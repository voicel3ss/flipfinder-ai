from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "eBay"
    domains: ClassVar[list[str]] = ["ebay.com"]
    auctions = True
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "itemId": "external_id",
        "buyItNowPrice": "asking_price",
        "currentBidPrice": "current_bid",
        "bidCount": "bid_count",
        "itemEndDate": "auction_end",
    }
