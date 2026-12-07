from datetime import date, datetime, timedelta, timezone

import pytest

from backend.app import services
from backend.app.database import Session, records
from backend.app.marketplaces import IntegrationError, reserve_request
from backend.app.schema import Listing


def test_daily_provider_budget_survives_new_client(client):
    old = client.get("/api/settings").json()
    try:
        client.patch("/api/settings", json={"daily_browse_limit": 1})
        reserve_request("sandbox")
        with pytest.raises(IntegrationError, match="budget"):
            reserve_request("sandbox")
        status = client.get("/api/marketplaces").json()[0]
        assert status["daily_requests_used"] == 1 and status["daily_request_limit"] == 1
    finally:
        client.patch("/api/settings", json=old)


def test_pause_and_auction_refresh(client, monkeypatch):
    from backend.app.catalog import ingest

    monkeypatch.setattr(services.ebay, "credentials", ("mock", "mock"))
    monkeypatch.setattr(services.ebay, "env", "production")
    monkeypatch.setattr(services.ebay, "search", lambda *args, **kwargs: ([], False))
    source = dict(
        marketplace="eBay",
        title="Test auction",
        external_id="auction-a",
        auction=True,
        current_bid=15,
        provenance="eBay Browse production",
        auction_end=datetime.now(timezone.utc) + timedelta(hours=3),
    )
    with Session.begin() as db:
        ingest(db, "personal", [Listing(**source)])
    monkeypatch.setattr(
        services.ebay,
        "detail",
        lambda identifier: Listing(**{**source, "current_bid": 22}),
    )
    client.post("/api/scans/start?recurring=true")
    services.run_scan()
    assert client.get("/api/listings").json()["items"][0]["current_bid"] == "22"
    assert client.post("/api/scans/pause").json()["current_scan"] == "allowed to finish"
    assert not client.get("/api/scans/status").json()["state"]["enabled"]


def test_visual_suggestion_requires_confirmation(client):
    item = client.post(
        "/api/analyze",
        json={
            "title": "Old brown jacket",
            "marketplace": "eBay",
            "asking_price": 25,
            "shipping": 4,
            "cleaning": 0,
            "purchase_tax": 0,
            "buyer_fees": 0,
            "condition": "Good",
            "size": "M",
        },
    ).json()
    sales = [
        {
            "marketplace": "eBay",
            "title": "Carhartt Detroit Jacket",
            "brand": "Carhartt",
            "model": "Detroit Jacket",
            "condition": "Good",
            "size": "M",
            "external_id": str(i),
            "verified": True,
            "sale_date": str(date.today()),
            "sale_price": 100,
        }
        for i in range(8)
    ]
    client.post("/api/import/comparables", json=sales)
    with Session.begin() as db:
        row = records(db, "personal", "listing")[0]
        row.payload = {
            **row.payload,
            "vision": {
                "brand_candidates": [{"brand": "Carhartt", "confidence": 0.81}],
                "possible_model": "Detroit Jacket",
            },
        }
    path = "/api/opportunities/" + str(item["id"])
    guessed = client.get(path).json()
    assert (
        float(guessed["expected"]) == 100
        and "Uncertain product identity" in guessed["risks"]
    )
    assert not guessed["high_confidence"]
    assert client.patch(
        "/api/listings/" + str(item["id"]),
        json={"brand": "Carhartt", "model": "Detroit Jacket"},
    ).json()["high_confidence"]
