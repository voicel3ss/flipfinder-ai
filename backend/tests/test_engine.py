from datetime import date
from decimal import Decimal as D

from backend.app.engine import evidence, finances, identify
from backend.app.schema import Fee, Settings


def test_profit_example():
    item = dict(
        asking_price="35", shipping="8", purchase_tax="3", buyer_fees="0", cleaning="4"
    )
    f = finances(item, 100, Fee())
    assert (f["acquisition"], f["selling_costs"], f["profit"], f["roi"]) == (
        50,
        18,
        32,
        64,
    )
    assert f["max_purchase"] == 67 and f["max_roi_purchase"] == D("39.66")
    assert f["break_even"] == D("64.45")
    assert finances({**item, "shipping": None}, 100, Fee())["profit"] is None


def test_sale_shipping_and_fees():
    item = dict(asking_price=10, shipping=0, purchase_tax=0, buyer_fees=0, cleaning=0)
    f = finances(
        item,
        100,
        Fee(
            shipping_revenue=10, processing_rate=".02", fixed=1, packaging=1, outbound=5
        ),
    )
    assert f["profit"] == D("79.80")


def test_misspelled_brand():
    assert identify(
        {"title": "Carhart Detroit Jacket"},
        [{"name": "Carhartt", "aliases": ["Carhart"], "families": ["Detroit Jacket"]}],
    ) == ("Carhartt", "Detroit Jacket")


def test_evidence_filters_and_outlier():
    item = dict(
        title="Carhartt Detroit Jacket",
        currency="USD",
        brand="Carhartt",
        model="Detroit Jacket",
        condition="Good",
    )
    sale = {
        **item,
        "marketplace": "eBay",
        "sale_date": date.today().isoformat(),
        "verified": True,
    }
    sales = [{**sale, "sale_price": p} for p in [90, 95, 100, 105, 110, 1000]]
    ev = evidence(
        item,
        sales + [{**sales[0], "currency": "CAD"}, {**sales[0], "excluded": True}],
        Settings(),
    )
    assert ev["comparable_count"] == 5 and ev["expected"] == 100
    assert ev["confidence"] > 70
    assert evidence(item, sales[:2], Settings())["expected"] is None
