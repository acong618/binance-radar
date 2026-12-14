import asyncio, os, time, logging
from datetime import datetime, timezone
from dotenv import load_dotenv
import aiohttp
from .binance import Binance
from .strategy import analyze, regime

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("radar")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN","").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID","").strip()
BASE = os.getenv("BINANCE_FAPI_BASE","https://fapi.binance.com").strip()
INTERVAL = max(30, int(os.getenv("SCAN_INTERVAL_SECONDS","60")))
MIN_VOL = float(os.getenv("MIN_QUOTE_VOLUME","10000000"))
MAX_SYMBOLS = int(os.getenv("MAX_SYMBOLS_PER_CYCLE","35"))
COOLDOWN = int(os.getenv("ALERT_COOLDOWN_MINUTES","180")) * 60
sent = {}

async def telegram(text):
    if not TOKEN or not CHAT_ID:
        log.warning("Telegram 未配置，跳过推送。请编辑 .env")
        return
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    async with aiohttp.ClientSession() as s:
        async with s.post(url, json={"chat_id":CHAT_ID,"text":text,"disable_web_page_preview":True}) as r:
            if r.status >= 400:
                log.error("Telegram 推送失败：%s %s", r.status, await r.text())

def fmt(x):
    return f"{x:.8g}"

async def scan_once(api):
    symbols = await api.symbols()
    tickers = await api.tickers()
    eligible = []
    for t in tickers:
        sym = t.get("symbol")
        qv = float(t.get("quoteVolume",0) or 0)
        if sym in symbols and qv >= MIN_VOL:
            eligible.append((sym,qv))
    eligible.sort(key=lambda x:x[1], reverse=True)
    # 以流动性优先，避免对全市场每个symbol都打高权重K线请求。
    candidates = eligible[:MAX_SYMBOLS]

    btc4 = await api.klines("BTCUSDT","4h",260)
    btc1d = await api.klines("BTCUSDT","1d",260)
    from .strategy import regime
    market_regime, _ = regime(btc4, btc1d)
    log.info("市场状态：%s；活跃合约：%s；深度扫描：%s", market_regime, len(eligible), len(candidates))

    for sym, qv in candidates:
        try:
            df4, df1d, df1, df15 = await asyncio.gather(
                api.klines(sym,"4h",260), api.klines(sym,"1d",260), api.klines(sym,"1h",260), api.klines(sym,"15m",260))
            funding, oi = await asyncio.gather(api.funding(sym), api.open_interest(sym))
            signal = analyze(sym, df4, df1d, df1, df15, funding, oi)
            if not signal: continue
            now = time.time()
            key = (sym, signal["direction"])
            if now - sent.get(key,0) < COOLDOWN: continue
            sent[key] = now
            msg = (
                f"【Binance Radar 候选机会】\\n"
                f"{sym}  {signal['direction']}\\n"
                f"评级：{signal['score']}/10（规则评分，不是胜率）\\n"
                f"大周期环境：{signal['regime']}\\n"
                f"参考现价：{fmt(signal['price'])}\\n"
                f"计划入场区：{fmt(signal['entry_low'])} – {fmt(signal['entry_high'])}\\n"
                f"止损参考：{fmt(signal['stop'])}\\n"
                f"止盈1：{fmt(signal['tp1'])}\\n"
                f"止盈2：{fmt(signal['tp2'])}\\n"
                f"理论盈亏比约：1:{signal['rr']:.2f}\\n"
                f"资金费率：{signal['funding']:.6%}\\n"
                f"OI快照：{fmt(signal['oi'])}\\n"
                f"15m量能/均量：{signal['vol_ratio']:.2f}x\\n"
                f"依据：\\n- " + "\\n- ".join(signal["reasons"]) +
                f"\\n失效条件：15分钟收盘有效跌破/突破止损参考位，或4小时市场状态反转。"
                f"\\n数据时间：{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"
                f"\\n注意：候选计划，不保证成交或盈利；请核验盘口、滑点、手续费和实际风险。"
            )
            await telegram(msg)
        except Exception as e:
            log.warning("%s 分析失败：%s", sym, e)
            await asyncio.sleep(0.15)

async def main():
    if not TOKEN or not CHAT_ID:
        print("提醒：尚未配置 Telegram。请先编辑 .env。")
    while True:
        started = time.time()
        try:
            async with Binance(BASE) as api:
                await scan_once(api)
        except Exception:
            log.exception("扫描轮次失败，将自动重试")
        elapsed = time.time()-started
        await asyncio.sleep(max(5, INTERVAL-elapsed))

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("已停止雷达。")
