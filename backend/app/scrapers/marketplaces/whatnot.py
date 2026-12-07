from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "Whatnot"
    domains: ClassVar[list[str]] = ["whatnot.com"]
    auctions = True
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "listing_id": "external_id",
        "currentBid": "current_bid",
        "endsAt": "auction_end",
        "numberOfBids": "bid_count",
    }
