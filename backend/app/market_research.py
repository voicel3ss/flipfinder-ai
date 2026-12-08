"""Observed asking-price evidence and sourced, explicitly estimated expenses."""

import re
import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from protego import Protego
from rapidfuzz.fuzz import token_set_ratio
from sqlalchemy import text

from .database import Session, digest, lookup, now, put, records
from .engine import cents, normalized, quantile
from .schema import Fee
from .scrapers import web

D = Decimal
REVIEWED = "2026-12-08"
USPS = "https://pe.usps.com/text/dmm300/Notice123.htm"
DEPOP_SHIPPING = "https://depophelp.zendesk.com/hc/en-gb/articles/16523051318033-How-to-ship-on-Depop-US"
DEPOP_BUYER = "https://depophelp.zendesk.com/hc/en-gb/articles/21752555753361-What-is-the-Marketplace-fee"
DEPOP_SELLER = "https://depophelp.zendesk.com/hc/en-gb/articles/360001791127-Seller-fees-and-charges"
GRAILED_FEES = (
    "https://support.grailed.com/hc/en-us/articles/30282580172045-What-are-the-fees"
)
GRAILED_PROCESSING = "https://support.grailed.com/hc/en-us/articles/30299544492301-Does-Grailed-charge-a-payment-processing-fee"
CRAIGSLIST = "https://www.craigslist.org/about/help/safety/scams/avoiding"
CATEGORIES = [
    "/category/mens/tops/tshirts/",
    "/category/mens/tops/shirts/",
    "/category/mens/tops/hoodies/",
    "/category/mens/tops/jumpers/",
    "/category/mens/bottoms/jeans/",
    "/category/mens/bottoms/trousers/",
    "/category/mens/bottoms/shorts/",
    "/category/mens/coats-jackets/",
    "/category/mens/footwear/trainers/",
    "/category/mens/footwear/boots/",
    "/category/womens/tops/",
    "/category/womens/dresses/",
    "/category/womens/bottoms/jeans/",
    "/category/womens/bottoms/skirts/",
    "/category/womens/coats-jackets/",
    "/category/womens/footwear/",
    "/category/womens/accessories/bag/",
    "/category/womens/tops/jumpers/",
    "/category/womens/tops/hoodies/",
    "/category/womens/bottoms/shorts/",
]
# Ground Advantage Commercial, effective Oct 4 2026: zone 1, zone 5, zone 8.
POSTAGE = {
    ".5": ("7.33", "8.24", "8.95"),
    ".75": ("7.33", "8.24", "8.95"),
    ".9999375": ("7.33", "8.24", "8.95"),
    "1": ("8.01", "9.29", "11.22"),
    "2": ("8.39", "10.50", "13.42"),
    "3": ("9.04", "12.12", "16.30"),
    "4": ("9.93", "13.89", "19.06"),
}
TYPES = [
    ("boots", ("boots", "boot"), "4"),
    ("sneakers", ("sneakers", "sneaker", "trainers"), "3"),
    ("shoes", ("shoes", "shoe", "loafers", "heels", "sandals"), "3"),
    ("jacket", ("jacket", "coat", "parka", "blazer", "windbreaker"), "3"),
    ("hoodie", ("hoodie", "hoody", "hooded sweatshirt"), "2"),
    ("sweatshirt", ("sweatshirt", "crewneck", "crew neck"), "2"),
    ("sweater", ("sweater", "jumper", "cardigan", "knitwear"), "2"),
    ("jeans", ("jeans", "jean", "denim pants"), "2"),
    ("leggings", ("leggings", "legging", "yoga pants"), "1"),
    ("shorts", ("shorts",), "1"),
    ("trousers", ("trousers", "pants", "chinos", "slacks"), "2"),
    ("dress", ("dress", "gown"), "2"),
    ("skirt", ("skirt", "skort"), "1"),
    ("tshirt", ("t shirt", "tee", "tshirt"), ".5"),
    ("shirt", ("shirt", "button up", "button down", "flannel"), ".75"),
    ("top", ("top", "blouse", "tank", "camisole", "crop"), ".5"),
    ("bag", ("bag", "handbag", "purse", "backpack"), "2"),
    ("hat", ("hat", "cap", "beanie"), ".5"),
]
UNKNOWN_BRANDS = {
    "",
    "other",
    "unknown",
    "vintage",
    "unbranded",
    "no brand",
    "handmade",
}

FAMILY_PATHS = {
    "tshirt": "tops/tshirts",
    "shirt": "tops/shirts",
    "top": "tops",
    "hoodie": "tops/hoodies",
    "sweatshirt": "tops/sweatshirts",
    "sweater": "tops/jumpers",
    "jeans": "bottoms/jeans",
    "trousers": "bottoms/trousers",
    "shorts": "bottoms/shorts",
    "leggings": "bottoms/leggings",
    "jacket": "coats-jackets",
    "dress": "dresses",
    "skirt": "bottoms/skirts",
    "sneakers": "footwear/trainers",
    "boots": "footwear/boots",
    "shoes": "footwear",
    "bag": "accessories/bag",
    "hat": "accessories/hat",
}


def title_brand(item, brands):
    if normalized(item.get("brand")) not in UNKNOWN_BRANDS:
        return item
    text = " " + normalized(item["title"]) + " "
    found = [
        b
        for b in brands
        if len(normalized(b)) >= 3
        and normalized(b) not in UNKNOWN_BRANDS
        and " " + normalized(b) + " " in text
    ]
    return (
        {
            **item,
            "brand": max(found, key=len),
            "identity_source": "Brand explicitly named in seller title",
        }
        if found
        else item
    )


@lru_cache(maxsize=8192)
def garment(title):
    text = (" " + normalized(title) + " ").replace(" dress shirt ", " shirt ")
    return next(
        (
            (name, weight)
            for name, variants, weight in TYPES
            if any(" " + v + " " in text for v in variants)
        ),
        (None, None),
    )


def brand_key(value):
    return normalized(value).removeprefix("the ").replace(" ", "")


def product_family(item):
    primary = garment(item["title"])
    return primary if primary[0] else garment(item.get("description", "")[:400])


def audience(item):
    words = set(
        normalized(item["title"] + " " + item.get("description", "")[:200]).split()
    )
    for name, terms in [
        ("child", {"kids", "child", "children", "toddler", "baby", "boys", "girls"}),
        ("women", {"women", "womens", "ladies", "woman"}),
        ("men", {"men", "mens", "man"}),
    ]:
        if words & terms:
            return name
    return None


def parcel(item, market=None, settings=None):
    _, category_weight = product_family(item)
    explicit = item.get("package_weight_oz")
    bundle = re.search(
        r"\b(bundle|lot|pairs|pieces|collection)\b", normalized(item["title"])
    )
    if explicit is not None:
        ounces = D(str(explicit))
        weight_basis = "Supplied total packed weight, including packaging"
    elif category_weight and not bundle:
        ounces = D(category_weight) * 16
        weight_basis = "Category-estimated total packed weight, including packaging allowance; weigh to confirm"
    else:
        return None
    if ounces <= 0:
        return None
    market = market or item.get("marketplace")
    if market == "Depop" and ounces <= 160:
        amount = (
            D(str(getattr(settings, "depop_light_shipping", "1.99")))
            if ounces < 16
            else D(str(getattr(settings, "depop_standard_shipping", "5.99")))
        )
        return {
            "weight_lb": str(ounces / 16),
            "weight_oz": str(ounces),
            "low": min(amount, D(".99") if ounces < 16 else amount),
            "expected": amount,
            "high": max(amount, D("5.99") if ounces < 16 else D("6.49")),
            "source": DEPOP_SHIPPING,
            "basis": f"{weight_basis}: {ounces} oz. Editable Depop platform-label planning tier ({'under 1 lb' if ounces < 16 else '1–10 lb'}). Not a guaranteed published tariff; item price, promotions, dimensions and checkout can change the charge",
        }
    tier = next((key for key in POSTAGE if D(key) * 16 >= ounces), None)
    if tier is None:
        return None
    return {
        "weight_lb": str(ounces / 16),
        "weight_oz": str(ounces),
        "low": D(POSTAGE[tier][0]),
        "expected": D(POSTAGE[tier][1]),
        "high": D(POSTAGE[tier][2]),
        "source": USPS,
        "basis": f"{weight_basis}: {ounces} oz. USPS commercial Ground Advantage zone 1–8; domestic non-oversize parcel; assumes commercial-label access; checkout may differ",
    }


def costs(item, settings):
    value = {**item}
    assumptions = []
    shipment = parcel(item, settings=settings)
    price = item.get("current_bid") if item.get("auction") else item.get("asking_price")
    price = price if price is not None else item.get("asking_price")

    def estimate(field, amount, basis, source=None, low=None, high=None):
        if value.get(field) is None and amount is not None:
            value[field] = str(cents(amount))
            assumptions.append(
                {
                    "field": field,
                    "amount": value[field],
                    "low": str(cents(low if low is not None else amount)),
                    "high": str(cents(high if high is not None else amount)),
                    "basis": basis,
                    "source": source,
                    "reviewed": REVIEWED,
                }
            )

    if item.get("currency") != "USD" or item.get("market_region", "US") != "US":
        return value, assumptions
    pickup = D(0)
    if item["marketplace"] == "Craigslist":
        estimate(
            "shipping", D(0), "Local pickup assumed, confirm with seller", CRAIGSLIST
        )
        estimate(
            "buyer_fees",
            D(0),
            "Direct local transaction assumed, no platform checkout",
            CRAIGSLIST,
        )
        pickup = settings.estimated_pickup if item.get("shipping") is None else D(0)
    else:
        if shipment and item["marketplace"] in ("Depop", "eBay", "Grailed"):
            estimate(
                "shipping",
                shipment["expected"],
                shipment["basis"] + "; checkout quote may differ",
                shipment["source"],
                shipment["low"],
                shipment["high"],
            )
            if item["marketplace"] == "Depop":
                for assumption in assumptions:
                    if assumption["field"] == "shipping":
                        assumption["guidance_url"] = DEPOP_SHIPPING
        if item["marketplace"] == "Depop" and price is not None:
            maximum = D(str(price)) * D(".05") + 1
            estimate(
                "buyer_fees",
                maximum,
                "Published maximum buyer fee; final fee at checkout",
                DEPOP_BUYER,
                0,
                maximum,
            )
        elif item["marketplace"] in ("eBay", "Grailed"):
            estimate(
                "buyer_fees",
                D(0),
                "Standard US transaction, no separate buyer commission assumed",
                GRAILED_FEES
                if item["marketplace"] == "Grailed"
                else "https://www.ebay.com/help/selling/fees/fees-sellers?id=4822",
            )
    if price is not None and value.get("shipping") is not None:
        tax = (D(str(price)) + D(str(value["shipping"]))) * settings.estimated_tax_rate
        estimate(
            "purchase_tax",
            tax,
            f"Editable {settings.estimated_tax_rate * 100}% planning allowance; destination tax unknown",
            low=0,
            high=tax,
        )
    estimate(
        "cleaning",
        settings.estimated_cleaning + pickup,
        "Editable cleaning/repair allowance"
        + (f" plus USD {pickup} pickup travel allowance" if pickup else ""),
    )
    return value, assumptions


def fee_for(market, item, resale, settings):
    original = settings.fees.get(market, Fee())
    baseline = Fee()
    fields = (
        "minimum_marketplace",
        "fee_tax_rate",
        "marketplace_tax",
        "rate",
        "processing_rate",
        "fixed",
        "outbound",
        "packaging",
        "promotion_rate",
        "other",
        "shipping_revenue",
        "currency",
        "region",
        "enabled",
    )
    if any(getattr(original, k) != getattr(baseline, k) for k in fields):
        return original
    if (
        original.source != "User-editable planning assumption"
        and "Illustrative" not in original.assumptions
    ):
        return original
    shipping = parcel(item, market, settings)
    common = {
        "outbound": shipping["expected"] if shipping else original.outbound,
        "packaging": D(1),
        "fee_tax_rate": settings.estimated_tax_rate,
        "verified_on": date.fromisoformat(REVIEWED),
        "source": "Official US fee schedule; estimated parcel cost",
        "assumptions": "US domestic, unboosted. Tax, parcel weight, route and packaging are estimates.",
    }
    if market == "Depop":
        common["source"] = DEPOP_SELLER
        common["outbound"] = D(0)
        common["assumptions"] = (
            "US domestic, unboosted, buyer-paid Depop label. No seller shipping discount. Packaging remains seller-paid. Acquisition postage uses editable packed-weight Depop planning tiers until checkout."
        )
        return Fee(rate=0, processing_rate=".033", fixed=".45", **common)
    if market == "Grailed":
        common["source"] = GRAILED_FEES
        common["outbound"] = D(0)
        common["assumptions"] = (
            "US onboarded Stripe and buyer-paid Grailed Label assumed. Packaging remains seller-paid. Custom/self-shipped arrangements need an edited fee schedule."
        )
        return Fee(
            rate=".06" if resale < 120 else ".09",
            minimum_marketplace="1.99" if resale < 120 else 0,
            processing_rate=".0349",
            fixed=".49",
            **common,
        )
    if market == "eBay":
        common["source"] = "https://www.ebay.com/help/selling/fees/fees-sellers?id=4822"
        return Fee(
            rate=".136",
            fixed=".30" if resale <= 10 else ".40",
            marketplace_tax=True,
            **common,
        )
    if market == "Craigslist":
        return Fee(
            rate=0,
            fixed=0,
            outbound=0,
            packaging=0,
            verified_on=date.fromisoformat(REVIEWED),
            source="Direct local sale assumption",
            assumptions="Local in-person sale",
        )
    return original


def comparable_weight(item, quote):
    if quote.get("detail_error"):
        return 0
    if quote.get("url") == item.get("url") or set(item.get("image_urls", [])) & set(
        quote.get("image_urls", [])
    ):
        return 0
    if quote.get("physical_item_ref") and quote["physical_item_ref"] == item.get(
        "physical_item_ref"
    ):
        return 0
    if quote.get("currency") != item.get("currency") or quote.get(
        "market_region", "US"
    ) != item.get("market_region", "US"):
        return 0
    if (
        quote.get("availability") != "available"
        or not quote.get("asking_price")
        or D(quote["asking_price"]) <= 0
    ):
        return 0
    if normalized(item.get("brand")) in UNKNOWN_BRANDS or brand_key(
        item.get("brand")
    ) != brand_key(quote.get("brand")):
        return 0
    family, _ = product_family(item)
    if not family or product_family(quote)[0] != family:
        return 0
    a, b = audience(item), audience(quote)
    if "child" in (a, b) and a != b:
        return 0
    if (a or b) and a != b:
        return 0
    for k in ("model", "style_code", "collaboration", "item_type"):
        if item.get(k) and normalized(item[k]) not in normalized(
            quote.get(k) or quote["title"]
        ):
            return 0
    new = {"new", "new with tags", "brand new", "deadstock", "new in box"}
    if (
        item.get("condition")
        and quote.get("condition")
        and (normalized(item["condition"]) in new)
        != (normalized(quote["condition"]) in new)
    ):
        return 0
    if family in ("shoes", "sneakers", "boots") and (
        not item.get("size")
        or normalized(item.get("size")) != normalized(quote.get("size"))
    ):
        return 0
    a_size, b_size = normalized(item.get("size")), normalized(quote.get("size"))
    aliases = {
        "small": "s",
        "medium": "m",
        "large": "l",
        "extra large": "xl",
        "2xl": "xxl",
        "xx large": "xxl",
    }
    a_size, b_size = aliases.get(a_size, a_size), aliases.get(b_size, b_size)
    if (
        a_size
        and b_size
        and a_size not in ("other", "one size")
        and b_size not in ("other", "one size")
        and a_size != b_size
    ):
        return 0
    target_text = (
        " " + normalized(item["title"] + " " + item.get("description", "")[:120]) + " "
    )
    quote_text = (
        " "
        + normalized(quote["title"] + " " + quote.get("description", "")[:400])
        + " "
    )
    features = (
        "wristlet",
        "wallet",
        "clutch",
        "backpack",
        "tote",
        "flannel",
        "henley",
        "polo",
        "v neck",
        "heavyweight",
        "blank",
        "graphic",
        "501",
        "502",
        "505",
        "511",
        "j97",
        "j01",
        "air max",
        "sb dunk",
        "warriors",
        "lakers",
        "bulls",
        "celtics",
        "raiders",
        "49ers",
        "apex bionic",
        "denali",
        "nuptse",
        "retro x",
        "detroit",
        "sportswear club",
    )
    if any(
        " " + feature + " " in target_text and " " + feature + " " not in quote_text
        for feature in features
    ):
        return 0
    observed = quote.get("observed") or quote.get("last_checked")
    if not observed or datetime.now(UTC) - datetime.fromisoformat(observed) > timedelta(
        days=30
    ):
        return 0
    return (
        0.55
        + 0.25
        * token_set_ratio(normalized(item["title"]), normalized(quote["title"]))
        / 100
        + 0.1 * (item.get("size") == quote.get("size"))
    )


def asking_evidence(item, quotes, settings):
    matched = []
    seen = set()
    for q in quotes:
        quality = comparable_weight(item, q)
        if not quality or q.get("url") in seen:
            continue
        seen.add(q.get("url"))
        matched.append(
            ({**q, "sale_price": q["asking_price"], "verified": False}, quality)
        )
    if len(matched) < 3:
        return None
    mid = quantile(matched, 0.5)
    matched = [
        (q, w) for q, w in matched if mid / D(3) <= D(q["sale_price"]) <= mid * 3
    ]
    if len(matched) < 3:
        return None
    mid = quantile(matched, 0.5)
    discount = 1 - settings.asking_discount
    return {
        "expected": cents(mid * discount),
        "conservative": cents(
            quantile(matched, 0.25) * max(D(".50"), discount - D(".20"))
        ),
        "optimistic": cents(quantile(matched, 0.75)),
        "market_asking_median": mid,
        "market_reference_count": len(matched),
        "market_references": [
            {k: v for k, v in q.items() if k != "sale_price"} for q, _ in matched
        ],
        "confidence": min(40, 20 + len(matched) * 2),
        "comparable_count": 0,
        "verified_count": 0,
        "recent_sales": 0,
        "observed_days": None,
        "demand": "Unknown",
        "demand_window": settings.demand_days,
        "comparables": [],
        "valuation_basis": "Active asking prices",
        "method": f"Asking-price median with editable {settings.asking_discount * 100}% negotiation allowance. Sales and time-to-sale are unverified.",
    }


def scenario(item, assumptions, fee, bound):
    value = {**item}
    for assumption in assumptions:
        value[assumption["field"]] = assumption[bound]
    shipment = parcel(item, "eBay")
    if shipment and fee.outbound > 0 and fee.source.startswith("https://"):
        fee = fee.model_copy(update={"outbound": shipment[bound]})
    return value, fee


def parse_cards(content, page_url):
    soup = BeautifulSoup(content, "html.parser")
    output = []
    seen = set()
    for card in soup.select("[data-product-card]"):
        link = card.select_one('a[href^="/products/"]')
        image = card.select_one("img[alt]")
        prices = card.select_one("[data-product-card-price]")
        details = card.select("[data-product-card-details] p")
        if not link or not image or not prices or not details:
            continue
        amounts = re.findall(
            r"\$([\d,]+(?:\.\d{2})?)",
            (prices.select_one('[class*="priceValue"]') or prices).get_text(
                " ", strip=True
            ),
        )
        if not amounts:
            continue
        url = web.product_url("depop", urljoin(page_url, link["href"]))
        if url in seen:
            continue
        seen.add(url)
        output.append(
            {
                "marketplace": "Depop",
                "url": url,
                "title": image.get("alt"),
                "brand": details[0].get_text(" ", strip=True),
                "size": details[-1].get_text(" ", strip=True)
                if len(details) > 1
                else None,
                "asking_price": str(D(amounts[0].replace(",", ""))),
                "currency": "USD",
                "market_region": "US",
                "availability": "available",
                "image_urls": [image["src"]]
                if image.get("src", "").startswith("https://")
                else [],
                "observed": now(),
                "provenance": "Public Depop market research",
                "basis": "Active asking price",
                "source_page": page_url,
            }
        )
    if not output:
        raise ValueError("No product cards with dollar prices found")
    return output


def enrich_market():
    from .catalog import prefs

    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        settings = prefs(db, "personal")
        if not settings.market_research:
            return
        day = datetime.now(UTC).date().isoformat()
        old = lookup(db, "personal", "market_state", "details")
        if old and old.payload.get("next_run", "") > now():
            return
        used = (
            old.payload.get("used", 0) if old and old.payload.get("day") == day else 0
        )
        if used >= settings.market_detail_budget:
            return
        quotes = records(db, "personal", "market_quote")
        products = records(db, "personal", "listing")
        brands = {q.payload.get("brand") for q in quotes if q.payload.get("brand")}
        selected = {}
        for product in sorted(
            products, key=lambda r: D(r.payload.get("asking_price") or "1000000")
        ):
            item = title_brand(product.payload, brands)
            family = product_family(item)[0]
            if not family or not item.get("brand"):
                continue
            probe = {
                **item,
                "title": f"{item['brand']} {audience(item) or ''} {family}",
                "description": "",
                "model": None,
                "style_code": None,
                "collaboration": None,
                "item_type": None,
            }
            candidates = [q for q in quotes if comparable_weight(probe, q.payload)]
            candidates.sort(
                key=lambda q: token_set_ratio(
                    normalized(item["title"]), normalized(q.payload["title"])
                ),
                reverse=True,
            )
            for quote in candidates[:5]:
                if not quote.payload.get("details_checked"):
                    selected[quote.key] = quote.payload["url"]
        pending = list(selected.items())[: settings.market_detail_budget - used]
        if not pending:
            return
        lease = (datetime.now(UTC) + timedelta(minutes=20)).isoformat()
        put(
            db,
            "personal",
            "market_state",
            "details",
            {
                "status": "running",
                "day": day,
                "used": used,
                "pending": len(pending),
                "next_run": lease,
            },
        )
    errors = []
    with web.http_client() as client:
        for key, url in pending:
            time.sleep(2)
            data = None
            try:
                safe = web.product_url("depop", url)
                from .scrapers.parsers import read_rows

                data = web.listing_objects(
                    "depop", safe, read_rows(web.fetch(client, safe), ".html", "Depop")
                )[0].model_dump(mode="json")
            except (ValueError, httpx.HTTPError) as exc:
                errors.append(str(exc)[:140])
            used += 1
            with Session.begin() as db:
                row = lookup(db, "personal", "market_quote", key)
                if row:
                    patch = {
                        k: v for k, v in (data or {}).items() if v not in (None, "", [])
                    }
                    row.payload = {
                        **row.payload,
                        **patch,
                        "details_checked": now(),
                        "detail_error": errors[-1] if not data else None,
                    }
                put(
                    db,
                    "personal",
                    "market_state",
                    "details",
                    {
                        "status": "running",
                        "day": day,
                        "used": used,
                        "pending": len(pending),
                        "errors": errors[-5:],
                        "next_run": lease,
                    },
                )
            if (
                not data
                and errors
                and (
                    "403" in errors[-1]
                    or "429" in errors[-1]
                    or "challenge" in errors[-1]
                )
            ):
                break
    with Session.begin() as db:
        put(
            db,
            "personal",
            "market_state",
            "details",
            {
                "status": "completed with errors" if errors else "completed",
                "day": day,
                "used": used,
                "errors": errors[-5:],
                "finished": now(),
                "next_run": (datetime.now(UTC) + timedelta(hours=6)).isoformat()
                if errors
                else now(),
            },
        )


def refresh_market():
    from .catalog import prefs

    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        if not prefs(db, "personal").market_research:
            return
        state = lookup(db, "personal", "market_state", "refresh")
        if state and state.payload.get("next_run", "") > now():
            return
        brands = {}
        groups = {}
        known_brands = {
            r.payload.get("brand")
            for r in records(db, "personal", "market_quote")
            if r.payload.get("brand")
        }
        known_brands.update(r.payload["name"] for r in records(db, "personal", "brand"))
        for row in records(db, "personal", "listing"):
            product = title_brand(row.payload, known_brands)
            brand = product.get("brand")
            if normalized(brand) not in UNKNOWN_BRANDS and brand:
                key = normalized(brand.replace("'", "").replace("’", "")).replace(
                    " ", "-"
                )
                if key == "north-face":
                    key = "the-north-face"
                if re.fullmatch(r"[a-z0-9-]+", key):
                    brands[key] = brands.get(key, 0) + 1
                    family = product_family(product)[0]
                    if family in FAMILY_PATHS and audience(product) != "child":
                        genders = (
                            ["womens"]
                            if audience(product) == "women"
                            else ["mens"]
                            if audience(product) == "men"
                            else ["mens", "womens"]
                        )
                        for gender in genders:
                            path = f"/brands/{key}/c/{gender}/{FAMILY_PATHS[family]}/"
                            groups[path] = groups.get(path, 0) + 1
        paths = (
            sorted(groups, key=groups.get, reverse=True)[:80]
            + CATEGORIES
            + [
                f"/brands/{b}/"
                for b in sorted(brands, key=brands.get, reverse=True)[:30]
            ]
        )
        put(
            db,
            "personal",
            "market_state",
            "refresh",
            {
                "status": "running",
                "started": now(),
                "collected": 0,
                "next_run": (datetime.now(UTC) + timedelta(hours=6)).isoformat(),
                "errors": [],
            },
        )
    count = 0
    errors = []
    started = now()
    timer = time.monotonic()
    denials = 0
    origin = "https://www.depop.com"
    try:
        with web.http_client() as client:
            robots = Protego.parse(
                web.fetch(client, origin + "/robots.txt", True).decode(
                    "utf8", errors="replace"
                )
            )
            for path in paths:
                if time.monotonic() - timer > 720:
                    errors.append(
                        "Refresh time limit reached. Saved quotes are retained."
                    )
                    break
                url = origin + path
                if not robots.can_fetch(url, "FlipFinder"):
                    continue
                time.sleep(max(2, float(robots.crawl_delay("FlipFinder") or 0)))
                try:
                    quotes = parse_cards(web.fetch(client, url), url)
                except web.AccessStop as exc:
                    errors.append(f"{path}: {exc!s}")
                    denials += 1
                    if "403" not in str(exc) or denials >= 3:
                        break
                    continue
                except (ValueError, httpx.HTTPError) as exc:
                    errors.append(f"{path}: {type(exc).__name__}")
                    continue
                denials = 0
                with Session.begin() as db:
                    for quote in quotes:
                        key = digest(quote["marketplace"], quote["url"])
                        existing = lookup(db, "personal", "market_quote", key)
                        put(
                            db,
                            "personal",
                            "market_quote",
                            key,
                            {**(existing.payload if existing else {}), **quote},
                        )
                    count += len(quotes)
                    put(
                        db,
                        "personal",
                        "market_state",
                        "refresh",
                        {
                            "status": "running",
                            "started": started,
                            "collected": count,
                            "errors": errors[-5:],
                            "next_run": (
                                datetime.now(UTC) + timedelta(hours=6)
                            ).isoformat(),
                        },
                    )
    except (ValueError, httpx.HTTPError) as exc:
        errors.append(str(exc)[:180])
    with Session.begin() as db:
        put(
            db,
            "personal",
            "market_state",
            "refresh",
            {
                "status": "completed" if not errors else "completed with errors",
                "started": started,
                "finished": now(),
                "collected": count,
                "errors": errors[-8:],
                "next_run": (datetime.now(UTC) + timedelta(hours=6)).isoformat(),
            },
        )
