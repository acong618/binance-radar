# Binance Radar（本地运行版）

这是一个**只读行情监控 MVP**：运行在你的 Windows 电脑上，扫描 Binance USDⓈ-M 永续合约公开市场数据，按大周期市场状态过滤短周期信号，并向 Telegram 推送候选交易计划。不会下单，不需要币安 API Key。

> 当前版本不是完整的“全网情报终端”：TraderAX 页面、X/Twitter、链上巨鲸、期权链、Binance TradFi 的独立数据适配器尚未接入。请勿把本版本误认为已覆盖这些数据。后续可逐个接入稳定且有授权的数据源。

## 1. 安装（Windows 10/11）

1. 安装 Python 3.11 或 3.12（安装时勾选 Add Python to PATH）。
2. 解压本项目。
3. 双击 `安装依赖.bat`。
4. 复制 `.env.example` 为 `.env`，填入 Telegram Bot Token 和 Chat ID。
5. 双击 `启动雷达.bat`。

## 2. Telegram 配置

1. 在 Telegram 找 `@BotFather`，发送 `/newbot` 创建机器人，取得 Token。
2. 打开你自己的机器人，点击 Start。
3. 获取 Chat ID：可临时访问 `https://api.telegram.org/bot你的TOKEN/getUpdates`，从返回 JSON 的 `message.chat.id` 读取。
4. 把 Token 和 Chat ID 写入 `.env`。不要把 Token 发给任何人，也不要提交到公开仓库。

## 3. 当前监控逻辑

- 动态读取 Binance USDⓈ-M 合约列表，只保留 `TRADING`、`PERPETUAL`、USDT 计价合约。
- 定时获取全市场 24h ticker，按成交额和流动性过滤。
- 对候选标的计算 4h/1h/15m EMA、RSI、MACD、ADX、ATR、Bollinger 带宽、成交量变化。
- 用 BTC 4h/1d 状态做市场环境过滤：牛、熊、宽幅震荡、窄幅震荡/待突破、转换/不明确。
- 获取资金费率和 OI（公开接口）；信号必须同时满足趋势、入场结构、成交量和盈亏比门槛。
- 以 ATR/结构位估算入场区、止损和止盈。只发“候选计划”，不保证成交、不保证胜率。
- Telegram 去重，避免同一币种短时间重复刷屏。

## 4. 重要限制

- 这是第一阶段：目前只扫 Binance USDⓈ-M USDT 永续，不包含 COIN-M、现货、TradFi 股票/黄金等合约、期权、链上钱包、X/Twitter、TraderAX。
- Binance TradFi 及部分新产品的公开行情/合约元数据接口可能与标准 USDⓈ-M Futures 不同，需按官方当前接口单独开发适配器；本项目不会猜接口或伪造数据。
- OI/资金费率通过 REST 补充，频率受 Binance IP 权重限制。默认只对少量候选币请求，避免超限。
- 本地电脑休眠、断网、关机时监控会停止。需要全天候运行时应迁移到 VPS/小主机。
- 该机器人只做信息提示，不构成投资建议。先纸面观察并回测，勿直接按推送满仓交易。

## 5. 参数

编辑 `.env`：
- `SCAN_INTERVAL_SECONDS=60`：每轮扫描间隔。
- `MIN_QUOTE_VOLUME=10000000`：24h USDT 成交额下限。
- `MAX_SYMBOLS_PER_CYCLE=35`：每轮深入分析的候选数量。
- `MIN_RR=2.0`：最低预期盈亏比。
- `ALERT_SCORE=7`：最低评分（满分10）。
- `ALERT_COOLDOWN_MINUTES=180`：同一币种提醒冷却时间。

## 6. 下一阶段路线

1. COIN-M 合约与 Binance TradFi 交易对适配器（先核实官方数据接口和可交易清单）。
2. TraderAX 高手复盘/资金费率监控数据接入（先确认页面数据许可、稳定接口和反爬限制；优先使用官方/授权 API）。
3. X 实时搜索、官方公告、新闻源和事件分类。
4. 链上巨鲸：交易所充值/提现、实体标签、地址历史表现；区分内部归集与真实卖压。
5. 期权：仅对有可用期权市场的标的接入 IV、Put/Call、期限结构、偏度和 OI。
6. 建立信号数据库，按市场状态统计胜率、期望值、最大回撤和手续费滑点后表现。
