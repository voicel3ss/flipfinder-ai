from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "Facebook Marketplace"
    domains: ClassVar[list[str]] = ["facebook.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "listing_id": "external_id",
        "pickup_area": "region",
        "distance": "distance_miles",
        "listing_price": "asking_price",
    }
