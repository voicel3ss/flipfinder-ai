from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "Craigslist"
    domains: ClassVar[list[str]] = ["craigslist.org"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "posting_id": "external_id",
        "area": "region",
        "asking": "asking_price",
        "posted_at": "date_listed",
    }
