from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "StockX"
    domains: ClassVar[list[str]] = ["stockx.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "listing_id": "external_id",
        "styleId": "style_code",
        "lowestAsk": "asking_price",
        "highestBid": "highest_bid",
        "lastSalePrice": "sale_price",
        "colorway": "color",
    }
