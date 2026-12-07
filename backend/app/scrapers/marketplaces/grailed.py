from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "Grailed"
    domains: ClassVar[list[str]] = ["grailed.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "listing_id": "external_id",
        "designer": "brand",
        "item_name": "model",
        "garment_measurements": "measurements",
    }
