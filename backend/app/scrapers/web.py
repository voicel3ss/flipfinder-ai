"""Collect bounded public product pages using fixed marketplace origins."""

import re
import time
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from protego import Protego

from .parsers import read_rows
from .registry import ADAPTERS, POLICIES

PRODUCT_PATHS = {
    "depop": r"/products/[^/]+",
    "ebay": r"/itm/(?:[^/]+/)?[0-9]+",
    "mercari": r"/us/item/[a-zA-Z0-9]+",
    "poshmark": r"/listing/[^/]+",
    "grailed": r"/listings/[^/]+",
    "vinted": r"/items/[^/]+",
    "shopgoodwill": r"/item/[0-9]+",
    "facebook_marketplace": r"/marketplace/item/[0-9]+",
    "offerup": r"/item/detail/[^/]+",
    "thredup": r"/product/(?:[^/]+/)*[0-9]+",
    "stockx": r"/[a-z0-9]+(?:-[a-z0-9]+)+",
    "goat": r"/(?:sneakers|apparel)/[^/]+",
    "therealreal": r"/products/(?:[^/]+/)*[^/]+",
    "etsy": r"/listing/[0-9]+(?:/[^/]+)?",
    "whatnot": r"/listing/[^/]+",
    "craigslist": r"(?:/(?:[^/]+/)*d/[^/]+/[0-9]+\.html|/view/d/[^/]+/[A-Za-z0-9]+)",
}
DISCOVERY = {"depop": "/category/mens/", "craigslist": "/search/area/sfbay?cat=cla"}
USER_AGENT = "FlipFinder/1.0"
MAX_PRODUCTS = 5


class AccessStop(ValueError):
    """The source asked this client to stop."""


def product_url(slug, value):
    site = urlsplit(POLICIES[slug]["site"])
    url = urlsplit(value)
    host = url.hostname or ""
    local_area = slug == "craigslist" and re.fullmatch(
        r"[a-z0-9]+\.craigslist\.org", host
    )
    if (
        url.scheme != "https"
        or (host != site.hostname and not local_area)
        or url.username is not None
        or url.password is not None
        or url.port not in (None, 443)
        or not re.fullmatch(r"/[A-Za-z0-9_./~+-]+", url.path)
        or any(p in (".", "..") for p in url.path.split("/"))
        or not re.fullmatch(PRODUCT_PATHS[slug], url.path.rstrip("/"))
    ):
        raise ValueError("Use a public product URL on this marketplace's listing path")
    return f"https://{host}{url.path}"


def fetch(client, url, robots=False):
    with client.stream("GET", url) as resp:
        if robots and resp.status_code == 404:
            return b""
        if resp.status_code in (401, 403, 429):
            delay = resp.headers.get("Retry-After", "")[:55]
            raise AccessStop(
                f"HTTP {resp.status_code}. Source paused."
                + (f" Retry after {delay}." if delay else "")
            )
        if resp.status_code != 200:
            raise ValueError(
                f"Source returned HTTP {resp.status_code} for {'robots.txt' if robots else 'a public page'}"
            )
        kind = resp.headers.get("content-type", "").split(";")[0].lower()
        if (robots and kind not in ("text/plain", "application/octet-stream")) or (
            not robots and kind not in ("text/html", "application/xhtml+xml")
        ):
            raise ValueError("Unexpected content type from public site")
        buf = bytearray()
        for chunk in resp.iter_bytes(65536):
            buf.extend(chunk)
            if len(buf) > 4 * 1024 * 1024:
                raise ValueError("Public page exceeds 4 MiB")
        return bytes(buf)


def craigslist_offers(soup):
    offers = {}
    for card in soup.select(".cl-static-search-result"):
        link, price, title = (
            card.select_one("a[href]"),
            card.select_one(".price"),
            card.select_one(".title"),
        )
        if not (link and price and title):
            continue
        cost = price.get_text(strip=True)
        if not re.fullmatch(r"\$[0-9,]+(?:\.\d{2})?", cost):
            continue
        try:
            url = product_url("craigslist", link["href"])
        except ValueError:
            continue
        location = card.select_one(".location")
        offers[url] = ADAPTERS["craigslist"].normalize_listing(
            {
                "title": title.get_text(" ", strip=True),
                "url": url,
                "price": cost,
                "currency": "USD",
                "market_region": "US",
                "availability": "available",
                "region": location.get_text(" ", strip=True) if location else None,
            },
            "Live public page Â· Craigslist",
        )
    return list(offers.values())


def collect(slug, urls, budget, cursor, active, consume, client, sleep=time.sleep):
    origin = POLICIES[slug]["site"].rstrip("/")
    policies = {}
    last_request = {}
    requests = 0

    def page(url):
        nonlocal requests
        if not active():
            raise InterruptedError("Scan stopped")
        host = "https://" + urlsplit(url).netloc
        if host not in policies:
            raw = fetch(client, host + "/robots.txt", robots=True)
            policies[host] = Protego.parse(raw.decode("utf-8-sig", errors="replace"))
            last_request[host] = time.monotonic()
        rules = policies[host]
        if not rules.can_fetch(url, "FlipFinder"):
            raise AccessStop("Source robots directives exclude this page.")
        delay = max(2, float(rules.crawl_delay("FlipFinder") or 0))
        if delay > 60:
            raise AccessStop(
                "Source crawl interval exceeds the interactive scan window."
            )
        sleep(max(0, delay - (time.monotonic() - last_request[host])))
        if not active():
            raise InterruptedError("Scan stopped")
        last_request[host] = time.monotonic()
        requests += 1
        return fetch(client, url)

    urls = list(dict.fromkeys(product_url(slug, u) for u in urls))
    if not urls:
        if slug not in DISCOVERY:
            raise ValueError("Enter one or more marketplace product URLs")
        content = page(origin + DISCOVERY[slug])
        soup = BeautifulSoup(content, "html.parser")
        if slug == "craigslist":
            offers = craigslist_offers(soup)
            if not offers:
                raise ValueError(
                    "No priced apparel listings found in the public results"
                )
            urls = [offer.url for offer in offers]
        for link in soup.select("a[href]") if slug != "craigslist" else []:
            try:
                u = product_url(slug, urljoin(origin, link["href"]))
            except ValueError:
                continue
            if u not in urls:
                urls.append(u)
        if not urls:
            raise ValueError("No product links found on the public category page")
    count = min(len(urls), budget, MAX_PRODUCTS)
    for offset in range(count):
        index = (cursor + offset) % len(urls)
        url = urls[index]
        content = page(url)
        rows = read_rows(content, ".html", ADAPTERS[slug].name)
        objects = []
        for row in rows:
            if slug == "craigslist" and not row.get("availability"):
                row["availability"] = "available"
            if row.get("image_urls"):
                row["image_urls"] = [
                    u
                    for u in row["image_urls"]
                    if isinstance(u, str) and u.startswith(("https://", "http://"))
                ][:8]
            if not row.get("url") and len(rows) == 1:
                row["url"] = url
            elif row.get("url"):
                row["url"] = urljoin(url, row["url"])
            objects.append(
                ADAPTERS[slug].normalize_listing(
                    row, f"Live public page Â· {ADAPTERS[slug].name}"
                )
            )
        consume(objects, (index + 1) % len(urls))
    return requests


def http_client():
    return httpx.Client(
        timeout=httpx.Timeout(20, connect=8),
        trust_env=False,
        follow_redirects=False,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain;q=0.9"},
    )
