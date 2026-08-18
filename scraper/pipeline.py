"""
Orchestrates one ingestion run:

  1. Try the primary HTML source (real browser-like session, paced, rotated).
  2. If that fails (blocked, empty, unparseable) after retries, fail over
     to the public JSON API — same data, different access pattern, so a
     block on one doesn't take down the whole pipeline.
  3. Log the outcome either way. Nothing fails silently.
"""
import logging
import time

import requests

from . import config, parser, storage
from .exceptions import IngestionError
from .identity import IdentityPool
from .transport import fetch

logger = logging.getLogger(__name__)


def _try_html(pool: IdentityPool):
    resp = fetch(config.HTML_URL, pool)
    return parser.parse_html(resp.text)


def _try_api_fallback(pool: IdentityPool):
    resp = fetch(config.API_FALLBACK_URL, pool)
    payload = resp.json()
    return parser.parse_api_json(payload)


def run_once() -> dict:
    """Runs one ingestion pass. Always returns a summary dict and never
    raises — callers (cron, API endpoint) can rely on that."""
    started_at = time.time()
    pool = IdentityPool()

    # --- Primary: HTML scrape ---
    try:
        listings = _try_html(pool)
        storage.upsert_listings(listings)
        finished_at = time.time()
        storage.log_run(started_at, finished_at, "success", "html", len(listings))
        logger.info("Run succeeded via HTML: %d listings", len(listings))
        return {
            "status": "success", "source_used": "html",
            "listings_found": len(listings), "error": None,
        }
    except IngestionError as exc:
        logger.warning("Primary HTML source failed: %s — falling back to API", exc)
        primary_error = str(exc)
    except requests.RequestException as exc:
        logger.warning("Primary HTML source network failure: %s — falling back to API", exc)
        primary_error = str(exc)

    # --- Fallback: public JSON API ---
    try:
        listings = _try_api_fallback(pool)
        storage.upsert_listings(listings)
        finished_at = time.time()
        storage.log_run(
            started_at, finished_at, "fallback_success", "api_fallback",
            len(listings), error=f"html_failed: {primary_error}",
        )
        logger.info("Run succeeded via API fallback: %d listings", len(listings))
        return {
            "status": "fallback_success", "source_used": "api_fallback",
            "listings_found": len(listings), "error": f"html_failed: {primary_error}",
        }
    except (IngestionError, requests.RequestException) as exc:
        finished_at = time.time()
        error_msg = f"html_failed: {primary_error} | api_failed: {exc}"
        storage.log_run(started_at, finished_at, "failure", "none", 0, error=error_msg)
        logger.error("Run failed on both sources: %s", error_msg)
        return {
            "status": "failure", "source_used": "none",
            "listings_found": 0, "error": error_msg,
        }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    result = run_once()
    print(result)
