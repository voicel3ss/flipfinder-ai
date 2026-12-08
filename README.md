# FlipFinder AI

A local resale research workspace for clothing, sneakers and accessories. Import an asking price and completed-sale evidence, compare resale destinations after expenses, and track the difference between projected and realized profit. The first launch opens a synthetic demo catalog. Choose **Personal workspace** in the top bar to work with your own records.

![FlipFinder AI desktop overview with synthetic listings](docs/overview.png)

## Install on Windows 11

Install 64-bit Python 3.12 (3.11 is also supported) and Node.js 24 LTS. Open PowerShell **in this project folder** and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

The execution-policy option applies only to that PowerShell process. If Python is installed in a custom location, pass `-Python "C:\path\to\python.exe"` to setup. Setup creates a virtual environment, installs pinned dependencies, creates a local `.env`, initializes SQLite, and loads the demo. It leaves existing settings and personal records in place. An explicit `-InstallVisionModel` switch opts into the optional model download if the Ollama CLI is installed.

Open [the dashboard](http://localhost:5173). Leave the terminal open while using the application. Ctrl+C stops both services. The backend also exposes an [API explorer](http://localhost:8000/docs) and a [machine-readable schema](http://localhost:8000/openapi.json). No credentials are required for the dashboard, imports, valuation, or inventory.

## Linux or macOS

With Python 3.11/3.12, Node.js 24 and npm installed:

```bash
bash scripts/setup.sh
bash scripts/start.sh
```

Set `PYTHON=/absolute/path/to/python3.12` before setup if needed. These launchers are supplied for portability. Windows 11 is the verified platform.

## First personal valuation

1. Switch the workspace selector from **Demo workspace** to **Personal workspace**.
2. Open **Market Research → Add completed sale**, or download its CSV template and import sales. Use a stable external ID or transaction URL. Mark transactions verified only after checking the underlying evidence. Match currency, brand, model, and category consistently.
3. Open **Manual Analyzer**. Enter the source marketplace, title, purchase price, shipping, tax, buyer fees, and repairs. A blank cost means unknown. Enter zero for an expense you know is zero. Upload permitted photos or screenshots if available.
4. Click **Analyze listing**. Inspect the matched sales, valuation range, destination comparison, estimated costs, and score factors. With insufficient completed-sale evidence the expected resale stays blank. An optional separate reference shows active asking prices when available.
5. Adjust costs in the details dialog to preview revised profit. **Save assumptions** persists them. **Record purchase** writes the actual all-in cost to inventory.
6. Open **Inventory → Record sale** and enter actual proceeds and expenses. **Sales History** shows realized profit, ROI, monthly forecast errors, and CSV export. The sale also becomes a verified comparable in this workspace.

Money is calculated with decimals. A $35 item with $8 inbound shipping, $3 tax, and $4 repairs costs $50. A $100 resale less $10 in fees and $8 in outbound shipping returns $32 profit and 64% ROI. The initial 10% selling rate and $8 outbound allowance are **illustrative planning assumptions**. Replace them per destination in Settings.

## Data and integrations

Open **Marketplace Scanner** to discover Bay Area clothing on Craigslist, scan Depop’s public category, track product URLs, schedule local feeds and review price changes. See the [scanner setup, access matrix and benchmark](SCRAPER_STATUS.md).

- **Demo** starts with 120 distinct listings, 200 completed-sale fixtures, 62 brands and locally drawn synthetic garment illustrations. All fixture prices are invented for testing. Settings can delete demo data. Selecting Personal hides demo data.
- **Manual and feed imports** support all 16 named marketplaces. UTF-8 CSV uses its first row for field names. JSON accepts arrays of records. Imports support up to 2,000 rows and 4 MiB per file. The import panels provide templates.
- **eBay Browse** provides optional read-only collection. Supply authorized environment-specific application credentials in `.env`. Sandbox results go into the demo workspace. Production results go into Personal. Configuration and access are distinct from successful live verification. See [Marketplace integrations](docs/MARKETPLACE_INTEGRATIONS.md).
- **Notifications** use an in-app center. Desktop notifications require permission and an open dashboard. Discord requires both an explicitly configured `DISCORD_WEBHOOK_URL` and the personal workspace setting. Demo opportunities never generate purchase alerts.
- **Local storage** lives in `data/runtime`. Stop the application and copy that directory for a consistent backup. Imported photos are normalized JPEGs stored by content hash. Keep `.env` and local data private. `FLIPFINDER_DATA` can select an alternative data directory.

## Market research and estimates

Personal workspace now supports a sourced asking-price library, focused brand and garment research, and explicit expense assumptions. Completed sales take priority. Provisional estimates show the matching listings and cost sources. See [market research and expense methodology](docs/MARKET_RESEARCH.md).

## Local AI

Text matching, duplicate detection, comparable valuation and inventory work without a model. To enable image analysis, install [Ollama](https://ollama.com/download), start its local service, then explicitly download one vision model:

```text
ollama pull qwen3-vl:2b-instruct
ollama list
```

Check **AI Performance**, then choose **Run local vision** on a listing with an uploaded image. The lightweight profile selects the 2B model. Larger profiles require their matching local model. Model guesses need manual confirmation. The application checks the local service and model capabilities before inference. See [AI models and optional OpenCLIP installation](docs/AI_MODELS.md).

## Repository

| Path | Contents |
| --- | --- |
| `backend/app/` | API, schemas, SQLite persistence, catalog, valuation, marketplace adapters, inference and workers |
| `backend/tests/` | Financial, evidence, integration, isolation and workflow tests |
| `frontend/src/` | React/TypeScript dashboard, imports, evidence review, portfolio and settings |
| `frontend/public/demo/` | Synthetic offline product illustrations |
| `frontend/e2e/` | Browser tests with a disposable database |
| `config/` | Brand catalog, query watchlists and initial fee assumptions |
| `scripts/` | Installers, launchers, test server and demo illustration generator |
| `docs/` | Architecture, marketplace access, model setup and dashboard screenshot |
| `DEVELOPMENT_STATUS.md` | Verified results, limitations and remaining work |

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run e2e
```

The browser suite uses installed Chrome or Edge on Windows. Otherwise run `npx playwright install chromium` from `frontend`, or set `PLAYWRIGHT_CHROME_EXECUTABLE` to an installed compatible browser. Browser tests allocate temporary data and use ports 5187 and 8187. On macOS/Linux use `.venv/bin/python` and `npm`.

To include the installed-model integration test in PowerShell, set `$env:FLIPFINDER_TEST_OLLAMA='1'` before running Pytest. It uses one synthetic illustration and verifies a second analysis reuses the local cache. The default test run skips this hardware-dependent test.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Python version check fails | Install Python 3.12 and pass its full executable path to setup. A Python 3.15 system installation can coexist with this environment. |
| A port is occupied | Change `API_PORT` or `UI_PORT` in the root `.env` and restart. Both loopback listeners use the same local service. For a separate frontend build set `VITE_API_URL` to your loopback API origin. |
| An estimate is blank | Check verified sale dates, matching product identity, currency, and destination. At least three accepted sales in one eligible market and one verified sale are required for a valuation. |
| Profit is blank | Fill in each acquisition expense and check the destination fee currency. A blank shipping price stays unknown. |
| Vision returns an error | Check **AI Performance** for the model, runtime and job error. Request the correct local model, add a photo, then retry. Lower resolution or concurrency on a memory-constrained machine. |
| Search finds no live listings | Configure eBay credentials or an authorized feed directory, enable a watchlist, switch to Personal and inspect **Marketplace Connections → Scan history**. |
| Demo looks different from the screenshot | Fixture discovery and sales dates are anchored to installation time. Freshness and recency scores evolve. |

