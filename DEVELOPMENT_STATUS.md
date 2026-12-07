# Development status

FlipFinder AI is a working local-first MVP for a single reseller. The verified workflow covers importing an item and completed sales, valuing it, recording its acquisition, and recording a completed resale.

The [scanner release report](SCRAPER_STATUS.md) covers the newer marketplace adapters, operating limits and benchmark. The results below describe the initial release.

## Implemented

| Area | Working features |
| --- | --- |
| Foundation | Windows installer, compiled React dashboard, FastAPI, SQLite WAL, workspace-scoped records and atomic purchase/sale operations |
| Discovery | eBay Browse client, environment-specific OAuth, pagination, buying filters, auction detail refresh, retry/backoff, durable daily quota and rate-limit cooldowns, local authorized CSV/JSON feeds |
| Offline catalog | 120 synthetic listings, 200 synthetic completed sales, 62 editable brands, separate personal records, brand aliases, exact deduplication and perceptual duplicate candidates |
| Local AI | Loopback Ollama, model inventory and capabilities, structured extraction, validated image uploads, digest-based result cache, daily/concurrent job limits, optional automatic triage, retry and restart recovery |
| Image comparison | Local perceptual-hash search; optional ViT-B-32 OpenCLIP image/text vectors, cached cosine search and multimodal comparable matching |
| Valuation | Currency-aware verified transactions, robust weighted quartiles, outlier filtering, independent destination estimates, recency and match weighting, evidence limits and explicit speculative asking-price references |
| Buying economics | Decimal acquisition costs, fee breakdowns, shipping revenue, scenario profits, ROI, break-even and bid ceilings, editable fee assumptions and budget gates |
| Demand and ranking | Selectable demand windows, observed time to sale where available, active competition counts, configurable score factors, freshness, identity, photo, counterfeit and damage flags |
| Dashboard | Twelve navigation views, overview chart, card/table browsing, sorting and filtering, detailed evidence and expenses, saving/dismissing, browser-persisted workspace and theme |
| Inventory and sales | Actual purchase costs and dates, inventory status, resale listing details, realized profit and ROI, monthly prediction errors, group totals, CSV exports and own-sale comparables |
| Monitoring | Start/pause/stop/manual scan controls, persistent job history, in-app alerts, price-drop cooldowns, quiet hours, optional browser desktop notifications and opt-in Discord |

## Verification record

Tests use synthetic inputs and disposable databases. The checked-in screenshot was captured by Playwright. Core tests mock external collectors.

| Windows verification | Observed result |
| --- | --- |
| Backend suite, including installed-model worker/cache test | 27 passed, one framework test-client deprecation warning |
| Frontend unit suite | 4 passed |
| Playwright against the compiled build | 3 scenarios repeated three times, 9 passes in 30.1 seconds |
| Setup, TypeScript check and Vite production build | Passed with Python 3.12.14 and Node 24.22.0 |
| Running compiled dashboard and API | HTTP 200 on port 5173, healthy API on port 8000, 38 documented API paths |
| Installed workspace isolation | 120 demo listings and 0 personal listings after validation |

- The financial fixture returns **$50 acquisition cost, $32 net profit and 64% ROI**. Missing expenses suppress net profit.
- The browser workflow imports a CSV listing and JSON completed sales, displays $100 expected resale, records the purchase, records a $105 sale, and displays **$35 realized profit** after actual expenses.
- API write transactions commit before sending success responses. Repeated browser runs verified that the immediate refresh sees the purchased item and the newly recorded sale.
- Real Ollama 0.40.21 returned schema-valid clothing observations from a synthetic garment illustration using an installed `qwen3-vl:2b-instruct` checkpoint. The worker/cache integration test requests analysis twice and verifies one cache entry. Observed uncached latency varied with load. A model's description of a brand or logo still requires human review.
- The normalized, resized-image perceptual comparison and near-duplicate tests pass without an embedding model. The eBay OAuth, search, error, quota, sandbox isolation and auction refresh tests use mocked provider responses.
- Both dependency advisory checks completed after updating the affected packages. `npm audit` and `pip-audit` reported zero known findings at verification. Python dependency consistency and compilation checks passed. Starlette emits an HTTPX test-client deprecation warning.
- Eight loopback dashboard requests over 120 listings and 200 sales took a median of 242 ms on this host (218–295 ms). Each JSON response was 8,907 bytes. Larger catalogs need separate measurement.

## Limits and outstanding work

- **Live integrations.** eBay sandbox and production access require user-authorized credentials. Neither environment was contacted for live listing verification. The remaining marketplaces use manual imports or authorized local feed files. Live Discord delivery was not exercised.
- **Models and devices.** Local Qwen inference and perceptual image search were exercised. OpenCLIP checkpoint inference, CUDA acceleration, and the 4B/8B profiles require separate validation on the intended hardware. The base setup downloads no model weights.
- **Evidence coverage.** Demand is an observed-sample heuristic. Sell-through requires complete listing and transaction cohorts. Seasonal modeling, size-specific demand curves, calibrated confidence, and trained price or time-to-sale regression remain future work. Seller identity and authentication require human evidence.
- **Market rules.** Seller fees begin as unverified USD planning assumptions. Enter rates, fixed amounts, applicability, source and verification date before acting. Complex tiered fees, currency conversion, and automated enforcement of each provider's category or seller restrictions remain outstanding. Buying budgets and overview monetary aggregates use USD.
- **Feeds and scheduling.** Authorized feeds are local files delivered by the operator. Automatic fetching from arbitrary remote feed URLs and restricted historical-sale APIs is outside this build. API request budgets are local caps, not an assertion about provider-granted quotas. An in-flight network request can complete after cancellation.
- **Scale and storage.** The application targets one local process on one computer. Catalog reports scan local records, and image similarity uses a linear search. Large-catalog indexing, load testing, provider-specific deletion callbacks, and automated data-rights workflows require further work.
- **Platform coverage.** Windows 11 with Python 3.12 and Node 24 was exercised. The supplied POSIX scripts and Python 3.11 compatibility were not tested on separate machines.

## Next validation steps

1. Import a small set of your own verified transactions and confirm that destination fees and shipping assumptions match your actual seller account.
2. Exercise one approved eBay sandbox search, then validate production permissions, quotas and retention obligations before enabling recurring production scans.
3. Install optional OpenCLIP weights if semantic search is needed. Validate the results on labeled product photos and compare performance before choosing larger models.

