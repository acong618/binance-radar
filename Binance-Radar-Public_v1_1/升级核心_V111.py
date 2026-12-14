from pathlib import Path
from datetime import datetime
import shutil
import py_compile
import tempfile
import traceback

ROOT = Path(__file__).resolve().parent

MARKET_DATA = r'''
import asyncio
import time
import math
from collections import Counter

import aiohttp
import pandas as pd


class MarketData:

    def __init__(self, base="https://fapi.binance.com"):
        self.base = base.rstrip("/")
        self.session = None

        self._exchange_cache = None
        self._exchange_time = 0

        self._server_offset = 0
        self._blocked_until = 0

        self._semaphore = asyncio.Semaphore(4)
        self._request_lock = asyncio.Lock()
        self._last_request = 0

    async def __aenter__(self):
        timeout = aiohttp.ClientTimeout(
            total=15,
            connect=8
        )

        self.session = aiohttp.ClientSession(
            timeout=timeout,
            headers={
                "User-Agent": "BinanceRadarPro/1.1.1"
            }
        )

        return self

    async def __aexit__(self, *args):
        if self.session:
            await self.session.close()

    async def _pace(self):
        async with self._request_lock:
            delay = 0.20 - (
                time.monotonic() - self._last_request
            )

            if delay > 0:
                await asyncio.sleep(delay)

            self._last_request = time.monotonic()

    async def get(self, path, params=None):
        if self.session is None:
            raise RuntimeError("行情会话尚未初始化")

        if time.monotonic() < self._blocked_until:
            raise RuntimeError("API处于限频保护期")

        last_error = None

        for attempt in range(3):
            try:
                async with self._semaphore:
                    await self._pace()

                    if time.monotonic() < self._blocked_until:
                        raise RuntimeError("API处于限频保护期")

                    async with self.session.get(
                        self.base + path,
                        params=params,
                        allow_redirects=False
                    ) as response:

                        status = response.status

                        if status in (418, 429):
                            default_wait = (
                                3600 if status == 418 else 120
                            )

                            try:
                                wait = float(
                                    response.headers.get(
                                        "Retry-After",
                                        default_wait
                                    )
                                )
                            except ValueError:
                                wait = default_wait

                            self._blocked_until = max(
                                self._blocked_until,
                                time.monotonic() + max(wait, 60)
                            )

                            raise RuntimeError(
                                f"Binance限频保护 HTTP {status}"
                            )

                        if 500 <= status < 600:
                            raise aiohttp.ClientConnectionError(
                                f"HTTP {status}"
                            )

                        if status != 200:
                            raise RuntimeError(
                                f"行情接口 HTTP {status}"
                            )

                        data = await response.json(
                            content_type=None
                        )

                        if isinstance(data, dict):
                            code = data.get("code")

                            if isinstance(code, int) and code < 0:
                                raise RuntimeError(
                                    f"Binance API错误码 {code}"
                                )

                        return data

            except (
                aiohttp.ClientError,
                asyncio.TimeoutError,
                ValueError
            ) as exc:

                last_error = type(exc).__name__

                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)

        raise RuntimeError(
            f"行情请求失败：{last_error}"
        )

    async def sync_time(self):
        before = time.time() * 1000

        data = await self.get("/fapi/v1/time")

        after = time.time() * 1000

        remote = int(data["serverTime"])

        self._server_offset = (
            remote - (before + after) / 2
        )

        return self._server_offset

    def now_ms(self):
        return int(
            time.time() * 1000 + self._server_offset
        )

    async def exchange_info(self, force=False):
        now = time.monotonic()

        if (
            not force
            and self._exchange_cache is not None
            and now - self._exchange_time < 600
        ):
            return self._exchange_cache

        data = await self.get(
            "/fapi/v1/exchangeInfo"
        )

        if not isinstance(data.get("symbols"), list):
            raise ValueError("合约清单格式错误")

        if not data["symbols"]:
            raise ValueError("合约清单为空")

        self._exchange_cache = data
        self._exchange_time = now

        return data

    @staticmethod
    def classify(item):
        contract = str(
            item.get("contractType", "")
        ).upper()

        underlying = str(
            item.get("underlyingType", "")
        ).upper()

        tags = {
            str(value).upper()
            for value in (
                item.get("underlyingSubType") or []
            )
        }

        if underlying == "PREMARKET":
            return "PREMARKET"

        if (
            "TRADFI" in contract
            or "TRADIFI" in contract
            or "TRADFI" in tags
        ):
            return "TRADFI"

        if underlying in {
            "EQUITY",
            "KR_EQUITY",
            "HK_EQUITY",
            "CN_EQUITY",
            "TW_EQUITY",
            "COMMODITY",
            "FX"
        }:
            return "TRADFI"

        if "QUARTER" in contract:
            return "DELIVERY"

        if (
            contract == "PERPETUAL"
            and (
                underlying == "COIN"
                or "CRYPTO" in tags
            )
        ):
            return "CRYPTO"

        return "OTHER"

    async def instruments(self):
        info = await self.exchange_info()

        result = {}

        for item in info["symbols"]:
            if item.get("status") != "TRADING":
                continue

            if item.get("quoteAsset") != "USDT":
                continue

            if item.get("marginAsset") != "USDT":
                continue

            symbol = item.get("symbol")

            if not symbol:
                continue

            tick_size = None

            for rule in item.get("filters", []):
                if rule.get("filterType") == "PRICE_FILTER":
                    tick_size = rule.get("tickSize")

            result[symbol] = {
                "symbol": symbol,
                "category": self.classify(item),
                "underlying": item.get(
                    "underlyingType", "UNKNOWN"
                ),
                "contract_type": item.get(
                    "contractType", "UNKNOWN"
                ),
                "tags": item.get(
                    "underlyingSubType", []
                ) or [],
                "onboard_time": item.get("onboardDate"),
                "delivery_time": item.get("deliveryDate"),
                "tick_size": tick_size
            }

        if not result:
            raise ValueError("未获取到USDT交易清单")

        return result

    async def tickers(self):
        result = await self.get(
            "/fapi/v1/ticker/24hr"
        )

        if not isinstance(result, list):
            raise ValueError("24小时行情格式异常")

        return result

    async def klines(
        self,
        symbol,
        interval,
        limit=260,
        closed_only=True
    ):
        snapshot_time = self.now_ms()

        count = min(
            1500,
            int(limit) + (1 if closed_only else 0)
        )

        raw = await self.get(
            "/fapi/v1/klines",
            {
                "symbol": symbol,
                "interval": interval,
                "limit": count
            }
        )

        columns = [
            "open_time", "open", "high", "low",
            "close", "volume", "close_time",
            "qvolume", "trades", "taker_buy_base",
            "taker_buy_quote", "ignore"
        ]

        df = pd.DataFrame(raw, columns=columns)

        if df.empty:
            raise ValueError("K线为空")

        numeric = [
            "open_time", "open", "high", "low",
            "close", "volume", "close_time",
            "qvolume", "trades", "taker_buy_base",
            "taker_buy_quote"
        ]

        for name in numeric:
            df[name] = pd.to_numeric(
                df[name],
                errors="coerce"
            )

        df = df.dropna(subset=numeric)

        df = df.sort_values(
            "open_time"
        ).drop_duplicates("open_time")

        if closed_only:
            df = df[
                df["close_time"] < snapshot_time
            ]

        if df.empty:
            raise ValueError("没有有效已收盘K线")

        if (df["close"] <= 0).any():
            raise ValueError("K线价格异常")

        if (df["volume"] < 0).any():
            raise ValueError("K线成交量异常")

        if (df["high"] < df["low"]).any():
            raise ValueError("K线高低价异常")

        return df.tail(limit).reset_index(drop=True)

    async def funding(self, symbol):
        data = await self.get(
            "/fapi/v1/premiumIndex",
            {"symbol": symbol}
        )

        return {
            "rate": float(data["lastFundingRate"]),
            "mark_price": float(data["markPrice"]),
            "next_time": data.get("nextFundingTime"),
            "time": data.get("time")
        }

    async def funding_history(self, symbol, limit=30):
        data = await self.get(
            "/fapi/v1/fundingRate",
            {
                "symbol": symbol,
                "limit": limit
            }
        )

        return [
            {
                "time": int(row["fundingTime"]),
                "rate": float(row["fundingRate"])
            }
            for row in data
        ]

    async def current_oi(self, symbol):
        data = await self.get(
            "/fapi/v1/openInterest",
            {"symbol": symbol}
        )

        return {
            "value": float(data["openInterest"]),
            "time": int(data["time"])
        }

    async def oi_history(self, symbol):
        data = await self.get(
            "/futures/data/openInterestHist",
            {
                "symbol": symbol,
                "period": "5m",
                "limit": 60
            }
        )

        values = {}

        for row in data:
            stamp = int(row["timestamp"])
            value = float(row["sumOpenInterest"])

            if value > 0 and math.isfinite(value):
                values[stamp] = value

        if not values:
            raise ValueError("历史OI数据不足")

        latest_time = max(values)
        latest = values[latest_time]

        result = {
            "latest": latest,
            "time": latest_time,
            "age_seconds": (
                self.now_ms() - latest_time
            ) / 1000,
            "samples": len(values)
        }

        for name, minutes in [
            ("5m", 5),
            ("15m", 15),
            ("1h", 60),
            ("4h", 240)
        ]:
            previous = values.get(
                latest_time - minutes * 60000
            )

            if previous is not None and previous > 0:
                result[name] = (
                    latest / previous - 1
                ) * 100
            else:
                result[name] = None

        return result

    async def market_ratio(self, symbol, kind):
        endpoints = {
            "global": (
                "/futures/data/globalLongShortAccountRatio",
                "longShortRatio"
            ),
            "top_account": (
                "/futures/data/topLongShortAccountRatio",
                "longShortRatio"
            ),
            "top_position": (
                "/futures/data/topLongShortPositionRatio",
                "longShortRatio"
            ),
            "taker": (
                "/futures/data/takerlongshortRatio",
                "buySellRatio"
            )
        }

        path, field = endpoints[kind]

        data = await self.get(
            path,
            {
                "symbol": symbol,
                "period": "15m",
                "limit": 5
            }
        )

        if not data:
            raise ValueError("多空比数据不足")

        row = max(
            data,
            key=lambda x: int(x["timestamp"])
        )

        return {
            "ratio": float(row[field]),
            "time": int(row["timestamp"])
        }

    async def orderbook(self, symbol):
        data = await self.get(
            "/fapi/v1/depth",
            {
                "symbol": symbol,
                "limit": 20
            }
        )

        bids = data["bids"]
        asks = data["asks"]

        bid = float(bids[0][0])
        ask = float(asks[0][0])

        if bid <= 0 or ask < bid:
            raise ValueError("盘口价格异常")

        bid_value = sum(
            float(price) * float(qty)
            for price, qty in bids
        )

        ask_value = sum(
            float(price) * float(qty)
            for price, qty in asks
        )

        total = bid_value + ask_value

        return {
            "bid": bid,
            "ask": ask,
            "spread_percent": (
                (ask - bid) / ((ask + bid) / 2)
            ) * 100,
            "bid_value": bid_value,
            "ask_value": ask_value,
            "imbalance": (
                (bid_value - ask_value) / total
                if total > 0 else None
            ),
            "event_time": data.get("E")
        }

    @staticmethod
    def distribution(instruments):
        return Counter(
            item["category"]
            for item in instruments.values()
        )
'''


MARKET_SCAN = r'''
import asyncio
import csv
import logging
import math
import sys
import time

from pathlib import Path
from datetime import datetime, timezone
from collections import Counter, defaultdict, deque
from logging.handlers import RotatingFileHandler

from .market_data import MarketData


ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"

DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

INTERVAL = 60

HISTORY = defaultdict(
    lambda: deque(maxlen=12)
)

LOCK_FILE = None


def acquire_lock():
    global LOCK_FILE

    if sys.platform != "win32":
        return True

    import msvcrt

    LOCK_FILE = open(
        DATA_DIR / "market_scan.lock",
        "a+b"
    )

    LOCK_FILE.seek(0, 2)

    if LOCK_FILE.tell() == 0:
        LOCK_FILE.write(b"1")
        LOCK_FILE.flush()

    LOCK_FILE.seek(0)

    try:
        msvcrt.locking(
            LOCK_FILE.fileno(),
            msvcrt.LK_NBLCK,
            1
        )
        return True

    except OSError:
        LOCK_FILE.close()
        LOCK_FILE = None
        return False


def setup_logging():
    logger = logging.getLogger("market_scan")
    logger.setLevel(logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s"
    )

    console = logging.StreamHandler()
    console.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        LOG_DIR / "market_scan.log",
        maxBytes=3 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8"
    )

    file_handler.setFormatter(formatter)

    logger.addHandler(console)
    logger.addHandler(file_handler)

    return logger


def export_instruments(instruments):
    destination = DATA_DIR / "合约交易清单.csv"
    temporary = destination.with_suffix(".tmp")

    with temporary.open(
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "交易对",
            "系统分类",
            "合约类型",
            "标的类型",
            "所属板块",
            "价格精度步长",
            "上市时间戳",
            "交割时间戳"
        ])

        for symbol, item in sorted(
            instruments.items()
        ):
            writer.writerow([
                symbol,
                item["category"],
                item["contract_type"],
                item["underlying"],
                "|".join(item["tags"]),
                item["tick_size"],
                item["onboard_time"],
                item["delivery_time"]
            ])

    temporary.replace(destination)


def calculate_change(symbol, now_ms, price):
    samples = HISTORY[symbol]

    if not samples or samples[-1][0] < now_ms:
        samples.append((now_ms, price))

    target = now_ms - 300000

    candidates = [
        (abs(stamp - target), old_price)
        for stamp, old_price in samples
        if abs(stamp - target) <= 45000
    ]

    if not candidates:
        return None

    _, old_price = min(candidates)

    if old_price <= 0:
        return None

    return (price / old_price - 1) * 100


async def scan_once(api, logger):
    instruments = await api.instruments()

    tickers = await api.tickers()

    now_ms = api.now_ms()

    valid = {}
    stale = set()
    invalid = set()

    for ticker in tickers:
        symbol = ticker.get("symbol")

        if symbol not in instruments:
            continue

        try:
            price = float(ticker["lastPrice"])
            volume = float(ticker["quoteVolume"])
            change = float(
                ticker["priceChangePercent"]
            )

            close_time = int(ticker["closeTime"])

            if not all(
                math.isfinite(x)
                for x in (price, volume, change)
            ):
                raise ValueError

            if price <= 0 or volume < 0:
                raise ValueError

            age = now_ms - close_time

            if age > 180000 or age < -30000:
                stale.add(symbol)
                continue

            valid[symbol] = {
                "price": price,
                "volume": volume,
                "change": change,
                "time": close_time,
                "category": instruments[symbol]["category"]
            }

        except (KeyError, ValueError, TypeError):
            invalid.add(symbol)

    missing = (
        set(instruments)
        - set(valid)
        - stale
        - invalid
    )

    logger.info("-" * 55)

    logger.info(
        "USDT交易清单：%s | 有效行情：%s",
        len(instruments),
        len(valid)
    )

    logger.info(
        "行情更新过期：%s | 格式异常：%s | 未匹配：%s",
        len(stale),
        len(invalid),
        len(missing)
    )

    logger.info(
        "基础行情匹配率：%.2f%%",
        len(valid) / len(instruments) * 100
    )

    distribution = api.distribution(instruments)

    logger.info(
        "资产分类：%s",
        dict(distribution)
    )

    contracts = Counter(
        item["contract_type"]
        for item in instruments.values()
    )

    logger.info(
        "合约类型：%s",
        dict(contracts)
    )

    for label, symbols in [
        ("数据过期", stale),
        ("数据异常", invalid),
        ("行情缺失", missing)
    ]:
        if symbols:
            logger.warning(
                "%s示例：%s",
                label,
                ", ".join(sorted(symbols)[:10])
            )

    if not valid:
        logger.warning("本轮没有有效行情")
        return

    crypto = {
        symbol: row
        for symbol, row in valid.items()
        if row["category"] == "CRYPTO"
        and row["volume"] > 0
    }

    if crypto:
        up = sum(
            row["change"] > 0
            for row in crypto.values()
        )

        down = sum(
            row["change"] < 0
            for row in crypto.values()
        )

        logger.info(
            "加密市场24h广度：上涨%s | 下跌%s | 平盘%s",
            up,
            down,
            len(crypto) - up - down
        )

        logger.info(
            "加密市场上涨比例：%.2f%%",
            up / len(crypto) * 100
        )

    for symbol in ("BTCUSDT", "ETHUSDT"):
        row = valid.get(symbol)

        if row:
            logger.info(
                "%s | 价格 %.8g | 24h涨跌幅 %+.2f%%",
                symbol,
                row["price"],
                row["change"]
            )

    sector_map = defaultdict(list)

    ignored_tags = {
        "CRYPTO", "TRADFI"
    }

    for symbol, row in crypto.items():
        for tag in set(
            instruments[symbol]["tags"]
        ):
            if str(tag).upper() not in ignored_tags:
                sector_map[tag].append(row)

    sectors = []

    for tag, rows in sector_map.items():
        if len(rows) < 3:
            continue

        average = sum(
            row["change"]
            for row in rows
        ) / len(rows)

        breadth = sum(
            row["change"] > 0
            for row in rows
        ) / len(rows) * 100

        turnover = sum(
            row["volume"]
            for row in rows
        )

        sectors.append(
            (tag, average, breadth, turnover, len(rows))
        )

    sectors.sort(
        key=lambda item: item[1],
        reverse=True
    )

    if sectors:
        logger.info(
            "加密板块24h等权涨幅前5："
        )

        for tag, avg, breadth, turnover, size in sectors[:5]:
            logger.info(
                "%s | 均涨跌 %+.2f%% | 上涨占比 %.1f%%"
                " | 成交额 %.2f亿 | 样本%s",
                tag,
                avg,
                breadth,
                turnover / 100000000,
                size
            )

    movements = defaultdict(list)

    for symbol, row in valid.items():
        five_min_change = calculate_change(
            symbol,
            row["time"],
            row["price"]
        )

        if five_min_change is None:
            continue

        if row["volume"] <= 0:
            continue

        movements[row["category"]].append(
            (
                symbol,
                five_min_change,
                row["volume"]
            )
        )

    if not movements:
        logger.info(
            "正在积累短周期价格样本，约5分钟后显示异动榜。"
        )

    for category, rows in movements.items():
        rows.sort(
            key=lambda item: abs(item[1]),
            reverse=True
        )

        logger.info(
            "%s | 约5分钟价格异动前5 | 有效样本%s",
            category,
            len(rows)
        )

        for symbol, change, volume in rows[:5]:
            logger.info(
                "%s | %+.3f%% | 24h成交额 %.2f万USDT",
                symbol,
                change,
                volume / 10000
            )

    logger.info(
        "本轮仅为基础行情监控，不生成正式交易指令。"
    )

    try:
        export_instruments(instruments)

    except PermissionError:
        logger.warning(
            "交易清单CSV可能正被Excel占用，请关闭后重试。"
        )

    except OSError as exc:
        logger.warning(
            "交易清单保存失败：%s",
            type(exc).__name__
        )


async def main():
    logger = setup_logging()

    logger.info("=" * 55)
    logger.info("BINANCE RADAR PRO V1.1.1")
    logger.info("全市场基础行情扫描模块")
    logger.info("数据模式：公开行情，只读")
    logger.info("自动交易：已禁用")
    logger.info("Telegram正式信号：本模块暂未启用")
    logger.info("=" * 55)

    failures = 0
    clock_sync_time = None

    async with MarketData() as api:

        while True:
            start = time.monotonic()

            try:
                if (
                    clock_sync_time is None
                    or start - clock_sync_time >= 600
                ):
                    offset = await api.sync_time()
                    clock_sync_time = time.monotonic()

                    logger.info(
                        "服务器时间校准：%+.0f毫秒",
                        offset
                    )

                await scan_once(api, logger)

                failures = 0

                elapsed = time.monotonic() - start

                logger.info(
                    "本轮耗时：%.2f秒",
                    elapsed
                )

                await asyncio.sleep(
                    max(5, INTERVAL - elapsed)
                )

            except asyncio.CancelledError:
                raise

            except Exception as exc:
                failures += 1

                delay = min(
                    300,
                    10 * (2 ** min(failures - 1, 5))
                )

                logger.warning(
                    "扫描异常：%s | %s | %s秒后重试",
                    type(exc).__name__,
                    str(exc)[:150],
                    delay
                )

                await asyncio.sleep(delay)


if __name__ == "__main__":
    if not acquire_lock():
        print("全市场扫描程序已经运行，请勿重复启动。")
        sys.exit(1)

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("\n全市场扫描已停止。")

    finally:
        if LOCK_FILE is not None:
            LOCK_FILE.close()
'''


START_BAT = r'''@echo off
setlocal
title Binance Radar Pro - Market Scanner V1.1.1

cd /d "%~dp0" || goto failed

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found.
    goto failed
)

if not exist "src\market_data.py" (
    echo [ERROR] market_data.py not found.
    goto failed
)

if not exist "src\market_scan.py" (
    echo [ERROR] market_scan.py not found.
    goto failed
)

echo ==============================================
echo       BINANCE RADAR PRO V1.1.1
echo       FULL MARKET MONITOR
echo ==============================================
echo.

".venv\Scripts\python.exe" -m src.market_scan

echo.
echo Market scanner stopped.
pause
exit /b 0

:failed
echo Startup failed.
pause
exit /b 1
'''


def install():
    print("=" * 58)
    print("BINANCE RADAR PRO V1.1.1")
    print("全市场行情核心模块升级工具")
    print("=" * 58)

    print(f"\n当前项目：{ROOT}")

    if ROOT.name.lower() != "binance_radar_v1_1":
        raise RuntimeError(
            "当前目录不是binance_radar_v1_1，"
            "为保护原始项目，升级已停止。"
        )

    if not (ROOT / "src" / "bot.py").exists():
        raise RuntimeError("没有找到原始项目src/bot.py")

    if not (
        ROOT / ".venv" / "Scripts" / "python.exe"
    ).exists():
        raise RuntimeError("未找到独立虚拟环境")

    files = {
        Path("src/market_data.py"): MARKET_DATA,
        Path("src/market_scan.py"): MARKET_SCAN,
        Path("启动全市场扫描.bat"): START_BAT
    }

    print("\n[1/4] 检查新增文件语法...")

    for relative, content in files.items():
        if relative.suffix == ".py":
            compile(
                content,
                str(relative),
                "exec"
            )

            print(f"[OK] {relative}")

    print("\n[2/4] 准备临时安装文件...")

    backup_dir = (
        ROOT
        / "backups"
        / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    )

    originals = {}
    written = []

    with tempfile.TemporaryDirectory(
        dir=ROOT
    ) as temp:

        staging = Path(temp)

        for relative, content in files.items():
            temporary = staging / relative

            temporary.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            temporary.write_text(
                content.lstrip("\n"),
                encoding="utf-8"
            )

            if relative.suffix == ".py":
                py_compile.compile(
                    str(temporary),
                    doraise=True
                )

        print("\n[3/4] 检查并备份已有同名文件...")

        for relative in files:
            destination = ROOT / relative

            if destination.exists():
                backup = backup_dir / relative

                backup.parent.mkdir(
                    parents=True,
                    exist_ok=True
                )

                shutil.copy2(destination, backup)
                originals[relative] = backup

                print(f"[备份] {relative}")

            else:
                originals[relative] = None

        print("\n[4/4] 安装新版市场模块...")

        try:
            for relative in files:
                source = staging / relative
                destination = ROOT / relative

                source.replace(destination)
                written.append(relative)

                print(f"[OK] {relative}")

        except Exception:
            print("安装异常，尝试恢复已修改文件...")

            for relative in reversed(written):
                destination = ROOT / relative
                backup = originals[relative]

                if backup is None:
                    destination.unlink(missing_ok=True)
                else:
                    shutil.copy2(backup, destination)

            raise

    print("\n" + "=" * 58)
    print("V1.1.1 全市场行情模块安装完成")
    print("=" * 58)

    print("\n本次新增：")
    print("src/market_data.py")
    print("src/market_scan.py")
    print("启动全市场扫描.bat")

    print("\n原始策略及配置文件没有修改。")
    print("没有读取或修改.env。")
    print("没有自动启动程序。")

    if any(originals.values()):
        print(f"\n已有文件备份位置：{backup_dir}")

    print("\n下一步：双击 启动全市场扫描.bat")


if __name__ == "__main__":
    try:
        install()

    except Exception:
        print("\n升级失败：")
        traceback.print_exc()

    finally:
        input("\n按回车键退出...")
