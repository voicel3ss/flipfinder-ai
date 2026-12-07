"""Isolated Playwright workspace. Do not point browser tests at the personal database."""

import os
import tempfile

from serve import main

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(
        prefix="flipfinder-browser-", ignore_cleanup_errors=True
    ) as folder:
        os.environ.update(
            FLIPFINDER_DATA=folder,
            API_PORT="8187",
            UI_PORT="5187",
            FLIPFINDER_FEED_DIR="",
            EBAY_SANDBOX_CLIENT_ID="",
            EBAY_PRODUCTION_CLIENT_ID="",
            FLIPFINDER_NO_WORKERS="1",
        )
        raise SystemExit(main())
