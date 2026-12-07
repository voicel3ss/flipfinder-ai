import csv
import io
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import yaml
from rapidfuzz.fuzz import ratio
from sqlalchemy import delete

from .database import (
    ROOT,
    Base,
    Record,
    PriceObservation,
    Session,
    digest,
    engine,
    lookup,
    now,
    put,
    records,
)
from .engine import identify, normalized
from .schema import MARKETS, Brand, Comparable, Fee, Listing, Settings, Watchlist


def prefs(db, space):
    row = lookup(db, space, "settings", "preferences")
    settings = Settings.model_validate(row.payload) if row else Settings()
    if row and settings.fees and "Craigslist" not in settings.fees:
        settings.fees["Craigslist"] = Fee()
    return settings


def source_key(obj):
    if obj.external_id:
        return digest(obj.marketplace, obj.external_id)
    if obj.url:
        return digest(obj.marketplace, obj.url.split("#")[0])
    common = [
        obj.marketplace,
        normalized(obj.title),
        obj.currency,
        obj.size,
        obj.condition,
    ]
    if isinstance(obj, Comparable):
        return digest(*common, obj.sale_date, str(obj.sale_price.normalize()))
    return digest(
        *common,
        obj.date_listed,
        str(obj.asking_price.normalize()) if obj.asking_price is not None else None,
    )


def observe(db, row, previous, item):
    fields = (
        "asking_price",
        "current_bid",
        "shipping",
        "handling",
        "buyer_fees",
        "availability",
        "currency",
    )
    old = {k: previous.get(k) for k in fields}
    current = {k: item.get(k) for k in fields}
    if previous and old == current:
        return
    price_field = (
        "current_bid"
        if item.get("auction") and current["current_bid"] is not None
        else "asking_price"
    )
    before, after = old[price_field], current[price_field]
    change = None
    if (
        old["currency"] == current["currency"]
        and before
        and after is not None
        and Decimal(before)
    ):
        change = str(
            ((Decimal(after) - Decimal(before)) * 100 / Decimal(before)).quantize(
                Decimal(".01")
            )
        )
    db.add(
        PriceObservation(
            listing_id=row.id,
            observed=item["last_checked"],
            changes={
                "previous": old,
                "current": current,
                "percent": change,
                "source": item["provenance"],
            },
        )
    )


def ingest(db, space, objects, stamp=None, brands=None):
    if brands is None:
        brands = [r.payload for r in records(db, space, "brand")]
    output = []
    for obj in objects:
        kind = "comparable" if isinstance(obj, Comparable) else "listing"
        key = source_key(obj)
        existing = lookup(db, space, kind, key)
        item = obj.model_dump(mode="json")
        for ref in item["image_keys"]:
            if not lookup(db, space, "image", ref):
                raise ValueError("Unknown image reference for this workspace")
        item["brand"], item["model"] = identify(item, brands)
        if existing:
            if kind == "listing":
                # Preserve manual review and processing state across refreshes.
                updated = {
                    **existing.payload,
                    **item,
                    **existing.payload.get("overrides", {}),
                    "last_checked": now(),
                }
                if not updated.get("physical_item_ref") and existing.payload.get(
                    "physical_item_ref"
                ):
                    updated["physical_item_ref"] = existing.payload["physical_item_ref"]
                if not item["image_keys"] and item[
                    "image_urls"
                ] == existing.payload.get("image_urls"):
                    updated["image_keys"] = existing.payload.get("image_keys", [])
                if any(
                    existing.payload.get(k) != updated.get(k)
                    for k in ("image_keys", "title", "description")
                ):
                    updated.update(vision=None, ai_status="pending", ai_model=None)
                    updated.pop("visual_embedding", None)
                updated.pop("scanner_fingerprint", None)
                observe(db, existing, existing.payload, updated)
                existing.payload = updated
            elif item.get("sale_evidence") or item.get("provenance") in (
                "Authorized local export",
                "Manual capture",
                "Demo capture",
            ):
                existing.payload = {
                    **item,
                    "excluded": existing.payload.get("excluded", False),
                }
            output.append((existing, False))
            continue
        if kind == "listing":
            discovered = stamp or now()
            item.update(
                discovered=discovered,
                last_checked=discovered,
                saved=False,
                dismissed=False,
                purchased=False,
                ai_status="unprocessed",
                ai_model=None,
                hidden_gem=not normalized(item.get("brand"))
                in normalized(item["title"])
                or not item.get("brand"),
            )
            if item["image_keys"]:
                item["low_resolution"] = all(
                    min(meta.get("width", 1024), meta.get("height", 1024)) < 224
                    for meta in (
                        lookup(db, space, "image", key).payload
                        for key in item["image_keys"]
                    )
                )
                hashes = [
                    lookup(db, space, "image", k).payload["phash"]
                    for k in item["image_keys"]
                ]
                for old in records(db, space, "listing"):
                    p = old.payload
                    if (
                        item["currency"] != p["currency"]
                        or item.get("size") != p.get("size")
                        or item.get("brand") != p.get("brand")
                        or ratio(normalized(item["title"]), normalized(p["title"])) < 88
                    ):
                        continue
                    if any(
                        (int(a, 16) ^ int(b, 16)).bit_count() <= 4
                        for a in hashes
                        for b in p.get("image_hashes", [])
                    ):
                        same_photos = set(item["image_keys"]) & set(
                            p.get("image_keys", [])
                        )
                        description = normalized(item.get("description", ""))
                        if (
                            p["marketplace"] != item["marketplace"]
                            and len(same_photos) >= 2
                            and item.get("size")
                            and item.get("brand")
                            and item.get("condition") == p.get("condition")
                            and len(description) >= 60
                            and description == normalized(p.get("description", ""))
                        ):
                            group = p.get("physical_item_ref") or digest(
                                "physical", old.key
                            )
                            old.payload = {**p, "physical_item_ref": group}
                            item["physical_item_ref"] = group
                        else:
                            item["possible_duplicate"] = old.id
                        break
                item["image_hashes"] = hashes
        row = put(db, space, kind, key, item)
        if kind == "listing":
            observe(db, row, {}, item)
        output.append((row, True))
    return output


def parse_file(raw, extension, model):
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("Import exceeds 4 MiB")
    text = raw.decode("utf-8-sig")
    if extension.lower() == ".csv":
        rows = [
            {k: v for k, v in row.items() if v not in ("", None)}
            for row in csv.DictReader(io.StringIO(text))
        ]
    elif extension.lower() == ".json":
        rows = json.loads(text)
    else:
        raise ValueError("Choose a CSV or JSON file")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2000:
        raise ValueError("Supply 1 to 2,000 rows")
    return [model.model_validate(row) for row in rows]


PRODUCTS = [
    ("Carhartt", "Detroit Jacket", "Jackets", "Brown", "Detroit work jacket", 146),
    ("New Balance", "990", "Sneakers", "Grey", "990 running sneakers", 126),
    ("Patagonia", "Retro-X", "Fleece", "Cream", "Classic Retro-X fleece", 114),
    ("Levi's", "501", "Denim", "Indigo", "501 straight-leg jeans", 90),
    ("Stüssy", "8 Ball", "Knitwear", "Olive", "8 Ball knit pullover", 120),
    ("Arc'teryx", "Beta", "Jackets", "Blue", "Beta shell jacket", 175),
    ("Nike", "SB Dunk", "Sneakers", "Green", "SB Dunk low sneakers", 138),
    ("Supreme", "Box Logo", "Hoodies", "Rose", "Box Logo hoodie", 132),
    ("Dickies", "874", "Trousers", "Khaki", "874 work pants", 63),
    ("Champion", "Reverse Weave", "Sweatshirts", "Grey", "Reverse Weave crewneck", 72),
    (
        "Comme des Garçons",
        "PLAY Converse",
        "Sneakers",
        "Black",
        "PLAY high-top sneakers",
        112,
    ),
    ("Russell Athletic", "Crewneck", "Sweatshirts", "Navy", "Vintage crewneck", 68),
]


def seed_demo(db):
    anchor = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    for n, (brand, model, category, color, title, base) in enumerate(PRODUCTS):
        for j in range(18 if n != 11 else 2):
            age = 1 + (j * 7 + n) % 84
            sold = anchor.date() - timedelta(days=age)
            obj = Comparable(
                marketplace=["eBay", "Grailed"][j // 10],
                external_id=f"fixture-sale-{n}-{j}",
                title=f"{brand} {title}",
                brand=brand,
                model=model,
                category=category,
                size="M" if category != "Sneakers" else "10",
                condition="Good",
                color=color,
                sale_price=base + (j % 5 - 2) * 4 + (8 if j >= 10 else 0),
                verified=True,
                sale_date=sold,
                listed_date=sold - timedelta(days=10 + j),
                shipping_revenue=0,
                provenance="Synthetic demo sale",
            )
            put(db, "demo", "comparable", source_key(obj), obj.model_dump(mode="json"))
    for i in range(120):
        n = i % len(PRODUCTS)
        brand, model, category, color, title, base = PRODUCTS[n]
        vague = i % 13 == 0
        bundle = i % 37 == 0
        label = (
            "Closet cleanout bundle"
            if bundle
            else f"Old {color.lower()} {category.lower()}"
            if vague
            else f"{'Carhart' if n == 0 and i % 24 == 0 else brand} {title}"
        )
        days = (i * 17 + i // 4) % 14
        stamp = (
            anchor
            - timedelta(days=days, minutes=(i * 19) % 1320)
            + timedelta(minutes=1)
        ).isoformat()
        obj = Listing(
            marketplace=["eBay", "Depop", "Grailed", "Mercari", "Poshmark"][
                (i // 3) % 5
            ],
            external_id=f"fixture-{i}",
            title=label,
            description="Possible replica"
            if i % 31 == 0
            else "Synthetic catalog example.",
            brand=None if bundle else brand,
            model=None if bundle else model,
            category=category,
            color=color,
            condition="Damaged" if i % 23 == 0 else "Good",
            size="10" if category == "Sneakers" else "M",
            asking_price=base + 15 if i % 9 == 0 else 22 + (i * 11) % 44,
            shipping=None if i % 17 == 0 else 5,
            buyer_fees=0,
            purchase_tax=3,
            cleaning=2,
            date_listed=stamp,
            auction=i % 8 == 0,
            auction_end=anchor + timedelta(days=2, hours=i % 12)
            if i % 8 == 0
            else None,
            provenance="Synthetic demo listing",
        )
        row = ingest(db, "demo", [obj], stamp)[0][0]
        row.payload = {**row.payload, "demo_art": n, "possible_duplicate": None}
        if i == 119:
            ingest(db, "demo", [obj], stamp)
    put(db, "system", "state", "seed", {"initialized": True})


def initialize():
    Base.metadata.create_all(engine)
    with Session.begin() as db:
        for space in ("demo", "personal"):
            if lookup(db, space, "settings", "preferences"):
                continue
            fees = yaml.safe_load(
                (ROOT / "config/marketplace_fees.yaml").read_text(encoding="utf8")
            )
            settings = Settings(fees={m: Fee(**fees) for m in MARKETS})
            put(db, space, "settings", "preferences", settings.model_dump(mode="json"))
            for kind, filename, model in [
                ("brand", "brands", Brand),
                ("watchlist", "watchlists", Watchlist),
            ]:
                for raw in yaml.safe_load(
                    (ROOT / f"config/{filename}.yaml").read_text(encoding="utf8")
                ):
                    obj = model.model_validate(raw)
                    put(
                        db,
                        space,
                        kind,
                        normalized(obj.name),
                        obj.model_dump(mode="json"),
                    )
        if not lookup(db, "system", "migration", "scanner-watchlists-v1"):
            aliases = yaml.safe_load(
                (ROOT / "config/search_queries.yaml").read_text(encoding="utf8")
            )
            for space in ("demo", "personal"):
                for raw in aliases:
                    if not lookup(db, space, "watchlist", normalized(raw["name"])):
                        put(
                            db,
                            space,
                            "watchlist",
                            normalized(raw["name"]),
                            Watchlist(**raw).model_dump(mode="json"),
                        )
            put(db, "system", "migration", "scanner-watchlists-v1", {"done": True})
        if not lookup(db, "system", "state", "seed"):
            seed_demo(db)


def delete_demo(db):
    from .vision import image_path

    for row in records(db, "demo", "image"):
        image_path("demo", row.key).unlink(missing_ok=True)
    db.execute(
        delete(Record).where(
            Record.space == "demo",
            Record.kind.not_in(["settings", "watchlist", "brand"]),
        )
    )
    put(db, "system", "state", "seed", {"initialized": True, "deleted": True})
