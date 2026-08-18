"""
Transport layer: wraps a single HTTP GET with retry + exponential backoff,
and classifies the response so callers can tell "blocked" apart from
"genuinely empty" apart from "transient network blip".
"""
import logging
import random
import time

import requests

from . import config
from .exceptions import BlockedError
from .identity import IdentityPool

logger = logging.getLogger(__name__)

# Status codes and response signals that indicate an active block rather
# than a normal error.
BLOCK_STATUS_CODES = {403, 429, 503}
CAPTCHA_MARKERS = (
    "captcha", "are you human", "verify you are a human",
    "cloudflare", "just a moment", "attention required",
    "turnstile", "enable javascript",
)


def _looks_blocked(resp: requests.Response) -> bool:
    if resp.status_code in BLOCK_STATUS_CODES:
        return True
    body_sample = resp.text[:2000].lower() if resp.text else ""
    return any(marker in body_sample for marker in CAPTCHA_MARKERS)


def fetch(url: str, pool: IdentityPool) -> requests.Response:
    """Fetch a URL with pacing, rotation, and retry/backoff.

    Raises BlockedError if all retries are exhausted while still looking
    blocked, so the caller can decide to fail over to a fallback source.
    """
    last_exc: Exception | None = None

    for attempt in range(config.MAX_RETRIES):
        identity = pool.current()

        # Pace every request, including the first — a burst-then-pause
        # pattern is as detectable as no pacing at all.
        delay = config.jittered_delay()
        logger.debug("Sleeping %.1fs before request (attempt %d)", delay, attempt + 1)
        time.sleep(delay)

        try:
            resp = identity.get(url)
        except requests.RequestException as exc:
            last_exc = exc
            logger.warning("Network error on attempt %d: %s", attempt + 1, exc)
            backoff = config.BACKOFF_BASE_SECONDS * (2 ** attempt) + random.uniform(0, 1)
            time.sleep(backoff)
            continue

        if _looks_blocked(resp):
            logger.warning(
                "Block signal detected (status=%d) on attempt %d",
                resp.status_code, attempt + 1,
            )
            pool.force_rotate()
            backoff = config.BACKOFF_BASE_SECONDS * (2 ** attempt) + random.uniform(0, 1)
            time.sleep(backoff)
            last_exc = BlockedError(f"status={resp.status_code}")
            continue

        if resp.status_code >= 400:
            last_exc = IOError(f"HTTP {resp.status_code}")
            logger.warning("HTTP error %d on attempt %d", resp.status_code, attempt + 1)
            continue

        return resp

    raise BlockedError(
        f"Exhausted {config.MAX_RETRIES} retries fetching {url}"
    ) from last_exc
