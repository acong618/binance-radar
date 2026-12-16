# Codex Task — Phase 1B.3: Market Data Quality Gates and Snapshot Consistency

Date: 2026-12-17
Work ONLY in:
E:\\创业\\交易\\Binance-Radar-v2-dev\\repository-clean

## Context
Phase 1B.1 closed-kline filtering and Phase 1B.2 shared time/rate-limit service have been implemented with offline tests. Phase 1B.2 still has explicitly UNKNOWN endpoint weights and no cross-process shared budget. Do not assume these are fully resolved; inspect the implementation and preserve safe behavior.

## Objective
Build a consistent data-quality gate so stale, incomplete, malformed or mutually inconsistent market data cannot produce a candidate signal.

## Scope
Audit and improve only the data-quality and snapshot-consistency layer. Do not change strategy scoring, Telegram delivery, launchers, or add new data providers in this phase.

### Step 1 — Audit existing code
Trace data flow from Binance REST adapters through src.bot, src.strategy, and newer market scanner paths. Identify:
- Kline timestamp gaps, duplicates, ordering and closed-candle status.
- Missing/NaN/Inf/zero values and invalid OHLC relationships.
- Stale ticker, OI, funding, depth and long/short statistics.
- Timestamp semantics and source-vs-retrieval timestamps.
- Cross-timeframe snapshot alignment and server-time uncertainty.
- How errors propagate: UNKNOWN / STALE / INVALID / RATE_LIMITED must not be converted to zero or silently ignored.
- Existing Phase 1B.2 rate limiter behavior for UNKNOWN weights; ensure it fails closed.

### Step 2 — Write offline tests first
Use fake clocks and mocked responses; block sockets/DNS and real HTTP sessions.

Cover at minimum:
1. Kline gaps and duplicate open times.
2. Out-of-order candles.
3. Invalid OHLC: high < low, open/close outside high-low, non-finite values.
4. Missing volume, negative volume, zero volume policy.
5. Missing/stale/future source timestamps.
6. OI/funding/depth values stale relative to the snapshot.
7. Different timeframes aligned to a common conservative snapshot.
8. A rate-limit or UNKNOWN-weight response cannot be treated as valid market data.
9. One required input missing causes explicit no-signal / data-quality state.
10. Optional input missing is labelled UNKNOWN and cannot silently improve a score.
11. No data-quality failure is converted to a numeric zero.
12. Regression tests for Phase 1B.1 closed-kline and Phase 1B.2 limiter/time-sync behavior.

Use documented, configurable freshness thresholds; do not invent one universal TTL for every endpoint. If thresholds are not grounded in endpoint cadence or current code, expose them as configuration and mark them as needing calibration.

### Step 3 — Implement minimal quality layer
- Add typed/structured quality outcomes (e.g. OK, STALE, INVALID, UNKNOWN, RATE_LIMITED).
- Preserve source timestamp and local retrieval timestamp separately.
- Validate candle continuity and OHLCV integrity before indicators consume data.
- Align required timeframes to a conservative common snapshot.
- Fail closed when required data is missing, stale, invalid, or rate-limited.
- Keep optional data explicitly UNKNOWN; never fabricate zero values.
- Keep endpoint weight UNKNOWN in a fail-closed state; do not invent weights or bypass the budget.
- Do not introduce paid data sources, LLM calls, or GPT API usage.

### Step 4 — Validation
- Run offline tests only.
- Run AST syntax checks and pip check.
- Confirm Phase 1B.1 and 1B.2 regression tests remain green.
- No live Binance requests, no scanner startup, no Telegram messages, no trading.

## Safety and Git
- Work only in repository-clean.
- Do not modify original v1.1 or older dirty repository.
- Do not stage, commit or push.
- Do not delete the 16 tracked runtime artifacts or modify .gitignore in this phase.
- Never read, print, copy or upload .env or secret values.
- List all changed files and explain each change.

## Deliverable
Create local PHASE1B3_DATA_QUALITY_REPORT.md containing:
- Data flow and failure propagation audit.
- Freshness rules and rationale per data type.
- Snapshot alignment method.
- Tests added and exact results.
- Any UNKNOWN thresholds/endpoints and conservative handling.
- Changed files and compatibility notes.
- Confirmation all tests were offline and no live messages/trades occurred.

Stop for review. Do not commit or push.