import asyncio
import sys
import time
import sqlite3
import subprocess
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"


# 优先使用项目独立虚拟环境
if __name__ == "__main__":
    if VENV_PYTHON.exists():
        if Path(sys.executable).resolve() != VENV_PYTHON.resolve():
            result = subprocess.run(
                [str(VENV_PYTHON), str(Path(__file__).resolve())],
                cwd=ROOT
            )
            sys.exit(result.returncode)


import aiohttp
from dotenv import dotenv_values


BASE = "https://fapi.binance.com"
SYMBOL = "BTCUSDT"

RESULTS = []
BLOCKED = False


def title(text):
    print()
    print("=" * 62)
    print(text)
    print("=" * 62)


def record(name, status, detail=""):
    RESULTS.append((name, status, detail))
    print(f"[{status}] {name}")

    if detail:
        print(f"       {detail}")


async def request(session, name, path, params=None):
    global BLOCKED

    if BLOCKED:
        record(name, "SKIP", "之前触发限频，停止后续请求")
        return None

    url = BASE + path

    try:
        async with session.get(
            url,
            params=params,
            allow_redirects=False
        ) as response:

            if response.status == 200:
                data = await response.json(content_type=None)

                if isinstance(data, dict):
                    code = data.get("code")
                    if isinstance(code, int) and code < 0:
                        record(name, "FAIL", f"API错误码：{code}")
                        return None

                if not data:
                    record(name, "EMPTY", "返回数据为空")
                    return None

                return data

            if response.status in (418, 429):
                BLOCKED = True

            record(
                name,
                "FAIL",
                f"HTTP状态码：{response.status}"
            )

    except asyncio.TimeoutError:
        record(name, "FAIL", "连接超时")

    except aiohttp.ClientError as exc:
        record(name, "FAIL", type(exc).__name__)

    except Exception as exc:
        record(name, "FAIL", type(exc).__name__)

    finally:
        await asyncio.sleep(0.35)

    return None


def check_database():
    title("01. SQLite 数据库功能检查")

    conn = None

    try:
        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE TABLE radar_test "
            "(id INTEGER PRIMARY KEY, value TEXT)"
        )

        conn.execute(
            "INSERT INTO radar_test(value) VALUES (?)",
            ("BINANCE_RADAR",)
        )

        value = conn.execute(
            "SELECT value FROM radar_test"
        ).fetchone()

        if value and value[0] == "BINANCE_RADAR":
            record(
                "SQLite 内存数据库读写",
                "OK",
                f"版本：{sqlite3.sqlite_version}"
            )
        else:
            record("SQLite 内存数据库读写", "FAIL")

    except Exception as exc:
        record("SQLite 数据库", "FAIL", type(exc).__name__)

    finally:
        if conn:
            conn.close()


async def check_exchange(session):
    title("02. Binance 服务器与全市场合约清单")

    start_ms = int(time.time() * 1000)

    data = await request(
        session,
        "服务器时间",
        "/fapi/v1/time"
    )

    end_ms = int(time.time() * 1000)
    server_time = None

    if isinstance(data, dict):
        try:
            server_time = int(data["serverTime"])
            local_midpoint = (start_ms + end_ms) / 2
            difference = abs(server_time - local_midpoint)

            record(
                "Binance 服务器连接",
                "OK",
                f"本机估算时间偏差：{difference:.0f} 毫秒"
            )

        except (KeyError, TypeError, ValueError):
            record("服务器时间格式", "FAIL")

    info = await request(
        session,
        "合约交易清单",
        "/fapi/v1/exchangeInfo"
    )

    if isinstance(info, dict) and isinstance(info.get("symbols"), list):
        symbols = info["symbols"]

        trading = [
            s for s in symbols
            if s.get("status") == "TRADING"
        ]

        usdt = [
            s for s in trading
            if s.get("quoteAsset") == "USDT"
            and s.get("marginAsset") == "USDT"
        ]

        perpetual = [
            s for s in usdt
            if s.get("contractType") == "PERPETUAL"
        ]

        types = Counter(
            s.get("contractType", "UNKNOWN")
            for s in usdt
        )

        asset_types = Counter(
            s.get("underlyingType", "UNKNOWN")
            for s in usdt
        )

        record(
            "合约交易清单",
            "OK",
            f"接口返回合约总数：{len(symbols)}"
        )

        print(f"       交易中合约：{len(trading)}")
        print(f"       USDT计价及保证金合约：{len(usdt)}")
        print(f"       USDT永续合约：{len(perpetual)}")
        print(f"       其他USDT合约：{len(usdt)-len(perpetual)}")

        print("\n       合约类型分布：")

        for key, value in types.items():
            print(f"       {key}: {value}")

        print("\n       标的类型分布：")

        for key, value in asset_types.items():
            print(f"       {key}: {value}")

        subtypes = Counter()

        for item in usdt:
            values = item.get("underlyingSubType", [])

            if isinstance(values, list):
                subtypes.update(str(x) for x in values)

        if subtypes:
            print("\n       标的子类别（前20项）：")

            for key, value in subtypes.most_common(20):
                print(f"       {key}: {value}")

    elif info is not None:
        record("合约清单格式", "FAIL")

    return server_time


async def check_ticker(session):
    title("03. 全市场行情与BTC价格检查")

    data = await request(
        session,
        "24小时行情",
        "/fapi/v1/ticker/24hr"
    )

    if isinstance(data, list):
        try:
            btc = next(
                x for x in data
                if x.get("symbol") == SYMBOL
            )

            price = float(btc["lastPrice"])
            change = float(btc["priceChangePercent"])
            volume = float(btc["quoteVolume"])

            record(
                "24小时行情",
                "OK",
                f"返回行情数量：{len(data)}"
            )

            print(f"       BTC最新价格：{price:,.2f} USDT")
            print(f"       24小时涨跌幅：{change:+.2f}%")
            print(f"       24小时成交额：{volume:,.0f} USDT")

        except Exception as exc:
            record("BTC行情解析", "FAIL", type(exc).__name__)

    elif data is not None:
        record("24小时行情格式", "FAIL")


async def check_klines(session, server_time):
    title("04. 多周期K线与主动资金数据")

    intervals = ["1m", "5m", "15m", "1h", "4h", "1d"]

    for interval in intervals:
        name = f"{interval} K线"

        data = await request(
            session,
            name,
            "/fapi/v1/klines",
            {
                "symbol": SYMBOL,
                "interval": interval,
                "limit": 30
            }
        )

        if data is None:
            continue

        try:
            if not isinstance(data, list) or len(data) < 2:
                raise ValueError("K线数据不足")

            now_ms = server_time or int(time.time() * 1000)

            closed = [
                row for row in data
                if len(row) >= 11
                and int(row[6]) < now_ms
            ]

            if not closed:
                raise ValueError("没有已收盘K线")

            row = closed[-1]

            close = float(row[4])
            volume = float(row[5])
            taker_buy = float(row[9])

            if volume > 0:
                buy_ratio = taker_buy / volume * 100
                buy_text = f"{buy_ratio:.2f}%"
            else:
                buy_text = "数据不足"

            record(
                name,
                "OK",
                f"已收盘价格：{close:,.2f}"
            )

            print(f"       已收盘K线数量：{len(closed)}")
            print(f"       主动买入成交占比：{buy_text}")

            if interval == "15m" and len(closed) >= 21:
                previous = [
                    float(x[5])
                    for x in closed[-21:-1]
                ]

                average = sum(previous) / len(previous)

                if average > 0:
                    ratio = volume / average
                    print(f"       成交量历史均量比：{ratio:.2f}x")

        except Exception as exc:
            record(name + "解析", "FAIL", type(exc).__name__)


async def check_funding(session):
    title("05. 当前及历史资金费率")

    current = await request(
        session,
        "当前资金费率",
        "/fapi/v1/premiumIndex",
        {"symbol": SYMBOL}
    )

    if current is not None:
        try:
            rate = float(current["lastFundingRate"])
            mark_price = float(current["markPrice"])

            record(
                "当前资金费率",
                "OK",
                f"最近资金费率：{rate:.6%}"
            )

            print(f"       标记价格：{mark_price:,.2f}")

        except Exception as exc:
            record("当前资金费率解析", "FAIL", type(exc).__name__)

    history = await request(
        session,
        "历史资金费率",
        "/fapi/v1/fundingRate",
        {
            "symbol": SYMBOL,
            "limit": 10
        }
    )

    if history is not None:
        try:
            rates = [
                float(x["fundingRate"])
                for x in history
            ]

            average = sum(rates) / len(rates)

            record(
                "历史资金费率",
                "OK",
                f"历史样本数量：{len(rates)}"
            )

            print(f"       最近样本平均费率：{average:.6%}")

        except Exception as exc:
            record("历史资金费率解析", "FAIL", type(exc).__name__)


async def check_oi(session):
    title("06. 当前OI与多周期历史OI")

    current = await request(
        session,
        "当前OI",
        "/fapi/v1/openInterest",
        {"symbol": SYMBOL}
    )

    if current is not None:
        try:
            oi = float(current["openInterest"])

            record(
                "当前OI",
                "OK",
                f"当前未平仓量：{oi:,.4f}"
            )

        except Exception as exc:
            record("当前OI解析", "FAIL", type(exc).__name__)

    history = await request(
        session,
        "历史OI",
        "/futures/data/openInterestHist",
        {
            "symbol": SYMBOL,
            "period": "5m",
            "limit": 60
        }
    )

    if history is not None:
        try:
            samples = {
                int(x["timestamp"]): float(x["sumOpenInterest"])
                for x in history
            }

            latest_time = max(samples)
            latest_oi = samples[latest_time]

            record(
                "历史OI接口",
                "OK",
                f"获取有效样本：{len(samples)}"
            )

            print(f"       最新历史OI：{latest_oi:,.4f}")

            for label, minutes in [
                ("5分钟", 5),
                ("15分钟", 15),
                ("1小时", 60),
                ("4小时", 240)
            ]:

                previous_time = latest_time - minutes * 60 * 1000
                previous_oi = samples.get(previous_time)

                if previous_oi is not None and previous_oi > 0:
                    change = (
                        latest_oi / previous_oi - 1
                    ) * 100

                    print(f"       {label}OI变化：{change:+.3f}%")

                else:
                    print(f"       {label}OI变化：数据不足")

            age_minutes = (
                time.time() * 1000 - latest_time
            ) / 60000

            print(f"       最新样本距本机时间：{age_minutes:.1f}分钟")

        except Exception as exc:
            record("历史OI解析", "FAIL", type(exc).__name__)


async def check_ratios(session):
    title("07. 多空比、大户持仓及主动成交")

    endpoints = [
        (
            "全市场账户多空比",
            "/futures/data/globalLongShortAccountRatio",
            "longShortRatio"
        ),
        (
            "大户账户多空比",
            "/futures/data/topLongShortAccountRatio",
            "longShortRatio"
        ),
        (
            "大户持仓多空比",
            "/futures/data/topLongShortPositionRatio",
            "longShortRatio"
        ),
        (
            "主动买卖成交量比",
            "/futures/data/takerlongshortRatio",
            "buySellRatio"
        )
    ]

    for name, path, field in endpoints:
        data = await request(
            session,
            name,
            path,
            {
                "symbol": SYMBOL,
                "period": "15m",
                "limit": 5
            }
        )

        if data is None:
            continue

        try:
            latest = max(
                data,
                key=lambda x: int(x["timestamp"])
            )

            ratio = float(latest[field])

            record(
                name,
                "OK",
                f"最新比值：{ratio:.4f}"
            )

            if "buyVol" in latest and "sellVol" in latest:
                print(f"       主动买入量：{latest['buyVol']}")
                print(f"       主动卖出量：{latest['sellVol']}")

        except Exception as exc:
            record(name + "解析", "FAIL", type(exc).__name__)


async def check_orderbook(session):
    title("08. 订单簿与流动性")

    data = await request(
        session,
        "订单簿深度",
        "/fapi/v1/depth",
        {
            "symbol": SYMBOL,
            "limit": 20
        }
    )

    if data is None:
        return

    try:
        bids = data["bids"]
        asks = data["asks"]

        best_bid = float(bids[0][0])
        best_ask = float(asks[0][0])

        spread = best_ask - best_bid

        midpoint = (best_bid + best_ask) / 2

        if midpoint <= 0 or spread < 0:
            raise ValueError("盘口数据异常")

        spread_percent = spread / midpoint * 100

        bid_value = sum(
            float(price) * float(amount)
            for price, amount in bids
        )

        ask_value = sum(
            float(price) * float(amount)
            for price, amount in asks
        )

        record(
            "订单簿深度",
            "OK",
            f"买盘{len(bids)}档，卖盘{len(asks)}档"
        )

        print(f"       最优买价：{best_bid:,.2f}")
        print(f"       最优卖价：{best_ask:,.2f}")
        print(f"       买卖价差：{spread_percent:.6f}%")
        print(f"       买盘名义金额：{bid_value:,.2f} USDT")
        print(f"       卖盘名义金额：{ask_value:,.2f} USDT")
        print("       注意：仅为当前盘口快照")

    except Exception as exc:
        record("订单簿解析", "FAIL", type(exc).__name__)


async def check_telegram(session):
    title("09. Telegram 消息推送测试（可选）")

    answer = input(
        "是否向已配置的Telegram发送一条测试消息？[Y/N]："
    ).strip().lower()

    if answer != "y":
        record("Telegram测试", "SKIP", "用户选择跳过")
        return

    env_file = ROOT / ".env"

    if not env_file.exists():
        record("Telegram配置", "FAIL", "未找到.env")
        return

    config = dotenv_values(env_file)

    token = (config.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (config.get("TELEGRAM_CHAT_ID") or "").strip()

    if not token or not chat_id:
        record("Telegram配置", "FAIL", "缺少必要配置")
        return

    ok_count = sum(
        1 for _, status, _ in RESULTS
        if status == "OK"
    )

    fail_count = sum(
        1 for _, status, _ in RESULTS
        if status in ("FAIL", "EMPTY")
    )

    message = (
        "🛰 BINANCE RADAR PRO\n\n"
        "系统诊断测试\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"✅ 检查通过：{ok_count} 项\n"
        f"⚠️ 异常项目：{fail_count} 项\n\n"
        "📡 Telegram消息通道测试\n"
        "🔍 数据来源：Binance公开行情\n"
        "🛡 自动交易：未启用\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "本消息仅用于系统诊断。\n"
        "不是交易信号。"
    )

    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"

        async with session.post(
            url,
            json={
                "chat_id": chat_id,
                "text": message
            },
            allow_redirects=False
        ) as response:

            if response.status != 200:
                record(
                    "Telegram推送",
                    "FAIL",
                    f"HTTP状态码：{response.status}"
                )
                return

            data = await response.json(content_type=None)

            if data.get("ok") is True:
                record(
                    "Telegram推送",
                    "OK",
                    "测试消息已成功提交"
                )
            else:
                record("Telegram推送", "FAIL", "接口返回失败")

    except Exception as exc:
        # 不输出完整异常文本，避免Token泄漏
        record("Telegram推送", "FAIL", type(exc).__name__)


def summary():
    title("10. 诊断结果汇总")

    counter = Counter(status for _, status, _ in RESULTS)

    print(f"检查通过：{counter['OK']}")
    print(f"检查失败：{counter['FAIL']}")
    print(f"数据为空：{counter['EMPTY']}")
    print(f"跳过项目：{counter['SKIP']}")

    errors = [
        (name, status, detail)
        for name, status, detail in RESULTS
        if status in ("FAIL", "EMPTY")
    ]

    if errors:
        print("\n需要进一步检查的项目：")

        for name, status, detail in errors:
            print(f"  [{status}] {name}：{detail}")

    print()
    print("本次没有修改原始项目源码。")
    print("本次没有调用交易或资金管理接口。")
    print("未输出Telegram Token和Chat ID。")
    print("诊断完成不代表全部交易功能已经实现。")


async def main():
    print("=" * 62)
    print("          BINANCE RADAR PRO V1.1.1")
    print("             真实市场数据诊断工具")
    print("=" * 62)

    print(f"Python版本：{sys.version.split()[0]}")
    print(f"独立虚拟环境：{'是' if sys.prefix != sys.base_prefix else '否'}")
    print("诊断标的：BTCUSDT")
    print("数据模式：只读公开市场数据")

    check_database()

    timeout = aiohttp.ClientTimeout(
        total=15,
        connect=8
    )

    async with aiohttp.ClientSession(
        timeout=timeout,
        headers={
            "User-Agent": "BinanceRadarDiagnostics/1.1.1"
        }
    ) as session:

        server_time = await check_exchange(session)

        await check_ticker(session)
        await check_klines(session, server_time)
        await check_funding(session)
        await check_oi(session)
        await check_ratios(session)
        await check_orderbook(session)
        await check_telegram(session)

    summary()


if __name__ == "__main__":
    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("\n诊断已手动停止。")

    except Exception as exc:
        print(f"\n程序异常：{type(exc).__name__}")

    finally:
        input("\n按回车键退出...")
