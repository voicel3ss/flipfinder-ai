# Architecture

## Runtime

One Uvicorn process serves the compiled React dashboard and API on two loopback listeners. The dashboard uses same-origin requests. Node and Vite compile the frontend during setup. The backend uses FastAPI, Pydantic and SQLAlchemy. SQLite uses WAL, scoped unique keys and atomic transactions. One backend process runs a local APScheduler. Multiple simultaneous service instances sharing a data directory are unsupported.

| Module | Responsibility |
| --- | --- |
| `database.py` | Workspace-scoped records, unique identities, database sessions and stable content digests |
| `schema.py` | Listing, sale, fee, configuration, brand and watchlist validation |
| `catalog.py` | Seeds, normalization, import parsing, identity preservation and duplicate detection |
| `marketplaces.py` | Read-only eBay adapter, local authorized feed adapter and capability directory |
| `engine.py` | Matching, robust weighted quartiles, confidence heuristic, cost arithmetic, liquidity and scoring |
| `vision.py` | Validated image handling, local Ollama extraction, hardware diagnostics, embedding cache |
| `services.py` | Background workers, durable scan/inference states, cancellation, notifications and maintenance |
| `main.py` | API routing, import/export, cross-workspace enforcement, portfolio transactions and reports |

## Evidence and money

1. Normalize the listing. Match brand aliases, then use fuzzy matching with conservative limits. Unknown brands stay available for exploration.
2. Match observed completed sales within currency. Known brand, model, style-code, category and collaboration conflicts disqualify matches. Specific title evidence, condition, size, color, material and optional indexed images refine the match.
3. For each eligible destination, use sales up to a year old. Weight by match strength, verification and recency with a 150-day half-life. With at least five matches, use a median absolute deviation filter with an 18% minimum tolerance band.
4. Produce weighted 25th, 50th and 75th percentile prices only with at least three retained matches and one verified sale. The evidence score combines verified sample coverage and mean weight. It is uncalibrated.
5. Seller proceeds include sale price and any buyer shipping revenue. Selling costs include marketplace, processing and promotion rates, fixed charges, outbound postage, packaging, and other expenses. The configured rates share the gross proceeds base. Rates and any fixed charges must match the configured currency. Unknown acquisition costs suppress net profit and ROI.
6. Score profit, ROI, demand, evidence, risk and freshness using configurable weights. Qualification additionally checks budgets, verified sales, identity, damage flags, availability and known observed holding times. An imminent auction has a budget-capped bid ceiling. Display destination comparison and risks for review.
7. Recording a purchase snapshots the expected resale price. Selling an inventory item atomically records its realized result, updates inventory and adds one own-sale comparable.

Dashboard currency summaries use USD. The sales ledger keeps each transaction's currency. Median time to sale requires at least three comparable listings with genuine listing dates. The liquidity label is a rule based on observed transaction count over the selected window. The discovery chart groups current evaluations by discovery date and is not a saved daily forecast.

## Local safeguards

Bounded file bodies, decoded-pixel limits, restricted raster formats, content-hash filenames, loopback-only model calls, parameterized database operations, trusted Host checks and origin checks protect the local workflow. The ingestion layer keeps demo and personal records separate. Frontend rendering escapes marketplace strings. Only explicit provider code may fetch remote data. Credentials stay in the process environment or local ignored `.env`.

The scheduler persists intent and job history, recovers interrupted jobs, and runs single-instance scans with bounded search requests. AI inference runs in separate worker threads. Periodic retention and SQLite maintenance run while the application is open. A cancelled job may finish an already-in-flight provider request.

