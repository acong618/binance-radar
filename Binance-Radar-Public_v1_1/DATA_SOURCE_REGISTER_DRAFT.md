# Binance Radar v2.0 — Data Source Register (Draft)

Status: candidate inventory only. No adapter is considered implemented until its endpoint, schema, freshness, limits, licensing/terms and failure behavior are verified in code and tests.

## Tier 1 — First-party market data

| Source | Candidate data | Access approach | Cost assumption | Integration status |
|---|---|---|---|---|
| Binance USDⓈ-M Futures public REST/WebSocket | Exchange info, tickers, klines, trades, depth, funding, open interest, long/short statistics where supported | Official documented public market-data endpoints | Public market endpoints generally do not require an API key; request-weight and IP limits apply | Existing partial adapters; needs unified weight-aware client |
| Binance Spot public market data | Spot exchange info, ticker, klines, trades, depth | Official documented Spot API | Public endpoints; request limits apply | Not yet integrated as a distinct adapter |
| Binance COIN-M Futures | COIN-M exchange info, klines, ticker, funding/OI where supported | Official documented COIN-M API | Public endpoints; request limits apply | Not yet integrated |

## Tier 2 — Market context and reference data

| Source | Candidate data | Access approach | Cost assumption | Caveats |
|---|---|---|---|---|
| CoinPaprika | Asset metadata, market listings, historical OHLCV/market data | Official API | Has a free access tier; verify current limits and endpoint coverage before use | Aggregated exchange coverage and update cadence vary |
| CoinGecko | Coin metadata, market cap, global market metrics, market history | Official API | Free/demo access exists with quotas; verify current plan and rate limits | Do not assume full historical granularity or unlimited calls |
| DeFiLlama | DeFi TVL, protocol/chain metrics, stablecoin supply and related public datasets | Official API/docs | Many endpoints are publicly accessible; endpoint-specific terms/limits must be checked | Not a substitute for exchange order flow or real-time trading data |

## Tier 3 — Derivatives analytics and sentiment (conditional)

| Source | Candidate data | Access approach | Cost assumption | Caveats |
|---|---|---|---|---|
| CoinGlass | Aggregated OI, liquidations, funding, long/short ratios | Official API only | Treat as paid/limited until current free allowance is verified | Website visibility does not imply free API access |
| Exchange-native APIs | Funding, OI, depth, trades, liquidations where published | Official exchange APIs | Usually public endpoints with rate limits | Normalize definitions and timestamps per venue |
| Official project/exchange announcement feeds | Listings, delistings, maintenance, token events | RSS/official API/public pages where permitted | Usually free to read; source-specific terms apply | Preserve publication time, retrieval time and URL |
| RSS news feeds | Headlines and article metadata | Publisher-provided RSS feeds | Often free to consume, subject to publisher terms | Do not republish copyrighted article text; retain short metadata/snippets only |
| X/Twitter | Selected KOL/public-account posts | Official API or a permitted authorized integration | Do not assume free API access | No scraping around login, paywalls, rate limits or access controls |

## Tier 4 — On-chain and options (conditional)

| Source | Candidate data | Access approach | Cost assumption | Caveats |
|---|---|---|---|---|
| Mempool.space | Bitcoin mempool, fee estimates, blocks and transactions | Public API/docs | Public endpoints available subject to fair-use/rate limits | Does not provide reliable named-whale identity labels |
| Blockchair | Multi-chain block/transaction queries | Official API | Treat as quota-limited; verify current free tier | Coverage and query limits vary by chain |
| Arkham / Nansen | Labeled entities and wallet intelligence | Official product/API only | Treat as paid unless a documented free allowance is confirmed | Labels are proprietary and can be uncertain |
| Deribit public API | Options instruments, order books, trades and summaries | Official public API | Public market endpoints; rate limits apply | Primarily relevant to supported crypto options, not all assets |
| Binance Options API | Options instruments and market data if currently supported for target instruments | Official docs only | Verify product availability and endpoint access | Do not assume every Binance listed product exposes an options chain |

## Mandatory adapter metadata

Every adapter must report:
- source name and exact endpoint;
- product/market and symbol coverage;
- source timestamp and local retrieval timestamp (UTC);
- expected update cadence and observed latency;
- quota/request weight and current backoff state;
- status: OK / DELAYED / STALE / UNAVAILABLE / ERROR;
- license/terms note and attribution URL;
- raw response schema version or normalized schema version.

## Rules

1. Official/authorized endpoints first. No bypassing login, paywalls, CAPTCHAs or access controls.
2. Never treat a web page as evidence of an accessible free API.
3. Do not hardcode "free" until current docs confirm the relevant endpoint and quota.
4. Missing data remains UNKNOWN; never fabricate or silently substitute.
5. No LLM API calls in the default runtime.
6. Build the Binance adapters first; add secondary providers only when they materially improve a defined metric.
7. Deduplicate overlapping feeds and cache slowly changing reference data to conserve quotas.
8. Record retrieval time separately from exchange event time.
