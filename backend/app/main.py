import csv
import io
import os
import re
from collections import Counter
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import Field, ValidationError
from sqlalchemy import select, text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import services
from .catalog import delete_demo, ingest, initialize, parse_file, prefs, source_key
from .database import (
    PriceObservation,
    Record,
    Session,
    digest,
    lookup,
    public,
    put,
    records,
)
from .engine import cents, normalized
from .marketplaces import IntegrationError, connections, ebay
from .schema import (
    MARKETS,
    Brand,
    Comparable,
    Listing,
    Model,
    Money,
    Settings,
    Short,
    Space,
    Watchlist,
)
from .scrapers import manager as scanner
from .scrapers.registry import ADAPTERS
from .vision import diagnostics, embed, image_embedding, image_path, store_image


@asynccontextmanager
async def lifespan(app):
    initialize()
    workers = os.getenv("FLIPFINDER_NO_WORKERS") != "1"
    if workers:
        services.start_workers()
    yield
    if workers:
        services.scheduler.shutdown(wait=True)


app = FastAPI(title="FlipFinder AI", version="0.1.0", lifespan=lifespan)
ports = {os.getenv("UI_PORT", "5173"), os.getenv("API_PORT", "8000")}
origins = {
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1", "[::1]")
    for port in ports
}
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(origins),
    allow_methods=["GET", "POST", "DELETE", "PATCH"],
    allow_headers=["Content-Type"],
)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"]
)


@app.middleware("http")
async def guard(request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if (origin and origin not in origins) or request.headers.get(
            "sec-fetch-site"
        ) == "cross-site":
            return JSONResponse({"detail": "Local dashboard origin required"}, 403)
        limit = (
            8 * 1024 * 1024 if request.url.path == "/api/images" else 4 * 1024 * 1024
        )
        size = 0
        chunks = []
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                return JSONResponse({"detail": "Upload exceeds size limit"}, 413)
            chunks.append(chunk)
        request._body = b"".join(chunks)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(ValueError)
async def invalid(request, exc):
    msg = (
        "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5]
        )
        if isinstance(exc, ValidationError)
        else str(exc)
    )
    return JSONResponse({"detail": msg[:600]}, 422)


def database(request: Request):
    with Session.begin() as session:
        if request.method in ("POST", "PATCH", "DELETE"):
            session.execute(text("BEGIN IMMEDIATE"))
        yield session


# Commit mutations before the browser receives success and refreshes the report.
DB = Depends(database, scope="function")


def record(db, space, kind, identifier):
    r = db.get(Record, identifier)
    if r is None or r.space != space or r.kind != kind:
        raise HTTPException(404, "Record not found in this workspace")
    return r


def page(rows, offset, limit):
    return {"total": len(rows), "items": rows[offset : offset + limit]}


def one_report(db, space, row, changes=None):
    from .engine import match

    report = services.reports(db, space, only=row, overrides=changes)[0]
    dates = [s["sale_date"] for s in report["comparables"]]
    report["comparable_date_range"] = [min(dates), max(dates)] if dates else []
    active = Counter()
    for listing in records(db, space, "listing"):
        candidate = listing.payload
        if (
            listing.id != row.id
            and candidate["availability"] == "available"
            and not candidate.get("purchased")
            and not candidate.get("possible_duplicate")
            and match(report, candidate)
        ):
            active[candidate["marketplace"]] += 1
    report["price_history"] = [
        {"observed": h.observed, **h.changes}
        for h in db.scalars(
            select(PriceObservation)
            .where(PriceObservation.listing_id == row.id)
            .order_by(PriceObservation.id.desc())
            .limit(50)
        )
    ]
    ref = row.payload.get("physical_item_ref")
    if ref:
        sources = [
            r.payload
            for r in records(db, space, "listing")
            if r.payload.get("physical_item_ref") == ref
            and r.payload.get("availability") == "available"
            and r.payload["currency"] == report["currency"]
        ]
        report["physical_sources"] = sorted(
            [
                {
                    "marketplace": s["marketplace"],
                    "url": s.get("url"),
                    "price": s["asking_price"],
                }
                for s in sources
                if s.get("asking_price") is not None
            ],
            key=lambda s: Decimal(s["price"]),
        )
    report["active_competition"] = active
    return report


def summary_row(report):
    details = {
        "comparables",
        "fee_breakdown",
        "alternatives",
        "breakdown",
        "overrides",
        "vision",
        "description",
        "market_references",
    }
    return {k: v for k, v in report.items() if k not in details}


@app.get("/api/health")
def health():
    return {"status": "ok", "storage": "SQLite WAL", "inference": "local only"}


@app.get("/api/dashboard")
def dashboard(space: Space = "personal", db=DB):
    rows = services.reports(db, space)
    active = [
        r
        for r in rows
        if not r["dismissed"]
        and not r["purchased"]
        and not r.get("possible_duplicate")
        and r["availability"] == "available"
    ]
    financial = [
        r for r in active if r["profit"] is not None and r["currency"] == "USD"
    ]
    rois = [r["roi"] for r in financial if r["roi"] is not None]
    inventory = [r.payload for r in records(db, space, "inventory")]
    sales = [r.payload for r in records(db, space, "sale")]
    today = date.today()
    history = []
    for ago in reversed(range(14)):
        day = (today - timedelta(days=ago)).isoformat()
        subset = [r for r in rows if r["discovered"][:10] == day]
        history.append(
            {
                "date": day,
                "listings": len(subset),
                "qualified": sum(r["high_confidence"] for r in subset),
            }
        )
    return {
        "scanned_today": history[-1]["listings"],
        "scanned_week": sum(h["listings"] for h in history[-7:]),
        "evaluated": len(rows),
        "high_confidence": sum(r["high_confidence"] for r in active),
        "potential_profit": sum(max(0, r["profit"]) for r in financial),
        "average_profit": round(sum(r["profit"] for r in financial) / len(financial), 2)
        if financial
        else None,
        "average_roi": round(sum(rois) / len(rois), 1) if rois else None,
        "purchased": len(inventory),
        "realized_profit": sum(
            Decimal(s["realized_profit"]) for s in sales if s["currency"] == "USD"
        ),
        "history": history,
        "categories": Counter(r.get("category") or "Unknown" for r in active),
        "markets": Counter(r["marketplace"] for r in active),
        "top": [summary_row(r) for r in sorted(active, key=lambda r: -r["score"])[:5]],
        "scans": [public(r) for r in records(db, space, "scan")[-5:]][::-1],
        "currency": "USD",
    }


@app.get("/api/listings")
def listing_archive(
    space: Space = "personal",
    q: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db=DB,
):
    return page(
        [
            public(r)
            for r in reversed(records(db, space, "listing"))
            if q.casefold() in r.payload["title"].casefold()
        ],
        offset,
        limit,
    )


@app.get("/api/opportunities")
def opportunities(
    space: Space = "personal",
    q: str = "",
    brand: str = "",
    marketplace: str = "",
    category: str = "",
    size: str = "",
    condition: str = "",
    risk: str = "",
    demand: str = "",
    view: Literal[
        "all", "qualified", "speculative", "saved", "dismissed", "hidden", "auctions"
    ] = "all",
    max_price: float | None = None,
    min_profit: float | None = None,
    min_roi: float | None = None,
    min_confidence: int = 0,
    min_score: int = 0,
    max_age: int | None = None,
    sort: Literal[
        "score",
        "profit",
        "conservative_profit",
        "roi",
        "expected",
        "asking_price",
        "confidence",
        "discovered",
        "auction_end",
        "recent_sales",
        "acquisition",
    ] = "score",
    direction: Literal["asc", "desc"] = "desc",
    offset: int = Query(0, ge=0),
    limit: int = Query(30, ge=1, le=200),
    db=DB,
):
    rows = services.reports(db, space)

    def keep(r):
        if r["dismissed"] != (view == "dismissed"):
            return False
        if r["purchased"] or (r["availability"] != "available" and view != "dismissed"):
            return False
        modes = {
            "qualified": r["high_confidence"],
            "speculative": not r["high_confidence"],
            "saved": r["saved"],
            "hidden": r["hidden_gem"],
            "auctions": r["auction"],
        }
        if not modes.get(view, True):
            return False
        if (
            q.casefold()
            not in " ".join(
                str(r.get(k) or "") for k in ("title", "brand", "model", "description")
            ).casefold()
        ):
            return False
        for k, v in [
            ("brand", brand),
            ("marketplace", marketplace),
            ("category", category),
            ("size", size),
            ("condition", condition),
            ("demand", demand),
        ]:
            if v and v.casefold() != (r.get(k) or "").casefold():
                return False
        if risk and not any(risk.casefold() in v.casefold() for v in r["risks"]):
            return False
        if (
            max_age is not None
            and (
                datetime.now(timezone.utc) - datetime.fromisoformat(r["discovered"])
            ).days
            > max_age
        ):
            return False
        return (
            r["confidence"] >= min_confidence
            and r["score"] >= min_score
            and (
                max_price is None
                or r["asking_price"] is not None
                and float(r["asking_price"]) <= max_price
            )
            and (
                min_profit is None
                or r["profit"] is not None
                and float(r["profit"]) >= min_profit
            )
            and (min_roi is None or r["roi"] is not None and float(r["roi"]) >= min_roi)
        )

    found = [r for r in rows if keep(r)]
    known = [r for r in found if r.get(sort) is not None]
    known.sort(
        key=lambda r: float(r[sort]) if sort == "asking_price" else r[sort],
        reverse=direction == "desc",
    )
    result = page(known + [r for r in found if r.get(sort) is None], offset, limit)
    result["items"] = [summary_row(r) for r in result["items"]]
    return result


@app.get("/api/listings/{identifier}")
@app.get("/api/opportunities/{identifier}")
def listing_detail(identifier: int, space: Space = "personal", db=DB):
    return one_report(db, space, record(db, space, "listing", identifier))


@app.get("/api/opportunities/{identifier}/asking-reference")
def asking_reference(identifier: int, space: Space = "personal", db=DB):
    from statistics import median

    from .engine import match

    row = record(db, space, "listing", identifier)
    matches = [
        r
        for r in records(db, space, "listing")
        if r.id != identifier
        and not r.payload.get("possible_duplicate")
        and r.payload["availability"] == "available"
        and not r.payload.get("purchased")
        and not r.payload.get("auction")
        and r.payload.get("asking_price") is not None
        and match(row.payload, r.payload)
    ]
    return {
        "type": "Speculative active asking-price reference",
        "count": len(matches),
        "currency": row.payload["currency"],
        "median_ask": median(Decimal(r.payload["asking_price"]) for r in matches)
        if len(matches) >= 3
        else None,
        "limitation": "Active asks do not establish sale proceeds. Excluded from valuation, ranking and alerts.",
    }


class Adjustment(Model):
    package_weight_oz: Money | None = None
    asking_price: Money | None = None
    shipping: Money | None = None
    buyer_fees: Money | None = None
    purchase_tax: Money | None = None
    cleaning: Money | None = None
    destination: str | None = None
    brand: str | None = None
    model: str | None = None
    saved: bool = False
    dismissed: bool = False


@app.patch("/api/listings/{identifier}")
@app.post("/api/opportunities/{identifier}/preview")
def adjust(
    request: Request,
    identifier: int,
    change: Adjustment,
    space: Space = "personal",
    db=DB,
):
    row = record(db, space, "listing", identifier)
    fields = change.model_dump(mode="json", exclude_unset=True)
    Listing.model_validate(
        {k: v for k, v in (row.payload | fields).items() if k in Listing.model_fields}
    )
    if request.method == "PATCH":
        row.payload = (
            row.payload
            | fields
            | {"overrides": row.payload.get("overrides", {}) | fields}
        )
    return one_report(db, space, row, fields)


@app.post("/api/analyze")
def analyze(obj: Listing, space: Space = "personal", db=DB):
    row = ingest(db, space, [obj])[0][0]
    result = one_report(db, space, row)
    services.notify(db, space, result, prefs(db, space))
    if prefs(db, space).auto_vision and row.payload.get("image_keys"):
        services.process_candidates(db, space)
    return result


@app.post("/api/import/{kind}")
async def import_rows(
    kind: Literal["listings", "comparables"],
    request: Request,
    format: Literal["csv", "json"] = "json",
    space: Space = "personal",
    db=DB,
):
    objects = parse_file(
        await request.body(),
        "." + format,
        Listing if kind == "listings" else Comparable,
    )
    result = ingest(db, space, objects)
    settings = prefs(db, space)
    if settings.auto_vision or (space == "personal" and settings.notifications):
        services.process_candidates(db, space)
    return {
        "created": sum(new for _, new in result),
        "duplicates": sum(not new for _, new in result),
        "ids": [r.id for r, _ in result],
    }


@app.get("/api/templates/{kind}.csv")
def template(kind: Literal["listings", "comparables"]):
    fields = Listing.model_fields if kind == "listings" else Comparable.model_fields
    return Response(
        ",".join(k for k in fields if k not in ("image_keys", "image_urls")) + "\r\n",
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{kind}.csv"'},
    )


@app.get("/api/comparables")
def comparables(
    space: Space = "personal",
    q: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=2000),
    db=DB,
):
    return page(
        [
            public(r)
            for r in reversed(records(db, space, "comparable"))
            if q.casefold() in r.payload["title"].casefold()
        ],
        offset,
        limit,
    )


@app.patch("/api/comparables/{identifier}")
def edit_comparable(identifier: int, changes: dict, space: Space = "personal", db=DB):
    r = record(db, space, "comparable", identifier)
    obj = Comparable.model_validate(
        {k: v for k, v in r.payload.items() if k in Comparable.model_fields} | changes
    )
    if any(not lookup(db, space, "image", key) for key in obj.image_keys):
        raise ValueError("Unknown image reference for this workspace")
    existing = lookup(db, space, "comparable", source_key(obj))
    if existing and existing.id != r.id:
        raise HTTPException(409, "Duplicate completed sale")
    r.key = source_key(obj)
    r.payload = obj.model_dump(mode="json")
    return public(r)


@app.get("/api/brands")
@app.get("/api/watchlists")
def lists(request: Request, space: Space = "personal", db=DB):
    return [
        public(r)
        for r in records(
            db, space, "brand" if request.url.path.endswith("brands") else "watchlist"
        )
    ]


@app.post("/api/brands")
def brand(obj: Brand, space: Space = "personal", db=DB):
    return public(
        put(db, space, "brand", normalized(obj.name), obj.model_dump(mode="json"))
    )


@app.post("/api/watchlists")
def watchlist(obj: Watchlist, space: Space = "personal", db=DB):
    return public(
        put(db, space, "watchlist", normalized(obj.name), obj.model_dump(mode="json"))
    )


@app.get("/api/settings")
def settings(space: Space = "personal", db=DB):
    return prefs(db, space)


@app.get("/api/market-research")
def market_research_status(space: Space = "personal", db=DB):
    state = lookup(db, space, "market_state", "refresh")
    details = lookup(db, space, "market_state", "details")
    quotes = records(db, space, "market_quote")
    return {
        "state": state.payload if state else {"status": "Not run"},
        "quotes": len(quotes),
        "detailed_quotes": sum(
            bool(r.payload.get("details_checked")) and not r.payload.get("detail_error")
            for r in quotes
        ),
        "details": details.payload if details else {},
    }


@app.post("/api/market-research/refresh")
def queue_market_research(space: Space = "personal", db=DB):
    if space != "personal" or not prefs(db, space).market_research:
        raise ValueError("Enable market research in Personal workspace Settings first")
    current = lookup(db, space, "market_state", "refresh")
    if current and current.payload.get("status") == "running":
        return current.payload
    return public(
        put(db, space, "market_state", "refresh", {"status": "queued", "next_run": ""})
    )


@app.patch("/api/settings")
def update_settings(changes: dict, space: Space = "personal", db=DB):
    old = prefs(db, space).model_dump(mode="json")
    if "fees" in changes:
        changes["fees"] = old["fees"] | changes["fees"]
    obj = Settings.model_validate(old | changes)
    put(db, space, "settings", "preferences", obj.model_dump(mode="json"))
    return obj


class Purchase(Model):
    listing_id: int
    actual_cost: Money
    purchase_date: date = Field(default_factory=date.today)


@app.get("/api/inventory")
def inventory(space: Space = "personal", db=DB):
    return [public(r) for r in reversed(records(db, space, "inventory"))]


@app.post("/api/inventory")
def purchase(obj: Purchase, space: Space = "personal", db=DB):
    row = record(db, space, "listing", obj.listing_id)
    if lookup(db, space, "inventory", row.id):
        raise HTTPException(409, "Purchase already recorded")
    if obj.purchase_date > date.today():
        raise ValueError("Purchase date is in the future")
    report = one_report(db, space, row)
    row.payload = {**row.payload, "purchased": True}
    value = {
        k: report.get(k)
        for k in [
            "marketplace",
            "currency",
            "title",
            "brand",
            "model",
            "category",
            "size",
            "condition",
            "image_keys",
            "demo_art",
        ]
    }
    return public(
        put(
            db,
            space,
            "inventory",
            row.id,
            value
            | obj.model_dump(mode="json")
            | {
                "status": "In stock",
                "predicted": str(report["expected"])
                if report["expected"] is not None
                else None,
            },
        )
    )


class InventoryUpdate(Model):
    status: Literal["In stock", "Listed"]
    listed_date: date | None = None
    asking_price: Money | None = None
    resale_platform: str | None = None


@app.patch("/api/inventory/{identifier}")
def edit_stock(identifier: int, obj: InventoryUpdate, space: Space = "personal", db=DB):
    row = record(db, space, "inventory", identifier)
    if row.payload["status"] == "Sold":
        raise HTTPException(409, "Item already sold")
    if obj.resale_platform and obj.resale_platform not in MARKETS:
        raise ValueError("Unknown marketplace")
    if (
        obj.listed_date
        and not date.fromisoformat(row.payload["purchase_date"])
        <= obj.listed_date
        <= date.today()
    ):
        raise ValueError("Invalid listing date")
    row.payload = row.payload | obj.model_dump(mode="json")
    return public(row)


class Sale(Model):
    inventory_id: int
    marketplace: Short
    sale_price: Money
    fees: Money
    shipping_cost: Money
    shipping_revenue: Money
    other_costs: Money
    sale_date: date = Field(default_factory=date.today)


@app.get("/api/sales")
def sales(space: Space = "personal", db=DB):
    return [public(r) for r in reversed(records(db, space, "sale"))]


@app.get("/api/performance")
def sales_performance(space: Space = "personal", db=DB):
    buckets = {}
    for row in records(db, space, "sale"):
        sale = row.payload
        month = sale["sale_date"][:7]
        key = (month, sale["currency"])
        group = buckets.setdefault(
            key,
            {
                "month": month,
                "currency": sale["currency"],
                "sales": 0,
                "profit": Decimal(0),
                "errors": [],
            },
        )
        group["sales"] += 1
        group["profit"] += Decimal(sale["realized_profit"])
        if sale.get("predicted") is not None:
            group["errors"].append(
                abs(Decimal(sale["predicted"]) - Decimal(sale["sale_price"]))
            )
    result = []
    for key, group in sorted(buckets.items()):
        errors = group.pop("errors")
        result.append(
            {
                **group,
                "paired_predictions": len(errors),
                "mean_absolute_error": cents(sum(errors) / len(errors))
                if errors
                else None,
            }
        )
    return result


@app.post("/api/sales")
def sell(obj: Sale, space: Space = "personal", db=DB):
    row = record(db, space, "inventory", obj.inventory_id)
    item = row.payload
    if item["status"] == "Sold":
        raise HTTPException(409, "Sale already recorded")
    hold = (obj.sale_date - date.fromisoformat(item["purchase_date"])).days
    if hold < 0 or obj.sale_date > date.today():
        raise ValueError("Sale date must fall between purchase and today")
    actual = Decimal(item["actual_cost"])
    profit = cents(
        obj.sale_price
        + obj.shipping_revenue
        - obj.fees
        - obj.shipping_cost
        - obj.other_costs
        - actual
    )
    product = {
        k: item[k]
        for k in (
            "title",
            "brand",
            "model",
            "category",
            "condition",
            "size",
            "currency",
            "image_keys",
        )
    }
    comp = Comparable(
        **product,
        marketplace=obj.marketplace,
        external_id="inventory-" + str(row.id),
        provenance="Own recorded sale",
        sale_price=obj.sale_price,
        shipping_revenue=obj.shipping_revenue,
        sale_date=obj.sale_date,
        verified=True,
        listed_date=item.get("listed_date"),
    )
    ingest(db, space, [comp])
    row.payload = {**item, "status": "Sold"}
    return public(
        put(
            db,
            space,
            "sale",
            row.id,
            {
                **item,
                **obj.model_dump(mode="json"),
                "status": "Sold",
                "source_marketplace": item["marketplace"],
                "realized_profit": str(profit),
                "realized_roi": str(cents(100 * profit / actual)) if actual else None,
                "days_held": hold,
            },
        )
    )


@app.get("/api/export/{kind}.csv")
def export(
    kind: Literal["inventory", "sales", "comparables", "listings"],
    space: Space = "personal",
    db=DB,
):
    model = {
        "inventory": "inventory",
        "sales": "sale",
        "comparables": "comparable",
        "listings": "listing",
    }[kind]
    rows = [public(r) for r in records(db, space, model)]
    fields = sorted(
        set(k for r in rows for k, v in r.items() if not isinstance(v, (list, dict)))
    )
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields)
    w.writeheader()
    for r in rows:
        w.writerow(
            {
                k: (
                    "'" + str(r[k])
                    if isinstance(r.get(k), str)
                    and r[k].lstrip().startswith(("=", "+", "-", "@"))
                    else r.get(k)
                )
                for k in fields
            }
        )
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="flipfinder-{space}-{kind}.csv"'
        },
    )


def adapter_for(slug):
    if slug not in ADAPTERS:
        raise HTTPException(404, "Unknown marketplace adapter")
    return ADAPTERS[slug]


@app.get("/api/scanner/discoveries")
def discoveries(space: Space = "personal", db=DB):
    return [
        public(r)
        for r in records(db, space, "discovery")
        if r.payload["status"] == "pending"
    ]


@app.post("/api/scanner/discoveries/{identifier}")
def review_discovery(
    identifier: int,
    action: Literal["accept", "dismiss"],
    space: Space = "personal",
    db=DB,
):
    candidate = record(db, space, "discovery", identifier)
    data = candidate.payload
    if action == "accept":
        existing = lookup(db, space, "brand", normalized(data["brand"]))
        brand = Brand.model_validate(
            existing.payload if existing else {"name": data["brand"]}
        )
        if data.get("model") and data["model"] not in brand.families:
            brand.families.append(data["model"])
        put(db, space, "brand", normalized(brand.name), brand.model_dump(mode="json"))
    candidate.payload = {**data, "status": action}
    return public(candidate)


@app.get("/api/scanner")
def scanner_index(space: Space = "personal", db=DB):
    return scanner.status(db, space)


@app.post("/api/scanner/run-all")
def scanner_run_all(space: Space = "personal", db=DB):
    queued = []
    for market in scanner.status(db, space):
        if market["config"]["enabled"] and (
            market["config"]["source"] == "web" or market["feed_available"]
        ):
            scanner.control(db, space, market["slug"], "run")
            queued.append(market["name"])
    return {"queued": queued}


@app.patch("/api/scanner/{slug}")
def scanner_config(
    slug: str, settings: scanner.ScanConfig, space: Space = "personal", db=DB
):
    adapter_for(slug)
    return scanner.save_config(db, space, slug, settings)


@app.post("/api/scanner/{slug}/control")
def scanner_control(
    slug: str,
    action: Literal["run", "paused", "stopped"],
    space: Space = "personal",
    db=DB,
):
    adapter_for(slug)
    return scanner.control(db, space, slug, action)


@app.get("/api/scanner/{slug}/fixture")
def scanner_fixture(slug: str):
    adapter_for(slug)
    return scanner.fixture(slug)


@app.post("/api/scanner/{slug}/import")
async def scanner_import(
    slug: str,
    request: Request,
    format: Literal["html", "json", "csv"],
    space: Space = "personal",
    db=DB,
):
    adapter = adapter_for(slug)
    objects = adapter.parse(
        await request.body(),
        "." + format,
        "Manual capture" if space == "personal" else "Demo capture",
    )
    started = scanner.now()
    from time import perf_counter

    timer = perf_counter()
    counts = scanner.import_batch(db, space, slug, objects)
    put(
        db,
        space,
        "scraper_run",
        digest(slug, started),
        {
            "slug": slug,
            "started": started,
            "status": "manual import",
            "error": None,
            "files": 1,
            "duration_ms": round((perf_counter() - timer) * 1000, 1),
            **counts,
        },
    )
    return counts


@app.get("/api/marketplaces")
def marketplaces():
    return connections()


@app.get("/api/ai/status")
def ai_status(space: Space = "personal", db=DB):
    jobs = [public(r) for r in records(db, space, "ai_job")]
    latencies = [
        r.payload["latency_seconds"] for r in records(db, space, "vision_cache")
    ]
    return diagnostics() | {
        "jobs": jobs[::-1][:30],
        "average_latency": sum(latencies) / len(latencies) if latencies else None,
        "image_cache_bytes": sum(
            p.stat().st_size
            for p in image_path(space, "").parent.glob("*.jpg")
            if p.is_file()
        ),
        "embedding_jobs": [public(r) for r in records(db, space, "embedding_job")][
            -20:
        ],
    }


@app.post("/api/images")
async def image_upload(request: Request, space: Space = "personal", db=DB):
    return {"key": store_image(db, space, await request.body())}


@app.get("/api/images/{key}")
def image_file(key: str, space: Space = "personal", db=DB):
    if not re.fullmatch("[a-f0-9]{64}", key) or not lookup(db, space, "image", key):
        raise HTTPException(404, "Image not found")
    return FileResponse(image_path(space, key), media_type="image/jpeg")


@app.post("/api/listings/{identifier}/vision")
def queue_vision(identifier: int, space: Space = "personal", db=DB):
    row = record(db, space, "listing", identifier)
    if not row.payload["image_keys"]:
        raise ValueError("Upload a photo first")
    job = services.enqueue_vision(db, space, row)
    if job is None:
        raise HTTPException(429, "Daily inference budget reached")
    return public(job)


@app.post("/api/listings/{identifier}/cache-image")
def cache_provider_image(identifier: int, space: Space = "personal", db=DB):
    row = record(db, space, "listing", identifier)
    p = row.payload
    if (
        not p["provenance"].startswith("eBay Browse ")
        or p["marketplace"] != "eBay"
        or not p["image_urls"]
    ):
        raise ValueError("No approved eBay image on this listing")
    try:
        if p.get("image_keys") and image_path(space, p["image_keys"][0]).is_file():
            return {"key": p["image_keys"][0]}
        key = store_image(db, space, ebay.image(p["image_urls"][0]))
    except IntegrationError as exc:
        raise HTTPException(502, str(exc)) from exc
    row.payload = {
        **p,
        "image_keys": [key],
        "image_hashes": [lookup(db, space, "image", key).payload["phash"]],
    }
    return {"key": key}


@app.post("/api/ai/jobs/{identifier}/cancel")
def cancel_ai(identifier: int, space: Space = "personal", db=DB):
    job = record(db, space, "ai_job", identifier)
    if job.payload["status"] in ("running", "queued"):
        job.payload = {**job.payload, "status": "cancelled"}
        row = record(db, space, "listing", job.payload["listing_id"])
        row.payload = {**row.payload, "ai_status": "cancelled"}
    return public(job)


@app.get("/api/similar/{identifier}")
def similar(identifier: int, space: Space = "personal", db=DB):
    row = record(db, space, "listing", identifier)
    keys = row.payload["image_keys"]
    semantic = bool(os.getenv("OPENCLIP_WEIGHTS"))
    if not keys and not semantic:
        raise ValueError(
            "Upload a photo for perceptual comparison, or configure OpenCLIP for text search"
        )
    query = (
        embed(db, space, image_key=keys[0] if keys else None, text=row.payload["title"])
        if semantic
        else None
    )
    hashes = [int(lookup(db, space, "image", key).payload["phash"], 16) for key in keys]
    hits = []
    for kind in ["listing", "comparable"]:
        for other in records(db, space, kind):
            if other.id == identifier or not other.payload.get("image_keys"):
                continue
            key = other.payload["image_keys"][0]
            if semantic:
                vec = embed(db, space, image_key=key)
                value = round(float(np.dot(query, vec)), 4)
            else:
                h = int(lookup(db, space, "image", key).payload["phash"], 16)
                value = 1 - min((a ^ h).bit_count() for a in hashes) / 64
            hits.append(
                {
                    "id": other.id,
                    "kind": kind,
                    "title": other.payload["title"],
                    "similarity": value,
                    "method": "OpenCLIP cosine"
                    if semantic
                    else "Perceptual hash agreement",
                }
            )
    return sorted(hits, key=lambda h: -h["similarity"])[:20]


@app.post("/api/index/{kind}/{identifier}")
def index_image(
    kind: Literal["listing", "comparable"],
    identifier: int,
    space: Space = "personal",
    db=DB,
):
    row = record(db, space, kind, identifier)
    if not row.payload["image_keys"]:
        raise ValueError("A local product photo is required")
    key = row.payload["image_keys"][0]
    embedding = image_embedding(db, space, key)
    row.payload = {**row.payload, "visual_embedding": embedding}
    return {"dimensions": len(embedding["vector"]), "method": "OpenCLIP cosine"}


@app.post("/api/scans/start")
def scan_start(recurring: bool = False, space: Space = "personal"):
    if space == "demo":
        raise ValueError("Select the personal workspace to collect real listings")
    return services.queue_scan(recurring)


@app.post("/api/scans/stop")
def scan_stop(space: Space = "personal", db=DB):
    if space == "demo":
        raise ValueError("Select the personal workspace to manage scans")
    put(
        db,
        space,
        "scheduler",
        "state",
        {**services.scan_state(db), "enabled": False, "cancel": True},
    )
    for job in records(db, space, "scan"):
        if job.payload["status"] == "queued":
            job.payload = {**job.payload, "status": "cancelled"}
    return {"enabled": False}


@app.post("/api/scans/pause")
def pause_scans(space: Space = "personal", db=DB):
    if space == "demo":
        raise ValueError("Select the personal workspace to manage scans")
    put(db, space, "scheduler", "state", {**services.scan_state(db), "enabled": False})
    return {"enabled": False, "current_scan": "allowed to finish"}


@app.get("/api/scans/status")
def scan_status(space: Space = "personal", db=DB):
    return {
        "state": services.scan_state(db) if space == "personal" else {"enabled": False},
        "history": [public(r) for r in reversed(records(db, space, "scan")[-50:])],
    }


@app.get("/api/notifications")
def notifications(space: Space = "personal", db=DB):
    return [public(r) for r in reversed(records(db, space, "notification"))]


@app.post("/api/notifications/{identifier}/read")
def read_notice(identifier: int, space: Space = "personal", db=DB):
    r = record(db, space, "notification", identifier)
    r.payload = {**r.payload, "read": True}
    return public(r)


@app.delete("/api/demo")
def remove_demo(db=DB):
    delete_demo(db)
    return {"deleted": True}


@app.delete("/api/records/{kind}/{identifier}")
def remove(
    kind: Literal["listing", "comparable", "watchlist", "brand"],
    identifier: int,
    space: Space = "personal",
    db=DB,
):
    row = record(db, space, kind, identifier)
    db.delete(row)
    return {"deleted": True}
