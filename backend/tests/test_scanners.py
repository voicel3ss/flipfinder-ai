import asyncio
import json
from datetime import date
from decimal import Decimal

import pytest

from backend.app.database import Session
from backend.app.schema import Comparable, Listing
from backend.app.scrapers import manager
from backend.app.scrapers.registry import ADAPTERS


@pytest.mark.parametrize("slug", ADAPTERS)
def test_marketplace_fixture_and_permission(slug):
    adapter = ADAPTERS[slug]
    result = manager.fixture(slug)[0]
    assert result["marketplace"] == adapter.name
    assert result["external_id"] and result["provenance"] == "Synthetic parser fixture"
    assert result["asking_price"] is not None or result["current_bid"] is not None
    assert not asyncio.run(adapter.search_listings("jacket", {}))["supported"]
    assert adapter.get_capabilities()["live_details"]
    assert adapter.get_capabilities()["live_request_budget"] > 0


def test_html_strategies_and_block_detection():
    adapter = ADAPTERS["depop"]
    product = {
        "@type": "Product",
        "name": "Jacket",
        "productID": "1",
        "offers": {
            "price": "1,234.50",
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock",
            "shippingDetails": {"shippingRate": {"value": 4, "currency": "USD"}},
            "url": "https://www.depop.com/products/example/?utm_source=x#specs",
        },
    }
    html = (
        '<script type="application/ld+json">'
        + json.dumps({"@graph": [product]})
        + "</script>"
    )
    item = adapter.parse(html.encode(), ".html", "Test")[0]
    assert (
        item.asking_price == Decimal("1234.50")
        and item.shipping == 4
        and item.url.endswith("/example/")
    )
    assert item.availability == "available"
    semantic = b'<article itemtype="https://schema.org/Product"><b itemprop="name">Jacket</b><meta itemprop="productID" content="3"><meta itemprop="priceCurrency" content="USD"><b itemprop="price">$0.99</b></article>'
    assert adapter.parse(semantic, ".html", "Test")[0].asking_price == Decimal(".99")
    for bad in (
        b"<h1>Access denied</h1>" + semantic,
        b"<title>Sign in</title>",
        b"<html>Changed layout</html>",
    ):
        with pytest.raises(ValueError):
            adapter.parse(bad, ".html", "Test")
    for change in (
        {"currency": ""},
        {"url": "https://depop.com.example.org/item"},
        {"price": "EUR 100"},
        {"price": "$3-6"},
    ):
        with pytest.raises(ValueError):
            adapter.normalize_listing(
                {"external_id": "1", "title": "Jacket", "currency": "USD", **change},
                "Test",
            )


def test_market_specific_evidence_and_shipping():
    stock = ADAPTERS["stockx"]
    raw = {
        "title": "Shoe",
        "listing_id": 1,
        "lowestAsk": 95,
        "highestBid": 80,
        "lastSalePrice": 90,
        "currency": "USD",
    }
    ask = stock.parse(json.dumps(raw).encode(), ".json", "Test")[0]
    assert (
        isinstance(ask, Listing) and ask.highest_bid == 80 and ask.current_bid is None
    )
    raw.update(
        sale_date=str(date.today()),
        sale_id="s1",
        verified=True,
        sale_evidence="Settlement export 1",
    )
    offer, sale = stock.parse(json.dumps(raw).encode(), ".json", "Test")
    assert (
        isinstance(offer, Listing)
        and isinstance(sale, Comparable)
        and sale.sale_price == 90
    )
    assert sale.external_id == "s1" and sale.verified
    with pytest.raises(ValueError, match="sale_evidence"):
        stock.normalize_listing({**raw, "sale_price": 90, "sale_evidence": ""}, "Test")
    row = manager.fixture("shopgoodwill")[0]
    assert row["handling"] == "2.50" and row["auction"] and row["current_bid"] == "16"
    assert manager.fixture("vinted")[0]["market_region"] == "FR"


def test_incremental_history_alert_and_candidate_review(client):
    url = "/api/scanner/mercari/import?format=json"
    item = {
        "title": "Sample jacket",
        "item_id": "1",
        "currency": "USD",
        "brand": "Unknown Label",
        "item_price": 50,
        "availability": "available",
    }

    def send(data):
        res = client.post(url, json=[data])
        assert res.status_code == 200, res.text
        return res.json()

    assert send(item)["created"] == 1
    assert send(item)["unchanged"] == 1
    assert send({**item, "item_price": 35})["changed"] == 1
    assert send({**item, "item_price": 35})["unchanged"] == 1
    identifier = client.get("/api/listings").json()["items"][0]["id"]
    history = client.get(f"/api/listings/{identifier}").json()["price_history"]
    assert len(history) == 2 and history[0]["percent"] == "-30.00"
    assert len(client.get("/api/notifications").json()) == 1
    candidate = client.get("/api/scanner/discoveries").json()[0]
    assert client.post(
        f"/api/scanner/discoveries/{candidate['id']}?action=dismiss"
    ).is_success
    assert client.get("/api/scanner/discoveries").json() == []
    assert client.get("/api/scanner/ebay/fixture").is_success
    assert client.get("/api/listings").json()["total"] == 1


def test_feed_budget_recovery_pause_and_failure_isolation(
    client, tmp_path, monkeypatch
):
    monkeypatch.setenv("FLIPFINDER_SCANNER_DIR", str(tmp_path))
    for slug in ("ebay", "depop"):
        folder = tmp_path / slug
        folder.mkdir()
        for index in range(2):
            (folder / f"{index}.csv").write_text(
                f"title,external_id,price,currency,availability\nJacket,{index},42,USD,available\n"
            )
        assert client.patch(
            "/api/scanner/" + slug, json={"enabled": True, "file_budget": 1}
        ).is_success
    assert (
        client.patch("/api/scanner/vinted", json={"enabled": True}).status_code == 422
    )
    assert (
        client.patch("/api/scanner/ebay?space=demo", json={"enabled": True}).status_code
        == 422
    )
    manager.tick()
    assert client.get("/api/listings").json()["total"] == 2
    client.post("/api/scanner/ebay/control?action=paused")
    client.post("/api/scanner/depop/control?action=run")
    manager.tick()
    assert client.get("/api/listings").json()["total"] == 3
    with Session.begin() as db:
        manager.set_state(db, "personal", "ebay", status="running")
        manager.recover(db)
        assert manager.state(db, "personal", "ebay")["status"] == "queued"
    manager.tick()
    assert client.get("/api/listings").json()["total"] == 4
    (tmp_path / "depop" / "bad.html").write_text("<title>Access denied</title>")
    assert client.post("/api/scanner/run-all").is_success
    manager.tick()
    states = {s["slug"]: s for s in client.get("/api/scanner").json()}
    assert states["depop"]["status"] == "paused" and states["ebay"]["status"] == "idle"
    assert (
        states["depop"]["logs"][0]["error"] and states["ebay"]["logs"][0]["files"] == 0
    )


def test_canonical_url_filters_and_unchanged_replay(client):
    base = "/api/scanner/depop/import?format=json"
    offer = {
        "title": "Vintage jacket",
        "url": "https://www.depop.com/products/sample/?utm_campaign=demo",
        "currency": "USD",
        "price": 29,
    }
    assert client.post(base, json=offer).json()["created"] == 1
    assert (
        client.post(
            base,
            json={
                **offer,
                "url": "https://www.depop.com/products/sample/#photos",
                "external_id": "newly-disclosed-id",
            },
        ).json()["unchanged"]
        == 1
    )
    adapter = ADAPTERS["depop"]
    item = adapter.normalize_listing(
        {**offer, "category": "Jackets", "region": "Oakland", "distance_miles": 4},
        "Test",
    )
    cfg = manager.ScanConfig(
        max_price=30, category="Jackets", region="Oakland", distance_miles=5
    )
    assert manager.matches(item, cfg, ["vintage jacket"])
    assert not manager.matches(item, cfg, ["running sneakers"])
    assert not manager.matches(
        item.model_copy(update={"distance_miles": None}), cfg, []
    )


def test_authorized_local_photos_and_crosslist(client, tmp_path, monkeypatch):
    from PIL import Image

    monkeypatch.setenv("FLIPFINDER_SCANNER_DIR", str(tmp_path))
    sample = {
        "title": "Sample stitched denim jacket",
        "description": "Small irregular repair at the right shoulder, three vintage brass buttons and a handwritten label.",
        "external_id": "a",
        "brand": "Sample label",
        "size": "M",
        "condition": "Good",
        "currency": "USD",
        "price": 20,
        "availability": "available",
        "image_files": ["front.png", "back.png"],
    }
    for slug in ("mercari", "grailed"):
        folder = tmp_path / slug
        folder.mkdir()
        for name, color in (("front.png", "red"), ("back.png", "blue")):
            Image.new("RGB", (64, 64), color).save(folder / name)
        (folder / "offers.json").write_text(
            json.dumps({**sample, "price": 20 if slug == "mercari" else 16})
        )
        client.patch("/api/scanner/" + slug, json={"enabled": True})
    manager.tick()
    items = client.get("/api/listings").json()["items"]
    assert len(items) == 2 and len({i["physical_item_ref"] for i in items}) == 1
    sources = client.get("/api/listings/" + str(items[0]["id"])).json()[
        "physical_sources"
    ]
    assert [s["marketplace"] for s in sources] == ["Grailed", "Mercari"]
    with Session.begin() as db, pytest.raises(ValueError):
        manager.local_images(db, tmp_path, ["../sensitive.png"])


def test_scanner_to_value_and_alert(client):
    data = {
        "title": "Carhartt Detroit Jacket",
        "brand": "Carhartt",
        "model": "Detroit Jacket",
        "condition": "Good",
        "size": "M",
        "currency": "USD",
        "availability": "available",
    }
    sales = [
        {
            **data,
            "sale_id": str(i),
            "external_id": str(i),
            "sale_price": 130,
            "sale_date": str(date.today()),
            "verified": True,
            "sale_evidence": f"Synthetic settlement {i}",
        }
        for i in range(8)
    ]
    assert (
        client.post("/api/scanner/grailed/import?format=json", json=sales).json()[
            "sales"
        ]
        == 8
    )
    item = {
        **data,
        "item_id": "test-only",
        "price": 35,
        "shipping": 4,
        "buyer_fees": 1,
        "cleaning": 2,
        "purchase_tax": 3,
    }
    result = client.post("/api/scanner/mercari/import?format=json", json=[item, item])
    assert result.is_success, result.text
    assert result.json()["opportunities"] == 1 and result.json()["unchanged"] == 1
    report = client.get("/api/opportunities?view=qualified").json()["items"][0]
    assert (
        float(report["acquisition"]) == 45
        and float(report["profit"]) == 64
        and report["destination"] == "Grailed"
    )
    assert len(client.get("/api/notifications").json()) == 1
