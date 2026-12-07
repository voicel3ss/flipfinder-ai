from typing import ClassVar

from ..base import BaseScraper


class Adapter(BaseScraper):
    name = "The RealReal"
    domains: ClassVar[list[str]] = ["therealreal.com"]
    auctions = False
    aliases: ClassVar[dict[str, str]] = {
        "price": "asking_price",
        "item_id": "external_id",
        "designer": "brand",
        "authentication_claim": "source_claim",
        "condition_notes": "description",
    }
