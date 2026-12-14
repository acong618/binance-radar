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
