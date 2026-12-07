from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "Mercari"
    domains: ClassVar[list[str]] = ["mercari.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "item_id": "external_id",
        "buyer_fee": "buyer_fees",
        "shipping_cost": "shipping",
        "item_price": "asking_price",
    }
