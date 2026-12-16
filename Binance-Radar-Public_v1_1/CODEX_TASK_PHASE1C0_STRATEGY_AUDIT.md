# Codex Task — Phase 1C.0: Strategy Engine Audit and Design (No Production Changes)

Date: 2026-12-17
Work ONLY in:
E:\\创业\\交易\\Binance-Radar-v2-dev\\repository-clean

## Purpose
Begin Phase 1C by auditing the existing strategy and producing an evidence-based design. This is an analysis/design phase only. Do not change production strategy code or scoring yet.

## Accepted baseline
Phase 1B.1–1B.4 have passed offline regression reports. Preserve all existing tests and data-quality/rate-limit/deadline protections.

## Audit scope
1. Trace the complete active strategy path from symbol selection through BTC regime, candidate analysis, signal construction and post-scan delivery handoff.
2. Document every current score component, maximum possible score, thresholds, hard gates, and configuration source. Identify discrepancies between comments, docs and executable behavior.
3. Inspect BTC 4h/1d regime logic: determine whether it truly gates candidate direction or merely labels/logs context. Document behavior for bullish, bearish, sideways, conflicting and unavailable BTC data.
4. Inspect trend, range, breakout and reversal logic. Identify overlapping rules, missing confirmation, look-ahead risk, and dependence on the same underlying indicator more than once.
5. Audit OI, funding, volume, taker buy/sell, depth and long/short ratio availability. Separate currently consumed inputs from merely fetched or optional fields. Do not infer institutional/whale intent from OI or funding alone.
6. Audit entry price, stop, targets, risk/reward and position sizing assumptions. Include fees, slippage and entry-range uncertainty where supported; identify missing assumptions rather than inventing them.
7. Identify data leakage and backtest hazards: candle close timing, signal timestamp, future data access, symbol survivorship, delisted contracts, funding timestamp alignment, and duplicate signals.
8. Document all unresolved provisional freshness thresholds and UNKNOWN endpoint weights. Do not bypass the existing fail-closed behavior.

## Design deliverable
Produce a strategy design proposal with:
- A clear market-regime state machine (BTC and candidate asset), including UNKNOWN/NO_TRADE.
- Separate hard eligibility gates from soft scoring; invalid/stale data must never be compensated by a high score.
- A non-duplicative scorecard with explicit denominator and per-component rationale.
- Distinct setups for trend continuation, range mean reversion and breakout; do not combine incompatible assumptions in one score.
- Explicit confirmation rules using price, volume, OI and funding only where timestamp/quality is valid.
- A risk model specifying entry zone, invalidation, stop, targets, fees/slippage assumptions and minimum net reward/risk.
- A signal lifecycle and deduplication key based on symbol, setup/version and closed-candle timestamp.
- A walk-forward/backtest plan with out-of-sample periods, transaction costs, slippage, funding, delisted symbols and benchmark comparisons.
- A list of hypotheses that require empirical validation; do not claim profitability or a target win rate.

## Offline analysis and tests
- Add design-focused tests only if useful, but do not alter production modules.
- Existing tests must remain unchanged and pass if run.
- No network calls, no live Binance API, no scanner startup, no Telegram, no trading.

## Safety and Git
- Only repository-clean may receive a new design document.
- Do not modify strategy/source files, tests, launchers or .gitignore.
- Do not stage, commit, push, reset, restore, clean or stash.
- Do not read, print, copy or upload .env or credentials.
- Preserve original v1.1 and the older dirty repository.

## Deliverables
Create PHASE1C_STRATEGY_DESIGN.md with the audit, proposed architecture, scorecard draft, risk model, validation plan, unresolved questions and exact evidence paths/line references.
Create PHASE1C_AUDIT_REPORT.md summarizing findings and confirming no production code was changed.
Stop for review. Do not implement the strategy yet.