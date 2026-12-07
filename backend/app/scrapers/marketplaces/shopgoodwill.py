from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "ShopGoodwill"
    domains: ClassVar[list[str]] = ["shopgoodwill.com"]
    auctions = True
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "itemId": "external_id",
        "currentBid": "current_bid",
        "handlingFee": "handling",
        "endTime": "auction_end",
        "shippingCost": "shipping",
    }
