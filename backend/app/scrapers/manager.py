import hashlib
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter
from typing import Literal
from urllib.parse import urlsplit

import httpx
from pydantic import Field
from rapidfuzz.fuzz import partial_ratio
from sqlalchemy import text

from .. import services
from ..catalog import ingest, prefs, source_key
from ..database import ROOT, Record, Session, digest, lookup, now, put, records
from ..engine import normalized
from ..schema import Comparable, Model, Money, Short
from . import web
from .registry import ADAPTERS, POLICIES


class ScanConfig(Model):
    source: Literal["feed", "web"] = "feed"
    product_urls: list[Short] = Field(default_factory=list, max_length=200)
    page_budget: int = Field(default=150, ge=1, le=web.MAX_PRODUCTS)
    enabled: bool = False
    interval_minutes: int = Field(default=30, ge=1, le=1440)
    file_budget: int = Field(default=4, ge=1, le=40)
    queries: list[Short] = Field(default_factory=list, max_length=100)
    watchlist_modes: list[str] = Field(default_factory=list, max_length=3)
    max_price: Money | None = None
    category: Short | None = None
    region: Short | None = None
    distance_miles: float | None = Field(default=None, ge=0, le=10000)


def source_dir(slug):
    source = os.getenv("FLIPFINDER_SCANNER_DIR")
    if not source:
        return None
    root = Path(source).resolve()
    path = root / slug
    return (
        path
        if path.is_dir()
        and path.resolve().parent == root
        and path.resolve().name == slug
        else None
    )


def config(db, space, slug):
    row = lookup(db, space, "scraper_config", slug)
    return ScanConfig.model_validate(row.payload if row else {})


def state(db, space, slug):
    row = lookup(db, space, "scraper_state", slug)
    return row.payload if row else {"status": "idle", "failures": 0}


def set_state(db, space, slug, **values):
    return put(
        db, space, "scraper_state", slug, {**state(db, space, slug), **values}
    ).payload


def save_config(db, space, slug, settings):
    if settings.source == "web":
        settings.product_urls = list(
            dict.fromkeys(web.product_url(slug, u) for u in settings.product_urls)
        )
        if settings.enabled and not settings.product_urls and slug not in web.DISCOVERY:
            raise ValueError("Enter a public product URL to enable this scanner")
    if settings.enabled and (
        space != "personal" or (settings.source == "feed" and not source_dir(slug))
    ):
        raise ValueError(
            "Enable live pages in Personal or configure a local marketplace feed folder"
        )
    if set(settings.watchlist_modes) - {"known", "exploration", "misspelling"}:
        raise ValueError("Unknown discovery mode")
    put(db, space, "scraper_config", slug, settings.model_dump(mode="json"))
    if settings.enabled and state(db, space, slug)["status"] == "stopped":
        set_state(db, space, slug, status="idle", next_scan=now())
    if not settings.enabled:
        set_state(db, space, slug, status="stopped")
    return settings


def control(db, space, slug, action):
    if space != "personal":
        raise ValueError(
            "Use fixture tests in Demo. Scheduled feeds belong to Personal."
        )
    current = state(db, space, slug)
    if action == "run":
        cfg = config(db, space, slug)
        if not cfg.enabled or (cfg.source == "feed" and not source_dir(slug)):
            raise ValueError("Enable a configured feed first")
        if current["status"] == "running":
            return current
        return set_state(db, space, slug, status="queued", failures=0, next_scan=now())
    return set_state(db, space, slug, status=action, next_scan=None)


def matches(obj, cfg, queries):
    if isinstance(obj, Comparable):
        return True
    price = (
        obj.current_bid
        if obj.auction and obj.current_bid is not None
        else obj.asking_price
    )
    if cfg.max_price is not None and (
        obj.currency != "USD" or price is None or price > cfg.max_price
    ):
        return False
    if cfg.region and normalized(obj.region) != normalized(cfg.region):
        return False
    if cfg.category and normalized(obj.category) != normalized(cfg.category):
        return False
    if cfg.distance_miles is not None and (
        obj.distance_miles is None or obj.distance_miles > cfg.distance_miles
    ):
        return False
    title = normalized(
        " ".join(filter(None, (obj.title, obj.brand, obj.model, obj.description)))
    )
    return not queries or any(partial_ratio(q, title) >= 90 for q in queries)


def event_notice(db, space, key, title, message, row=None):
    if (
        space != "personal"
        or lookup(db, space, "notification", key)
        or not prefs(db, space).notifications
    ):
        return
    put(
        db,
        space,
        "notification",
        key,
        {
            "title": title,
            "message": message,
            "risks": [],
            "created": now(),
            "read": False,
            "listing_id": row.id if row else None,
            "url": row.payload.get("url") if row else None,
            "webhook_status": "pending"
            if prefs(db, space).discord and os.getenv("DISCORD_WEBHOOK_URL")
            else "off",
        },
    )


def import_batch(db, space, slug, objects, cfg=None):
    cfg = cfg or ScanConfig()
    queries = list(cfg.queries)
    if cfg.watchlist_modes:
        for watch in records(db, space, "watchlist"):
            if (
                watch.payload["enabled"]
                and watch.payload["mode"] in cfg.watchlist_modes
            ):
                queries.extend(watch.payload["queries"])
    terms = set(filter(None, map(normalized, queries)))
    counts = {
        "created": 0,
        "changed": 0,
        "unchanged": 0,
        "filtered": 0,
        "sales": 0,
        "new_sales": 0,
        "opportunities": 0,
    }
    changed = {}
    brands = [r.payload for r in records(db, space, "brand")]
    brand_names = {normalized(b["name"]) for b in brands}
    updated_sales = []
    for obj in objects:
        kind = "comparable" if isinstance(obj, Comparable) else "listing"
        key = source_key(obj)
        row = lookup(db, space, kind, key)
        identity = (
            digest(slug, kind, obj.url) if obj.url and kind == "listing" else None
        )
        if identity and not row:
            alias = lookup(db, space, "scanner_url", identity)
            if alias:
                linked = db.get(Record, alias.payload["listing_id"])
                if (
                    linked
                    and linked.space == space
                    and linked.kind == kind
                    and linked.payload.get("url") == obj.url
                ):
                    row = linked
                    obj = obj.model_copy(
                        update={"external_id": row.payload.get("external_id")}
                    )
                    key = row.key
        if not row and not matches(obj, cfg, terms):
            counts["filtered"] += 1
            continue
        fingerprint = digest(obj.model_dump(mode="json", exclude={"provenance"}))
        old = row.payload.copy() if row else {}
        if old.get("scanner_fingerprint") == fingerprint:
            counts["unchanged"] += 1
            continue
        row, created = ingest(db, space, [obj], brands=brands)[0]
        row.payload = {**row.payload, "scanner_fingerprint": fingerprint}
        if identity:
            put(db, space, "scanner_url", identity, {"listing_id": row.id})
        if (
            os.getenv("OPENCLIP_WEIGHTS")
            and row.payload.get("image_keys")
            and not row.payload.get("visual_embedding")
        ):
            put(
                db,
                space,
                "embedding_job",
                str(row.id),
                {
                    "target": row.id,
                    "image": row.payload["image_keys"][0],
                    "status": "queued",
                },
            )
        counts["created" if created else "changed"] += 1
        if kind == "comparable":
            counts["sales"] += 1
            counts["new_sales"] += int(created)
            updated_sales.append(row.payload)
            continue
        changed[row.id] = row
        brand = row.payload.get("brand")
        if brand and normalized(brand) not in brand_names:
            candidate_key = digest(
                normalized(brand), normalized(row.payload.get("model"))
            )
            if not lookup(db, space, "discovery", candidate_key):
                put(
                    db,
                    space,
                    "discovery",
                    candidate_key,
                    {
                        "brand": brand,
                        "model": row.payload.get("model"),
                        "listing_id": row.id,
                        "status": "pending",
                        "created": now(),
                    },
                )
        event_key = digest(row.id, fingerprint)
        if (
            old.get("saved")
            and obj.availability == "ended"
            and old.get("availability") != "ended"
        ):
            event_notice(
                db,
                space,
                "ended-" + event_key,
                obj.title,
                "Saved listing became unavailable.",
                row,
            )
        prev = old.get("asking_price")
        if (
            prev is not None
            and obj.asking_price is not None
            and obj.currency == old["currency"]
            and obj.asking_price < type(obj.asking_price)(prev)
        ):
            event_notice(
                db,
                space,
                "drop-" + event_key,
                obj.title,
                f"Price dropped from {prev} to {obj.asking_price} {obj.currency}.",
                row,
            )
    if updated_sales:
        from ..engine import match

        for listing in records(db, space, "listing"):
            if listing.id not in changed and any(
                match(listing.payload, s) for s in updated_sales
            ):
                changed[listing.id] = listing
    if changed:
        counts["opportunities"] = services.process_candidates(
            db, space, rows=list(changed.values()), scanner_batch=True
        )
    return counts


def fixture(slug):
    adapter = ADAPTERS[slug]
    content = (
        ROOT / "backend" / "tests" / "fixtures" / "scanners" / (slug + ".json")
    ).read_bytes()
    return [
        o.model_dump(mode="json")
        for o in adapter.parse(content, ".json", "Synthetic parser fixture")
    ]


def status(db, space):
    runs = records(db, space, "scraper_run")
    data = []
    for slug, adapter in ADAPTERS.items():
        history = [r.payload for r in runs if r.payload["slug"] == slug]
        today = [r for r in history if r["started"][:10] == now()[:10]]
        cfg = config(db, space, slug)
        data.append(
            {
                **adapter.get_capabilities(),
                **POLICIES[slug],
                "category_discovery": slug in web.DISCOVERY,
                "live_request_budget": cfg.page_budget,
                "slug": slug,
                "config": cfg.model_dump(mode="json"),
                "feed_available": space == "personal" and source_dir(slug) is not None,
                **state(db, space, slug),
                "logs": history[-8:][::-1],
                "today": sum(
                    r.get("created", 0) - r.get("new_sales", 0) for r in today
                ),
                "duplicates": sum(r.get("unchanged", 0) for r in history),
                "unique": sum(
                    r.get("created", 0) - r.get("new_sales", 0) for r in history
                ),
                "opportunities": sum(r.get("opportunities", 0) for r in today),
                "average_ms": round(
                    sum(r.get("duration_ms", 0) for r in history) / len(history), 1
                )
                if history
                else None,
            }
        )
    return data


def local_images(db, directory, names):
    from ..vision import store_image

    if not isinstance(names, list) or not 1 <= len(names) <= 8:
        raise ValueError("Specify one to eight local image filenames")
    keys = []
    for name in names:
        if not isinstance(name, str) or Path(name).name != name or ":" in name:
            raise ValueError("Use an image filename in the feed folder")
        path = directory / name
        if (
            path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")
            or path.resolve().parent != directory
            or path.is_symlink()
        ):
            raise ValueError("Invalid local image path")
        with path.open("rb") as handle:
            keys.append(store_image(db, "personal", handle.read(8 * 1024 * 1024 + 1)))
    return keys


def run_feed(slug):
    started = now()
    timer = perf_counter()
    total = {
        "created": 0,
        "changed": 0,
        "unchanged": 0,
        "filtered": 0,
        "sales": 0,
        "new_sales": 0,
        "opportunities": 0,
        "files": 0,
    }
    error = None
    access_stop = False
    try:
        with Session() as db:
            cfg = config(db, "personal", slug)
            cursor = state(db, "personal", slug).get("web_cursor", 0)
        if cfg.source == "web":

            def active():
                with Session() as db:
                    return state(db, "personal", slug)["status"] == "running"

            def consume(objects, next_cursor):
                with Session.begin() as db:
                    db.execute(text("BEGIN IMMEDIATE"))
                    if state(db, "personal", slug)["status"] != "running":
                        raise InterruptedError("Scan stopped")
                    result = import_batch(db, "personal", slug, objects, cfg)
                    set_state(db, "personal", slug, web_cursor=next_cursor)
                for field, count in result.items():
                    total[field] += count
                total["parsed_products"] = total.get("parsed_products", 0) + len(
                    objects
                )

            with web.http_client() as client:

                def progress(values):
                    total.update(values)
                    with Session.begin() as db:
                        set_state(
                            db, "personal", slug, progress={**total, "started": started}
                        )

                total["page_requests"] = web.collect(
                    slug,
                    cfg.product_urls,
                    cfg.page_budget,
                    cursor,
                    active,
                    consume,
                    client,
                    progress=progress,
                )
        else:
            directory = source_dir(slug)
            if not directory:
                raise ValueError("Local source folder is missing")
            paths = sorted(
                (
                    p
                    for p in directory.iterdir()
                    if p.suffix.lower() in (".html", ".json", ".csv")
                    and p.is_file()
                    and p.resolve().parent == directory
                    and not p.is_symlink()
                ),
                key=lambda p: (p.stat().st_mtime_ns, p.name),
            )
            for path in paths:
                key = digest(slug, path.name)
                stat = path.stat()
                stamp = [stat.st_size, stat.st_mtime_ns]
                with Session() as db:
                    if state(db, "personal", slug)["status"] != "running":
                        break
                    checkpoint = lookup(db, "personal", "feed_cursor", key)
                    if checkpoint and checkpoint.payload["stamp"] == stamp:
                        continue
                with path.open("rb") as source:
                    content = source.read(4 * 1024 * 1024 + 1)
                checksum = hashlib.sha256(content).hexdigest()

                with Session.begin() as db:
                    db.execute(text("BEGIN IMMEDIATE"))
                    if state(db, "personal", slug)["status"] != "running":
                        break
                    objects = ADAPTERS[slug].parse(
                        content,
                        path.suffix.lower(),
                        "Authorized local export",
                        lambda names: local_images(db, directory, names),
                    )
                    result = import_batch(db, "personal", slug, objects, cfg)
                    for field, count in result.items():
                        total[field] += count
                    total["files"] += 1
                    put(
                        db,
                        "personal",
                        "feed_cursor",
                        key,
                        {
                            "stamp": stamp,
                            "sha256": checksum,
                            "last_id": objects[-1].external_id,
                            "finished": now(),
                        },
                    )
                if total["files"] >= cfg.file_budget:
                    break
    except InterruptedError:
        pass
    except web.AccessStop as exc:
        access_stop = True
        error = str(exc)
    except httpx.HTTPError as exc:
        error = f"Public website connection failed ({type(exc).__name__})"
    except Exception as exc:  # noqa: BLE001 - isolate each marketplace worker and record its failure.
        from pydantic import ValidationError

        error = (
            "Unexpected export field: " + str(exc.errors()[0]["loc"])
            if isinstance(exc, ValidationError)
            else str(exc)[:250]
            if isinstance(exc, ValueError)
            else "Could not read feed. Check directory access and application logs."
        )
    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        current = state(db, "personal", slug)
        failures = current.get("failures", 0) + 1 if error else 0
        status_value = (
            current["status"]
            if current["status"] != "running"
            else "paused"
            if access_stop or failures >= 3 or (error and "challenge" in error)
            else "idle"
        )
        delay = config(db, "personal", slug).interval_minutes * min(
            2 ** min(failures, 4), 16
        )
        next_scan = (
            (datetime.now(UTC) + timedelta(minutes=delay)).isoformat()
            if status_value == "idle"
            else None
        )
        set_state(
            db,
            "personal",
            slug,
            status=status_value,
            failures=failures,
            next_scan=next_scan,
            **({"last_failure": now()} if error else {"last_success": now()}),
        )
        put(
            db,
            "personal",
            "scraper_run",
            digest(slug, started),
            {
                "slug": slug,
                "started": started,
                "error": error,
                "status": "failed"
                if error
                else "completed"
                if status_value == "idle"
                else status_value,
                "duration_ms": round((perf_counter() - timer) * 1000, 1),
                **total,
            },
        )
        if failures >= 3:
            event_notice(
                db,
                "personal",
                digest(slug, started),
                ADAPTERS[slug].name,
                "Feed paused after repeated parser failures.",
            )


def tick():
    for slug in ADAPTERS:
        with Session.begin() as db:
            db.execute(text("BEGIN IMMEDIATE"))
            cfg = config(db, "personal", slug)
            current = state(db, "personal", slug)
            if (
                not cfg.enabled
                or current["status"] in ("paused", "stopped", "running")
                or (current.get("next_scan") or "") > now()
            ):
                continue
            set_state(db, "personal", slug, status="running")
        run_feed(slug)


def photo_tick():
    from ..vision import store_image

    hosts = {
        "Craigslist": "images.craigslist.org",
        "Depop": "media-photos.depop.com",
        "Grailed": "media-assets.grailed.com",
    }
    with Session() as db:
        target = next(
            (
                r
                for r in records(db, "personal", "listing")
                if r.payload.get("provenance", "").startswith("Live public page")
                and r.payload.get("image_urls")
                and not r.payload.get("image_keys")
                and r.payload.get("photo_attempt_url") != r.payload["image_urls"][0]
            ),
            None,
        )
        if target is None:
            return
        ident, source, market = (
            target.id,
            target.payload["image_urls"][0],
            target.payload["marketplace"],
        )
    try:
        parsed = urlsplit(source)
        if (
            parsed.scheme != "https"
            or parsed.hostname != hosts.get(market)
            or parsed.port not in (None, 443)
            or parsed.username
            or parsed.password
        ):
            raise ValueError("Unsupported marketplace image host")
        with (
            httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client,
            client.stream("GET", source) as response,
        ):
            if response.status_code != 200 or response.headers.get(
                "content-type", ""
            ).split(";")[0] not in ("image/jpeg", "image/png", "image/webp"):
                raise ValueError(
                    f"Image server returned HTTP {response.status_code} or an unsupported format"
                )
            raw = bytearray()
            for chunk in response.iter_bytes(65536):
                raw.extend(chunk)
                if len(raw) > 8 * 1024 * 1024:
                    raise ValueError("Image exceeds 8 MiB")
        with Session.begin() as db:
            row = db.get(Record, ident)
            if (
                not row
                or row.payload.get("image_urls", [])[:1] != [source]
                or row.payload.get("image_keys")
            ):
                return
            key = store_image(db, "personal", bytes(raw))
            row.payload = {
                **row.payload,
                "image_keys": [key],
                "image_hashes": [lookup(db, "personal", "image", key).payload["phash"]],
                "photo_attempt_url": source,
                "photo_error": None,
            }
            services.process_candidates(db, "personal", rows=[row], scanner_batch=True)
    except (httpx.HTTPError, ValueError, OSError) as exc:
        with Session.begin() as db:
            row = db.get(Record, ident)
            if row and row.payload.get("image_urls", [])[:1] == [source]:
                row.payload = {
                    **row.payload,
                    "photo_attempt_url": source,
                    "photo_error": str(exc)[:180],
                }


def embedding_tick():
    from ..vision import image_embedding

    for space in ("personal", "demo"):
        with Session() as db:
            job = next(
                (
                    r
                    for r in records(db, space, "embedding_job")
                    if r.payload["status"] == "queued"
                ),
                None,
            )
            if not job:
                continue
            job_id, target, key = job.id, job.payload["target"], job.payload["image"]
        try:
            with Session.begin() as db:
                embedding = image_embedding(db, space, key)
            with Session.begin() as db:
                row = db.get(Record, target)
                current = db.get(Record, job_id)
                if current and current.payload["image"] == key:
                    if (
                        row
                        and row.space == space
                        and row.payload.get("image_keys", [])[:1] == [key]
                    ):
                        row.payload = {**row.payload, "visual_embedding": embedding}
                        if row.kind == "listing":
                            services.notify(
                                db,
                                space,
                                services.reports(db, space, only=row)[0],
                                prefs(db, space),
                            )
                    db.delete(current)
        except (OSError, ValueError, RuntimeError) as exc:
            with Session.begin() as db:
                current = db.get(Record, job_id)
                if current and current.payload["image"] == key:
                    current.payload = {
                        **current.payload,
                        "status": "failed",
                        "error": str(exc)[:140],
                    }


def alert_tick():
    with Session.begin() as db:
        cfg = prefs(db, "personal")
        if not cfg.notifications:
            return
        pending = [
            r
            for r in records(db, "personal", "ai_job")
            if r.payload["status"] == "queued"
        ]
        if len(pending) > max(4, cfg.concurrency * 4):
            event_notice(
                db,
                "personal",
                digest("queue", now()[:10]),
                "Local vision queue",
                f"{len(pending)} listings await analysis.",
            )
        current = datetime.now(UTC)
        ending = [
            r
            for r in records(db, "personal", "listing")
            if r.payload.get("auction_end")
            and r.payload.get("availability") == "available"
            and not r.payload.get("purchased")
            and not r.payload.get("dismissed")
            and current
            < datetime.fromisoformat(r.payload["auction_end"])
            <= current + timedelta(hours=1)
        ]
        for report in services.reports(db, "personal", rows=ending) if ending else []:
            bid = report.get("current_bid")
            if (
                bid is not None
                and report.get("recommended_max")
                and float(bid) < report["recommended_max"]
            ):
                row = next(r for r in ending if r.id == report["id"])
                event_notice(
                    db,
                    "personal",
                    digest("auction", report["id"], report["auction_end"]),
                    report["title"],
                    f"Auction ends within an hour. Current bid {bid} is below your estimated maximum {report['recommended_max']}.",
                    row,
                )


def recover(db):
    for row in records(db, "personal", "scraper_state"):
        if row.payload["status"] == "running":
            row.payload = {**row.payload, "status": "queued", "next_scan": now()}
