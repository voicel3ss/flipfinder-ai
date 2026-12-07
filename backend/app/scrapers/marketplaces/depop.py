from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "Depop"
    domains: ClassVar[list[str]] = ["depop.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "product_id": "external_id",
        "listing_price": "asking_price",
        "originalPrice": "original_price",
        "dateListed": "date_listed",
    }
