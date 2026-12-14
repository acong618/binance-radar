import aiohttp
import pandas as pd

class Binance:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.session = None

    async def __aenter__(self):
        timeout = aiohttp.ClientTimeout(total=15)
        self.session = aiohttp.ClientSession(timeout=timeout, headers={"User-Agent":"BinanceRadarLocal/0.1"})
        return self

    async def __aexit__(self, *args):
        await self.session.close()

    async def get(self, path, params=None):
        async with self.session.get(self.base + path, params=params) as r:
            r.raise_for_status()
            return await r.json()

    async def symbols(self):
        info = await self.get("/fapi/v1/exchangeInfo")
        return [s["symbol"] for s in info["symbols"]
                if s.get("status") == "TRADING"
                and s.get("contractType") == "PERPETUAL"
                and s.get("quoteAsset") == "USDT"
                and s.get("symbol", "").endswith("USDT")]

    async def tickers(self):
        return await self.get("/fapi/v1/ticker/24hr")

    async def klines(self, symbol, interval, limit=260):
        raw = await self.get("/fapi/v1/klines", {"symbol":symbol,"interval":interval,"limit":limit})
        cols = ["open_time","open","high","low","close","volume","close_time","quote_volume","trades","taker_buy_base","taker_buy_quote","ignore"]
        df = pd.DataFrame(raw, columns=cols)
        for c in ["open","high","low","close","volume","quote_volume","taker_buy_base","taker_buy_quote"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        return df.rename(columns={"quote_volume":"qvolume"})

    async def funding(self, symbol):
        d = await self.get("/fapi/v1/premiumIndex", {"symbol":symbol})
        return float(d.get("lastFundingRate", 0))

    async def open_interest(self, symbol):
        d = await self.get("/fapi/v1/openInterest", {"symbol":symbol})
        return float(d.get("openInterest", 0))
