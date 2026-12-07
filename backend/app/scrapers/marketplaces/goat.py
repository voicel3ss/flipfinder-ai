from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "GOAT"
    domains: ClassVar[list[str]] = ["goat.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "listing_id": "external_id",
        "sku": "style_code",
        "shoe_condition": "condition",
        "colorway": "color",
        "listing_price": "asking_price",
    }
