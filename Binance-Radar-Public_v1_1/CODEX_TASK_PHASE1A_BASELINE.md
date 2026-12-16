# Codex Task — Phase 1A: Safe Baseline and Git/Launcher Readiness

Date: 2026-12-17
Project: E:\创业\交易\Binance-Radar-v2-dev
Branch target: v2.0-dev

The Python 3.12.10 isolated environment has been created and dependency/import/syntax checks passed. Begin Phase 1A, but do not yet change strategy behavior or launch the scanner.

## Objectives

### A. Protect the working copy
1. Confirm the exact working directory and that the original v1.1 directory remains untouched.
2. Inspect Git status using any currently available trusted Git executable. Do not stage, commit, reset, checkout, clean, or push.
3. If Git for Windows is unavailable, stop and give the user the official Git for Windows installation link and the exact minimal options. Do not install software silently.
4. Investigate the 16 remote-tracked log/CSV/cache files absent from the local checkout. List only their paths and file types; do not restore them, delete them remotely, or stage their deletion.
5. Confirm all local .env files, credentials, logs and runtime data remain excluded from any upload.

### B. Fix the project layout plan
Current layout:
- Development root contains .venv.
- Source project is nested at repository\Binance-Radar-Public_v1_1.
- Existing BAT launchers expect .venv under the source project root.

Explain the safest way to adapt launchers to use the parent development-root .venv while preserving relative paths and the original v1.1 launchers. Do not edit BAT files yet.

### C. Establish baseline tests (read-only design first)
Review current modules and propose offline tests for:
- K-line close-time filtering (closed vs currently forming candle).
- Missing, stale, NaN and infinite market data.
- Indicator edge cases: flat prices, all-up, all-down, insufficient history.
- Strategy score denominator, thresholds and risk/reward calculations.
- Telegram message formatting and success/failure cooldown behavior, using mocked responses only.
- API rate-limit handling for 429/418 and Retry-After, using mocked responses only.

Do not run live network calls, scanners or Telegram. Do not require real credentials.

### D. Deliverable
Create a concise report in the local project and summarize:
- Git availability and safe next action.
- The 16 absent tracked artifact paths.
- Launcher path mismatch and proposed fix.
- Proposed offline test plan and files to add.
- Any blockers.

## Hard constraints
- No source-code modifications in this task.
- No package installation or removal.
- No live Binance calls.
- No Telegram messages.
- No trading or order placement.
- No secret values in output.
- No staging, commits, pushes, resets, checkout or clean operations.
