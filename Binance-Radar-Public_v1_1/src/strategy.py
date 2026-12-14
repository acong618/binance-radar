from .indicators import enrich

def regime(df4h, df1d):
    a, b = enrich(df4h).iloc[-1], enrich(df1d).iloc[-1]
    if any(str(v) == "nan" for v in [a.ema200, b.ema200, a.adx, a.bb_width]):
        return "数据不足", "neutral"
    up = a.close > a.ema50 > a.ema200 and b.close > b.ema50
    dn = a.close < a.ema50 < a.ema200 and b.close < b.ema50
    if up and a.adx >= 20: return "牛市趋势", "long"
    if dn and a.adx >= 20: return "熊市趋势", "short"
    if a.adx < 18 and a.bb_width >= 0.08: return "宽幅震荡", "range"
    if a.bb_width < 0.045: return "窄幅震荡/待突破", "squeeze"
    return "趋势转换/不明确", "neutral"

def analyze(symbol, df4h, df1d, df1h, df15, funding, oi):
    r, bias = regime(df4h, df1d)
    h4, h1, m15 = [enrich(x).iloc[-1] for x in (df4h, df1h, df15)]
    price = float(m15.close)
    atr = float(m15.atr)
    if not atr or atr <= 0: return None
    direction = None
    reasons = []
    score = 0

    # 先服从4h/1d环境，窄幅区间不猜方向，等待有效突破。
    if bias == "long":
        if h1.close > h1.ema20 and h1.ema20 > h1.ema50 and m15.close > m15.ema20 and 48 <= m15.rsi <= 68 and m15.macd_hist > 0:
            direction = "LONG"; score += 4
            reasons += ["4小时/日线偏多，1小时趋势延续", "15分钟价格站上EMA20，MACD动能为正"]
    elif bias == "short":
        if h1.close < h1.ema20 and h1.ema20 < h1.ema50 and m15.close < m15.ema20 and 32 <= m15.rsi <= 52 and m15.macd_hist < 0:
            direction = "SHORT"; score += 4
            reasons += ["4小时/日线偏空，1小时趋势延续", "15分钟价格位于EMA20下方，MACD动能为负"]
    elif bias == "range":
        # Range reversal only near Bollinger extremes; conservative placeholder.
        if m15.rsi < 35 and m15.close > m15.ema20:
            direction = "LONG"; score += 2
            reasons += ["宽幅震荡环境，RSI进入极端超卖区，需等待价格重新站回EMA20确认"]
        elif m15.rsi > 65 and m15.close < m15.ema20:
            direction = "SHORT"; score += 2
            reasons += ["宽幅震荡环境，RSI进入极端超买区，需等待价格跌回EMA20确认"]
    if not direction: return None

    vol_ratio = float(m15.volume / m15.vol_ma20) if m15.vol_ma20 else 0
    if vol_ratio >= 1.25: score += 2; reasons.append(f"15分钟成交量为20周期均量的{vol_ratio:.2f}倍")
    if float(h1.adx) >= 20: score += 1; reasons.append(f"1小时ADX={h1.adx:.1f}，趋势强度达到观察阈值")
    if direction == "LONG" and funding < 0.0005: score += 1; reasons.append("资金费率未显示明显多头拥挤")
    if direction == "SHORT" and funding > -0.0005: score += 1; reasons.append("资金费率未显示明显空头拥挤")
    if oi > 0: score += 1; reasons.append("已取得当前未平仓量快照（单点OI不代表OI正在增加）")

    if direction == "LONG":
        entry_low, entry_high = price - 0.15*atr, price + 0.05*atr
        stop = min(float(m15.low), price - 1.2*atr)
        risk = max(entry_high-stop, atr*0.8)
        tp1, tp2 = entry_high + 2*risk, entry_high + 3*risk
    else:
        entry_low, entry_high = price - 0.05*atr, price + 0.15*atr
        stop = max(float(m15.high), price + 1.2*atr)
        risk = max(stop-entry_low, atr*0.8)
        tp1, tp2 = entry_low - 2*risk, entry_low - 3*risk
    rr = abs(tp1 - (entry_low if direction=="LONG" else entry_high)) / max(abs((entry_low if direction=="LONG" else entry_high)-stop), 1e-12)
    if rr < 2: return None
    if score < 7: return None
    return {"symbol":symbol,"direction":direction,"regime":r,"price":price,
            "entry_low":entry_low,"entry_high":entry_high,"stop":stop,"tp1":tp1,"tp2":tp2,
            "rr":rr,"score":score,"funding":funding,"oi":oi,"vol_ratio":vol_ratio,"reasons":reasons}
