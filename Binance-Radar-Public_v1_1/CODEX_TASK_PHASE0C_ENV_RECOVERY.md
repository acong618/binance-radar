# Codex Task — Phase 0C: Recover a Reproducible Python Environment

Date: 2026-12-16
Priority: unblock local testing without changing the original v1.1 installation.

## User-approved objective
Prepare an isolated v2.0 development environment using Python 3.12 while preserving the original v1.1 folder and its existing .env.

## Safety rules
- Do not delete, overwrite, rename or modify the original v1.1 folder.
- Do not read out, copy, upload, print or commit any secret values from .env.
- Never put .env, Telegram tokens, API keys, chat IDs, logs or local runtime data into Git.
- Do not launch the live scanner, send Telegram messages or place orders.
- Do not change the GitHub main branch.
- Work only in a separate v2.0 working directory and on branch v2.0-dev.
- If Python 3.12 is not installed and installation requires elevation or user interaction, stop and give the user the exact official installation steps; do not use unofficial mirrors or unknown installers.

## Step A — Inspect before changing
1. Report the exact local project path, current branch, remote URL (redact embedded credentials), and git status.
2. Check `py -0p`, `where.exe python`, `where.exe py`, Windows app execution aliases, and common Python install locations.
3. Check whether Python 3.11 or 3.12 already exists at another path.
4. Check available disk space using a reliable Windows command.
5. Confirm the v1.1 working tree and files are preserved. Record a file manifest/hash for source files if practical.
6. Check whether `V2_ROADMAP.md`, `V1_1_AUDIT_SUMMARY.md`, and this task file are present locally. If missing, fetch from GitHub v2.0-dev without touching .env.

## Step B — Create isolated working copy
1. Create a new sibling folder named `Binance-Radar-v2-dev`; never create it inside v1.1.
2. Populate it from GitHub branch `v2.0-dev` or a clean copy of tracked source files, preserving the original directory untouched.
3. Exclude .env, .venv, __pycache__, logs, CSV snapshots, databases, caches, secrets and generated runtime artifacts.
4. Create a safe `.env.example` with placeholder values only. Do not copy the real .env.
5. Ensure .gitignore excludes at least: .env, .venv/, venv/, __pycache__/, *.py[cod], logs/, data/runtime/, *.db, *.sqlite*, *.csv, .pytest_cache/, .mypy_cache/, .ruff_cache/.
6. If Python 3.12 is available, create a fresh `.venv` in the new folder. If not, stop and request the user to install Python 3.12 from python.org; do not download or install it silently.

## Step C — Dependency verification
1. Inspect requirements.txt; install only the declared dependencies in the isolated v2 folder after Python 3.12 is confirmed.
2. Capture exact installed versions into a lock/report file; do not modify the original requirements without evidence.
3. Run import checks and compileall/AST syntax checks on source files. Do not run the bot or scanner entry points.
4. Add a brief environment report with interpreter path/version, dependency versions and checks performed.

## Step D — Report
Return:
- Original v1.1 preservation confirmation.
- New v2 working-copy path and branch/commit.
- Python interpreter path/version.
- Disk space.
- Dependency install/import/syntax check results.
- Secret exclusion and Git tracking status (paths only, no values).
- Any blockers requiring user action.

Do not start Phase 1 code changes until the user reviews this report.
