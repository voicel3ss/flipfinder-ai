from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "OfferUp"
    domains: ClassVar[list[str]] = ["offerup.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "item_id": "external_id",
        "pickup_area": "region",
        "distance": "distance_miles",
        "offer_price": "asking_price",
    }
