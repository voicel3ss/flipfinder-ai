from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "Etsy"
    domains: ClassVar[list[str]] = ["etsy.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "listing_id": "external_id",
        "production_type": "item_type",
        "listing_price": "asking_price",
        "maker_brand": "brand",
    }
