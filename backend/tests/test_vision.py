import os

import pytest

from backend.app import services
from backend.app.database import ROOT, Session, records


@pytest.mark.skipif(
    os.getenv("FLIPFINDER_TEST_OLLAMA") != "1",
    reason="Opt in to an installed local vision model",
)
def test_installed_ollama_worker_and_cache(client):
    # Use the disposable synthetic workspace and a generated garment illustration.
    photo = (ROOT / "frontend/public/demo/0.webp").read_bytes()
    key = client.post("/api/images?space=demo", content=photo).json()["key"]
    receipt = client.post(
        "/api/scanner/ebay/import?format=json&space=demo",
        json={
            "title": "Synthetic garment illustration",
            "marketplace": "eBay",
            "external_id": "vision-integration-test",
            "currency": "USD",
            "image_keys": [key],
        },
    ).json()
    assert receipt["created"] == 1
    r = client.get(
        "/api/listings?space=demo&q=Synthetic%20garment%20illustration"
    ).json()["items"][0]
    client.patch("/api/settings?space=demo", json={"inference_timeout": 240})
    for iteration in range(2):
        job = client.post(f"/api/listings/{r['id']}/vision?space=demo").json()
        services.run_ai(job["id"])
        report = client.get(f"/api/listings/{r['id']}?space=demo").json()
        assert report["ai_status"] == "completed", client.get(
            "/api/ai/status?space=demo"
        ).json()["jobs"][0]
        assert report["ai_model"] and report["vision"]["reasoning_summary"]
        assert report["latency_seconds"] > 0
    with Session() as db:
        assert len(records(db, "demo", "vision_cache")) == 1
    print(
        "Local response",
        report["ai_model"],
        "uncached seconds",
        report["latency_seconds"],
    )
