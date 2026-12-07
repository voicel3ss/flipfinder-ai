from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "ThredUp"
    domains: ClassVar[list[str]] = ["thredup.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "item_id": "external_id",
        "estimated_retail": "original_price",
        "clearance_price": "asking_price",
    }
