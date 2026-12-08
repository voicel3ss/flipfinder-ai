from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MARKETS = [
    "eBay",
    "Depop",
    "Mercari",
    "Poshmark",
    "Grailed",
    "Vinted",
    "ShopGoodwill",
    "Facebook Marketplace",
    "OfferUp",
    "ThredUp",
    "StockX",
    "GOAT",
    "The RealReal",
    "Etsy",
    "Whatnot",
    "Craigslist",
]
Money = Annotated[
    Decimal, Field(ge=0, le=100000000, decimal_places=2, allow_inf_nan=False)
]
Rate = Annotated[Decimal, Field(ge=0, lt=1, allow_inf_nan=False)]
Short = Annotated[str, Field(min_length=1, max_length=250)]
Space = Literal["demo", "personal"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def safe_url(value):
    p = urlsplit(value)
    if (
        p.scheme not in ("http", "https")
        or not p.hostname
        or p.username
        or p.password
        or len(value) > 2048
    ):
        raise ValueError("A valid HTTP(S) reference URL is required")
    return value


class Product(Model):
    item_type: Short | None = None
    market_region: Annotated[str, Field(pattern="^[A-Z]{2}$")] = "US"
    marketplace: str
    title: Short
    external_id: Short | None = None
    url: str | None = None
    brand: Short | None = None
    model: Short | None = None
    style_code: Short | None = None
    collaboration: Short | None = None
    material: Short | None = None
    category: Short | None = None
    size: Short | None = None
    color: Short | None = None
    condition: Short | None = None
    currency: Annotated[str, Field(pattern="^[A-Z]{3}$")] = "USD"
    provenance: Short = "Manual entry"
    image_keys: list[Annotated[str, Field(pattern="^[a-f0-9]{64}$")]] = Field(
        default_factory=list, max_length=8
    )
    image_urls: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("image_urls")
    @classmethod
    def image_links(cls, values):
        return [safe_url(v) for v in values]

    @field_validator("url")
    @classmethod
    def reference(cls, value):
        return safe_url(value) if value else None

    @field_validator("marketplace")
    @classmethod
    def market(cls, v):
        for name in MARKETS:
            if name.casefold() == v.casefold():
                return name
        raise ValueError("Unknown marketplace")


class Listing(Product):
    package_weight_oz: (
        Annotated[Decimal, Field(gt=0, le=1120, allow_inf_nan=False)] | None
    ) = None
    physical_item_ref: Short | None = None
    original_price: Money | None = None
    highest_bid: Money | None = None
    bid_count: int | None = Field(default=None, ge=0)
    handling: Money | None = None
    region: Short | None = None
    distance_miles: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    measurements: Short | None = None
    source_claim: Short | None = None
    description: str = Field(default="", max_length=12000)
    asking_price: Money | None = None
    shipping: Money | None = None
    purchase_tax: Money | None = None
    buyer_fees: Money | None = None
    cleaning: Money | None = None
    date_listed: datetime | None = None
    availability: Literal["available", "ended", "unknown"] = "available"
    auction: bool = False
    auction_end: datetime | None = None
    current_bid: Money | None = None
    destination: str | None = None

    @field_validator("destination")
    @classmethod
    def destination_market(cls, value):
        return cls.market(value) if value else None

    @field_validator("auction_end", "date_listed")
    @classmethod
    def timestamp(cls, value):
        return (
            value.replace(tzinfo=timezone.utc)
            if value and value.tzinfo is None
            else value
        )


class Comparable(Product):
    sale_evidence: Short | None = None
    sale_price: Annotated[Money, Field(gt=0)]
    sale_date: date
    shipping_revenue: Money | None = None
    verified: bool = False
    excluded: bool = False
    listed_date: date | None = None

    @model_validator(mode="after")
    def dates(self):
        if self.sale_date > date.today() or (
            self.listed_date and self.listed_date > self.sale_date
        ):
            raise ValueError(
                "Completed sale dates must be in the past and follow the listing date"
            )
        return self


class Brand(Model):
    name: Short
    group: Short = "Custom"
    aliases: list[Short] = []
    families: list[Short] = []
    collaborations: list[Short] = []
    style_codes: list[Short] = []
    visual_features: list[Short] = []
    risk_indicators: list[Short] = []
    max_price: Money | None = None
    priority: int = Field(default=2, ge=0, le=5)


class Watchlist(Model):
    name: Short
    mode: Literal["known", "exploration", "misspelling"] = "known"
    queries: list[Short] = Field(min_length=1, max_length=100)
    enabled: bool = True


class Fee(Model):
    minimum_marketplace: Money = Decimal(0)
    fee_tax_rate: Rate = Decimal(0)
    marketplace_tax: bool = False
    currency: Annotated[str, Field(pattern="^[A-Z]{3}$")] = "USD"
    rate: Rate = Decimal("0.10")
    processing_rate: Rate = Decimal(0)
    promotion_rate: Rate = Decimal(0)
    fixed: Money = Decimal(0)
    outbound: Money = Decimal(8)
    packaging: Money = Decimal(0)
    other: Money = Decimal(0)
    shipping_revenue: Money = Decimal(0)
    source: Short = "User-editable planning assumption"
    region: Short = "US"
    verified_on: date | None = None
    assumptions: Short = "Illustrative fees. Confirm your seller agreement."
    enabled: bool = True

    @model_validator(mode="after")
    def valid_rates(self):
        tax_multiplier = 1 + self.fee_tax_rate
        if (
            self.rate * (tax_multiplier if self.marketplace_tax else 1)
            + self.processing_rate * tax_multiplier
            + self.promotion_rate
            >= 1
        ):
            raise ValueError("Combined selling fee rate must be less than 100%")
        return self


class Settings(Model):
    market_research: bool = False
    market_detail_budget: int = Field(default=120, ge=0, le=500)
    estimated_tax_rate: Rate = Decimal("0.10")
    estimated_cleaning: Money = Decimal("2")
    estimated_pickup: Money = Decimal("5")
    depop_light_shipping: Money = Decimal("1.99")
    depop_standard_shipping: Money = Decimal("5.99")
    asking_discount: Annotated[Decimal, Field(ge=0, le=Decimal("0.50"))] = Decimal(
        "0.15"
    )
    max_price: Money = Decimal(100)
    min_profit: Money = Decimal(25)
    min_roi: float = Field(default=50, ge=0, le=10000)
    min_verified: int = Field(default=5, ge=1, le=1000)
    min_confidence: int = Field(default=70, ge=0, le=100)
    daily_budget: Money = Decimal(100)
    individual_budget: Money = Decimal(100)
    preferred_days: int = Field(default=30, ge=1, le=365)
    demand_days: Literal[30, 90, 180, 365] = 90
    profile: Literal["Low-resource", "Balanced", "High-performance"] = "Low-resource"
    model_name: str = Field(default="auto", pattern=r"^[a-zA-Z0-9_.:-]{1,100}$")
    resolution: int = Field(default=640, ge=224, le=1536)
    max_images: int = Field(default=1, ge=1, le=8)
    inference_timeout: int = Field(default=120, ge=10, le=900)
    concurrency: int = Field(default=1, ge=1, le=4)
    daily_inferences: int = Field(default=12, ge=0, le=500)
    exploration_budget: int = Field(default=3, ge=0, le=100)
    scanner_vision_percent: int = Field(default=5, ge=0, le=100)
    scan_minutes: int = Field(default=10, ge=5, le=1440)
    request_limit: int = Field(default=4, ge=1, le=40)
    daily_browse_limit: int = Field(default=100, ge=0, le=50000)
    retention_days: int = Field(default=30, ge=1, le=365)
    notifications: bool = True
    discord: bool = False
    auto_vision: bool = False
    ebay_sort: Literal["newlyListed", "endingSoonest"] = "newlyListed"
    ebay_buying: Literal["", "AUCTION", "FIXED_PRICE"] = ""
    ebay_category: Annotated[str, Field(pattern="^[0-9]{0,12}$")] = ""
    ebay_pages: int = Field(default=1, ge=1, le=10)
    feed_minutes: int = Field(default=30, ge=1, le=1440)
    auction_minutes: int = Field(default=15, ge=5, le=1440)
    desktop: bool = False
    alert_score: int = Field(default=75, ge=0, le=100)
    quiet_start: int | None = Field(default=None, ge=0, le=23)
    quiet_end: int | None = Field(default=None, ge=0, le=23)
    alert_cooldown_hours: int = Field(default=24, ge=1, le=720)
    weights: list[int] = Field(
        default=[25, 20, 20, 20, 10, 5], min_length=6, max_length=6
    )
    fees: dict[str, Fee] = {}

    @field_validator("weights")
    @classmethod
    def weight_sum(cls, values):
        if sum(values) != 100 or min(values) < 0:
            raise ValueError("Ranking weights must be nonnegative and sum to 100")
        return values

    @field_validator("fees")
    @classmethod
    def known_markets(cls, values):
        if any(k not in MARKETS for k in values):
            raise ValueError("Unknown fee marketplace")
        return values
