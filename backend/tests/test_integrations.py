import httpx
import pytest
from pydantic import ValidationError

from backend.app.marketplaces import Ebay, IntegrationError
from backend.app.vision import Vision, endpoint


def test_ebay_normalization():
    item = Ebay().normalize(
        dict(
            itemId="id",
            title="Jacket",
            currentBidPrice={"value": "18.50", "currency": "USD"},
            buyingOptions=["AUCTION"],
        )
    )
    assert (
        item.auction
        and item.shipping is None
        and item.asking_price is None
        and str(item.current_bid) == "18.50"
    )


def test_cached_oauth_and_page(monkeypatch):
    monkeypatch.setenv("EBAY_ENV", "sandbox")
    calls = []

    def handler(req):
        calls.append(req)
        if req.url.path.endswith("token"):
            return httpx.Response(
                200, json={"access_token": "test-token", "expires_in": 1800}
            )
        assert req.headers["Authorization"] == "Bearer test-token"
        return httpx.Response(200, json={"itemSummaries": [], "next": "next"})

    adapter = Ebay(httpx.Client(transport=httpx.MockTransport(handler)))
    adapter.credentials = ("sandbox-id", "dummy")
    assert adapter.search(
        "jacket",
        category="123",
        minimum=5,
        maximum=100,
        buying="FIXED_PRICE",
        offset=50,
    ) == ([], True)
    adapter.search("denim")
    assert len(calls) == 3 and calls[0].url.host == "api.sandbox.ebay.com"
    assert "priceCurrency:USD" in calls[1].url.params["filter"]


@pytest.mark.parametrize("status", [401, 403, 429, 503])
def test_provider_failure(status, monkeypatch):
    from backend.app import marketplaces

    monkeypatch.setattr(marketplaces.time, "sleep", lambda t: None)

    def handler(req):
        if req.url.path.endswith("token"):
            return httpx.Response(200, json={"access_token": "mock", "expires_in": 600})
        return httpx.Response(status, headers={"Retry-After": "60"})

    adapter = Ebay(httpx.Client(transport=httpx.MockTransport(handler)))
    adapter.credentials = ("", "")
    with pytest.raises(IntegrationError, match="Missing"):
        adapter.search("tee")
    adapter.credentials = ("id", "dummy")
    with pytest.raises(IntegrationError):
        adapter.search("tee")
    if status == 429:
        with pytest.raises(IntegrationError, match="cooldown"):
            adapter.search("tee")


def test_local_only_schema(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "https://remote.example")
    with pytest.raises(ValueError, match="loopback"):
        endpoint()
    with pytest.raises(ValidationError):
        Vision.model_validate({"authentic": True, "price": 100})
