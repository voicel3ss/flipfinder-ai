from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from backend.app.database import now
from backend.app.engine import evaluate, finances
from backend.app.market_research import (
    asking_evidence,
    comparable_weight,
    costs,
    fee_for,
    parcel,
    parse_cards,
    scenario,
)
from backend.app.schema import Fee, Settings


def item(**changes):
    return {
        "title": "Nike men's cotton hoodie",
        "brand": "Nike",
        "marketplace": "Craigslist",
        "currency": "USD",
        "market_region": "US",
        "condition": "Good",
        "size": "M",
        "asking_price": "5",
        "url": "https://www.craigslist.org/view/d/jacket/one",
        "description": "",
        "discovered": now(),
        "availability": "available",
        "saved": False,
        "dismissed": False,
        "purchased": False,
        **changes,
    }


def quotes():
    return [
        item(
            marketplace="Depop",
            url=f"https://www.depop.com/products/quote-{i}/",
            asking_price=str(70 + i * 5),
            observed=now(),
        )
        for i in range(5)
    ]


def test_estimated_costs_are_explicit_and_quotes_have_precedence():
    settings = Settings(market_research=True)
    value, assumptions = costs(item(), settings)
    assert value["shipping"] == "0.00" and value["cleaning"] == "7.00"
    assert len(assumptions) == 4 and all(a["basis"] for a in assumptions)
    value, assumptions = costs(
        item(
            marketplace="Depop",
            shipping="4.50",
            purchase_tax="0",
            cleaning="0",
            buyer_fees="0",
        ),
        settings,
    )
    assert value["shipping"] == "4.50" and assumptions == []
    value, assumptions = costs(item(marketplace="Depop"), settings)
    assert value["shipping"] == "5.99"
    assert value["buyer_fees"] == "1.25"
    assert next(a for a in assumptions if a["field"] == "shipping")["high"] == "6.49"


def test_public_market_evidence_never_becomes_verified_sales():
    settings = Settings(market_research=True)
    result = evaluate(item(), [], settings, market_quotes=quotes())
    assert (
        result["expected"] == D("68.00")
        and result["profit"] is not None
        and result["roi"] is not None
    )
    assert (
        result["verified_count"] == 0
        and result["recent_sales"] == 0
        and result["demand"] == "Unknown"
    )
    assert (
        "Asking-price median" in result["method"]
        and result["valuation_basis"] == "Active asking prices"
        and not result["high_confidence"]
    )
    assert (
        result["conservative_profit"] <= result["profit"] <= result["optimistic_profit"]
    )
    assert result["cost_assumptions"] and result["market_reference_count"] == 5


@pytest.mark.parametrize(
    "change",
    [
        {"url": item()["url"]},
        {"brand": "Adidas"},
        {"title": "Nike women's cotton hoodie"},
        {"title": "Nike men's cotton shorts"},
        {"currency": "CAD"},
        {"market_region": "FR"},
        {
            "observed": (date.today() - timedelta(days=60)).isoformat()
            + "T00:00:00+00:00"
        },
        {"condition": "New"},
        {"size": "XL"},
    ],
)
def test_reject_incompatible_market_quotes(change):
    quote = {**quotes()[0], **change}
    assert comparable_weight(item(), quote) == 0


def test_insufficient_references_and_footwear_sizes():
    settings = Settings()
    assert asking_evidence(item(), quotes()[:2], settings) is None
    shoe = item(title="Nike men's sneakers", size="10")
    assert (
        comparable_weight(shoe, quotes()[0] | {"title": shoe["title"], "size": "11"})
        == 0
    )


def test_distinctive_features_and_children_are_kept_separate():
    quote = quotes()[0]
    assert (
        comparable_weight(item(title="Nike men's heavyweight blank hoodie"), quote) == 0
    )
    assert (
        comparable_weight(
            item(title="Nike grey hoodie"), quote | {"title": "Nike boys grey hoodie"}
        )
        == 0
    )
    assert comparable_weight(item(title="Nike grey hoodie"), quote) == 0
    assert (
        comparable_weight(
            item(title="Nike men flannel shirt"), quote | {"title": "Nike men shirt"}
        )
        == 0
    )
    wristlet = item(title="Coach wristlet mini bag", brand="Coach")
    bag = quote | {"title": "Coach women's tote bag", "brand": "Coach"}
    assert comparable_weight(wristlet, bag) == 0


def test_current_fee_schedules_minimums_and_custom_override():
    settings = Settings(market_research=True)
    depop = fee_for("Depop", item(), D(100), settings)
    assert (
        depop.rate == 0
        and depop.processing_rate == D(".033")
        and depop.fixed == D(".45")
    )
    grailed = fee_for("Grailed", item(), D(20), settings)
    assert grailed.rate == D(".06") and grailed.minimum_marketplace == D("1.99")
    complete = item(shipping=0, purchase_tax=0, buyer_fees=0, cleaning=0)
    out = finances(complete, 20, grailed)
    assert out["fee_breakdown"]["marketplace"] == D("1.99")
    assert out["fee_breakdown"]["processing"] == D(".77")
    custom = Fee(rate=".20", enabled=False)
    settings.fees = {"Depop": custom}
    assert fee_for("Depop", item(), D(100), settings) == custom


def test_card_current_price_and_source():
    page = b'<div data-product-card><a href="/products/example/"><img alt="Nike men hoodie" src="https://media-photos.depop.com/item.jpg"></a><div data-product-card-details><p>Nike</p><p>M</p></div><div data-product-card-price><span class="priceValue">$25</span><del>$50</del></div></div>'
    quote = parse_cards(page, "https://www.depop.com/brands/nike/")[0]
    assert quote["asking_price"] == "25" and quote["brand"] == "Nike"
    assert quote["basis"] == "Active asking price" and quote["source_page"]


def test_market_evidence_reaches_dashboard_without_inventing_sales(client):
    from backend.app.database import Session, put, records

    old = client.get("/api/settings").json()
    try:
        assert client.patch("/api/settings", json={"market_research": True}).is_success
        with Session.begin() as db:
            for i, quote in enumerate(quotes()):
                put(db, "personal", "market_quote", str(i), quote)
        payload = {
            k: v
            for k, v in item().items()
            if k not in ("discovered", "saved", "dismissed", "purchased")
        }
        report = client.post("/api/analyze", json=payload)
        assert report.is_success, report.text
        detail = client.get("/api/listings/" + str(report.json()["id"])).json()
        assert detail["market_reference_count"] == 5 and detail["profit"] is not None
        assert detail["cost_assumptions"] and detail["verified_count"] == 0
        assert (
            client.get("/api/opportunities").json()["items"][0]["valuation_basis"]
            == "Active asking prices"
        )
        with Session() as db:
            assert records(db, "personal", "comparable") == []
    finally:
        client.patch("/api/settings", json=old)


def test_buyer_paid_labels_do_not_become_seller_postage_in_any_scenario():
    settings = Settings(market_research=True)
    for market in ("Depop", "Grailed"):
        value, assumptions = costs(item(marketplace=market), settings)
        fee = fee_for(market, value, D(80), settings)
        assert fee.outbound == 0
        assert value["shipping"] == ("5.99" if market == "Depop" else "10.50")
        for bound in ("low", "high"):
            _, adjusted = scenario(value, assumptions, fee, bound)
            assert adjusted.outbound == 0
        explicit = Fee(outbound="4.75")
        settings.fees = {market: explicit}
        assert fee_for(market, value, D(80), settings).outbound == D("4.75")
        settings.fees = {}


def test_packed_weight_boundary_and_platform_specific_estimates():
    settings = Settings()
    light = item(marketplace="Depop", package_weight_oz="15.99")
    assert parcel(light, settings=settings)["expected"] == D("1.99")
    assert parcel(light | {"package_weight_oz": "16"}, settings=settings)[
        "expected"
    ] == D("5.99")
    assert parcel(light | {"package_weight_oz": "160.01"}, settings=settings) is None
    assert parcel(light | {"title": "Nike bundle", "package_weight_oz": None}) is None
    assert parcel(light | {"title": "Nike bundle"})["expected"] == D("1.99")
    assert parcel(light, "eBay")["expected"] == D("8.24")
    assert parcel(item(marketplace="Depop", title="Pink dress shirt"))["expected"] == D(
        "1.99"
    )
    settings.depop_light_shipping = D(".99")
    assert parcel(light, settings=settings)["expected"] == D(".99")
    assert parcel(item(marketplace="Depop", title="Nike cotton tee"))["expected"] == D(
        "1.99"
    )


def test_weight_override_recalculates_shipping_without_storing_estimates(client):
    from backend.app.database import Record, Session

    previous = client.get("/api/settings").json()
    try:
        client.patch("/api/settings", json={"market_research": True})
        payload = {
            k: v
            for k, v in item(marketplace="Depop", package_weight_oz="15.99").items()
            if k not in ("discovered", "saved", "dismissed", "purchased")
        }
        response = client.post("/api/analyze", json=payload)
        assert response.is_success, response.text
        row_id = response.json()["id"]
        assert response.json()["shipping"] == "1.99"
        changed = client.patch(
            f"/api/listings/{row_id}", json={"package_weight_oz": "16"}
        )
        assert changed.is_success, changed.text
        assert changed.json()["shipping"] == "5.99"
        assert (
            client.patch(
                f"/api/listings/{row_id}", json={"package_weight_oz": "0"}
            ).status_code
            == 422
        )
        with Session() as db:
            assert db.get(Record, row_id).payload.get("shipping") is None
    finally:
        client.patch("/api/settings", json=previous)
