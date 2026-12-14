from pathlib import Path
from datetime import datetime
import shutil
import tempfile
import subprocess
import traceback

ROOT = Path(__file__).resolve().parent


QUALITY_CODE = r'''
import math
import time
from collections import defaultdict, deque
from statistics import median


# ==============================
# 基础参数
# ==============================

SCAN_INTERVAL = 60

MAX_DATA_AGE_SECONDS = 180

MAX_FUTURE_SECONDS = 30

NEW_LISTING_DAYS = 7

DELIVERY_WARNING_DAYS = 14

REFERENCE_TOLERANCE_SECONDS = 20

WINDOWS = (1, 5, 15)


# ==============================
# 已知商品分类
# ==============================

PRECIOUS_METALS = {
    "XAUUSDT",
    "XAGUSDT",
    "XPTUSDT",
    "XPDUSDT",
}

ENERGY = {
    "BZUSDT",
    "CLUSDT",
    "NATGASUSDT",
}

INDUSTRIAL_METALS = {
    "COPPERUSDT",
}

EQUITY_TYPES = {
    "EQUITY",
    "HK_EQUITY",
    "KR_EQUITY",
    "CN_EQUITY",
    "TW_EQUITY",
}


def asset_class(item):
    symbol = item["symbol"]

    underlying = str(
        item.get("underlying", "")
    ).upper()

    contract = str(
        item.get("contract_type", "")
    ).upper()

    original = str(
        item.get("category", "")
    ).upper()

    if "QUARTER" in contract:
        return "DELIVERY"

    if underlying == "PREMARKET":
        return "PREMARKET"

    if underlying == "COMMODITY":
        if symbol in PRECIOUS_METALS:
            return "PRECIOUS_METAL"

        if symbol in ENERGY:
            return "ENERGY"

        if symbol in INDUSTRIAL_METALS:
            return "INDUSTRIAL_METAL"

        return "COMMODITY"

    if underlying in EQUITY_TYPES:
        return underlying

    if underlying == "FX":
        return "FX"

    if underlying == "INDEX":
        if original == "CRYPTO":
            return "CRYPTO_INDEX"

        return "INDEX"

    if original == "CRYPTO":
        return "CRYPTO"

    if original == "TRADFI":
        return "OTHER_TRADFI"

    return "OTHER"


def market_group(asset):
    if asset in {"CRYPTO", "CRYPTO_INDEX"}:
        return "CRYPTO"

    if asset == "DELIVERY":
        return "DELIVERY"

    if asset == "PREMARKET":
        return "PREMARKET"

    if asset == "OTHER":
        return "OTHER"

    return "TRADFI"


def safe_float(value):
    try:
        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (TypeError, ValueError):
        return None


def safe_timestamp(value):
    try:
        stamp = int(value)

        if stamp <= 0:
            return None

        return stamp

    except (TypeError, ValueError, OverflowError):
        return None


def liquidity_level(asset, turnover):
    if turnover is None or turnover <= 0:
        return "NO_VOLUME"

    if asset not in {"CRYPTO", "CRYPTO_INDEX"}:
        return "SEPARATE_MODEL"

    if turnover >= 1_000_000_000:
        return "L1"

    if turnover >= 100_000_000:
        return "L2"

    if turnover >= 10_000_000:
        return "L3"

    if turnover >= 1_000_000:
        return "L4"

    return "L5"


def assess_item(item, ticker, now_ms):
    symbol = item["symbol"]
    asset = asset_class(item)
    group = market_group(asset)

    reasons = []

    result = {
        "symbol": symbol,
        "asset": asset,
        "group": group,
        "contract_type": item.get("contract_type"),
        "underlying": item.get("underlying"),
        "tags": "|".join(
            str(x) for x in item.get("tags", [])
        ),
        "status": "MISSING",
        "price": None,
        "turnover": None,
        "change_24h": None,
        "ticker_time": None,
        "age_seconds": None,
        "liquidity": "UNKNOWN",
        "listing_days": None,
        "delivery_days": None,
        "change_1m": None,
        "change_5m": None,
        "change_15m": None,
        "reason_1m": "",
        "reason_5m": "",
        "reason_15m": "",
        "risk": "",
    }

    onboard = safe_timestamp(
        item.get("onboard_time")
    )

    if onboard is not None:
        days = (now_ms - onboard) / 86400000

        result["listing_days"] = round(days, 2)

        if 0 <= days < NEW_LISTING_DAYS:
            reasons.append("新上市合约")

        if days < 0:
            reasons.append("上市时间异常")

    if asset == "DELIVERY":
        delivery = safe_timestamp(
            item.get("delivery_time")
        )

        if delivery is not None:
            days = (
                delivery - now_ms
            ) / 86400000

            result["delivery_days"] = round(days, 2)

            if days <= 0:
                reasons.append("交割时间已到")

            elif days <= DELIVERY_WARNING_DAYS:
                reasons.append("临近交割")

        else:
            reasons.append("缺少交割时间")

    if asset == "PREMARKET":
        reasons.append("预市场高风险")

    if group == "TRADFI":
        reasons.append("底层交易时段待核验")

    if asset in {"OTHER", "OTHER_TRADFI"}:
        reasons.append("资产类型待核实")

    if ticker is None:
        reasons.append("缺少行情记录")

        result["risk"] = "|".join(reasons)

        return result

    price = safe_float(
        ticker.get("lastPrice")
    )

    turnover = safe_float(
        ticker.get("quoteVolume")
    )

    change = safe_float(
        ticker.get("priceChangePercent")
    )

    ticker_time = safe_timestamp(
        ticker.get("closeTime")
    )

    result["price"] = price
    result["turnover"] = turnover
    result["change_24h"] = change
    result["ticker_time"] = ticker_time

    if (
        price is None
        or price <= 0
        or turnover is None
        or turnover < 0
        or change is None
        or ticker_time is None
    ):
        result["status"] = "INVALID"

        reasons.append("行情字段异常")

        result["risk"] = "|".join(reasons)

        return result

    age = (now_ms - ticker_time) / 1000

    result["age_seconds"] = round(age, 2)

    level = liquidity_level(asset, turnover)

    result["liquidity"] = level

    if age < -MAX_FUTURE_SECONDS:
        result["status"] = "FUTURE_TIME"

        reasons.append("行情时间超前")

    elif age > MAX_DATA_AGE_SECONDS:
        result["status"] = "STALE"

        reasons.append("行情统计时间过旧")

    elif turnover == 0:
        result["status"] = "NO_VOLUME"

        reasons.append("24小时无成交额")

    else:
        result["status"] = "OK"

    if level == "L5":
        reasons.append("低成交额")

    elif level == "L4":
        reasons.append("流动性需审查")

    if (
        group != "CRYPTO"
        and 0 < turnover < 100000
    ):
        reasons.append("24小时成交额低于10万USDT")

    result["risk"] = "|".join(reasons)

    return result


class PriceHistory:

    def __init__(self):
        self.samples = defaultdict(
            lambda: deque(maxlen=40)
        )

    def prune(self, active_symbols):
        for symbol in list(self.samples):
            if symbol not in active_symbols:
                del self.samples[symbol]

    def update(self, row, sampled_at):
        symbol = row["symbol"]

        if row["status"] != "OK":
            for minutes in WINDOWS:
                row[f"reason_{minutes}m"] = (
                    "CURRENT_" + row["status"]
                )

            return

        history = self.samples[symbol]

        # 当前与历史参考点都需要满足更严格的时间检查
        age = row["age_seconds"]

        if age is None or age > 60 or age < -5:
            for minutes in WINDOWS:
                row[f"reason_{minutes}m"] = (
                    "TICKER_TIME_UNRELIABLE"
                )

            return

        ticker_time = row["ticker_time"]

        if history:
            last_ticker = history[-1][2]

            if ticker_time < last_ticker:
                for minutes in WINDOWS:
                    row[f"reason_{minutes}m"] = (
                        "TIMESTAMP_REVERSED"
                    )

                return

            if ticker_time == last_ticker:
                for minutes in WINDOWS:
                    row[f"reason_{minutes}m"] = (
                        "TIMESTAMP_UNCHANGED"
                    )

                return

        current = (
            sampled_at,
            row["price"],
            ticker_time
        )

        history.append(current)

        for minutes in WINDOWS:
            change_key = f"change_{minutes}m"
            reason_key = f"reason_{minutes}m"

            duration = minutes * 60

            if len(history) < 2:
                row[reason_key] = "WARMUP"
                continue

            elapsed = sampled_at - history[0][0]

            if elapsed < duration:
                row[reason_key] = "WARMUP"
                continue

            target = sampled_at - duration

            eligible = [
                point
                for point in history
                if point[0] < sampled_at
                and abs(
                    point[0] - target
                ) <= REFERENCE_TOLERANCE_SECONDS
            ]

            if not eligible:
                row[reason_key] = "NO_REFERENCE"
                continue

            reference = min(
                eligible,
                key=lambda x: abs(x[0] - target)
            )

            old_sample, old_price, old_ticker = reference

            if old_price <= 0:
                row[reason_key] = "BAD_PRICE"
                continue

            exchange_elapsed = (
                ticker_time - old_ticker
            ) / 1000

            if abs(exchange_elapsed - duration) > 30:
                row[reason_key] = "TIME_GAP"
                continue

            change = (
                row["price"] / old_price - 1
            ) * 100

            if not math.isfinite(change):
                row[reason_key] = "BAD_PRICE"
                continue

            row[change_key] = round(change, 6)

            row[reason_key] = "OK"


def sector_statistics(rows):
    groups = defaultdict(list)

    for row in rows:
        if row["status"] != "OK":
            continue

        if row["asset"] != "CRYPTO":
            continue

        if row["turnover"] <= 0:
            continue

        tags = set(row["tags"].split("|"))

        for tag in tags:
            if not tag:
                continue

            if tag.upper() in {
                "CRYPTO",
                "TRADFI"
            }:
                continue

            groups[tag].append(row)

    result = []

    for tag, members in groups.items():
        if len(members) < 3:
            continue

        changes = [
            row["change_24h"]
            for row in members
        ]

        turnover = sum(
            row["turnover"]
            for row in members
        )

        weighted = sum(
            row["turnover"] * row["change_24h"]
            for row in members
        ) / turnover

        breadth = (
            sum(x > 0 for x in changes)
            / len(changes)
            * 100
        )

        five_minute = [
            row["change_5m"]
            for row in members
            if row["change_5m"] is not None
        ]

        result.append({
            "sector": tag,
            "samples": len(members),
            "avg_24h": round(
                sum(changes) / len(changes), 4
            ),
            "median_24h": round(
                median(changes), 4
            ),
            "weighted_24h": round(weighted, 4),
            "breadth": round(breadth, 2),
            "turnover": round(turnover, 2),
            "samples_5m": len(five_minute),
            "median_5m": (
                round(median(five_minute), 4)
                if len(five_minute) >= 3
                else None
            )
        })

    result.sort(
        key=lambda row: row["median_24h"],
        reverse=True
    )

    return result
'''


SCANNER_CODE = r'''
import asyncio
import csv
import logging
import os
import sys
import time
import tempfile

from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from logging.handlers import RotatingFileHandler

from .market_data import MarketData

from .market_scan import (
    acquire_lock,
    export_instruments
)

from .quality_v112 import (
    SCAN_INTERVAL,
    WINDOWS,
    PriceHistory,
    assess_item,
    sector_statistics,
)


ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"

DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

BEIJING = timezone(timedelta(hours=8))


def create_logger():
    log = logging.getLogger("radar_v112")

    log.setLevel(logging.INFO)
    log.propagate = False

    if log.handlers:
        return log

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s"
    )

    screen = logging.StreamHandler()
    screen.setFormatter(fmt)

    disk = RotatingFileHandler(
        LOG_DIR / "radar_v112.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=6,
        encoding="utf-8"
    )

    disk.setFormatter(fmt)

    log.addHandler(screen)
    log.addHandler(disk)

    return log


def csv_cell(value):
    if value is None:
        return ""

    if isinstance(value, str):
        if value.startswith(
            ("=", "+", "-", "@", "\t", "\r")
        ):
            return "'" + value

    return value


def save_csv(filename, headers, rows, log):
    destination = DATA_DIR / filename

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            newline="",
            encoding="utf-8-sig",
            dir=DATA_DIR,
            delete=False,
            suffix=".tmp"
        ) as file:

            temp_path = Path(file.name)

            writer = csv.writer(file)

            writer.writerow(
                list(headers.values())
            )

            for row in rows:
                writer.writerow([
                    csv_cell(row.get(key))
                    for key in headers
                ])

        os.replace(temp_path, destination)

    except PermissionError:
        log.warning(
            "%s 正被占用，请关闭Excel或WPS。",
            filename
        )

    except OSError as exc:
        log.warning(
            "%s 保存失败：%s",
            filename,
            type(exc).__name__
        )

    finally:
        if temp_path and temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


STATUS_HEADERS = {
    "sample_time": "采样时间_北京时间",
    "symbol": "交易对",
    "asset": "资产分类",
    "group": "市场分组",
    "contract_type": "合约类型",
    "underlying": "官方标的类型",
    "tags": "所属板块",
    "status": "行情状态",
    "price": "最新价格",
    "turnover": "24小时成交额_USDT",
    "change_24h": "24小时涨跌幅_百分比",
    "ticker_time": "行情统计时间戳",
    "age_seconds": "行情统计时间偏差_秒",
    "liquidity": "流动性初步分级",
    "listing_days": "上市天数",
    "delivery_days": "剩余交割天数",
    "change_1m": "1分钟变化_百分比",
    "change_5m": "5分钟变化_百分比",
    "change_15m": "15分钟变化_百分比",
    "reason_1m": "1分钟样本状态",
    "reason_5m": "5分钟样本状态",
    "reason_15m": "15分钟样本状态",
    "risk": "风险标记"
}


MOVEMENT_HEADERS = {
    "sample_time": "采样时间_北京时间",
    "symbol": "交易对",
    "asset": "资产类型",
    "price": "价格",
    "change_1m": "1分钟变化_百分比",
    "change_5m": "5分钟变化_百分比",
    "change_15m": "15分钟变化_百分比",
    "change_24h": "24小时变化_百分比",
    "turnover": "24小时成交额_USDT",
    "liquidity": "流动性分级",
    "risk": "风险标记"
}


SECTOR_HEADERS = {
    "sample_time": "采样时间_北京时间",
    "sector": "板块",
    "samples": "24小时样本数",
    "avg_24h": "24小时等权平均涨跌幅_百分比",
    "median_24h": "24小时中位数涨跌幅_百分比",
    "weighted_24h": "24小时成交额加权涨跌幅_百分比",
    "breadth": "上涨标的占比_百分比",
    "turnover": "板块24小时成交额_USDT",
    "samples_5m": "5分钟有效样本",
    "median_5m": "5分钟中位数涨跌幅_百分比"
}


def status_report(rows, log):
    total = len(rows)

    states = Counter(
        row["status"]
        for row in rows
    )

    groups = defaultdict(Counter)

    for row in rows:
        groups[row["asset"]][row["status"]] += 1

    valid = states["OK"]

    matched = total - states["MISSING"]

    log.info(
        "USDT总合约：%s | 行情匹配：%s | 有效行情：%s",
        total,
        matched,
        valid
    )

    if total:
        log.info(
            "清单匹配率：%.2f%% | 数据检查通过率：%.2f%%",
            matched / total * 100,
            valid / total * 100
        )

    log.info(
        "行情状态：%s",
        dict(states)
    )

    log.info("---------- 资产分类及行情状态 ----------")

    for asset in sorted(groups):
        count = groups[asset]
        total_asset = sum(count.values())

        log.info(
            "%-18s | 总数 %3d | 正常 %3d | 过期 %3d | 其他异常 %3d",
            asset,
            total_asset,
            count["OK"],
            count["STALE"],
            total_asset - count["OK"] - count["STALE"]
        )

    stale_rows = [
        row for row in rows
        if row["status"] == "STALE"
    ]

    if stale_rows:
        stale_rows.sort(
            key=lambda row: row["age_seconds"],
            reverse=True
        )

        log.warning(
            "过期行情共%s个，以下为时间偏差最大前5：",
            len(stale_rows)
        )

        for row in stale_rows[:5]:
            log.warning(
                "%s | %s | 时间偏差 %.1f分钟",
                row["symbol"],
                row["asset"],
                row["age_seconds"] / 60
            )

    low = [
        row for row in rows
        if row["liquidity"] == "L5"
    ]

    new_listings = [
        row for row in rows
        if "新上市合约" in row["risk"]
    ]

    deliveries = [
        row for row in rows
        if "临近交割" in row["risk"]
    ]

    log.info(
        "低成交额加密合约：%s | 新上市：%s | 临近交割：%s",
        len(low),
        len(new_listings),
        len(deliveries)
    )

    if new_listings:
        log.info(
            "新上市示例：%s",
            ", ".join(
                row["symbol"]
                for row in new_listings[:10]
            )
        )

    if deliveries:
        log.info(
            "临近交割合约：%s",
            ", ".join(
                row["symbol"]
                for row in deliveries
            )
        )


def breadth_report(rows, log):
    crypto = [
        row for row in rows
        if row["asset"] == "CRYPTO"
        and row["status"] == "OK"
    ]

    if not crypto:
        log.warning("没有有效加密市场广度样本")
        return

    up = sum(
        row["change_24h"] > 0
        for row in crypto
    )

    down = sum(
        row["change_24h"] < 0
        for row in crypto
    )

    flat = len(crypto) - up - down

    log.info("---------- 加密市场广度 ----------")

    log.info(
        "上涨 %s | 下跌 %s | 平盘 %s | 上涨比例 %.2f%%",
        up,
        down,
        flat,
        up / len(crypto) * 100
    )

    for symbol in ("BTCUSDT", "ETHUSDT"):

        row = next(
            (
                row
                for row in crypto
                if row["symbol"] == symbol
            ),
            None
        )

        if row:
            log.info(
                "%s | 价格 %.8g | 24h %+.2f%%",
                symbol,
                row["price"],
                row["change_24h"]
            )


def movement_report(rows, log):
    for minutes in WINDOWS:

        key = f"change_{minutes}m"
        reason_key = f"reason_{minutes}m"

        usable = [
            row for row in rows
            if row[key] is not None
        ]

        reasons = Counter(
            row[reason_key]
            for row in rows
            if row[key] is None
        )

        log.info(
            "%s分钟价格变化 | 有效样本 %s/%s",
            minutes,
            len(usable),
            len(rows)
        )

        if reasons:
            log.info(
                "%s分钟未纳入原因：%s",
                minutes,
                dict(reasons)
            )

        if not usable:
            continue

        groups = defaultdict(list)

        for row in usable:
            groups[row["group"]].append(row)

        for group, members in sorted(groups.items()):

            members.sort(
                key=lambda row: abs(row[key]),
                reverse=True
            )

            log.info(
                "%s | %s分钟价格异动 | 样本%s",
                group,
                minutes,
                len(members)
            )

            limit = 5 if minutes == 5 else 3

            for row in members[:limit]:

                log.info(
                    "%s | %+.3f%% | 成交额 %.2f万 | %s",
                    row["symbol"],
                    row[key],
                    row["turnover"] / 10000,
                    row["liquidity"]
                )


def sector_report(sectors, log):
    log.info("---------- 板块中位数涨幅前5 ----------")

    for row in sectors[:5]:

        log.info(
            "%s | 均值 %+.2f%% | 中位数 %+.2f%% "
            "| 上涨比例 %.1f%% | 样本 %s",
            row["sector"],
            row["avg_24h"],
            row["median_24h"],
            row["breadth"],
            row["samples"]
        )


async def scan_once(api, history, log):
    instruments = await api.instruments()

    tickers = await api.tickers()

    sample_clock = time.monotonic()

    now_ms = api.now_ms()

    sample_time = datetime.fromtimestamp(
        now_ms / 1000,
        tz=BEIJING
    ).strftime("%Y-%m-%d %H:%M:%S")

    ticker_map = {
        ticker["symbol"]: ticker
        for ticker in tickers
        if isinstance(ticker, dict)
        and ticker.get("symbol")
    }

    history.prune(set(instruments))

    rows = []

    for symbol, item in sorted(instruments.items()):

        row = assess_item(
            item,
            ticker_map.get(symbol),
            now_ms
        )

        row["sample_time"] = sample_time

        history.update(
            row,
            sample_clock
        )

        rows.append(row)

    log.info("=" * 68)

    log.info(
        "本轮交易所校准时间：%s（北京时间）",
        sample_time
    )

    status_report(rows, log)

    breadth_report(rows, log)

    sectors = sector_statistics(rows)

    for row in sectors:
        row["sample_time"] = sample_time

    sector_report(sectors, log)

    log.info("---------- 多周期价格异动 ----------")

    movement_report(rows, log)

    movements = [
        row for row in rows
        if row["change_5m"] is not None
    ]

    movements.sort(
        key=lambda row: abs(row["change_5m"]),
        reverse=True
    )

    save_csv(
        "市场状态明细.csv",
        STATUS_HEADERS,
        rows,
        log
    )

    save_csv(
        "价格异动排行榜.csv",
        MOVEMENT_HEADERS,
        movements,
        log
    )

    save_csv(
        "板块强弱排行榜.csv",
        SECTOR_HEADERS,
        sectors,
        log
    )

    try:
        export_instruments(instruments)

    except OSError as exc:
        log.warning(
            "合约交易清单保存失败：%s",
            type(exc).__name__
        )

    log.info(
        "市场扫描完成 | 只读模式 | 暂不发送正式交易信号"
    )


async def main():
    log = create_logger()

    log.info("=" * 68)
    log.info("BINANCE RADAR PRO V1.1.2-A")
    log.info("全市场行情质量与多周期异动系统")
    log.info("数据来源：Binance公开市场行情")
    log.info("自动交易：禁用")
    log.info("正式Telegram交易推送：未启用")
    log.info("扫描间隔：%s秒", SCAN_INTERVAL)
    log.info("=" * 68)

    history = PriceHistory()

    failures = 0

    last_sync = None

    rounds = 0

    async with MarketData() as api:

        while True:
            started = time.monotonic()

            try:
                if (
                    last_sync is None
                    or started - last_sync >= 600
                ):

                    offset = await api.sync_time()

                    last_sync = time.monotonic()

                    log.info(
                        "服务器时间校准：%+.0f毫秒",
                        offset
                    )

                await scan_once(
                    api,
                    history,
                    log
                )

                rounds += 1

                failures = 0

                elapsed = time.monotonic() - started

                log.info(
                    "完成轮次：%s | 本轮耗时：%.2f秒",
                    rounds,
                    elapsed
                )

                await asyncio.sleep(
                    max(
                        5,
                        SCAN_INTERVAL - elapsed
                    )
                )

            except asyncio.CancelledError:
                raise

            except Exception as exc:
                failures += 1

                delay = min(
                    300,
                    10 * 2 ** min(failures - 1, 5)
                )

                log.exception(
                    "扫描异常：%s | %s秒后重试",
                    type(exc).__name__,
                    delay
                )

                await asyncio.sleep(delay)


if __name__ == "__main__":
    if not acquire_lock():
        print(
            "检测到全市场扫描程序正在运行，请勿重复启动。"
        )
        sys.exit(1)

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("\nBinance Radar Pro 已停止。")
'''


START_BAT = r'''@echo off
setlocal
title Binance Radar Pro V1.1.2-A

cd /d "%~dp0" || goto failed

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment missing.
    goto failed
)

if not exist "src\scanner_v112.py" (
    echo [ERROR] Scanner module missing.
    goto failed
)

if not exist "src\quality_v112.py" (
    echo [ERROR] Quality module missing.
    goto failed
)

echo ==================================================
echo             BINANCE RADAR PRO V1.1.2-A
echo ==================================================
echo.
echo Starting market scanner...
echo Press CTRL+C to stop.
echo.

".venv\Scripts\python.exe" -m src.scanner_v112

set "RESULT=%ERRORLEVEL%"

echo.
echo Scanner stopped. Exit code: %RESULT%
pause
exit /b %RESULT%

:failed
echo.
echo Startup failed.
pause
exit /b 1
'''


TEST_CODE = r'''
from src.quality_v112 import (
    PriceHistory,
    assess_item,
    asset_class
)

from src.scanner_v112 import (
    scan_once,
    create_logger
)


def make_row(price, timestamp):
    return {
        "symbol": "TESTUSDT",
        "status": "OK",
        "price": price,
        "ticker_time": timestamp,
        "age_seconds": 0,
        "change_1m": None,
        "change_5m": None,
        "change_15m": None
    }


history = PriceHistory()

base_time = 1800000000000

for minute in range(16):
    row = make_row(
        100 + minute,
        base_time + minute * 60000
    )

    history.update(
        row,
        1000.0 + minute * 60
    )

    if minute < 5:
        assert row["change_5m"] is None

    if minute == 5:
        assert abs(
            row["change_5m"] - 5
        ) < 0.00001

    if minute < 15:
        assert row["change_15m"] is None

    if minute == 15:
        assert abs(
            row["change_15m"] - 15
        ) < 0.00001


item = {
    "symbol": "XAUUSDT",
    "underlying": "COMMODITY",
    "contract_type": "TRADIFI_PERPETUAL",
    "category": "TRADFI",
    "tags": ["TradFi"]
}

assert asset_class(item) == "PRECIOUS_METAL"

item["symbol"] = "CLUSDT"

assert asset_class(item) == "ENERGY"

item["symbol"] = "COPPERUSDT"

assert asset_class(item) == "INDUSTRIAL_METAL"


ticker = {
    "lastPrice": "100",
    "quoteVolume": "800000",
    "priceChangePercent": "1",
    "closeTime": base_time - 600000
}

result = assess_item(
    item,
    ticker,
    base_time
)

assert result["status"] == "STALE"

ticker["closeTime"] = base_time

result = assess_item(
    item,
    ticker,
    base_time
)

assert result["status"] == "OK"

result = assess_item(
    item,
    None,
    base_time
)

assert result["status"] == "MISSING"

print("[OK] Local self-tests passed.")
'''


def main():
    print("=" * 60)
    print("        BINANCE RADAR PRO V1.1.2-A")
    print("              一键核心升级工具")
    print("=" * 60)

    print(f"\n当前目录：{ROOT}")

    if ROOT.name.lower() != "binance_radar_v1_1":
        raise RuntimeError(
            "当前目录不是binance_radar_v1_1，"
            "为保护原始项目，已停止升级。"
        )

    python = (
        ROOT / ".venv" / "Scripts" / "python.exe"
    )

    required = [
        ROOT / "src" / "__init__.py",
        ROOT / "src" / "market_data.py",
        ROOT / "src" / "market_scan.py",
        python
    ]

    print("\n[1/6] 检查上一版本文件...")

    for file in required:
        if not file.exists():
            raise RuntimeError(
                f"缺少必要文件：{file.name}"
            )

        print(f"[OK] {file.name}")

    files = {
        Path("src/quality_v112.py"): QUALITY_CODE,
        Path("src/scanner_v112.py"): SCANNER_CODE,
        Path("启动雷达_V112A.bat"): START_BAT
    }

    print("\n[2/6] 检查新版源码语法...")

    for relative, content in files.items():
        if relative.suffix == ".py":
            compile(
                content,
                str(relative),
                "exec"
            )

            print(f"[OK] {relative}")

    compile(
        TEST_CODE,
        "offline_self_test",
        "exec"
    )

    print("\n[3/6] 准备临时安装文件...")

    backup_dir = (
        ROOT
        / "backups"
        / (
            "V112A_"
            + datetime.now().strftime(
                "%Y%m%d_%H%M%S_%f"
            )
        )
    )

    originals = {}
    installed = []

    with tempfile.TemporaryDirectory(
        dir=ROOT
    ) as temp_folder:

        staging = Path(temp_folder)

        for relative, content in files.items():
            temp_file = staging / relative

            temp_file.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            temp_file.write_text(
                content.lstrip("\n"),
                encoding="utf-8"
            )

        print("\n[4/6] 备份已有同名文件...")

        for relative in files:
            destination = ROOT / relative

            if destination.exists():
                backup = backup_dir / relative

                backup.parent.mkdir(
                    parents=True,
                    exist_ok=True
                )

                shutil.copy2(
                    destination,
                    backup
                )

                originals[relative] = backup

                print(f"[已备份] {relative}")

            else:
                originals[relative] = None

        print("\n[5/6] 安装新模块...")

        try:
            for relative in files:
                source = staging / relative
                destination = ROOT / relative

                source.replace(destination)

                installed.append(relative)

                print(f"[OK] {relative}")

            print("\n[6/6] 本地离线自检...")

            result = subprocess.run(
                [
                    str(python),
                    "-c",
                    TEST_CODE
                ],
                cwd=ROOT,
                timeout=60
            )

            if result.returncode != 0:
                raise RuntimeError(
                    "离线自检未通过"
                )

        except Exception:
            print("\n安装失败，正在恢复原文件...")

            for relative in reversed(installed):
                destination = ROOT / relative
                backup = originals[relative]

                if backup is None:
                    destination.unlink(
                        missing_ok=True
                    )

                else:
                    shutil.copy2(
                        backup,
                        destination
                    )

            raise

    print("\n" + "=" * 60)
    print("          V1.1.2-A 升级安装完成")
    print("=" * 60)

    print("\n新增文件：")
    print("  src/quality_v112.py")
    print("  src/scanner_v112.py")
    print("  启动雷达_V112A.bat")

    print("\n原版程序未修改。")
    print("V1.1.1扫描模块未修改。")
    print(".env配置文件未修改。")
    print("未安装额外依赖。")
    print("未连接交易账户。")
    print("未自动启动扫描程序。")

    if any(originals.values()):
        print(f"\n备份位置：{backup_dir}")

    print("\n下一步：双击 启动雷达_V112A.bat")


if __name__ == "__main__":
    try:
        main()

    except Exception:
        print("\n[ERROR] 升级未完成")
        traceback.print_exc()

    finally:
        input("\n按回车键退出...")
