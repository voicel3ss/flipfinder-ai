from abc import ABC, abstractmethod
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ..schema import Comparable, Listing
from .parsers import amount, read_rows


class BaseScraper(ABC):
    version = "1.1"
    auctions = False

    @property
    @abstractmethod
    def aliases(self):
        """Map fields in this marketplace's authorized export to catalog fields."""

    def canonical_url(self, value):
        parts = urlsplit(value)
        host = (parts.hostname or "").lower()
        if (
            parts.scheme != "https"
            or parts.port not in (None, 443)
            or parts.username is not None
            or parts.password is not None
            or not any(host == d or host.endswith("." + d) for d in self.domains)
        ):
            raise ValueError(f"Expected a public HTTPS listing URL on {self.name}")
        query = [
            (k, v)
            for k, v in parse_qsl(parts.query)
            if not k.startswith("utm_") and k not in ("fbclid", "gclid")
        ]
        return urlunsplit(("https", host, parts.path, urlencode(query), ""))

    def normalize_listing(self, raw, provenance):
        fields = {**raw}
        if (
            raw.get("country_code")
            and raw.get("market_region")
            and raw["country_code"] != raw["market_region"]
        ):
            raise ValueError("Conflicting marketplace region fields")
        for source, target in self.aliases.items():
            if fields.get(target) in (None, "") and fields.get(source) not in (
                None,
                "",
            ):
                fields[target] = fields[source]
        if (
            fields.get("marketplace")
            and fields["marketplace"].casefold() != self.name.casefold()
        ):
            raise ValueError("Capture belongs to another marketplace")
        model = Comparable if fields.get("sale_price") not in (None, "") else Listing
        item = {
            k: v
            for k, v in fields.items()
            if k in model.model_fields and v not in (None, "")
        }
        item.update(marketplace=self.name, provenance=provenance)
        if not item.get("url") and not item.get("external_id"):
            raise ValueError("A listing URL or marketplace listing ID is required")
        if item.get("url"):
            item["url"] = self.canonical_url(item["url"])
        if item.get("external_id") is not None:
            item["external_id"] = str(item["external_id"])
        if not item.get("currency"):
            raise ValueError("Specify the ISO currency of this offer")
        item["currency"] = item["currency"].upper()
        if not item.get("market_region"):
            if item["currency"] != "USD":
                raise ValueError("Specify market_region for non-US offers")
            item["market_region"] = "US"
        for k in (
            "asking_price",
            "sale_price",
            "current_bid",
            "highest_bid",
            "original_price",
            "buyer_fees",
            "shipping",
            "handling",
            "cleaning",
            "purchase_tax",
            "shipping_revenue",
        ):
            if k in item:
                item[k] = amount(item[k], item["currency"])
        if model is Listing:
            status = str(item.get("availability", "unknown")).casefold().split("/")[-1]
            item["availability"] = {
                "instock": "available",
                "in stock": "available",
                "out of stock": "ended",
                "available": "available",
                "sold": "ended",
                "soldout": "ended",
                "outofstock": "ended",
                "ended": "ended",
                "unavailable": "ended",
            }.get(status, "unknown")
            if item.get("current_bid") is not None or item.get("auction_end"):
                item["auction"] = True
            if item.get("auction") in (True, "true", "True", "1") and not self.auctions:
                raise ValueError("Auction records are unsupported by this adapter")
        elif str(item.get("verified", "")).lower() in (
            "1",
            "true",
            "yes",
            "on",
            "t",
            "y",
        ) and not fields.get("sale_evidence"):
            raise ValueError(
                "Verified sales require sale_evidence and an explicit final sale price"
            )
        if model is Comparable and fields.get("sale_evidence"):
            item["sale_evidence"] = fields["sale_evidence"]
        if isinstance(item.get("image_urls"), str):
            item["image_urls"] = [item["image_urls"]]
        if item.get("condition"):
            condition = item["condition"].split("/")[-1]
            item["condition"] = {
                "NewCondition": "New",
                "UsedCondition": "Used",
                "DamagedCondition": "Damaged",
            }.get(condition, condition)
        return model.model_validate(item)

    def parse(self, content, suffix, provenance, image_loader=None):
        try:
            objects = []
            for row in read_rows(content, suffix, self.name):
                if row.get("image_files"):
                    if image_loader is None:
                        raise ValueError(
                            "Local image filenames require an authorized feed folder"
                        )
                    row["image_keys"] = image_loader(row["image_files"])
                mapped = {**row}
                for source, target in self.aliases.items():
                    if target not in mapped and source in row:
                        mapped[target] = row[source]
                if mapped.get("sale_price") not in (None, "") and any(
                    mapped.get(k) not in (None, "")
                    for k in ("asking_price", "current_bid", "highest_bid")
                ):
                    # Keep the current offer and a separately dated transaction.
                    offer = {
                        k: v
                        for k, v in mapped.items()
                        if k != "sale_price" and self.aliases.get(k) != "sale_price"
                    }
                    objects.append(self.normalize_listing(offer, provenance))
                    if mapped.get("sale_date"):
                        mapped["external_id"] = mapped.get("sale_id") or None
                        if not mapped["external_id"]:
                            raise ValueError(
                                "Supply a sale_id for a transaction attached to an active offer"
                            )
                    else:
                        continue
                objects.append(self.normalize_listing(mapped, provenance))
            return objects
        except (AttributeError, TypeError, RecursionError) as exc:
            raise ValueError(
                "Unexpected product schema. Check the export field types."
            ) from exc

    def get_capabilities(self):
        return {
            "name": self.name,
            "live_search": False,
            "live_details": True,
            "live_availability": False,
            "feed_search": True,
            "sale_import": True,
            "auction_import": self.auctions,
            "parser_version": self.version,
            "fields": self.aliases,
            "live_request_budget": 5,
        }

    async def search_listings(self, query, filters):
        return {
            "supported": False,
            "reason": "Use the scanner to fetch product URLs or an available category source.",
        }
