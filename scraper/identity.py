"""
Manages a pool of "identities" — each one a requests.Session bound to a
fixed User-Agent/header set, reused for a limited number of requests before
being retired and replaced.

Why sessions at all: a real browser keeps cookies, connection pooling, and
TLS session tickets consistent across a visit. Firing off bare, cookie-less
requests one after another is a stronger tell than almost anything else.
"""
import logging
import requests

from . import config

logger = logging.getLogger(__name__)


class Identity:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(config.random_headers())
        self.requests_made = 0

    def is_exhausted(self) -> bool:
        return self.requests_made >= config.REQUESTS_PER_IDENTITY

    def get(self, url: str, timeout: float = 15.0) -> requests.Response:
        self.requests_made += 1
        return self.session.get(url, timeout=timeout)


class IdentityPool:
    """Hands out the current identity and rotates it out when exhausted."""

    def __init__(self):
        self._current: Identity | None = None

    def current(self) -> Identity:
        if self._current is None or self._current.is_exhausted():
            self._rotate()
        return self._current

    def _rotate(self):
        old = self._current
        self._current = Identity()
        if old is not None:
            logger.info(
                "Rotating identity after %d requests", old.requests_made
            )
        else:
            logger.info("Initialized first identity")

    def force_rotate(self):
        """Called when a request comes back looking like a block — burn
        the identity immediately rather than waiting for it to exhaust
        naturally."""
        logger.warning("Forcing identity rotation due to suspected block")
        self._current = None
