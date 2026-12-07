"""Read-only marketplace collection. Remote hosts are fixed by the eBay environment."""

import os
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from threading import Lock
from urllib.parse import quote, urlsplit

import httpx
from sqlalchemy import text

from .catalog import parse_file, prefs
from .database import Session, lookup, put
from .schema import MARKETS, Comparable, Listing


class IntegrationError(RuntimeError):
    pass


def quota_state(db, env):
    row = lookup(db, "system", "ebay_quota", env)
    state = dict(row.payload) if row else {"blocked_until": 0}
    today = datetime.now(timezone.utc).date().isoformat()
    if state.get("day") != today:
        state.update(day=today, used=0)
    return state


def reserve_request(env, blocked_until=None):
    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        state = quota_state(db, env)
        if blocked_until is not None:
            state["blocked_until"] = blocked_until
        else:
            if state["blocked_until"] > time.time():
                raise IntegrationError("eBay rate limit cooldown is active")
            if state["used"] >= prefs(db, "personal").daily_browse_limit:
                raise IntegrationError("Local daily eBay Browse request budget reached")
            state["used"] += 1
        put(db, "system", "ebay_quota", env, state)


class Ebay:
    def __init__(self, client=None, quota=None):
        self.quota = quota
        self.env = os.getenv("EBAY_ENV", "sandbox")
        if self.env not in ("sandbox", "production"):
            raise ValueError("EBAY_ENV must be sandbox or production")
        self.host = (
            "https://api.sandbox.ebay.com"
            if self.env == "sandbox"
            else "https://api.ebay.com"
        )
        prefix = "EBAY_" + self.env.upper()
        self.credentials = (
            os.getenv(prefix + "_CLIENT_ID", ""),
            os.getenv(prefix + "_CLIENT_SECRET", ""),
        )
        self.market = os.getenv("EBAY_MARKETPLACE", "EBAY_US")
        self.http = client or httpx.Client(
            timeout=18, trust_env=False, follow_redirects=False
        )
        self.token = ""
        self.expiry = 0
        self.blocked_until = 0
        self.lock = Lock()

    def authorize(self):
        with self.lock:
            if self.token and time.monotonic() < self.expiry:
                return self.token
            if not all(self.credentials):
                raise IntegrationError(
                    f"Missing eBay {self.env} application credentials"
                )
            res = self.http.post(
                self.host + "/identity/v1/oauth2/token",
                auth=self.credentials,
                data={
                    "grant_type": "client_credentials",
                    "scope": "https://api.ebay.com/oauth/api_scope",
                },
            )
            if res.status_code != 200:
                raise IntegrationError(
                    f"eBay OAuth failed (HTTP {res.status_code}). Check the selected environment and approval."
                )
            data = res.json()
            self.token = data["access_token"]
            self.expiry = time.monotonic() + max(0, int(data["expires_in"]) - 90)
            return self.token

    def get(self, path, params=None):
        if time.time() < self.blocked_until:
            raise IntegrationError("eBay rate limit cooldown is active")
        for attempt in range(3):
            token = self.authorize()
            if self.quota:
                self.quota(self.env)
            try:
                res = self.http.get(
                    self.host + "/buy/browse/v1/" + path,
                    params=params,
                    headers={
                        "Authorization": "Bearer " + token,
                        "X-EBAY-C-MARKETPLACE-ID": self.market,
                    },
                )
            except httpx.TransportError as exc:
                if attempt == 2:
                    raise IntegrationError(
                        "eBay connection failed after three attempts"
                    ) from exc
                time.sleep(0.5 * 2**attempt)
                continue
            if res.status_code == 429:
                try:
                    delay = max(60, int(res.headers.get("Retry-After", "900")))
                except ValueError:
                    try:
                        delay = max(
                            60,
                            round(
                                parsedate_to_datetime(
                                    res.headers["Retry-After"]
                                ).timestamp()
                                - time.time()
                            ),
                        )
                    except (TypeError, ValueError, OverflowError):
                        delay = 900
                self.blocked_until = time.time() + delay
                if self.quota:
                    self.quota(self.env, self.blocked_until)
                raise IntegrationError(
                    f"eBay rate limited requests. Cooldown {delay} seconds."
                )
            if res.status_code == 401 and attempt == 0:
                self.expiry = 0
                continue
            if res.status_code >= 500 and attempt < 2:
                time.sleep(0.5 * 2**attempt)
                continue
            if res.status_code != 200:
                raise IntegrationError(
                    f"eBay Browse returned HTTP {res.status_code}. Check permissions and filters."
                )
            return res.json()

    def search(
        self,
        query="",
        category=None,
        minimum=None,
        maximum=None,
        sort="newlyListed",
        buying=None,
        offset=0,
        limit=50,
        currency="USD",
    ):
        params = {"sort": sort, "limit": min(200, limit), "offset": offset}
        if query:
            params["q"] = query
        if category:
            params["category_ids"] = category
        filters = []
        if minimum is not None or maximum is not None:
            filters += [
                f"price:[{minimum if minimum is not None else ''}..{maximum if maximum is not None else ''}]",
                "priceCurrency:" + currency,
            ]
        if buying:
            filters.append("buyingOptions:{" + buying + "}")
        if filters:
            params["filter"] = ",".join(filters)
        data = self.get("item_summary/search", params)
        return [self.normalize(i) for i in data.get("itemSummaries", [])], bool(
            data.get("next")
        )

    def detail(self, external_id):
        return self.normalize(self.get("item/" + quote(external_id, safe="")))

    def image(self, url):
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or parts.netloc != "i.ebayimg.com"
            or not parts.path.startswith("/images/")
            or parts.query
            or parts.fragment
        ):
            raise IntegrationError("Unsupported eBay image reference")
        with self.http.stream("GET", url) as response:
            if response.status_code != 200 or response.headers.get(
                "Content-Type", ""
            ).split(";")[0] not in ("image/jpeg", "image/png", "image/webp"):
                raise IntegrationError("eBay image unavailable or unsupported")
            content = bytearray()
            for chunk in response.iter_bytes(65536):
                content.extend(chunk)
                if len(content) > 8 * 1024 * 1024:
                    raise IntegrationError("eBay image exceeds 8 MiB")
        return bytes(content)

    def normalize(self, item):
        price = item.get("price") or {}
        bid = item.get("currentBidPrice") or {}
        currency = price.get("currency") or bid.get("currency")
        if not currency:
            raise IntegrationError("Listing lacks a price currency")
        options = item.get("shippingOptions") or []
        shipping = options[0].get("shippingCost", {}) if options else {}
        image = (item.get("image") or {}).get("imageUrl")
        categories = item.get("categories") or []
        return Listing(
            marketplace="eBay",
            external_id=item["itemId"],
            title=item["title"],
            url=item.get("itemWebUrl"),
            description=item.get("shortDescription") or "",
            asking_price=price.get("value"),
            currency=currency,
            shipping=shipping.get("value")
            if shipping.get("currency") == currency
            else None,
            date_listed=item.get("itemCreationDate"),
            auction="AUCTION" in item.get("buyingOptions", []),
            bid_count=item.get("bidCount"),
            auction_end=item.get("itemEndDate"),
            current_bid=bid.get("value") if bid.get("currency") == currency else None,
            category=categories[-1]["categoryName"] if categories else None,
            condition=item.get("condition"),
            image_urls=[image]
            if image and urlsplit(image).hostname == "i.ebayimg.com"
            else [],
            provenance="eBay Browse " + self.env,
        )


ebay = Ebay(quota=reserve_request)


def feed_files():
    source = os.getenv("FLIPFINDER_FEED_DIR")
    if not source:
        return []
    base = Path(source).resolve(strict=True)
    return sorted(
        p
        for p in base.iterdir()
        if p.is_file()
        and p.resolve().parent == base
        and p.suffix.lower() in (".csv", ".json")
    )


def read_feed(path):
    if path.stat().st_size > 4 * 1024 * 1024:
        raise IntegrationError("Feed exceeds 4 MiB")
    model = Comparable if path.name.startswith("sales-") else Listing
    rows = parse_file(path.read_bytes(), path.suffix, model)
    return [
        r.model_copy(update={"provenance": "Authorized local feed: " + path.name[:170]})
        for r in rows
    ]


def connections():
    authorized = bool(os.getenv("FLIPFINDER_FEED_DIR"))
    with Session() as db:
        quota = quota_state(db, ebay.env)
        limit = prefs(db, "personal").daily_browse_limit
    return [
        {
            "name": m,
            "manual": True,
            "authorized_feed": authorized,
            "active_search": m == "eBay" and all(ebay.credentials),
            "completed_sales": "Manual / authorized feed",
            "environment": ebay.env if m == "eBay" else None,
            "status": (
                "Credentials configured"
                if all(ebay.credentials)
                else "Credentials required"
            )
            if m == "eBay"
            else "Import available",
            "rate_limit_until": max(ebay.blocked_until, quota["blocked_until"])
            if m == "eBay"
            else None,
            "daily_requests_used": quota["used"] if m == "eBay" else None,
            "daily_request_limit": limit if m == "eBay" else None,
        }
        for m in MARKETS
    ]
