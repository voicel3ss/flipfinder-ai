from importlib import import_module

import yaml

from ..database import ROOT

POLICIES = yaml.safe_load(
    (ROOT / "config/marketplace_permissions.yaml").read_text(encoding="utf8")
)

SLUGS = [
    "depop",
    "ebay",
    "mercari",
    "poshmark",
    "grailed",
    "vinted",
    "shopgoodwill",
    "facebook_marketplace",
    "offerup",
    "thredup",
    "stockx",
    "goat",
    "therealreal",
    "etsy",
    "whatnot",
    "craigslist",
]
ADAPTERS = {
    slug: import_module(f".marketplaces.{slug}", __package__).Adapter()
    for slug in SLUGS
}
