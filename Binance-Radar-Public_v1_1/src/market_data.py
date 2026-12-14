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
