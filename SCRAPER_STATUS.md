# Marketplace scanner

Reviewed December 7, 2026. All 16 adapters accept operator-authorized local exports and manual uploads. Their synthetic fixtures are tested independently. The dashboard's fixture test previews a normalized record without adding it to either workspace.

## Access and parser coverage

| Marketplace | Live website collection | Supported export fields and uses | Access references |
| --- | --- | --- | --- |
| Depop | Category and product markup observed. The scheduled scan paused on HTTP 403. | Asking and original prices, dates, shipping and availability | [Site](https://www.depop.com/) · [Terms](https://depophelp.zendesk.com/hc/en-gb/articles/360001773148-Terms-of-Service) · [Robots](https://www.depop.com/robots.txt) |
| eBay | Public product URL mode available. Official Browse API is a separate integration. | Fixed price, current bid, bid count, closing time and confirmed sale records | [Site](https://www.ebay.com/) · [Terms](https://www.ebay.com/help/policies/member-behaviour-policies/user-agreement?id=4259) · [Robots](https://www.ebay.com/robots.txt) |
| Mercari | Public product URL mode available. Site extraction untested. | Asking prices, shipping and disclosed buyer fees | [Site](https://www.mercari.com/) · [Terms](https://www.mercari.com/us/help_center/topics/account/policies/prohibited-conduct/) · [Robots](https://www.mercari.com/robots.txt) |
| Poshmark | Public product URL mode available. Site extraction untested. | Asking and original prices, documented accepted sale prices | [Site](https://poshmark.com/) · [Terms](https://poshmark.com/terms) · [Robots](https://poshmark.com/robots.txt) |
| Grailed | Public outerwear links observed. Product scanning is paused after a detail request returned HTTP 403. | Designer, model and garment measurements | [Site](https://www.grailed.com/) · [Terms](https://www.grailed.com/about/terms) · [Robots](https://www.grailed.com/robots.txt) |
| Vinted | Public product URL mode available. Site extraction untested. | Country, currency, buyer protection and postage | [Site](https://www.vinted.com/) · [Terms](https://www.vinted.com/terms-and-conditions) · [Robots](https://www.vinted.com/robots.txt) |
| ShopGoodwill | Public product URL mode available. Site extraction untested. | Current bid, auction deadline, shipping and handling | [Site](https://shopgoodwill.com/) · [Terms](https://shopgoodwill.com/about/terms-of-use) · [Robots](https://shopgoodwill.com/robots.txt) |
| Facebook Marketplace | Public product URL mode available. Site extraction untested. | Pickup area, distance and local screenshot import through Manual Analyzer | [Site](https://www.facebook.com/) · [Terms](https://www.facebook.com/legal/automated_data_collection_terms) · [Robots](https://www.facebook.com/robots.txt) |
| OfferUp | Public product URL mode available. Site extraction untested. | Distance, pickup area and price filters | [Site](https://offerup.com/) · [Terms](https://offerup.com/terms) · [Robots](https://offerup.com/robots.txt) |
| ThredUp | Public product URL mode available. Site extraction untested. | Clearance price and advertised retail price | [Site](https://www.thredup.com/) · [Terms](https://www.thredup.com/legal/tou) · [Robots](https://www.thredup.com/robots.txt) |
| StockX | Public product URL mode available. Site extraction untested. | Style ID, size, colorway, lowest ask, highest bid and dated sale with separate transaction ID | [Site](https://stockx.com/) · [Terms](https://stockx.com/terms) · [Robots](https://stockx.com/robots.txt) |
| GOAT | Public product URL mode available. Site extraction untested. | Style code, colorway and shoe condition | [Site](https://www.goat.com/) · [Terms](https://www.goat.com/terms) · [Robots](https://www.goat.com/robots.txt) |
| The RealReal | Public product URL mode available. Site extraction untested. | Designer, condition notes and source-reported authentication claims | [Site](https://www.therealreal.com/) · [Terms](https://www.therealreal.com/terms) · [Robots](https://www.therealreal.com/robots.txt) |
| Etsy | Public product URL mode available. Site extraction untested. | Listing price and supplied production type, including reproduction and print-on-demand | [Site](https://www.etsy.com/) · [Terms](https://www.etsy.com/legal/terms-of-use/) · [Robots](https://www.etsy.com/robots.txt) |
| Whatnot | Public product URL mode available. Site extraction untested. | Current bid, closing time and bid count | [Site](https://www.whatnot.com/) · [Terms](https://www.whatnot.com/terms) · [Robots](https://www.whatnot.com/robots.txt) |
| Craigslist | Bay Area discovery opens individual product pages for descriptions, attributes, photos and posting dates. | Posting ID, area, price and posting date | [Site](https://www.craigslist.org/) · [Terms](https://www.craigslist.org/about/terms.of.use/en) · [Robots](https://www.craigslist.org/robots.txt) |

Live collection fetches public HTML over HTTPS. Each adapter accepts fixed-origin product URLs and extracts published product markup when available. Depop discovers links from its men’s category. Craigslist discovers links from the Bay Area category and fetches each selected listing’s detail page. A scan checks robots directives, spaces requests, and pauses on an access challenge or rate-limit response. Product pages on the other marketplaces can use different markup or require browser rendering.

Parser v1.1 supplements product JSON-LD with marketplace detail attributes. Depop captures visible size and condition. Grailed captures the shipping quote for the selected US destination. Craigslist reads listing attributes, descriptions, photographs and posting dates. Access-denied responses pause a source. Fields absent from the retrieved page remain unknown.

## Start a live scan

Open **Marketplace Scanner**, select **Personal workspace**, and choose **Manage** for a marketplace. Select **Public website** as the collection source. Leave product URLs empty on Craigslist for Bay Area clothing, or on Depop for men’s apparel. For other sources, enter public product URLs on separate lines. Set the target items per scan (up to 200) and interval, enable scheduled scanning, and save. New configurations default to 150 items. Existing configurations retain their saved target until edited. **Run now** queues the next scan. The run log records imported pages, changes and errors. Pause and Stop are available in the same panel. Real listings carry the source label **Live public page**.

## Install, migrate and start

From the project folder on Windows with Python 3.11 or 3.12 and Node.js 24 installed, run the following commands in PowerShell.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

Open **Marketplace Scanner** in the [local dashboard](http://localhost:5173/#Marketplace%20Scanner). On an existing installation, stop the service and copy `data/runtime` for a backup before running setup. Setup and startup both run the idempotent initializer. It adds the indexed `listing_price_history` table and discovery watchlists. Existing listings begin accruing history on their next observation. Existing preference values carry forward. New installations start at a $100 maximum purchase, $25 minimum profit, 50% minimum ROI and five verified comparables. The default holding preference is 30 days.

The application uses the existing SQLite WAL database. Listing, comparable, sale, inventory, alert, run, checkpoint and queue records have workspace-scoped keys. The `verified` field distinguishes documented and reported sales. A price observation stores previous and current monetary fields, currency, availability, observation time, percentage price change and provenance. Deleting a listing also deletes its price observations.

## Run an authorized feed

1. Put exports you have permission to process in a local parent folder, for example `C:\FlipFinderFeeds`. Create a subfolder named after the adapter module, such as `depop`, `facebook_marketplace` or `therealreal`.
2. Add `FLIPFINDER_SCANNER_DIR=C:\FlipFinderFeeds` to the project's local `.env`, then start the app. For a single capture, choose **Manage → Import capture** without configuring a directory.
3. In **Personal workspace → Marketplace Scanner → Manage**, select **Enable scheduled feed** and save. Set the interval, file budget, search phrases, watchlist modes and optional price, category, distance or pickup-area filters. **Run now** starts a scan on the next worker tick. **Run enabled feeds** queues every configured, enabled source.
4. Put a complete UTF-8 JSON, CSV or HTML file in the subfolder. Write to a temporary suffix and rename it when finished. The scanner reads up to the configured number of changed files per run, oldest modification first. Each file's rows, prices, alerts and checkpoint commit together. Pause and Stop take effect between file transactions. Run now resumes from the last committed checkpoint.
5. View the scan log in **Manage**. Open **Opportunities** for ranked results or **Market Research** for comparable sales. Unknown availability remains visible in the listing archive. Confirmed availability is required for the opportunity feed.

The maximum input is 4 MiB and 2,000 rows per file. Required input includes a title, ISO currency, and a stable marketplace listing ID or an HTTPS listing URL on the adapter's allowed domains. Each module defines aliases for authorized export fields. Names vary by provider agreement. The synthetic fixtures are examples of supported input shapes. HTML is parsed locally using Product JSON-LD, semantic Product microdata or product Open Graph tags. Access challenges and unexpected layouts produce diagnostics. Files remain with the operator. The application retains normalized fields and checksums.

For local photos, supply an `image_files` array of JPEG, PNG or WebP filenames alongside an authorized JSON feed. Each photo is limited to 8 MiB and 16 megapixels. The app resizes it, strips metadata and caches a JPEG by SHA-256 with a perceptual hash. Individual uploads can reference image keys from the same workspace. The eBay Browse client can fetch its permitted product image from a fixed image host. The gallery displays saved HTTPS image URLs. A background worker caches the first photo per scraped Craigslist, Depop and Grailed listing for local vision. Downloads use fixed image hosts, enforce image size and format limits, and reuse the existing local cache. The vision queue follows the automatic-analysis toggle and configured budgets.

A discovery scan follows up to ten public result or category pages to find enough unique product links. It fetches individual product details with at least two seconds between requests to a host. The live progress panel shows collected items, result pages and item errors. A malformed product page is logged and skipped. Access challenges still pause the source. Result sets can contain fewer items than the target.

## Evidence and review

- An asking price, highest bid, expired auction or advertised retail value is insufficient evidence of a sale. The scanner requires a final `sale_price` and `sale_date` for a sale record. Marking it verified additionally requires a `sale_evidence` reference. The operator is responsible for the reference's accuracy. A mixed transaction and current offer needs a separate `sale_id`.
- Supply a two-letter `market_region` for non-US exports. A USD offer without a region uses US. Other currencies require an explicit region. Comparable matching respects currency, region, condition and supplied Etsy production type. Currency conversion is unavailable. Undisclosed costs can prevent a profit estimate. ShopGoodwill also requires an explicit handling amount.
- Stable IDs, canonical URLs and fingerprints identify repeated observations. An explicit `physical_item_ref` can group known cross-listings. Automatic physical grouping also requires matching product details, two shared exact local photos and a matching detailed description. Single-image perceptual matches remain review suggestions. The detail view lists available sources in asking-price order.
- Unknown brands and model families can be reviewed in the scanner and accepted into the brand library. Adding a brand does not supply resale evidence. Watchlists support known products, hidden gems and misspellings. Search filters apply to previously unseen feed listings. Material updates to tracked listings remain eligible for processing.
- Scanner analysis uses a persistent queue. The default automatic detailed-vision allocation is 5% with a separate daily limit. Enable automatic vision in Settings. Valuation and indexing continue to work independently of the detailed vision queue. OpenCLIP indexing requires local weights and its optional dependencies.

## Local vision

Install Ollama, start its local service, then run one of the following downloads. The lightweight model was exercised on this machine.

```powershell
ollama pull qwen3-vl:2b-instruct
# Alternative for a machine with sufficient memory
ollama pull qwen3-vl:4b-instruct
ollama list
```

New settings use automatic selection among installed Qwen3-VL models. Explicit profiles select 2B, 4B or 8B. Ollama manages GPU acceleration and CPU inference. Inference runs on loopback and receives listing text and local photographs. The model supplies identification evidence. Comparable transactions and editable fees determine the estimates. [AI model setup](docs/AI_MODELS.md)

The expanded live Craigslist scan collected 150 complete listings in 302.6 seconds with zero item errors. Depop found 156 unique product links across seven public category pages and collected 150 complete listings in 315.1 seconds with zero item errors. Its batch contained 135 new listings and 15 unchanged records.

## Verification and limits

The release check passed 50 Python tests including installed-model inference, four frontend unit tests and four Chromium end-to-end tests. The TypeScript and Vite production build succeeded. The API tests emitted a Starlette test-client deprecation warning.

```powershell
$env:FLIPFINDER_TEST_OLLAMA='1'
.\.venv\Scripts\python.exe -m pytest backend/tests -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run e2e
.\.venv\Scripts\python.exe scripts/benchmark_scanner.py
```

A local benchmark parsed, persisted and valued 500 synthetic offers against the demo catalog in 3.079 seconds (162.4 rows/second). Replaying those records took 0.483 seconds (1,034.2 rows/second). The benchmark excludes image inference, network transfers and photo decoding. An uncached local Qwen3-VL 2B analysis took 58.77 seconds in a separate test. The repeated analysis hit the persistent cache. These measurements cover a short batch on this machine. Sustained daily throughput and multi-provider production traffic remain unmeasured.

There is no Playwright crawler, remote-feed polling, currency conversion, independent authentication of fashion items or automated transaction execution. The scanner does not infer a garment's vintage status from a seller's promotional claim. Marketplace-specific export aliases and synthetic files do not establish compatibility with every seller's export. Live Discord delivery and broader hardware profiles require separate validation.

Additional marketplace discovery modules need live testing against their public category and product markup.

## Market research and expense estimates — December 8, 2026

Enabled automatic public asking-price research in the Personal workspace. The validation run collected 2,963 unique references and checked 120 full product pages without detail errors. Of 466 live listings, 23 had at least three compatible fresh references after size, audience and distinctive-feature checks. None of those estimates showed positive profit after the configured expenses. Research refreshes every six hours and detail checks use an editable daily request budget.

Resale, profit, ROI and scores now use available compatible market evidence with explicit provisional labels. Verified completed transactions retain priority. Missing shipping uses a sourced US carrier planning range, explicit quotes retain precedence, and seller fees follow the reviewed standard US schedules where supported. Tax, cleaning, pickup, negotiation discount and parcel assumptions remain estimates. See [research methods and official sources](docs/MARKET_RESEARCH.md).
