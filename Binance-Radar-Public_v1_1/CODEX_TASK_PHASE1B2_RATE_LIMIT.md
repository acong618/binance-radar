# Codex Task — Phase 1B.2: Centralized Binance Rate Limiting and Server-Time Sync

Date: 2026-12-17
Work ONLY in:
E:\创业\交易\Binance-Radar-v2-dev\repository-clean

## Context
Phase 1B.1 closed-kline fix was reviewed and accepted. It currently obtains a fresh Binance server timestamp before every legacy kline request. With two BTC timeframe requests plus four requests per candidate, this adds 2 + 4N server-time requests per scan cycle (e.g. 142 extra requests for 35 candidates).

The next task is to reduce unnecessary requests while preserving the closed-candle safety guarantee.

## Goals
1. Centralize Binance server-time synchronization and request-weight-aware rate limiting.
2. Reuse a calibrated server-time offset across kline requests.
3. Preserve fail-closed behavior for invalid/stale time calibration.
4. Protect all Binance REST adapters from 429/418 and transient failures.
5. Add offline tests only; no live scan.

## Step 1 — Audit before implementation
- Trace all Binance REST calls in legacy Binance and newer MarketData clients.
- List endpoint paths, request weights (use documented weights already represented in project/docs; do not guess), concurrency, timeouts, retry behavior and current headers captured.
- Identify whether multiple clients/processes can issue requests concurrently.
- Identify every use of server time and how closed-candle filtering consumes it.
- Inspect official Binance USDⓈ-M documentation links in the project. If a weight is not verified, mark UNKNOWN and do not invent it.

## Step 2 — Design a shared rate/time service
Propose a minimal architecture with:
- Server-time offset synchronization using request start/end monotonic timestamps to reduce latency bias.
- A configurable freshness TTL for the offset.
- A maximum allowed clock uncertainty / staleness; fail closed if exceeded.
- One scan-cycle snapshot time or a shared calibrated clock, while ensuring each candle is judged against a timestamp that cannot incorrectly admit a forming candle.
- Endpoint-weight budget, not merely request-count throttling.
- Bounded concurrency.
- Parse and honor Retry-After / Binance retry hints for 429 and 418.
- Exponential backoff with jitter for retryable network/5xx failures.
- A circuit-breaker/cooldown that prevents request storms.
- Safe logging that redacts query strings, credentials and tokens.
- Explicit UNKNOWN / STALE / RATE_LIMITED states.

Do not assume a fixed requests-per-second limit is sufficient. Respect endpoint-specific weights and response headers such as used-weight when present.

## Step 3 — Offline tests first
Use mocked HTTP responses and fake clocks. Tests must not open sockets or create real network sessions.

Cover:
- One time-sync request reused across multiple kline requests within TTL.
- Expired TTL triggers resynchronization.
- High latency / excessive uncertainty causes fail-closed behavior.
- Local clock skew does not admit a forming candle.
- Weight budget prevents a request when insufficient capacity remains.
- Response used-weight headers update the budget.
- HTTP 429 honors Retry-After and blocks requests during cooldown.
- HTTP 418 activates a longer cooldown and prevents retry storms.
- Network timeout and 5xx retry with bounded exponential backoff.
- Non-retryable 4xx does not loop.
- Concurrent callers share the same limiter/time service safely.
- Logs never include API keys, Telegram tokens or sensitive query strings.

## Step 4 — Implement
Only after tests are written and demonstrated failing:
- Implement the smallest shared service that can be used by both Binance clients.
- Preserve existing public method signatures where possible.
- Keep closed-kline filtering strict: close_time must be earlier than a conservative calibrated snapshot.
- Avoid adding a server-time call per kline request.
- Do not alter strategy scoring, Telegram delivery, indicators or launchers in this task.
- Do not add external paid services or GPT/LLM API calls.

## Step 5 — Validate and report
- Run offline unit tests.
- Run AST syntax checks and pip check.
- Use no live Binance calls.
- Do not start scanners, send Telegram messages or place orders.
- Report exact test count/results, changed files, API weight assumptions and any UNKNOWN weights.
- Create PHASE1B2_RATE_LIMIT_REPORT.md locally.
- Stop for review.

## Git/safety constraints
- No changes to original v1.1 or the older dirty repository.
- Do not stage, commit or push.
- Do not delete the 16 tracked runtime artifacts or modify .gitignore in this task.
- Never read, print, copy or upload .env or credentials.
- Keep all changes inside repository-clean.
