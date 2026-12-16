# Binance Radar v2.0 — Implementation Roadmap

## Baseline audit (2026-12-16)

Repository: `acong618/binance-radar`
Baseline: `main` branch, folder `Binance-Radar-Public_v1_1/`
Development branch: `v2.0-dev` (created from `main`; original `main` remains unchanged).

The public v1.1 README describes a read-only Binance USDⓈ-M USDT perpetual scanner. Existing modules include:
- `src/market_data.py`: asynchronous Binance Futures REST client, exchange metadata, tickers, closed klines, funding and OI helpers.
- `src/market_scan.py`: periodic market breadth, movement and sector scans.
- `src/indicators.py`, `src/strategy.py`: indicator and strategy logic.
- `src/scanner_v112.py`, `src/quality_v112.py`: v1.12 scanner and data-quality checks.
- `升级核心_V112A.py`: generated/embedded quality module and upgrade utility.
- `requirements.txt`: aiohttp, pandas, numpy, python-dotenv.

The README explicitly says that X/Twitter, on-chain whale labels, options-chain data, TraderAX and Binance TradFi adapters are not yet integrated. These must not be represented as already working.

## Non-negotiable engineering rules

1. No live trading or order placement. Read-only data collection and paper-trading only.
2. No GPT/LLM API calls in the default runtime. Scanning, indicators, scoring, alert filtering and statistics must run locally in Python.
3. Prefer official public endpoints and genuinely free data. Record source, endpoint, timestamp, update cadence, quota/rate limit, attribution and failure status for every adapter.
4. Never scrape around authentication, paywalls, CAPTCHAs or access controls. Use documented/authorized APIs or omit the source.
5. Missing, stale, delayed or unavailable fields must be marked UNKNOWN/STALE/UNAVAILABLE; never fabricate or silently substitute values.
6. Keep secrets out of Git. Use environment variables and a checked-in `.env.example` containing placeholders only.
7. Preserve v1.1 and the `main` branch. Develop only on `v2.0-dev`; make small, testable commits.
8. Every signal is a candidate, not a promise of profit. Validate with historical data, fees, slippage and out-of-sample paper trading before considering any execution feature.

## Target v2.0 architecture

- `core/`: configuration, scheduler, typed models, health/status and event bus.
- `adapters/`: Binance USDⓈ-M first; later COIN-M, spot and supported TradFi products only after official endpoint validation.
- `indicators/`: deterministic local calculations (EMA, MA, RSI, MACD, ADX, ATR, Bollinger, volume, VWAP where data supports it).
- `regime/`: BTC/ETH and market-wide trend/breadth classification.
- `signals/`: independent strategy families and time horizons; score components and invalidation reasons must be explainable.
- `sentiment/`: official announcements, accessible news feeds and authorized social sources; source attribution and timestamps required.
- `onchain/`: chain data and labeled-entity flows only when reliable free/authorized sources exist.
- `options/`: options metrics only for instruments with accessible, validated options data.
- `storage/`: SQLite initially for snapshots, signals, source health, paper trades and outcomes.
- `backtest/`: reproducible historical evaluation, fees, slippage, funding, drawdown and out-of-sample splits.
- `alerts/`: Telegram messages with deduplication, cooldowns, source freshness and risk disclaimers.
- `dashboard/`: optional local dashboard after core data and signal pipeline are stable.

## Delivery phases

### Phase 0 — Stabilize and audit (first)
- Map all files and entry points; identify duplicated/legacy implementations.
- Review API weight/rate-limit handling, retries, concurrency, clock alignment, stale-data checks and Telegram secret handling.
- Add baseline tests and a reproducible environment.
- Do not rewrite working v1.1 modules before test coverage exists.

### Phase 1 — Reliable market-data foundation
- Build a source registry and adapter interface.
- Normalize instrument metadata, candles, trades/tickers, funding, OI and order-book snapshots.
- Add cache, bounded concurrency, backoff, rate-limit budget, source-health checks and data provenance.
- Binance public endpoints first; no API key required for public market data.

### Phase 2 — Local quantitative engine
- Separate market regime, strategy signals and risk calculations.
- Produce explainable LONG/SHORT/NO-TRADE candidates with entry zone, invalidation, stop, targets, risk/reward and freshness.
- Avoid fixed claims of win rate until statistically validated.

### Phase 3 — Intelligence sources
- Add macro/news/official announcement feeds and selected KOL sources only through stable permitted feeds/APIs.
- Add on-chain and options adapters only after availability, licensing, coverage and limits are verified.
- TraderAX integration requires confirmation of an authorized stable interface; otherwise keep it as a manual research link, not a brittle scraper.

### Phase 4 — Research and paper trading
- Persist all signals and subsequent outcomes in SQLite.
- Evaluate by symbol, strategy, regime and timeframe; include fees, slippage and funding.
- Report sample size, expectancy, win rate, max drawdown and confidence limitations.
- Paper-trade before any real-money execution discussion.

### Phase 5 — User interface and operations
- Dashboard, Telegram controls, health checks, restart recovery and Windows startup.
- Document installation, backups, upgrades and safe configuration.

## Immediate next audit tasks

1. Inspect all source files and launch scripts; establish the actual active entry point.
2. Inspect recent logs for runtime exceptions, API throttling and duplicate alerts.
3. Verify `.gitignore` and scan tracked files for accidental secrets or volatile runtime artifacts.
4. Add tests for Binance response parsing, candle closure, time freshness and signal calculations.
5. Only then implement Phase 1 in isolated modules.


## Additional source audit observations (2026-12-16)

The repository currently contains multiple launch paths, so the active runtime must be confirmed from the user's actual Windows workflow and recent logs before changing code:

- `启动雷达.bat` launches `python -m src.bot` and requires `.env`.
- `启动雷达_V112A.bat` launches `python -m src.scanner_v112`.
- `启动全市场扫描.bat` launches `python -m src.market_scan`.

These are distinct implementations, not interchangeable launch labels. The README's description of the product should be reconciled with whichever entry point is actually used.

Specific review flags to verify with tests:
- `src/bot.py` appears to build Telegram messages with escaped backslash-n sequences (`\\n`) rather than actual newline characters; verify against the user's observed Telegram output before fixing.
- `src/binance.py` returns K-lines without filtering the currently forming candle. The strategy reads the final row, so signals may be based on an unclosed candle. The newer `src/market_data.py` has a closed-candle filter; confirm which pipeline is active.
- `src/bot.py` requests four timeframes per candidate plus funding and OI, so concurrency, request pacing, retry/backoff and per-cycle API weight need explicit measurement.
- `src/strategy.py` uses simple threshold rules and a single current OI snapshot; its score is a heuristic, not a measured probability or validated win rate.
- Repository root listing currently exposes only a root README and the project folder; no root `.gitignore` is visible in the listing. Verify hidden/tracked files and add ignore rules only after a full tracked-file/secret review.

No source files have been changed as part of this audit note. Keep the next step read-only until the active launcher, current local folder state and baseline tests are confirmed.
