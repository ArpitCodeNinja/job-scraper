"""
Parses job listings out of HTML. Markup drift is treated as an expected,
recurring failure mode, not an edge case — so we keep an ordered list of
selector strategies and try each until one yields results, instead of
hard-coding a single brittle selector set.
"""
import logging
from dataclasses import dataclass, asdict

from bs4 import BeautifulSoup

from .exceptions import EmptyResultError, ParseError

logger = logging.getLogger(__name__)


@dataclass
class Listing:
    title: str
    company: str
    location: str
    url: str
    source: str
    tags: list[str]

    def to_dict(self):
        return asdict(self)


def _strategy_current(soup: BeautifulSoup) -> list[Listing]:
    """RemoteOK's markup as of this writing: rows are <tr class="job">."""
    listings = []
    rows = soup.select("tr.job")
    for row in rows:
        title_el = row.select_one("h2") or row.select_one(".company_and_position h2")
        company_el = row.select_one("h3") or row.select_one(".companyLink h3")
        if not title_el or not company_el:
            continue
        href = row.get("data-href") or row.get("data-url") or ""
        url = f"https://remoteok.com{href}" if href.startswith("/") else href
        location_el = row.select_one(".location")
        tag_els = row.select(".tag")
        listings.append(Listing(
            title=title_el.get_text(strip=True),
            company=company_el.get_text(strip=True),
            location=location_el.get_text(strip=True) if location_el else "Remote",
            url=url,
            source="html:current",
            tags=[t.get_text(strip=True) for t in tag_els],
        ))
    return listings


def _strategy_legacy_fallback(soup: BeautifulSoup) -> list[Listing]:
    """A looser, more permissive pass in case class names shift — matches
    on structural role (table rows with a link + two headings) rather than
    exact class names. Lower precision, but survives cosmetic rebrands."""
    listings = []
    for row in soup.find_all("tr"):
        headings = row.find_all(["h2", "h3"])
        link = row.find("a", href=True)
        if len(headings) < 2 or not link:
            continue
        listings.append(Listing(
            title=headings[0].get_text(strip=True),
            company=headings[1].get_text(strip=True),
            location="Remote",
            url=link["href"],
            source="html:legacy_fallback",
            tags=[],
        ))
    return listings


# Ordered strategies: most specific / highest-confidence first.
STRATEGIES = [_strategy_current, _strategy_legacy_fallback]


def parse_html(html: str) -> list[Listing]:
    soup = BeautifulSoup(html, "html.parser")

    for strategy in STRATEGIES:
        try:
            listings = strategy(soup)
        except Exception as exc:  # a single bad row shouldn't kill the run
            logger.warning("Strategy %s raised: %s", strategy.__name__, exc)
            continue
        if listings:
            logger.info(
                "Parsed %d listings using strategy=%s",
                len(listings), strategy.__name__,
            )
            return listings

    if len(html) < 500:
        raise ParseError("Response body suspiciously short — likely not a real page")

    raise EmptyResultError("No strategy matched — markup has likely changed")


def parse_api_json(payload: list[dict]) -> list[Listing]:
    """Parse the fallback JSON API response. RemoteOK's API returns a legal
    disclaimer as the first element of the array, which we skip."""
    listings = []
    for item in payload:
        if "id" not in item or "position" not in item:
            continue  # skip the disclaimer entry
        listings.append(Listing(
            title=item.get("position", "Unknown"),
            company=item.get("company", "Unknown"),
            location=item.get("location") or "Remote",
            url=item.get("url", ""),
            source="api_fallback",
            tags=item.get("tags", []),
        ))
    if not listings:
        raise EmptyResultError("API fallback returned no usable listings")
    return listings
