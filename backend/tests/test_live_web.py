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
        and report["provenance"] == "Live public page " + chr(183) + " Depop"
    )
    with Session() as db:
        state = manager.state(db, "personal", "depop")
        assert state["last_success"] and state["next_scan"]


def test_craigslist_discovers_then_fetches_detail_pages():
    history = []

    def handle(request):
        history.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *")
        if request.url.path.startswith("/view/d/"):
            i = int(request.url.path.rsplit("/", 1)[1])
            detail = (
                '<script type="application/ld+json">'
                + __import__("json").dumps(
                    {
                        "@type": "Product",
                        "name": f"Jacket {i}",
                        "description": "Local jacket",
                        "offers": {"price": 25 + i, "priceCurrency": "USD"},
                    }
                )
                + '</script><section id="postingbody">Full jacket description</section><div class="attrgroup"><div class="attr"><span class="labl">condition:</span><span class="valu">excellent</span></div></div>'
            )
            return httpx.Response(
                200, text=detail, headers={"Content-Type": "text/html"}
            )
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
    assert count == 3 and history == [
        "/robots.txt",
        "/search/area/sfbay",
        "/view/d/jacket/1",
        "/view/d/jacket/2",
    ]
    assert [(obj.title, obj.asking_price, cursor) for obj, cursor in seen] == [
        ("Jacket 1", 26, 2),
        ("Jacket 2", 27, 0),
    ]
    assert all(
        obj.shipping is None
        and obj.condition == "excellent"
        and obj.description == "Full jacket description"
        for obj, _ in seen
    )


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


def test_visible_attributes_enrich_jsonld():
    from backend.app.scrapers.parsers import read_rows

    product = '<script type="application/ld+json">{"@type":"Product","name":"Shirt","productID":"1","offers":{"price":8,"priceCurrency":"USD","itemCondition":"https://schema.org/UsedCondition"}}</script>'
    depop = (
        product
        + '<div data-testid="productPrimaryAttributes"><p>Size S</p><p>Excellent condition</p><a aria-label="Brand: Dockers">Dockers</a></div><div>More from this seller Size XL</div>'
    )
    row = read_rows(depop.encode(), ".html", "Depop")[0]
    assert (row["size"], row["condition"], row["brand"]) == (
        "S",
        "Excellent",
        "Dockers",
    )
    grailed = (
        product
        + '<div class="xyz_shipping"><span>+ $49 Shipping — ASIA to</span><select id="listing_page_shipping_destination"><option selected value="us">United States</option></select></div><p class="abc_metadata">Men’s L • Gently Used</p>'
    )
    row = read_rows(grailed.encode(), ".html", "Grailed")[0]
    assert row["shipping"] == "49" and row["condition"] == "Gently Used"
    foreign = grailed.replace('value="us"', 'value="uk"')
    assert read_rows(foreign.encode(), ".html", "Grailed")[0]["shipping"] is None


def test_craigslist_detail_without_jsonld_keeps_visible_data():
    from backend.app.scrapers.parsers import read_rows

    page = b'<h1><span id="titletextonly">Vintage jacket (M)</span></h1><section id="postingbody">Full description</section><a class="thumb" href="https://images.craigslist.org/example.jpg"></a>'
    row = read_rows(page, ".html", "Craigslist")[0]
    assert row["size"] == "M" and row["description"] == "Full description"
    assert row["image_urls"] == ["https://images.craigslist.org/example.jpg"]
    assert row["asking_price"] is None


def test_scraped_photo_enters_local_vision_input(client, monkeypatch):
    import io

    from PIL import Image

    from backend.app.database import records
    from backend.app.scrapers import manager
    from backend.app.vision import image_path

    image = io.BytesIO()
    Image.new("RGB", (32, 48), "blue").save(image, "JPEG")
    sample = {
        "external_id": "photo-test",
        "title": "Vintage jacket",
        "currency": "USD",
        "price": 24,
        "image_urls": ["https://images.craigslist.org/sample.jpg"],
    }
    assert client.post(
        "/api/scanner/craigslist/import?format=json", json=sample
    ).is_success
    with Session.begin() as db:
        row = records(db, "personal", "listing")[0]
        ident = row.id
        row.payload = {**row.payload, "provenance": "Live public page · Craigslist"}
    constructor = httpx.Client
    monkeypatch.setattr(
        manager.httpx,
        "Client",
        lambda **kwargs: constructor(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200,
                    content=image.getvalue(),
                    headers={"Content-Type": "image/jpeg"},
                )
            )
        ),
    )
    manager.photo_tick()
    manager.photo_tick()
    with Session() as db:
        row = records(db, "personal", "listing")[0]
        assert len(row.payload["image_keys"]) == 1
        assert image_path("personal", row.payload["image_keys"][0]).is_file()
    assert client.post(f"/api/listings/{ident}/vision").is_success


def test_pagination_collects_unique_details_across_result_pages():
    import json

    visited = []

    def handle(request):
        visited.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *")
        if request.url.path == "/category/mens/":
            second = request.url.params.get("page") == "2"
            start = 20 if second else 0
            cards = "".join(
                f'<a href="/products/item-{i}/">Item</a>'
                for i in range(start, start + 25)
            )
            more = '<a rel="next" href="?page=2">Next</a>'
            return httpx.Response(
                200, text=cards + more, headers={"Content-Type": "text/html"}
            )
        data = {
            "@type": "Product",
            "name": "Jacket",
            "productID": request.url.path,
            "offers": {"price": 25, "priceCurrency": "USD"},
        }
        return httpx.Response(
            200,
            text='<script type="application/ld+json">' + json.dumps(data) + "</script>",
            headers={"Content-Type": "text/html"},
        )

    saved = []
    progress = []
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        web.collect(
            "depop",
            [],
            40,
            0,
            lambda: True,
            lambda objects, cursor: saved.extend(objects),
            client,
            lambda _: None,
            progress.append,
        )
    assert len(saved) == 40 and len({item.url for item in saved}) == 40
    assert progress[-1]["result_pages"] == 2 and progress[-1]["parsed_products"] == 40
    assert sum("page=2" in url for url in visited) == 1


def test_bad_product_does_not_discard_following_listing():
    def handle(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *")
        if request.url.path == "/products/broken/":
            return httpx.Response(
                200,
                text="<html>Missing product</html>",
                headers={"Content-Type": "text/html"},
            )
        return response(request)

    saved = []
    stats = []
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        web.collect(
            "depop",
            [ORIGIN + "/products/broken/", ORIGIN + "/products/example/"],
            2,
            0,
            lambda: True,
            lambda objects, cursor: saved.extend(objects),
            client,
            lambda _: None,
            stats.append,
        )
    assert len(saved) == 1 and stats[-1]["failed_products"] == 1
