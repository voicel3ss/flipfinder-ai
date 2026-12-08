# Market comparisons and expense estimates

Reviewed December 8, 2026.

The engine uses completed transactions first. When those are unavailable, it can produce provisional estimates from independently observed asking prices. Each estimate includes its matching source listings, observation dates, confidence, expense assumptions and a range of outcomes.

## Current research sources

The local background worker reads public Depop category pages and focused brand, gender and garment pages. It saves current asking prices in workspace-scoped market_quote records. Source URLs, product names, sizes, image references and observation times are retained. The research library refreshes every six hours when enabled. Selected references are checked against their full product pages, with an initial limit of 120 detail requests per day. Settings exposes this limit. Detail checks add condition, description and size evidence, and access errors are recorded. A manual refresh can be queued from Market Research. The worker bounds its page list and execution time, records inaccessible pages and stops after repeated access denials or a rate limit.

Public eBay completed-sale search returned HTTP 403 during development. The engine therefore has no automatically verified eBay transaction source. Completed transactions can still come through existing sales imports, authorized feeds and recorded user resales. A listing disappearing, a sold badge and an original asking price do not establish the accepted sale amount.

## Comparable matching

A provisional estimate needs at least three unique, recent references with the same brand, garment family, currency and geographic market. The engine respects supplied model, collaboration, item type and style-code constraints. It excludes the item's own URL and shared product images. Known audiences must agree. Unknown audiences are not matched to explicitly gendered references. Children's garments are separated from adult clothing. Distinctive supplied features such as flannel, heavyweight construction, model numbers and team graphics must appear in references. Known apparel sizes must agree. Conflicting known new/used conditions are rejected. Footwear needs compatible explicit sizes. Missing condition remains a limitation for product-card evidence.

The engine computes weighted asking-price quartiles and removes extreme observations. The expected estimate applies a configurable negotiation allowance, initially 15%, to the median. The lower scenario uses a further 20 percentage-point discount on the lower quartile. The upper scenario uses the upper quartile without an extra discount. These allowances are planning assumptions. They are not measured sale discounts.

Provisional confidence is capped at 40/100. Demand and observed selling time stay unknown until transaction evidence exists. Provisional results cannot qualify as high-confidence purchase alerts. Existing configurable scoring weights remain in effect. A real item can receive a low score or a projected loss after expenses.

## Shipping and fees

Visible listing amounts and saved user overrides take precedence. Missing expenses are estimated when the market and garment type support a domestic US planning model. Estimates are calculated at report time and leave the original scraped values intact.

| Cost or marketplace | Implemented basis | Source |
| --- | --- | --- |
| USPS parcel planning | Ground Advantage commercial rates effective October 4, 2026. Category-based total packed-weight assumptions from 0.5 to 4 lb. A supplied total packed weight overrides category assumptions. Sub-pound weights stay in the sub-pound tariff; a full 16 oz moves to the 1 lb tariff. Zone 5 is the central estimate. Zones 1 and 8 bound the shipping range. Oversize and international shipments require additional information. | [USPS Notice 123](https://pe.usps.com/text/dmm300/Notice123.htm) |
| Depop inbound shipping | Actual quoted amount first. If unavailable, an editable Depop platform-label allowance is used: $1.99 below 16 oz packed and $5.99 from 16 through 160 oz. These are planning defaults, not an official fixed tariff. Depop says the final amount is shown at checkout and depends on item and package factors. The exact checkout charge can be lower or higher. The lower/upper planning range allows $0.99–$5.99 below 1 lb and $5.99–$6.49 for heavier supported parcels. | [Depop US shipping guidance](https://depophelp.zendesk.com/hc/en-gb/articles/16523051318033-How-to-ship-on-Depop-US) |
| Depop buyer fee | Maximum published 5% of item price plus $1, excluding tax and shipping. The lower bound is zero. An exact disclosed fee overrides the estimate. | [Depop marketplace fee](https://depophelp.zendesk.com/hc/en-gb/articles/21752555753361-What-is-the-Marketplace-fee) |
| Depop selling | US standard selling commission 0%, processing 3.3% plus $0.45. Boosting is excluded from the default scenario. Processing includes estimated buyer sales tax. Buyer-paid Depop Labels are assumed, with no seller postage deduction or seller shipping discount. | [Depop seller fees](https://depophelp.zendesk.com/hc/en-gb/articles/360001791127-Seller-fees-and-charges) |
| Grailed buying | Standard buyer commission assumed zero. Preserve a visible shipping quote. Missing domestic parcel quotes use the carrier planning model. | [Grailed fees](https://support.grailed.com/hc/en-us/articles/30282580172045-What-are-the-fees) |
| Grailed selling | Standard commission 9% at $120 and above. Below $120, 6% with a $1.99 minimum. US onboarded Stripe processing 3.49% plus $0.49. Buyer-paid Grailed Labels are assumed, with no seller postage deduction. Custom shipping arrangements require an edited fee schedule. | [Grailed commission](https://support.grailed.com/hc/en-us/articles/30282580172045-What-are-the-fees), [processing](https://support.grailed.com/hc/en-us/articles/30299544492301-Does-Grailed-charge-a-payment-processing-fee) |
| eBay selling | Baseline most-category, non-store fee 13.6% and $0.40 per order, or $0.30 for orders of $10 or less. Estimated buyer sales tax is included in the fee base. Special category and seller-specific rates require an edited schedule. | [eBay fees](https://www.ebay.com/help/selling/fees/fees-sellers?id=4822) |
| Craigslist | Local in-person pickup assumed. Inbound postage and platform buyer commission are zero under that scenario. Pickup travel is included in the editable acquisition allowance. | [Craigslist local transactions](https://www.craigslist.org/about/help/safety/scams/avoiding) |

The following initial planning assumptions are editable in Settings.

- Purchase tax allowance is 10% of item price plus estimated shipping. Actual jurisdiction, exemptions and taxability can differ.
- Cleaning and repairs allowance is $2 per item.
- Local pickup travel allowance is $5, added to the acquisition allowance when local pickup is assumed.
- Outbound packaging is $1 in the researched standard selling scenarios.
- Depop and Grailed default to buyer-paid platform labels. The label is paid to the platform by the buyer, so the model includes neither label revenue nor label expense in seller proceeds. Seller-funded discounts, free shipping and custom labels require an edited fee schedule. eBay retains seller-paid postage in its default scenario.

Custom fee schedules retain precedence over automatic default schedules. Assumed cost ranges feed the conservative and optimistic profit scenarios. Confirm exact dimensions, weight, destination and checkout charges before relying on a purchase calculation.

Shipping responsibility follows [Depop US listing guidance](https://depophelp.zendesk.com/hc/en-gb/articles/360032716413-How-to-list-an-item) and [Grailed Labels buyer shipping guidance](https://support.grailed.com/hc/en-us/articles/30298811180941-Shipping-Cost-and-Tax-Facts-for-Buyers). The earlier retail fallback and seller-paid platform-label assumptions overstated costs and were corrected. For a category-estimated 2 lb Depop parcel, the current central acquisition allowance is $5.99. Default Depop/Grailed seller postage falls from $14.85 to $0 because the next buyer pays the platform directly. Exact platform checkout amounts remain unknown until quoted.

## Using the results

Enable market research and estimated expenses in Personal workspace Settings. Open Market Research to inspect the refresh status, quote count and collection errors. Open an opportunity to see asking-price references, expense sources and the range of estimates. Enter an exact cost in Purchase assumptions to override an estimate. Enter Packed weight in ounces including the item, mailer or box, cushioning and any other packaging. Exactly 16 oz is not sub-pound. Category weights include a packaging allowance and remain estimates until weighed. A bundle requires a supplied combined packed weight. Depop tier prices are editable in Settings.

[Recent independent observations](https://sellwhere.app/blog/depop-shipping-prices/) support the planning defaults but also show price-dependent rates and promotions. Depop's official guidance does not guarantee a universal $1.99 rate.

A blank valuation means the current library lacks enough compatible evidence. A blank profit can also mean shipping or another required expense cannot be estimated. This behavior prevents a general brand price from being assigned to an unmatched product.
