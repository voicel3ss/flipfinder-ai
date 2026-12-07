"""Measure local parser, persistence and valuation throughput on a disposable database."""

import json
import os
import sys
import tempfile
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    with tempfile.TemporaryDirectory(prefix="flipfinder-benchmark-") as work:
        os.environ["FLIPFINDER_DATA"] = work
        from backend.app.catalog import initialize
        from backend.app.database import Session, engine
        from backend.app.scrapers.manager import import_batch
        from backend.app.scrapers.registry import ADAPTERS

        initialize()
        payload = json.dumps(
            [
                {
                    "external_id": f"bench-{i}",
                    "title": "Carhartt Detroit Jacket",
                    "currency": "USD",
                    "price": 35,
                    "availability": "available",
                    "brand": "Carhartt",
                    "model": "Detroit Jacket",
                    "category": "Jackets",
                    "size": "M",
                    "condition": "Good",
                    "shipping": 5,
                    "cleaning": 1,
                    "buyer_fees": 1,
                    "purchase_tax": 2,
                }
                for i in range(500)
            ]
        ).encode()
        try:
            for label in ("first pass", "unchanged replay"):
                start = perf_counter()
                batch = ADAPTERS["depop"].parse(payload, ".json", "Synthetic benchmark")
                parsed = perf_counter()
                with Session.begin() as db:
                    counts = import_batch(db, "demo", "depop", batch)
                elapsed = perf_counter() - start
                print(
                    f"{label}: {len(batch)} rows, parse {parsed - start:.3f}s, total {elapsed:.3f}s, {len(batch) / elapsed:.1f} rows/s, {counts}"
                )
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
