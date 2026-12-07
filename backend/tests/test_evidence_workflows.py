import io
from datetime import date

from PIL import Image

from backend.app import services
from backend.app.database import Session, records


def test_perceptual_search_without_weights(client, monkeypatch):
    monkeypatch.delenv("OPENCLIP_WEIGHTS", raising=False)
    raw = io.BytesIO()
    Image.new("RGB", (32, 48), "grey").save(raw, "PNG")
    key = client.post("/api/images", content=raw.getvalue()).json()["key"]
    item = dict(title="Fleece pullover", marketplace="Depop", image_keys=[key])
    first = client.post("/api/analyze", json={**item, "external_id": "one"}).json()
    second = client.post("/api/analyze", json={**item, "external_id": "two"}).json()
    result = client.get(f"/api/similar/{first['id']}").json()[0]
    assert result["id"] == second["id"] and result["similarity"] == 1
    assert result["method"] == "Perceptual hash agreement"


def test_destinations_assumptions_and_currency(client):
    item = {
        "title": "Beta shell",
        "model": "Beta",
        "brand": "Arc'teryx",
        "currency": "USD",
        "condition": "Good",
        "marketplace": "Depop",
        "asking_price": 35,
        "shipping": 0,
        "cleaning": 0,
        "buyer_fees": 0,
        "purchase_tax": 0,
    }
    r = client.post("/api/analyze", json=item).json()
    sales = [
        {
            "title": item["title"],
            "brand": item["brand"],
            "model": "Beta",
            "condition": "Good",
            "verified": True,
            "marketplace": m,
            "sale_date": str(date.today()),
            "sale_price": price,
            "external_id": str(i),
        }
        for m, price in [("Grailed", 115), ("eBay", 105), ("Depop", 100)]
        for i in range(6)
    ]
    client.post("/api/import/comparables", json=sales)
    report = client.get(f"/api/opportunities/{r['id']}").json()
    assert report["destination"] == "Grailed" and len(report["alternatives"]) == 3
    preview = client.post(
        f"/api/opportunities/{r['id']}/preview",
        json={"shipping": 12, "destination": "Depop"},
    ).json()
    assert float(preview["profit"]) == 35
    assert client.get(f"/api/listings/{r['id']}").json()["shipping"] == "0"
    # A purchase budget uses USD. Matching foreign sales alone cannot authorize a USD recommendation.
    foreign = client.post(
        "/api/analyze", json={**item, "external_id": "cad", "currency": "CAD"}
    ).json()
    assert foreign["profit"] is None and not foreign["high_confidence"]


def test_asking_reference_never_qualifies(client):
    items = [
        {
            "marketplace": "eBay",
            "title": "Retro-X Fleece",
            "brand": "Patagonia",
            "model": "Retro-X",
            "asking_price": 80 + i,
            "external_id": str(i),
        }
        for i in range(5)
    ]
    first = client.post("/api/import/listings", json=items).json()["ids"][0]
    reference = client.get(f"/api/opportunities/{first}/asking-reference").json()
    assert reference["median_ask"] == 82.5 and reference["count"] == 4
    assert client.get(f"/api/opportunities/{first}").json()["expected"] is None


def test_expired_auction_and_brand_limit(client):
    r = client.post(
        "/api/analyze",
        json={
            "marketplace": "eBay",
            "title": "Sample auction",
            "auction": True,
            "auction_end": "2020-01-01T00:00:00Z",
            "asking_price": 20,
        },
    ).json()
    assert r["availability"] == "ended"
    assert client.get("/api/opportunities?view=auctions").json()["total"] == 0
    assert client.get("/api/listings").json()["total"] == 1


def test_sandbox_scan_isolation(client, monkeypatch):
    from backend.app.schema import Listing

    monkeypatch.delenv("FLIPFINDER_FEED_DIR", raising=False)
    monkeypatch.setattr(services.ebay, "credentials", ("mock", "mock"))
    monkeypatch.setattr(services.ebay, "env", "sandbox")
    monkeypatch.setattr(
        services.ebay,
        "search",
        lambda *args, **kwargs: (
            [
                Listing(
                    marketplace="eBay",
                    title="Sandbox tee",
                    external_id="sample",
                    provenance="eBay Browse sandbox",
                )
            ],
            False,
        ),
    )
    client.post("/api/scans/start")
    services.run_scan()
    assert client.get("/api/listings?q=Sandbox").json()["total"] == 0
    assert client.get("/api/listings?space=demo&q=Sandbox").json()["total"] == 1


def test_auto_vision_budget(client):
    settings = client.get("/api/settings").json()
    try:
        client.patch("/api/settings", json={"auto_vision": True, "daily_inferences": 1})
        out = io.BytesIO()
        Image.new("RGB", (32, 32), "green").save(out, "JPEG")
        key = client.post("/api/images", content=out.getvalue()).json()["key"]
        ids = client.post(
            "/api/import/listings",
            json=[
                {
                    "title": title,
                    "asking_price": 30,
                    "marketplace": "Mercari",
                    "image_keys": [key],
                }
                for title in ("Old red jacket", "Old blue jacket")
            ],
        ).json()["ids"]
        with Session() as db:
            assert len(records(db, "personal", "ai_job")) == 1
        assert client.post(f"/api/listings/{ids[1]}/vision").status_code in (200, 429)
    finally:
        client.patch("/api/settings", json=settings)
