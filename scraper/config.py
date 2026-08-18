"""
Configuration for the ingestion pipeline: identity pool, pacing, endpoints.

Everything here is deliberately centralized so the anti-detection posture
(user agents, delay ranges, retry policy) can be tuned in one place without
touching scraping logic.
"""
import random

# --- Target ---
SOURCE_NAME = "remoteok"
HTML_URL = "https://remoteok.com/remote-dev-jobs"
# Public fallback API (documented, low-risk, no auth) used when HTML
# scraping is blocked, empty, or the markup no longer parses.
API_FALLBACK_URL = "https://remoteok.com/api"

# --- Identity rotation ---
# A small pool of realistic, current desktop UAs. In production this would
# be sourced from a maintained UA-rotation library and periodically refreshed,
# since stale UAs are themselves a fingerprint.
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 "
    "Firefox/125.0",
]

def random_headers() -> dict:
    """Build a header set that matches what a real browser sends, not just
    a bare User-Agent (a lone UA with nothing else is itself a signal)."""
    ua = random.choice(USER_AGENTS)
    return {
        "User-Agent": ua,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                  "image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Cache-Control": "max-age=0",
    }

# --- Pacing ---
# Randomized delay range between requests, in seconds. A fixed delay is a
# fingerprint in itself; jitter approximates human variance.
MIN_DELAY_SECONDS = 4.0
MAX_DELAY_SECONDS = 11.0

def jittered_delay() -> float:
    return random.uniform(MIN_DELAY_SECONDS, MAX_DELAY_SECONDS)

# --- Retry policy ---
MAX_RETRIES = 3
BACKOFF_BASE_SECONDS = 2.0  # exponential: base * 2^attempt, plus jitter

# --- Session lifetime ---
# How many requests a single "identity" (session + UA + headers) is used for
# before rotating to a fresh one. Reusing one identity forever looks like a
# scraper; rotating on every single request looks like a botnet. Somewhere
# in between mimics a real user's browsing session.
REQUESTS_PER_IDENTITY = 8
