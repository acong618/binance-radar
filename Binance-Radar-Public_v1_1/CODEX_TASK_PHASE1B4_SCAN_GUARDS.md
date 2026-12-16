# Codex Task — Phase 1B.4: Scan Deadline, Price-Anomaly Guard and API Compatibility

Date: 2026-12-17
Work ONLY in:
E:\\创业\\交易\\Binance-Radar-v2-dev\\repository-clean

## Context
Phase 1B.3 adds structured quality states and common snapshots. The report explicitly states three gaps: no price-jump authenticity classification, no whole-scan timeout budget, and breaking API changes where legacy funding/OI methods now return Quality rather than float. Freshness defaults also require calibration and no live endpoint verification has occurred.

## Objective
Close these reliability gaps before strategy expansion. Do not change strategy scoring, Telegram delivery, add data providers, or claim that an unusual price move is false solely because it is large.

## Step 1 — Audit and design
1. Trace the full scan_once flow and every network wait point. Identify where a single candidate or full scan can run indefinitely or exceed its intended cadence.
2. Inventory all callers of Binance.funding/open_interest, MarketData methods, regime and analyze. Identify public/internal API compatibility changes and document exact migration requirements.
3. Review current price and candle anomaly checks. Distinguish INVALID data (schema/consistency failure) from SUSPECTED_MOVE (valid-looking but unusually large move requiring corroboration).
4. Inspect available first-party Binance public endpoints already implemented that can corroborate a move (e.g. ticker, recent trades, mark price). Do not invent endpoint weights or call them live. Any UNKNOWN-weight endpoint remains unavailable until verified.
5. Review all default freshness thresholds and identify which are based on existing project behavior versus provisional values needing calibration.

## Step 2 — Offline tests first
Use fake clocks, mocked clients and no sockets/network.

Tests must cover:
- A whole-scan deadline bounds the total time across sequential and concurrent candidate requests.
- Per-request timeout cannot exceed remaining scan budget.
- Deadline expiry yields explicit STALE/TIME_BUDGET_EXCEEDED and no candidate signal; no silent partial success unless explicitly configured and labelled.
- Cancellation propagates and releases concurrency/weight reservations safely.
- A valid large price move is marked SUSPECTED_MOVE, not automatically INVALID or reversed.
- Invalid OHLC / timestamp / source disagreement remains INVALID.
- Corroboration missing or unavailable leaves move SUSPECTED/UNKNOWN; it must not be labelled confirmed.
- If a verified independent source agrees within a configurable tolerance, classify as CORROBORATED, not as proof of future direction.
- No unknown-weight corroboration endpoint is called.
- API compatibility tests enumerate all callers of funding/open_interest/regime/analyze and verify explicit Quality handling.
- No missing values are coerced to zero.
- Existing 80 tests remain green.

## Step 3 — Implement minimally
- Add a configurable whole-scan deadline using monotonic time; pass remaining budget to each request and stage.
- Make deadline expiry explicit and fail closed for required inputs.
- Add price anomaly states such as NORMAL / SUSPECTED_MOVE / CORROBORATED / INVALID, with provisional configurable thresholds clearly marked for calibration.
- Never suppress a large move merely because it is large; large moves may be genuine market events.
- Only corroborate with already-supported, documented, weight-known first-party data. If no safe corroboration source exists, retain SUSPECTED_MOVE and report that limitation.
- Resolve API compatibility deliberately: either provide documented compatibility wrappers/deprecation path or explicitly version the breaking API and update every caller/test. Do not silently coerce Quality to float.
- Do not alter score formulas, strategy thresholds, Telegram behavior, launchers or indicator formulas.

## Step 4 — Validation
- Run all offline tests, AST syntax checks and pip check.
- No live Binance calls, scanner startup, Telegram, trades or orders.
- Report exact test count and any uncalibrated threshold.

## Safety
- Only repository-clean may change.
- Preserve original v1.1 and old dirty repository.
- No stage, commit, push, reset, restore, clean or stash.
- Do not modify/delete the 16 tracked runtime artifacts or .gitignore.
- Never read, print, copy or upload .env or secrets.

## Deliverable
Create PHASE1B4_SCAN_GUARDS_REPORT.md with audit, tests, implementation details, compatibility decision, provisional thresholds, files changed and safety confirmation. Stop for review.