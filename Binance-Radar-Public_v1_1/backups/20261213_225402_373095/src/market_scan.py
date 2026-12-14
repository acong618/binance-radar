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
