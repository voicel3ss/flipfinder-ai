import csv
import io
import json
import re
from decimal import Decimal

from bs4 import BeautifulSoup

MONEY = re.compile(
    r"(?:(USD|CAD|EUR|GBP|AUD)\s*)?([$€£])?\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d{1,2})?"
)
SYMBOLS = {"€": {"EUR"}, "£": {"GBP"}, "$": {"USD", "CAD", "AUD", "NZD", "SGD", "HKD"}}


def amount(value, currency):
    if isinstance(value, dict):
        if value.get("currency", value.get("priceCurrency", currency)) != currency:
            raise ValueError("Amount uses a different currency")
        value = value.get("value", value.get("price"))
    match = MONEY.fullmatch(str(value).strip())
    if (
        not match
        or (match[1] and match[1] != currency)
        or (match[2] and currency not in SYMBOLS[match[2]])
    ):
        raise ValueError("Invalid or mixed-currency price")
    return Decimal(match[3].replace(",", "") + (match[4] or ""))


def product_rows(node):
    if isinstance(node, list):
        for item in node:
            yield from product_rows(item)
    elif isinstance(node, dict):
        types = node.get("@type", [])
        if "Product" in (types if isinstance(types, list) else [types]):
            offers = node.get("offers") or {}
            if isinstance(offers, list):
                if len(offers) != 1:
                    raise ValueError(
                        "Export individual product variants with their own offers"
                    )
                offers = offers[0]
            shipping = offers.get("shippingDetails") or {}
            brand = node.get("brand")
            images = node.get("image") or []
            if not isinstance(images, list):
                images = [images]
            yield {
                "title": node.get("name"),
                "description": node.get("description"),
                "external_id": node.get("productID"),
                "style_code": node.get("sku"),
                "url": offers.get("url") or node.get("url"),
                "brand": brand.get("name") if isinstance(brand, dict) else brand,
                "category": node.get("category"),
                "size": node.get("size"),
                "color": node.get("color"),
                "condition": offers.get("itemCondition") or node.get("itemCondition"),
                "asking_price": offers.get("price"),
                "currency": offers.get("priceCurrency"),
                "shipping": shipping.get("shippingRate")
                if isinstance(shipping, dict)
                else None,
                "availability": offers.get("availability"),
                "image_urls": [
                    i.get("contentUrl", i.get("url")) if isinstance(i, dict) else i
                    for i in images
                ],
            }
        else:
            for key in ("@graph", "itemListElement", "item", "mainEntity"):
                if key in node:
                    yield from product_rows(node[key])


def html_rows(content):
    soup = BeautifulSoup(content, "html.parser")
    heading = " ".join(
        t.get_text(" ", strip=True) for t in soup.select("title,h1")
    ).lower()
    if any(
        s in heading
        for s in (
            "captcha",
            "access denied",
            "sign in",
            "log in",
            "just a moment",
            "verify you are human",
            "forbidden",
        )
    ) or soup.select_one('input[type="password"]'):
        raise ValueError(
            "Access challenge or login page. Supply a permitted product capture."
        )
    rows = []
    for tag in soup.select('script[type="application/ld+json"]'):
        rows.extend(product_rows(json.loads(tag.string or "null", parse_float=Decimal)))
    if rows:
        return rows
    for tag in soup.select('[itemtype$="/Product"]'):
        row = {}
        for key, field in {
            "name": "title",
            "price": "asking_price",
            "priceCurrency": "currency",
            "url": "url",
            "productID": "external_id",
            "sku": "style_code",
            "availability": "availability",
            "description": "description",
            "size": "size",
            "itemCondition": "condition",
        }.items():
            part = tag.select_one(f'[itemprop="{key}"]')
            if part:
                row[field] = (
                    part.get("content")
                    or part.get("href")
                    or part.get_text(" ", strip=True)
                )
        rows.append(row)
    if not rows:
        tags = {
            tag.get("property"): tag.get("content")
            for tag in soup.select("meta[property][content]")
        }
        if tags.get("og:type") in ("product", "og:product") and tags.get(
            "product:price:amount"
        ):
            rows.append(
                {
                    "title": tags.get("og:title"),
                    "url": tags.get("og:url"),
                    "description": tags.get("og:description"),
                    "asking_price": tags["product:price:amount"],
                    "currency": tags.get("product:price:currency"),
                    "availability": tags.get("product:availability"),
                    "image_urls": [tags["og:image"]] if tags.get("og:image") else [],
                }
            )
    if not rows:
        raise ValueError(
            "No supported product markup. Export JSON-LD, semantic Product HTML or a structured feed."
        )
    return rows


def read_rows(content, suffix):
    if len(content) > 4 * 1024 * 1024:
        raise ValueError("Capture exceeds 4 MiB")
    source = content.decode("utf-8-sig")
    if suffix == ".html":
        rows = html_rows(source)
    elif suffix == ".csv":
        rows = list(csv.DictReader(io.StringIO(source)))
    elif suffix == ".json":
        data = json.loads(source, parse_float=Decimal)
        if isinstance(data, dict) and ("@type" in data or "@graph" in data):
            rows = list(product_rows(data))
        else:
            rows = data if isinstance(data, list) else [data]
    else:
        raise ValueError("Choose a UTF-8 HTML, CSV or JSON capture")
    if not 1 <= len(rows) <= 2000 or any(not isinstance(row, dict) for row in rows):
        raise ValueError("Expected 1 to 2,000 product records")
    return rows
