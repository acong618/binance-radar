# Binance Radar v1.1 — Sanitized Local Audit Summary

Date: 2026-12-16
Source: User-provided read-only Codex audit report.
Scope: Static code, launch scripts, historical logs and a Python interpreter probe. No code changes, live scan, Telegram message or trade was executed during that audit.

## Launch paths

| Launcher | Module | Role |
|---|---|---|
| `启动雷达.bat` | `src.bot` | Legacy indicators, strategy score, candidate plan and Telegram |
| `启动全市场扫描.bat` | `src.market_scan` | Market breadth, sectors and sampled movement |
| `启动雷达_V112A.bat` | `src.scanner_v112` | Data-quality checks, asset classification, sampled movement and CSV export |

These are separate pipelines. V112A does not run the legacy strategy or send its candidate-trade alerts. No integrated release currently combines every capability.

## Runtime status

The local virtual-environment Python executable could not be launched during the audit. Therefore no launcher is currently certified as runnable. Historical logs show prior V1.1.1 and V1.1.2-A activity, but do not prove current availability.

## Highest-priority findings

1. Legacy strategy path may use an unclosed final kline.
2. Computed BTC market regime is logged but not applied as a candidate filter.
3. Signal score, configured thresholds, range rules and risk/reward assumptions are inconsistent or insufficiently validated.
4. Telegram formatting, success confirmation, failure-safe cooldown, persistent deduplication and secret-safe logging need repair.
5. Legacy Binance client lacks robust request-weight budgeting and 429/418 protection.
6. Data freshness, provenance, snapshot IDs and stale-export handling need improvement.
7. A local `.env` contains credentials. No credential values are included in this report. Never commit or upload that file.

## Recommended order

1. Verify local project path, branch, working-tree state and secret exclusion.
2. Restore a reproducible Python environment in a separate v2 working copy.
3. Add offline tests for closed candles, data quality, indicator edge cases and strategy logic.
4. Unify Binance data access, freshness gates, weight-aware rate limiting and retry/backoff.
5. Correct BTC regime filtering, scoring, risk/reward and configurable thresholds.
6. Make Telegram delivery reliable and persistent, with secret redaction.
7. Only then add more external data sources and paper-trading outcome statistics.

## Safety boundaries

- Preserve the original v1.1.
- Develop on `v2.0-dev` and in a separate local working copy.
- No live trading or order placement.
- No GPT/LLM API calls in the default runtime.
- Use public/authorized data sources; label missing or stale data explicitly.
- Never expose or commit `.env`, bot tokens, API keys or account identifiers.
