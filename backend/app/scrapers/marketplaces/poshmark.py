from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "Poshmark"
    domains: ClassVar[list[str]] = ["poshmark.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "post_id": "external_id",
        "listing_price": "asking_price",
        "original_price_amount": "original_price",
        "accepted_sale_price": "sale_price",
    }
