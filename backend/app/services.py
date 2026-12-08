import os
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from threading import Lock

import httpx
from apscheduler.schedulers.background import BackgroundScheduler

from .catalog import ingest, prefs
from .database import Record, Session, digest, lookup, now, put, records
from .engine import evaluate, normalized
from .marketplaces import ebay, feed_files, read_feed
from .vision import image_path, infer, store_image

scheduler = BackgroundScheduler(job_defaults={"max_instances": 1, "coalesce": True})
dispatch_lock = Lock()
scan_lock = Lock()
ai_lock = Lock()
running_ai = set()


def reports(db, space, only=None, overrides=None, rows=None):
    sales = defaultdict(list)
    for r in records(db, space, "comparable"):
        sales[r.payload["currency"]].append(
            {**r.payload, "id": r.id, "workspace": space}
        )
    brands = {
        normalized(r.payload["name"]): r.payload for r in records(db, space, "brand")
    }
    settings = prefs(db, space)
    quotes = []
    researched_brands = set()
    if settings.market_research:
        quotes = [r.payload for r in records(db, space, "market_quote")]
        researched_brands = {q.get("brand") for q in quotes if q.get("brand")}
        quotes += [
            {**r.payload, "observed": r.payload.get("last_checked")}
            for r in records(db, space, "listing")
        ]
    quote_index = defaultdict(list)
    if quotes:
        from .market_research import brand_key, product_family, title_brand

        for quote in quotes:
            quote_index[
                (brand_key(quote.get("brand")), product_family(quote)[0])
            ].append(quote)
    spent = sum(
        Decimal(r.payload["actual_cost"])
        for r in records(db, space, "inventory")
        if r.payload["purchase_date"] == date.today().isoformat()
        and r.payload["currency"] == "USD"
    )
    results = []
    targets = [only] if only is not None else rows
    for r in targets if targets is not None else records(db, space, "listing"):
        item = {**r.payload, "id": r.id, "workspace": space, **(overrides or {})}
        if researched_brands:
            item = title_brand(item, researched_brands)
        vision = item.get("vision") or {}
        candidates = sorted(
            vision.get("brand_candidates", []), key=lambda c: -c["confidence"]
        )
        if candidates and not item.get("brand"):
            item.update(brand=candidates[0]["brand"], identity_inferred=True)
        if vision.get("possible_model") and not item.get("model"):
            item.update(model=vision["possible_model"], identity_inferred=True)
        brand = brands.get(normalized(item.get("brand")), {})
        item.update(
            brand_max_price=brand.get("max_price"),
            brand_priority=brand.get("priority", 0),
        )
        if item.get("auction_end") and datetime.fromisoformat(
            item["auction_end"]
        ) <= datetime.now(timezone.utc):
            item["availability"] = "ended"
        candidates = (
            quote_index.get((brand_key(item.get("brand")), product_family(item)[0]), [])
            if quotes
            else []
        )
        result = evaluate(
            item, sales[item["currency"]], settings, spent, market_quotes=candidates
        )
        result.pop("visual_embedding", None)
        result["comparables"] = [
            {k: v for k, v in c.items() if k != "visual_embedding"}
            for c in result["comparables"]
        ]
        results.append(result)
    return results


def notify(db, space, report, settings):
    if (
        space == "demo"
        or not settings.notifications
        or not report["high_confidence"]
        or report["score"] < settings.alert_score
    ):
        return
    h = datetime.now().hour
    a, b = settings.quiet_start, settings.quiet_end
    if a is not None and b is not None and (a <= h < b if a <= b else h >= a or h < b):
        return
    key = (
        digest("physical-item", report["physical_item_ref"])
        if report.get("physical_item_ref")
        else str(report["id"])
    )
    old = lookup(db, space, "notification", key)
    if old:
        if old.payload["asking_price"] == report["asking_price"] or float(
            old.payload["asking_price"] or 0
        ) <= float(report["asking_price"] or 0):
            return
        if datetime.now(timezone.utc) - datetime.fromisoformat(
            old.payload["created"]
        ) < timedelta(hours=settings.alert_cooldown_hours):
            return
    put(
        db,
        space,
        "notification",
        key,
        {
            k: report[k]
            for k in (
                "title",
                "asking_price",
                "expected",
                "score",
                "roi",
                "confidence",
                "destination",
                "image_keys",
                "url",
                "risks",
                "currency",
            )
        }
        | {
            "listing_id": report["id"],
            "roi": str(report["roi"]),
            "profit": str(report["profit"]),
            "expected": str(report["expected"]),
            "created": now(),
            "read": False,
            "webhook_status": "pending"
            if settings.discord and os.getenv("DISCORD_WEBHOOK_URL")
            else "off",
        },
    )


def discord_tick():
    webhook = os.getenv("DISCORD_WEBHOOK_URL", "")
    if not re.fullmatch(
        r"https://discord\.com/api/webhooks/[0-9]+/[A-Za-z0-9_-]+", webhook
    ):
        return
    with Session.begin() as db:
        if not prefs(db, "personal").discord:
            return
        row = next(
            (
                r
                for r in records(db, "personal", "notification")
                if r.payload.get("webhook_status") == "pending"
            ),
            None,
        )
        if not row:
            return
        notice = row.payload
        row.payload = {**notice, "webhook_status": "sending"}
        identifier = row.id
    message = (
        f"{notice['title']} · {notice['message']}"
        if notice.get("message")
        else f"Resale opportunity · {notice['title']}\nAsk {notice['asking_price']} {notice['currency']} · "
        f"Projected resale {notice['expected']} · Net {notice['profit']} · Score {notice['score']}/100\n"
        + f"ROI {notice.get('roi', '—')}% · Confidence {notice.get('confidence', '—')} · {notice.get('destination') or 'No destination'}\n"
        + ", ".join(notice["risks"])
        + "\n"
        + (notice["url"] or "")
    )
    try:
        with httpx.Client(timeout=8, trust_env=False, follow_redirects=False) as client:
            response = client.post(
                webhook,
                json={"content": message[:1950], "allowed_mentions": {"parse": []}},
            )
        result = "delivered" if response.is_success else f"HTTP {response.status_code}"
    except httpx.HTTPError:
        result = "Delivery failed"
    with Session.begin() as db:
        row = db.get(Record, identifier)
        if row:
            row.payload = {**row.payload, "webhook_status": result}


def enqueue_vision(db, space, row):
    jobs = records(db, space, "ai_job")
    existing = next(
        (
            j
            for j in jobs
            if j.payload["listing_id"] == row.id
            and j.payload["status"] in ("queued", "running")
        ),
        None,
    )
    if existing:
        return existing
    if (
        sum(
            j.payload["created"][:10] == datetime.now(timezone.utc).date().isoformat()
            for j in jobs
        )
        >= prefs(db, space).daily_inferences
    ):
        return None
    row.payload = {**row.payload, "ai_status": "queued"}
    return put(
        db,
        space,
        "ai_job",
        now(),
        {"listing_id": row.id, "status": "queued", "created": now()},
    )


def process_candidates(db, space, rows=None, scanner_batch=False):
    settings = prefs(db, space)
    scored = reports(db, space, rows=rows)
    candidates = []
    for item in scored:
        notify(db, space, item, settings)
        price = item.get("current_bid") or item.get("asking_price")
        if (
            not settings.auto_vision
            or item["ai_status"] not in ("unprocessed", "pending")
            or not (
                item["image_keys"]
                or (
                    item["marketplace"] == "eBay"
                    and item["provenance"] == "eBay Browse production"
                    and item["image_urls"]
                )
            )
            or item["availability"] != "available"
            or item.get("possible_duplicate")
            or item["purchased"]
            or item["dismissed"]
            or item["currency"] != "USD"
            or (
                price is not None
                and Decimal(price)
                > min(
                    settings.max_price,
                    Decimal(item.get("brand_max_price") or settings.max_price),
                )
            )
        ):
            continue
        if item["hidden_gem"] or item["verified_count"] or item["brand_priority"]:
            candidates.append(item)
    candidates.sort(
        key=lambda r: (r["auction"], r["score"], r["brand_priority"], r["discovered"]),
        reverse=True,
    )
    remaining = len(candidates)
    if scanner_batch and settings.auto_vision:
        credit_row = lookup(db, space, "ai_budget", "scanner")
        credit = (credit_row.payload["credit"] if credit_row else 0) + len(
            scored
        ) * settings.scanner_vision_percent
        remaining = min(remaining, (credit + 99) // 100)
    exploration = 0
    used = 0
    for item in candidates:
        if used >= remaining:
            break
        if item["hidden_gem"] and exploration >= settings.exploration_budget:
            continue
        if enqueue_vision(db, space, db.get(Record, item["id"])) is None:
            break
        exploration += item["hidden_gem"]
        used += 1
    if scanner_batch and settings.auto_vision:
        put(db, space, "ai_budget", "scanner", {"credit": min(99, credit - used * 100)})

    return sum(item["high_confidence"] for item in scored)


def scan_state(db):
    r = lookup(db, "personal", "scheduler", "state")
    return (
        r.payload
        if r
        else {"enabled": False, "cancel": False, "cursor": 0, "last_run": None}
    )


def queue_scan(recurring=False):
    with dispatch_lock, Session.begin() as db:
        current = scan_state(db)
        busy = any(
            r.payload["status"] in ("queued", "running")
            for r in records(db, "personal", "scan")
        )
        if not busy:
            put(
                db,
                "personal",
                "scan",
                now(),
                {"status": "queued", "created": now(), "count": 0, "error": None},
            )
        put(
            db,
            "personal",
            "scheduler",
            "state",
            {**current, "enabled": recurring or current["enabled"], "cancel": False},
        )
    return {"queued": not busy, "recurring": recurring or current["enabled"]}


def stopped():
    with Session() as db:
        return scan_state(db)["cancel"]


def run_scan():
    if not scan_lock.acquire(blocking=False):
        return
    try:
        with Session.begin() as db:
            state = scan_state(db)
            settings = prefs(db, "personal")
            queued = next(
                (
                    r
                    for r in records(db, "personal", "scan")
                    if r.payload["status"] == "queued"
                ),
                None,
            )

            def due(key, minutes):
                stamp = state.get(key)
                return (
                    queued is not None
                    or not stamp
                    or datetime.now(timezone.utc) - datetime.fromisoformat(stamp)
                    >= timedelta(minutes=minutes)
                )

            search_due = all(ebay.credentials) and due(
                "last_search", settings.scan_minutes
            )
            feed_due = bool(os.getenv("FLIPFINDER_FEED_DIR")) and due(
                "last_feed", settings.feed_minutes
            )
            auction_due = all(ebay.credentials) and due(
                "last_auction", settings.auction_minutes
            )
            if not queued:
                if not state["enabled"] or not (search_due or feed_due or auction_due):
                    return
                queued = put(
                    db, "personal", "scan", now(), {"created": now(), "count": 0}
                )
            job = queued.id
            queued.payload = {**queued.payload, "status": "running"}
            started = {**state, "last_run": now()}
            for name, enabled in [
                ("last_search", search_due),
                ("last_feed", feed_due),
                ("last_auction", auction_due),
            ]:
                if enabled:
                    started[name] = started["last_run"]
            put(db, "personal", "scheduler", "state", started)
            watches = [
                r.payload
                for r in records(db, "personal", "watchlist")
                if r.payload["enabled"]
            ]
        count = 0
        used = 0
        searches = 0
        try:
            feeds = feed_files()
            if not feeds and not all(ebay.credentials):
                raise ValueError(
                    "Configure eBay credentials or an authorized feed directory in .env"
                )
            for path in feeds if feed_due else []:
                if stopped():
                    break
                objects = read_feed(path)
                with Session.begin() as db:
                    count += sum(new for _, new in ingest(db, "personal", objects))
            queries = list(
                dict.fromkeys(
                    q
                    for w in watches
                    if w["mode"] in ("known", "misspelling")
                    for q in w["queries"]
                )
            )
            explore = [
                q for w in watches if w["mode"] == "exploration" for q in w["queries"]
            ]
            target = "personal" if ebay.env == "production" else "demo"
            if auction_due:
                with Session() as db:
                    auctions = sorted(
                        (
                            r.payload
                            for r in records(db, target, "listing")
                            if r.payload["auction"]
                            and r.payload["provenance"] == "eBay Browse " + ebay.env
                            and not r.payload.get("dismissed")
                            and not r.payload.get("purchased")
                            and r.payload["availability"] == "available"
                            and r.payload.get("auction_end")
                            and datetime.fromisoformat(r.payload["auction_end"])
                            > datetime.now(timezone.utc)
                        ),
                        key=lambda r: (r["last_checked"], r["auction_end"]),
                    )
                for item in auctions[: max(1, settings.request_limit // 2)]:
                    if stopped():
                        break
                    refreshed = ebay.detail(item["external_id"])
                    used += 1
                    with Session.begin() as db:
                        ingest(db, target, [refreshed])
            if search_due:
                pool = queries + explore[: settings.exploration_budget]
                for i in range(min(settings.request_limit, len(pool))):
                    if stopped():
                        break
                    query = pool[(state["cursor"] + i) % len(pool)]
                    searches += 1
                    for page in range(settings.ebay_pages):
                        if stopped() or used >= settings.request_limit:
                            break
                        batch, has_next = ebay.search(
                            query,
                            maximum=settings.max_price,
                            category=settings.ebay_category or None,
                            sort=settings.ebay_sort,
                            buying=settings.ebay_buying or None,
                            offset=page * 50,
                        )
                        used += 1
                        with Session.begin() as db:
                            count += sum(new for _, new in ingest(db, target, batch))
                        if not has_next:
                            break
                    if used >= settings.request_limit:
                        break
            with Session.begin() as db:
                if not stopped():
                    process_candidates(db, "personal")
            status = "cancelled" if stopped() else "completed"
            error = None
        except Exception as exc:
            status, error = "failed", str(exc)[:400]
        with Session.begin() as db:
            row = db.get(Record, job)
            row.payload = {
                **row.payload,
                "status": status,
                "count": count,
                "error": error,
                "finished": now(),
            }
            updated = {**scan_state(db), "cursor": state["cursor"] + searches}
            put(db, "personal", "scheduler", "state", updated)
    finally:
        scan_lock.release()


def run_ai(job_id):
    try:
        with Session.begin() as db:
            job = db.get(Record, job_id)
            if not job or job.payload["status"] != "queued":
                return
            job.payload = {**job.payload, "status": "running", "started": now()}
            space, item_id = job.space, job.payload["listing_id"]
        with Session.begin() as db:
            row = db.get(Record, item_id)
            if (
                row
                and not row.payload["image_keys"]
                and row.payload["marketplace"] == "eBay"
                and row.payload["provenance"] == "eBay Browse production"
            ):
                key = store_image(db, space, ebay.image(row.payload["image_urls"][0]))
                row.payload = {
                    **row.payload,
                    "image_keys": [key],
                    "image_hashes": [lookup(db, space, "image", key).payload["phash"]],
                }
        with Session.begin() as db:
            row = db.get(Record, item_id)
            if not row or row.space != space:
                raise ValueError("Listing removed")
            signature = digest(
                row.payload["title"],
                row.payload["description"],
                row.payload["image_keys"],
            )
            result = infer(db, space, row.payload, prefs(db, space))
        with Session.begin() as db:
            row = db.get(Record, item_id)
            job = db.get(Record, job_id)
            if not job or job.payload["status"] == "cancelled" or not row:
                return
            if signature != digest(
                row.payload["title"],
                row.payload["description"],
                row.payload["image_keys"],
            ):
                job.payload = {
                    **job.payload,
                    "status": "cancelled",
                    "error": "Listing changed during inference",
                }
                return
            row.payload = {**row.payload, **result, "ai_status": "completed"}
            brands = {
                normalized(b.payload["name"]) for b in records(db, space, "brand")
            }
            vision = result.get("vision") or {}
            for candidate in vision.get("brand_candidates", []):
                name = candidate["brand"]
                key = digest(normalized(name), normalized(vision.get("possible_model")))
                if normalized(name) not in brands and not lookup(
                    db, space, "discovery", key
                ):
                    put(
                        db,
                        space,
                        "discovery",
                        key,
                        {
                            "brand": name,
                            "model": vision.get("possible_model"),
                            "listing_id": row.id,
                            "status": "pending",
                            "created": now(),
                        },
                    )
            job.payload = {**job.payload, "status": "completed", "finished": now()}
            notify(db, space, reports(db, space, only=row)[0], prefs(db, space))
    except Exception as exc:
        with Session.begin() as db:
            job = db.get(Record, job_id)
            if job and job.payload["status"] != "cancelled":
                job.payload = {
                    **job.payload,
                    "status": "failed",
                    "error": str(exc)[:350],
                    "finished": now(),
                }
                row = db.get(Record, job.payload["listing_id"])
                if row:
                    row.payload = {**row.payload, "ai_status": "failed"}
    finally:
        with ai_lock:
            running_ai.discard(job_id)


def ai_tick():
    with ai_lock, Session() as db:
        for space in ("personal", "demo"):
            for job in records(db, space, "ai_job"):
                if (
                    job.payload["status"] == "queued"
                    and job.id not in running_ai
                    and len(running_ai) < prefs(db, space).concurrency
                ):
                    running_ai.add(job.id)
                    scheduler.add_job(run_ai, args=[job.id], misfire_grace_time=60)


def maintain():
    with Session.begin() as db:
        cutoff = (
            datetime.now(timezone.utc)
            - timedelta(days=prefs(db, "personal").retention_days)
        ).isoformat()
        for space in ("demo", "personal"):
            for row in records(db, space, "listing"):
                if (
                    row.payload["provenance"].startswith("eBay Browse")
                    and row.payload["last_checked"] < cutoff
                ):
                    db.delete(row)
            db.flush()
            referenced = {
                k
                for kind in ["listing", "comparable", "inventory", "sale"]
                for row in records(db, space, kind)
                for k in row.payload.get("image_keys", [])
            }
            for image in records(db, space, "image"):
                if image.key not in referenced and image.payload["created"] < cutoff:
                    image_path(space, image.key).unlink(missing_ok=True)
                    db.delete(image)
        for kind in ("scan", "ai_job", "notification", "vision_cache"):
            for row in records(db, "personal", kind):
                if row.payload.get("created", "") < cutoff:
                    db.delete(row)


def start_workers():
    from .scrapers.manager import recover

    with Session.begin() as db:
        recover(db)
        for space in ("personal", "demo"):
            for kind in ("scan", "ai_job"):
                for row in records(db, space, kind):
                    if row.payload["status"] == "running":
                        row.payload = {
                            **row.payload,
                            "status": "queued",
                            "recovered": True,
                        }
    scheduler.add_job(
        run_scan, "interval", seconds=2, id="scans", replace_existing=True
    )
    scheduler.add_job(ai_tick, "interval", seconds=2, id="ai", replace_existing=True)
    scheduler.add_job(
        discord_tick, "interval", seconds=30, id="discord", replace_existing=True
    )
    scheduler.add_job(
        maintain, "interval", hours=24, id="retention", replace_existing=True
    )
    scheduler.add_job(
        optimize_database,
        "interval",
        weeks=1,
        id="sqlite-maintenance",
        replace_existing=True,
    )
    from .market_research import enrich_market, refresh_market
    from .scrapers.manager import alert_tick, embedding_tick, photo_tick, tick

    scheduler.add_job(
        refresh_market,
        "interval",
        minutes=1,
        id="market-research",
        replace_existing=True,
    )
    scheduler.add_job(
        enrich_market, "interval", minutes=2, id="market-details", replace_existing=True
    )

    scheduler.add_job(
        photo_tick, "interval", seconds=3, id="scanner-photos", replace_existing=True
    )

    scheduler.add_job(
        embedding_tick,
        "interval",
        seconds=3,
        id="scanner-embeddings",
        replace_existing=True,
    )
    scheduler.add_job(
        alert_tick, "interval", minutes=1, id="scanner-alerts", replace_existing=True
    )

    scheduler.add_job(
        tick, "interval", seconds=4, id="marketplace-scanner", replace_existing=True
    )
    scheduler.start()


def optimize_database():
    from .database import engine

    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql("PRAGMA optimize")
        connection.exec_driver_sql("PRAGMA wal_checkpoint(PASSIVE)")
