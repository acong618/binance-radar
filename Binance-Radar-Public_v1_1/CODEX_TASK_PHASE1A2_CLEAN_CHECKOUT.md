# Codex Task — Phase 1A.2: Create a Clean Development Checkout

Date: 2026-12-17
Purpose: establish a clean Git baseline without disturbing the current forensic working copy.

## Current known state
- Current repo: E:\创业\交易\Binance-Radar-v2-dev\repository
- Branch: v2.0-dev
- HEAD: 312fac26f302252a0e423b400c507ea1fb324137
- Index contains 16 staged deletions and 6 staged BAT mode-only changes.
- Two untracked files exist: root .gitignore and project .env.example.
- The 6 BAT working-tree bytes match the v1.1 baseline; do not treat these as content edits.
- Do not assume local origin/v2.0-dev is current; no fetch was performed.
- The .venv interpreter was previously verified but this latest audit reports it cannot start. Re-check before use.

## Hard safety requirements
- Preserve the existing repository folder exactly as-is for forensic reference.
- Do not run reset, restore, checkout, clean, stash, add, commit, push, or delete commands in the existing repository.
- Do not modify or read secret values in any .env file.
- Do not stage or commit any of the 16 deletions or 6 mode changes.
- Do not launch any bot/scanner, send Telegram messages, call live Binance endpoints, or trade.
- Do not change the original v1.1 folder.

## Tasks
1. Verify the current repository remote URL, redact any embedded credentials in output.
2. Fetch the latest refs from origin in the existing repository only if fetch is safe and does not alter the working tree or index. Do not merge or rebase. Report remote v2.0-dev HEAD.
3. Create a brand-new clean clone of origin branch v2.0-dev in a sibling directory:
   E:\创业\交易\Binance-Radar-v2-dev\repository-clean
   If the target already exists, stop and report; do not overwrite.
4. Verify the clean clone has no staged, unstaged or untracked changes and record its HEAD.
5. Compare the clean clone's tracked source tree with the existing repository's HEAD snapshot. Do not copy files from the dirty checkout.
6. Verify the clean clone excludes .env, credentials, local logs, databases and runtime CSVs. If any secret-like file is tracked, report its path only; never print values.
7. Re-check the root .venv interpreter path using the exact executable and run --version plus pip check only. Do not install/uninstall packages.
8. If the venv cannot start, diagnose the reason without modifying it; report the exact error and safe repair options.
9. Create a report named PHASE1A2_CLEAN_CHECKOUT_REPORT.md inside repository-clean (this is the only new file allowed in the clean clone; do not commit it).

## Output
- Remote branch latest commit and fetch timestamp.
- New clean clone path and HEAD.
- Clean Git status.
- Comparison summary.
- Secret/runtime-file check (paths only).
- Python .venv verification result.
- Confirmation that the old dirty repository and original v1.1 were not changed.

After this task, stop and wait. Do not begin source-code fixes yet.
