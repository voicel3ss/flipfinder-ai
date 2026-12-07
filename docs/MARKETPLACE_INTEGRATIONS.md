# Marketplace integrations

See the [scanner access matrix and per-market capabilities](../SCRAPER_STATUS.md) for website access, HTML capture formats and scheduled marketplace feeds.

## Access matrix

| Source | Active data | Completed transactions |
| --- | --- | --- |
| eBay | OAuth application token and official Browse search. Sandbox and production have separate credentials and hosts. | Manual entry, own sale, or authorized feed. Browse search supplies active asks. |
| Other 15 marketplaces | Manual entry, HTML captures, CSV/JSON uploads and authorized local feeds. | Manual entry, own sale, or authorized feed. |

## eBay setup

Create an approved developer application. Check eligibility, your quota, permitted storage duration, and display rights for the intended use. Set the matching values in your local `.env` and restart. Production access and sandbox access are independent.

```dotenv
EBAY_ENV=sandbox
EBAY_SANDBOX_CLIENT_ID=
EBAY_SANDBOX_CLIENT_SECRET=
EBAY_PRODUCTION_CLIENT_ID=
EBAY_PRODUCTION_CLIENT_SECRET=
EBAY_MARKETPLACE=EBAY_US
```

**Marketplace Connections** reports configuration and scan history. Configure account-specific request caps and intervals, category ID, buying format, and newly listed or ending soonest order under **Settings**. A scan rotates through enabled known-product and exploration queries. It paginates within the configured limits. The application uses an in-memory expiring token, refreshes on authorization expiry, backs off on transient server errors, and observes a cooldown on HTTP 429. Failed requests appear in scan history.

Sandbox items are written to Demo even though collection controls live in Personal. The default monetary filters use USD. Choose a suitable marketplace/currency combination for a live rollout. Images can be cached explicitly from the approved eBay image host when permitted. Automatic vision can also cache a selected production listing photo within its daily job budget. The backend accepts bounded image responses and disables redirects. Opening the original listing is a user action.

Scan, feed and auction refresh intervals can be set independently. Auction refreshes revisit active auction IDs using Browse item details. Pause allows a current scan to finish. Stop cancels remaining work after any in-flight request. A persistent UTC daily Browse budget counts search, detail and retry requests. The default local budget is 100 calls per day. Set the limit for your own approved quota. Provider rate-limit cooldowns persist across restarts.

Settings controls local eBay retention. The daily cleanup removes expired cached listing records. Confirm your granted terms before collection. If your approval requires provider-specific deletion callbacks or a different retention mechanism, complete that integration before enabling production ingestion.

[eBay Browse search reference](https://developer.ebay.com/develop/api/buy/browse_api/item/search) · [eBay authorization guide](https://developer.ebay.com/develop/guides/sell/authorization)

## Authorized feeds

Set `FLIPFINDER_FEED_DIR` to an absolute directory containing data you have permission to use. An operator or approved upstream exporter supplies the files. FlipFinder reads local files. It does not log into other marketplaces or fetch pasted feed URLs. Set the feed interval to your provider's permitted frequency.

- `listings.csv` or any ordinary CSV/JSON filename contains active listings.
- Prefix a completed-sale filename with `sales-`, for example `sales-december.json`.
- Both use the public import schemas and support all 16 marketplace names. Templates are available in the import panels. Date-only values use YYYY-MM-DD. Date-time fields use ISO 8601 with a timezone.
- Preserve stable external IDs. The fallback deduplication key uses source, title, size, condition and transaction details. Distinct sales with identical fallback fields need distinct external IDs or URLs.
- Supply photos through the image upload API or the dashboard. JSON can reference returned `image_keys` in the same workspace. Local filesystem paths and arbitrary remote image downloads are unsupported.
- A batch validates before writing. A scan may commit earlier feed files or pages before a later file fails. Correct the failing input and rerun. Stable IDs make the retry idempotent.

## Optional Discord delivery

Set `DISCORD_WEBHOOK_URL` to your own HTTPS Discord channel webhook and explicitly enable it in Personal settings. Qualifying notifications omit seller details, suppress mentions and include evidence risks. Delivery runs after the local notification is persisted. A send with an ambiguous network outcome is recorded as failed instead of retried automatically. In-app alerts remain available.

