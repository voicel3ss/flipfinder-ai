import httpx
import pytest

from backend.app.database import Session
from backend.app.scrapers import manager, web

ORIGIN = "https://www.depop.com"
HTML = '<script type="application/ld+json">{"@type":"Product","name":"Denim jacket","productID":"abc","offers":{"price":"24","priceCurrency":"USD","availability":"https://schema.org/InStock","url":"https://www.depop.com/products/example/"}}</script>'


def response(request):
    path = request.url.path
    if path == "/robots.txt":
        return httpx.Response(200, text="User-agent: *\nDisallow: /products/private*")
    if path == "/category/mens/":
        return httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            text='<a href="/products/example/">Jacket</a>',
        )
    return httpx.Response(200, headers={"Content-Type": "text/html"}, text=HTML)


def test_live_category_through_scheduler(client, monkeypatch):
    monkeypatch.setattr(
        web,
        "http_client",
        lambda: httpx.Client(transport=httpx.MockTransport(response)),
    )
    assert client.patch(
        "/api/scanner/depop", json={"source": "web", "enabled": True, "page_budget": 1}
    ).is_success
    assert client.post("/api/scanner/run-all").json()["queued"] == ["Depop"]
    manager.tick()
    report = client.get("/api/listings").json()["items"][0]
    assert (
        report["asking_price"] == "24"
        and report["provenance"] == "Live public page · Depop"
    )
    with Session() as db:
        state = manager.state(db, "personal", "depop")
        assert state["last_success"] and state["next_scan"]


def test_craigslist_rotates_visible_offers_without_detail_requests():
    history = []

    def handle(request):
        history.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *")
        cards = "".join(
            f'<li class="cl-static-search-result"><a href="https://www.craigslist.org/view/d/jacket/{i}"><div class="title">Jacket {i}</div><div class="price">${25 + i}</div></a></li>'
            for i in range(3)
        )
        return httpx.Response(200, text=cards, headers={"Content-Type": "text/html"})

    seen = []
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        count = web.collect(
            "craigslist",
            [],
            2,
            1,
            lambda: True,
            lambda batch, cursor: seen.append((batch[0], cursor)),
            client,
            lambda _: None,
        )
    assert count == 1 and history == ["/robots.txt", "/search/area/sfbay"]
    assert [(obj.title, obj.asking_price, cursor) for obj, cursor in seen] == [
        ("Jacket 1", 26, 2),
        ("Jacket 2", 27, 0),
    ]
    assert all(obj.shipping is None for obj, _ in seen)


def test_source_denial_and_origin():
    with (
        httpx.Client(transport=httpx.MockTransport(response)) as local,
        pytest.raises(web.AccessStop),
    ):
        web.collect(
            "depop",
            [ORIGIN + "/products/private-example/"],
            1,
            0,
            lambda: True,
            lambda *args: None,
            local,
            lambda _: None,
        )
    for url in (
        "http://127.0.0.1/products/x/",
        "https://www.depop.com@localhost/products/x/",
        "https://www.depop.com/products/../login",
        "https://www.depop.com/api/private",
    ):
        with pytest.raises(ValueError):
            web.product_url("depop", url)
    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda req: httpx.Response(429))
        ) as local,
        pytest.raises(web.AccessStop),
    ):
        web.collect(
            "depop", [], 1, 0, lambda: True, lambda *args: None, local, lambda _: None
        )
