from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "Vinted"
    domains: ClassVar[list[str]] = ["vinted.com", "vinted.fr", "vinted.co.uk", "vinted.de"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "item_id": "external_id",
        "buyer_protection": "buyer_fees",
        "country_code": "market_region",
        "postage": "shipping",
    }
