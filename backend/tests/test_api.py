import io
from datetime import date

from PIL import Image

from backend.app import services

ITEM = {
    "title": "Carhart Detroit Jacket",
    "marketplace": "eBay",
    "currency": "USD",
    "size": "M",
    "condition": "Good",
    "category": "Jackets",
    "asking_price": "35",
    "shipping": "8",
    "cleaning": "4",
    "purchase_tax": "3",
    "buyer_fees": "0",
}


def completed(n=5):
    return [
        {
            "external_id": str(i),
            "title": "Carhartt Detroit Jacket",
            "model": "Detroit Jacket",
            "marketplace": "eBay",
            "currency": "USD",
            "category": "Jackets",
            "size": "M",
            "condition": "Good",
            "sale_price": "100",
            "verified": True,
            "sale_date": str(date.today()),
            "provenance": "Test receipt",
        }
        for i in range(n)
    ]


def test_listing_to_realized_sale(client):
    res = client.post("/api/import/listings", json=[ITEM, ITEM])
    assert res.status_code == 200, res.text
    assert (res.json()["created"], res.json()["duplicates"]) == (1, 1)
    lid = res.json()["ids"][0]
    assert client.get(f"/api/opportunities/{lid}").json()["expected"] is None
    assert (
        client.post("/api/import/comparables", json=completed()).json()["created"] == 5
    )
    assert (
        client.post("/api/import/comparables", json=completed()).json()["duplicates"]
        == 5
    )
    report = client.get(f"/api/opportunities/{lid}").json()
    assert (
        float(report["expected"]) == 100
        and float(report["profit"]) == 32
        and float(report["roi"]) == 64
    )
    assert report["high_confidence"]
    assert client.get("/api/opportunities?view=qualified").json()["total"] == 1
    assert client.get(f"/api/opportunities/{lid}?space=demo").status_code == 404
    buy = {"listing_id": lid, "actual_cost": 50}
    inv = client.post("/api/inventory", json=buy).json()
    assert client.post("/api/inventory", json=buy).status_code == 409
    sale = dict(
        inventory_id=inv["id"],
        marketplace="eBay",
        sale_price=105,
        fees=11,
        shipping_cost=8,
        shipping_revenue=0,
        other_costs=1,
    )
    assert client.post("/api/sales", json=sale).json()["realized_profit"] == "35.00"
    assert client.post("/api/sales", json=sale).status_code == 409
    assert float(client.get("/api/dashboard").json()["realized_profit"]) == 35
    assert client.get("/api/comparables").json()["total"] == 6
    assert "35.00" in client.get("/api/export/sales.csv").text


def test_demo_isolation_and_crud(client):
    assert client.get("/api/opportunities?space=demo").json()["total"] >= 100
    assert client.get("/api/opportunities").json()["total"] == 0
    assert len(client.get("/api/brands").json()) >= 60
    assert len(client.get("/api/marketplaces").json()) == 16
    assert client.get("/api/notifications?space=demo").json() == []
    assert client.post("/api/scans/start?space=demo").status_code == 422
    assert (
        client.post(
            "/api/brands", json={"name": "Personal Brand", "aliases": ["PBTest"]}
        ).status_code
        == 200
    )
    item = client.post("/api/analyze", json={**ITEM, "title": "PBTest jacket"}).json()
    assert item["brand"] == "Personal Brand"
    assert (
        client.patch(f"/api/listings/{item['id']}", json={"saved": True}).status_code
        == 200
    )
    assert client.get("/api/opportunities?view=saved").json()["total"] == 1


def test_atomic_import_validation_csv_and_csrf(client):
    assert (
        client.post(
            "/api/import/listings", json=[ITEM, {**ITEM, "asking_price": -1}]
        ).status_code
        == 422
    )
    assert client.get("/api/listings").json()["total"] == 0
    raw = "marketplace,title,asking_price,shipping\neBay,Imported tee,19,\n"
    assert (
        client.post("/api/import/listings?format=csv", content=raw).json()["created"]
        == 1
    )
    assert client.get("/api/listings").json()["items"][0]["shipping"] is None
    assert (
        client.post("/api/import/comparables?format=csv", content=raw).status_code
        == 422
    )
    assert (
        client.post(
            "/api/analyze", json=ITEM, headers={"origin": "https://outside.example"}
        ).status_code
        == 403
    )
    assert (
        client.post("/api/analyze", json={**ITEM, "url": "file:///private"}).status_code
        == 422
    )
    assert (
        client.get("/api/health", headers={"host": "outside.example"}).status_code
        == 400
    )


def test_duplicate_images_and_recovery(client, monkeypatch):
    def image(size):
        out = io.BytesIO()
        Image.new("RGB", size, "brown").save(out, "PNG")
        return client.post("/api/images", content=out.getvalue()).json()["key"]

    assert client.post("/api/images", content=b"not an image").status_code == 422
    first = client.post(
        "/api/analyze",
        json={**ITEM, "external_id": "a", "image_keys": [image((32, 32))]},
    ).json()
    second = client.post(
        "/api/analyze",
        json={**ITEM, "external_id": "b", "image_keys": [image((48, 48))]},
    ).json()
    assert second["possible_duplicate"] == first["id"]
    job = client.post(f"/api/listings/{first['id']}/vision").json()

    def fail(*args):
        raise ValueError("Model unavailable")

    monkeypatch.setattr(services, "infer", fail)
    services.run_ai(job["id"])
    assert client.get(f"/api/listings/{first['id']}").json()["ai_status"] == "failed"
    retry = client.post(f"/api/listings/{first['id']}/vision").json()
    assert retry["id"] != job["id"]
    assert (
        client.post(f"/api/ai/jobs/{retry['id']}/cancel").json()["status"]
        == "cancelled"
    )


def test_scan_queue_and_feed(client, tmp_path, monkeypatch):
    monkeypatch.setenv("FLIPFINDER_FEED_DIR", str(tmp_path))
    monkeypatch.setattr(services.ebay, "credentials", ("", ""))
    (tmp_path / "items.csv").write_text(
        "marketplace,title,asking_price\nGrailed,Blue denim jacket,35\n"
    )
    assert client.post("/api/scans/start").json()["queued"]
    assert not client.post("/api/scans/start").json()["queued"]
    services.run_scan()
    job = client.get("/api/scans/status").json()["history"][0]
    assert job["status"] == "completed" and job["count"] == 1
    assert client.post("/api/scans/stop").json() == {"enabled": False}


def test_alert_dedup_and_comp_exclusion(client):
    client.post("/api/analyze", json={**ITEM, "asking_price": "25"})
    client.post("/api/import/comparables", json=completed(9))
    client.post("/api/import/comparables", json=completed(9))
    assert len(client.get("/api/notifications").json()) == 1
    row = client.get("/api/comparables").json()["items"][0]
    assert client.patch(
        "/api/comparables/" + str(row["id"]), json={"excluded": True}
    ).json()["excluded"]
