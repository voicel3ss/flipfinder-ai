"""Evidence-based estimates and deterministic seller economics. No network calls."""

import re
import unicodedata
from datetime import date, datetime, timezone
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from functools import lru_cache
from statistics import median

from rapidfuzz.fuzz import ratio, token_set_ratio

from .schema import Fee

D = Decimal
CENT = D("0.01")


def cents(value):
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


@lru_cache(maxsize=8192)
def normalized(value):
    value = (
        unicodedata.normalize("NFKD", value or "")
        .encode("ascii", "ignore")
        .decode()
        .lower()
    )
    return " ".join(re.findall(r"[a-z0-9]+", value))


def identify(item, brands):
    text = normalized(
        " ".join(
            filter(None, (item.get("brand"), item["title"], item.get("description")))
        )
    )
    candidates = []
    for b in brands:
        for alias in [b["name"], *b.get("aliases", [])]:
            name = normalized(alias)
            if f" {name} " in f" {text} " and (
                name != "on" or normalized(item.get("brand")) == "on"
            ):
                candidates.append((len(name), b))
            elif len(name) >= 6 and any(
                ratio(name, word) >= 91 for word in text.split()
            ):
                candidates.append((len(name) - 2, b))
    if not candidates:
        return item.get("brand"), item.get("model")
    brand = max(candidates, key=lambda c: c[0])[1]
    family = next(
        (name for name in brand.get("families", []) if normalized(name) in text), None
    )
    return brand["name"], item.get("model") or family


def finances(item, resale, fee: Fee, min_roi=50):
    tax_multiplier = 1 + fee.fee_tax_rate
    marketplace_rate = fee.rate * (tax_multiplier if fee.marketplace_tax else 1)
    processing_rate = fee.processing_rate * tax_multiplier
    rate = marketplace_rate + processing_rate + fee.promotion_rate
    fixed = fee.fixed + fee.outbound + fee.packaging + fee.other
    base_fixed = fixed
    full_rate = rate
    gross = D(resale) + fee.shipping_revenue
    if gross * marketplace_rate < fee.minimum_marketplace:
        rate -= marketplace_rate
        fixed += fee.minimum_marketplace
    fees = cents(gross * rate + fixed)
    proceeds = cents(gross - fees)
    price = (
        item.get("current_bid")
        if item.get("auction") and item.get("current_bid") is not None
        else item.get("asking_price")
    )
    fields = ["shipping", "purchase_tax", "buyer_fees", "cleaning"]
    if item.get("handling") is not None or item.get("marketplace") == "ShopGoodwill":
        fields.append("handling")
    missing = [key for key in fields if item.get(key) is None]
    result = {
        "net_proceeds": proceeds,
        "selling_costs": fees,
        "fee_breakdown": {
            "marketplace": max(
                cents(gross * marketplace_rate), fee.minimum_marketplace
            ),
            "processing": cents(gross * processing_rate),
            "promotional": cents(gross * fee.promotion_rate),
            "flat": fee.fixed,
            "packaging": fee.packaging,
            "other": fee.other,
            "outbound": fee.outbound,
            "shipping_revenue": fee.shipping_revenue,
        },
        "missing_costs": missing,
        "acquisition": None,
        "profit": None,
        "roi": None,
        "break_even": None,
        "max_purchase": None,
        "max_roi_purchase": None,
    }
    if missing:
        return result
    extras = sum(D(str(item[k])) for k in fields)
    result["max_purchase"] = cents(proceeds - extras)
    result["max_roi_purchase"] = (
        proceeds / (1 + D(str(min_roi)) / 100) - extras
    ).quantize(CENT, rounding=ROUND_FLOOR)
    if price is not None:
        cost = D(str(price)) + extras
        profit = cents(proceeds - cost)
        result.update(
            acquisition=cents(cost),
            profit=profit,
            roi=cents(100 * profit / cost) if cost else None,
            break_even=max(
                D(0),
                (
                    max(
                        (cost + base_fixed) / (1 - full_rate),
                        (cost + base_fixed + fee.minimum_marketplace)
                        / (1 - processing_rate - fee.promotion_rate),
                    )
                    - fee.shipping_revenue
                ).quantize(CENT, rounding=ROUND_CEILING),
            ),
        )
    return result


def match(item, sale):
    if (item.get("item_type") or sale.get("item_type")) and normalized(
        item.get("item_type")
    ) != normalized(sale.get("item_type")):
        return 0
    if item.get("market_region", "US") != sale.get("market_region", "US"):
        return 0
    if (
        (
            normalized(item.get("category")) in ("sneakers", "shoes", "footwear")
            or item.get("marketplace") in ("StockX", "GOAT")
        )
        and item.get("condition")
        and sale.get("condition")
    ):
        new = {"new", "new with tags", "new in box", "brand new", "deadstock"}
        if (normalized(item["condition"]) in new) != (
            normalized(sale["condition"]) in new
        ):
            return 0
    if sale.get("excluded") or sale["currency"] != item["currency"]:
        return 0
    for k in ["brand", "model", "style_code", "category", "collaboration"]:
        a, b = normalized(item.get(k)), normalized(sale.get(k))
        if a and b and a != b:
            return 0
    same = lambda key: (
        bool(item.get(key)) and normalized(item[key]) == normalized(sale.get(key))
    )
    title = token_set_ratio(normalized(item["title"]), normalized(sale["title"])) / 100
    similarity = None
    visual_a, visual_b = item.get("visual_embedding"), sale.get("visual_embedding")
    if visual_a and visual_b and visual_a["checkpoint"] == visual_b["checkpoint"]:
        similarity = sum(a * b for a, b in zip(visual_a["vector"], visual_b["vector"]))
    corroborated = (
        similarity is not None
        and similarity >= 0.88
        and same("category")
        and title >= 0.65
    )
    generic = {
        "old",
        "used",
        "vintage",
        "mens",
        "womens",
        "jacket",
        "shirt",
        "shoes",
        "sneakers",
        "pants",
        "jeans",
        "hoodie",
        "size",
        "good",
        "black",
        "blue",
        "brown",
    }
    identifiers = lambda x: (
        set(normalized(x["title"]).split())
        - set(normalized(x.get("brand")).split())
        - generic
    )
    specific = bool(identifiers(item) & identifiers(sale))
    anchored = same("style_code") or (
        same("brand")
        and (same("model") or (specific and title >= 0.88) or corroborated)
    )
    if not anchored:
        return 0
    weight = (
        0.52
        + 0.18 * title
        + 0.12 * same("condition")
        + 0.07 * same("size")
        + 0.05 * same("color")
        + 0.06 * same("material")
    )
    if item.get("condition") and sale.get("condition") and not same("condition"):
        weight *= 0.65
    if similarity is not None:
        weight *= 0.8 + 0.2 * max(0, min(1, similarity))
    return weight


def quantile(weighted, fraction):
    ordered = sorted(weighted, key=lambda x: D(str(x[0]["sale_price"])))
    threshold = sum(w for _, w in ordered) * fraction
    running = 0
    for sale, weight in ordered:
        running += weight
        if running >= threshold:
            return cents(str(sale["sale_price"]))
    return cents(str(ordered[-1][0]["sale_price"]))


def evidence(item, sales, prefs):
    weighted = []
    for sale in sales:
        age = (date.today() - date.fromisoformat(sale["sale_date"])).days
        quality = match(item, sale)
        if quality and 0 <= age <= 365:
            weighted.append(
                (sale, quality * 0.5 ** (age / 150) * (1 if sale["verified"] else 0.4))
            )
    if len(weighted) >= 5:
        prices = [float(s["sale_price"]) for s, _ in weighted]
        mid = median(prices)
        tolerance = max(3.5 * 1.4826 * median(abs(p - mid) for p in prices), mid * 0.18)
        weighted = [
            (s, w)
            for s, w in weighted
            if abs(float(s["sale_price"]) - mid) <= tolerance
        ]
    verified = sum(s["verified"] for s, _ in weighted)
    recent = [
        s
        for s, _ in weighted
        if (date.today() - date.fromisoformat(s["sale_date"])).days <= prefs.demand_days
    ]
    confidence = (
        round(
            100
            * min(1, verified / prefs.min_verified)
            * (sum(w for _, w in weighted) / len(weighted))
        )
        if weighted
        else 0
    )
    hold = [
        (date.fromisoformat(s["sale_date"]) - date.fromisoformat(s["listed_date"])).days
        for s in recent
        if s.get("listed_date")
    ]
    return {
        "comparable_count": len(weighted),
        "verified_count": verified,
        "confidence": confidence,
        "recent_sales": len(recent),
        "demand_window": prefs.demand_days,
        "observed_days": median(hold) if len(hold) >= 3 else None,
        "demand": "Unknown"
        if not weighted
        else "Very high"
        if len(recent) >= 15
        else "High"
        if len(recent) >= 6
        else "Medium"
        if len(recent) >= 3
        else "Low",
        "comparables": [s for s, _ in weighted],
        **{
            k: quantile(weighted, q) if len(weighted) >= 3 and verified else None
            for k, q in [
                ("conservative", 0.25),
                ("expected", 0.5),
                ("optimistic", 0.75),
            ]
        },
    }


def evaluate(item, sales, prefs, spent=0, market_quotes=None):
    cost_assumptions = []
    if prefs.market_research:
        from .market_research import (
            asking_evidence,
            costs,
            fee_for,
            product_family,
            scenario,
        )

        item, cost_assumptions = costs(item, prefs)
    results = []
    matched = [s for s in sales if match(item, s)]
    for market in sorted({s["marketplace"] for s in matched}):
        fee = prefs.fees.get(market, Fee())
        if (
            not fee.enabled
            or fee.currency != item["currency"]
            or fee.region.upper() != item.get("market_region", "US")
        ):
            continue
        ev = evidence(item, [s for s in matched if s["marketplace"] == market], prefs)
        if ev["expected"] is None:
            continue
        if prefs.market_research:
            fee = fee_for(market, item, ev["expected"], prefs)
        conservative_item, conservative_fee = (
            scenario(item, cost_assumptions, fee, "high")
            if prefs.market_research
            else (item, fee)
        )
        optimistic_item, optimistic_fee = (
            scenario(item, cost_assumptions, fee, "low")
            if prefs.market_research
            else (item, fee)
        )
        fin = finances(item, ev["expected"], fee, prefs.min_roi)
        results.append(
            {
                **ev,
                **fin,
                "destination": market,
                "fee_source": fee.source,
                "fee_verified": fee.verified_on,
                "fee_assumptions": fee.assumptions,
                "conservative_profit": finances(
                    conservative_item, ev["conservative"], conservative_fee
                )["profit"],
                "optimistic_profit": finances(
                    optimistic_item, ev["optimistic"], optimistic_fee
                )["profit"],
            }
        )
    if prefs.market_research and not results:
        quotes = market_quotes or []
        for market in sorted({q["marketplace"] for q in quotes}):
            if item.get("destination") and item["destination"] != market:
                continue
            ev = asking_evidence(
                item, [q for q in quotes if q["marketplace"] == market], prefs
            )
            if not ev:
                continue
            fee = fee_for(market, item, ev["expected"], prefs)
            if (
                not fee.enabled
                or fee.currency != item["currency"]
                or fee.region.upper() != item.get("market_region", "US")
            ):
                continue
            conservative_item, conservative_fee = scenario(
                item, cost_assumptions, fee, "high"
            )
            optimistic_item, optimistic_fee = scenario(
                item, cost_assumptions, fee, "low"
            )
            results.append(
                {
                    **ev,
                    **finances(item, ev["expected"], fee, prefs.min_roi),
                    "destination": market,
                    "fee_source": fee.source,
                    "fee_verified": fee.verified_on,
                    "fee_assumptions": fee.assumptions,
                    "conservative_profit": finances(
                        conservative_item, ev["conservative"], conservative_fee
                    )["profit"],
                    "optimistic_profit": finances(
                        optimistic_item, ev["optimistic"], optimistic_fee
                    )["profit"],
                }
            )
    results.sort(
        key=lambda r: (
            r["confidence"] >= prefs.min_confidence
            and r["verified_count"] >= prefs.min_verified,
            r["net_proceeds"],
            r["recent_sales"],
        ),
        reverse=True,
    )
    selected = (
        next((r for r in results if r["destination"] == item.get("destination")), None)
        if item.get("destination")
        else next(iter(results), None)
    )
    report = selected or {
        **evidence(
            item,
            [
                s
                for s in matched
                if not item.get("destination")
                or s["marketplace"] == item["destination"]
            ],
            prefs,
        ),
        "expected": None,
        "conservative": None,
        "optimistic": None,
        "profit": None,
        "conservative_profit": None,
        "optimistic_profit": None,
        "acquisition": None,
        "roi": None,
        "max_purchase": None,
        "max_roi_purchase": None,
        "break_even": None,
        "destination": None,
        "fee_breakdown": {},
    }
    risks = []
    if cost_assumptions:
        risks.append("Estimated acquisition expenses")
    if report.get("valuation_basis") == "Active asking prices":
        risks.append("Provisional estimate from asking prices")
    if not selected or report["verified_count"] < prefs.min_verified:
        risks.append("Insufficient verified comparable sales")
    identified_family = (
        prefs.market_research and item.get("brand") and product_family(item)[0]
    )
    if (
        not item.get("brand")
        or (not item.get("model") and not identified_family)
        or item.get("identity_inferred")
    ):
        risks.append("Uncertain product identity")
    if item.get("low_resolution"):
        risks.append("Low-resolution product photos")
    for key in ["asking_price", "shipping", "buyer_fees", "cleaning", "purchase_tax"]:
        if item.get(key) is None and not (
            key == "asking_price" and item.get("current_bid") is not None
        ):
            risks.append("Unknown " + key.replace("_", " "))
    text = normalized(
        item["title"]
        + " "
        + item.get("description", "")
        + " "
        + (item.get("condition") or "")
    )
    if any(word in text.split() for word in ("replica", "counterfeit", "fake")) or (
        item.get("vision") or {}
    ).get("warning_signs"):
        risks.append("Possible counterfeit")
    if any(word in text.split() for word in ("damaged", "holes", "torn")):
        risks.append("Visible or reported damage")
    if item.get("possible_duplicate"):
        risks.append("Possible duplicate")
    if (
        not item.get("image_keys")
        and not item.get("image_urls")
        and item.get("demo_art") is None
    ):
        risks.append("No product image")
    stamp = datetime.fromisoformat(item.get("date_listed") or item["discovered"])
    age = max(0, (datetime.now(timezone.utc) - stamp).total_seconds() / 86400)
    if age > 30:
        risks.append("Stale listing")
    if (
        report["expected"]
        and item.get("asking_price")
        and D(item["asking_price"]) < report["expected"] * D(".12")
    ):
        risks.append("Unusually low asking price")
    profit, roi = report["profit"], report["roi"]
    factors = [
        min(1, max(0, float(profit or 0) / max(1, float(prefs.min_profit) * 2))),
        min(1, max(0, float(roi or 0) / max(1, prefs.min_roi * 2))),
        {"Very high": 1, "High": 0.85, "Medium": 0.55, "Low": 0.25, "Unknown": 0}[
            report["demand"]
        ],
        report["confidence"] / 100,
        max(0, 1 - 0.3 * len(risks)),
        max(0, 1 - age / 30),
    ]
    breakdown = {
        k: round(v * w, 2)
        for k, v, w in zip(
            ["Profit", "ROI", "Demand", "Evidence", "Condition & risk", "Freshness"],
            factors,
            prefs.weights,
        )
    }
    score = round(sum(breakdown.values()))
    max_price = (
        min(prefs.max_price, D(str(item["brand_max_price"])))
        if item.get("brand_max_price") is not None
        else prefs.max_price
    )
    known = (
        selected
        and profit is not None
        and roi is not None
        and item["currency"] == "USD"
        and item.get("availability") == "available"
        and not item.get("dismissed")
        and not item.get("purchased")
        and report["confidence"] >= prefs.min_confidence
        and report["verified_count"] >= prefs.min_verified
        and not cost_assumptions
        and profit >= prefs.min_profit
        and roi >= prefs.min_roi
        and report["acquisition"]
        <= min(prefs.individual_budget, prefs.daily_budget - D(str(spent)))
        and D(item.get("current_bid") or item.get("asking_price") or 0) <= max_price
        and not any(
            r in risks
            for r in [
                "Possible counterfeit",
                "Visible or reported damage",
                "Possible duplicate",
                "Uncertain product identity",
                "Unusually low asking price",
            ]
        )
        and (
            report["observed_days"] is None
            or report["observed_days"] <= prefs.preferred_days
        )
        and (
            not item.get("auction_end")
            or datetime.fromisoformat(item["auction_end"]) > datetime.now(timezone.utc)
        )
    )
    bid = None
    if (
        report.get("max_roi_purchase") is not None
        and report.get("max_purchase") is not None
        and item["currency"] == "USD"
    ):
        extras = sum(
            D(str(item[k]))
            for k in ["shipping", "purchase_tax", "buyer_fees", "cleaning"]
        )
        bid = max(
            0,
            min(
                report["max_roi_purchase"],
                report["max_purchase"] - prefs.min_profit,
                max_price,
                prefs.daily_budget
                - D(str(spent))
                - extras
                - D(str(item.get("handling") or 0)),
                prefs.individual_budget - extras - D(str(item.get("handling") or 0)),
            ),
        )
    return {
        **item,
        **report,
        "destination": report["destination"],
        "intended_destination": item.get("destination"),
        "score": score,
        "high_confidence": bool(known),
        "cost_assumptions": cost_assumptions,
        "valuation_basis": report.get(
            "valuation_basis",
            "Completed sales" if selected else "Insufficient evidence",
        ),
        "opportunity_status": (
            "High confidence"
            if known
            else "Rejected"
            if item.get("availability") == "ended"
            or item.get("dismissed")
            or (profit is not None and profit <= 0)
            else "Requires manual review"
            if any(
                r in risks
                for r in (
                    "Possible counterfeit",
                    "Uncertain product identity",
                    "Visible or reported damage",
                )
            )
            else "Speculative"
            if report["verified_count"] < prefs.min_verified
            else "Potential"
        ),
        "risks": risks,
        "breakdown": breakdown,
        "recommended_max": bid,
        "alternatives": [
            {
                k: r[k]
                for k in (
                    "destination",
                    "expected",
                    "net_proceeds",
                    "selling_costs",
                    "confidence",
                    "recent_sales",
                )
            }
            for r in results
        ],
        "method": report.get(
            "method",
            "Recency- and match-weighted completed-sale quartiles. Evidence scores are heuristics.",
        ),
    }
