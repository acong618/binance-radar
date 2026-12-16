# Codex Task — Phase 1B.1: First Reliability Fix (Closed Klines + Offline Tests)

Date: 2026-12-17
Work ONLY in the clean checkout:
E:\创业\交易\Binance-Radar-v2-dev\repository-clean

Do not work in the older dirty repository or original v1.1 directory.

## Starting state
- Clean clone branch: v2.0-dev
- Starting HEAD reported by Phase 1A.2: cc11cc1bde56a0cadacd02a26a1f9056e43278e8
- Python 3.12.10 and pip check passed.
- The clean clone has one untracked report file: PHASE1A2_CLEAN_CHECKOUT_REPORT.md.
- Public repository still tracks 16 runtime artifacts and currently lacks a .gitignore. Do not remove these files in this task.

## Scope: one narrowly bounded code fix
Fix the legacy strategy data path so it cannot consume a currently-forming/unclosed Binance kline as the latest strategy candle.

### Step 1 — Inspect and document
1. Identify the exact legacy kline fetch function in src/binance.py and every caller.
2. Identify the exact point where src.bot / src.strategy selects the latest row.
3. Inspect the newer src/market_data.py closed_only implementation and compare timestamp semantics.
4. Confirm Binance kline close_time units and the existing server-time calibration approach.
5. Check whether tests or test framework already exist.

Do not make assumptions from comments; trace actual runtime call paths.

### Step 2 — Add offline tests first
Add tests (using the project's existing test framework if present; otherwise use unittest) covering:
- A candle whose close_time is earlier than the snapshot time is retained.
- A candle whose close_time is equal to or later than snapshot time is excluded.
- Empty response after filtering is handled explicitly and does not silently fall back to an unclosed candle.
- Missing/invalid close_time fails closed (reject data or return a clear data-quality error).
- Timestamp units are handled correctly (Binance milliseconds vs seconds).
- Network/server-time dependencies are mocked; tests must not call Binance.

### Step 3 — Implement minimal fix
1. Make the legacy strategy path use only fully closed candles.
2. Prefer one shared helper or shared client behavior; avoid duplicating subtly different filtering logic.
3. Keep public function signatures compatible where possible.
4. If there is no reliable snapshot/server time, fail closed or mark data unavailable; do not assume the last row is closed.
5. Preserve existing non-strategy consumers if they explicitly require the forming candle; make the behavior explicit rather than silently changing unrelated consumers.
6. Ensure the strategy has enough closed history for its longest indicator warm-up. If not, return an explicit insufficient-history/data-quality state, not a misleading signal.
7. Do not alter strategy scoring, Telegram, rate limiting or other modules in this task.

### Step 4 — Validate
- Run only offline tests.
- Run compileall/AST syntax checks.
- Run pip check.
- No live Binance calls, no scanner startup, no Telegram, no order placement.
- Report exact commands and results.

## Git and safety constraints
- Do not modify the original v1.1 or the older dirty repository.
- Do not stage, commit, push, reset, checkout, clean, stash or restore.
- Do not delete the 16 tracked runtime artifacts or modify .gitignore in this task.
- Do not read, print, copy or upload any .env or credential values.
- Keep changes confined to the clean checkout and list every modified/new file.
- If any code change would require altering a public API or changing a launcher, stop and ask rather than expanding scope.

## Deliverables
Create a local report named PHASE1B1_CLOSED_KLINE_REPORT.md in repository-clean containing:
- Call-path summary.
- Exact filtering semantics and timestamp units.
- Tests added and outcomes.
- Files changed.
- Any compatibility concerns.
- Confirmation all operations were offline and no live messages/trades occurred.

Stop after the report and wait for review. Do not commit or push.
