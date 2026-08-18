import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from scraper import parser
from scraper.exceptions import EmptyResultError, ParseError

FIXTURES = Path(__file__).parent.parent / "fixtures"


def test_parse_html_current_markup():
    html = (FIXTURES / "remoteok_sample.html").read_text()
    listings = parser.parse_html(html)
    assert len(listings) == 2
    assert listings[0].title == "Senior Backend Engineer"
    assert listings[0].company == "Acme Corp"
    assert listings[0].source == "html:current"
    assert "python" in listings[0].tags


def test_parse_html_survives_markup_drift():
    """When class names change, the legacy structural fallback strategy
    should still extract something rather than returning zero results."""
    html = (FIXTURES / "remoteok_drifted.html").read_text()
    listings = parser.parse_html(html)
    assert len(listings) == 1
    assert listings[0].title == "Platform Engineer"
    assert listings[0].source == "html:legacy_fallback"


def test_parse_html_raises_on_totally_empty_page():
    with pytest.raises((EmptyResultError, ParseError)):
        parser.parse_html("<html><body>Nothing here</body></html>")


def test_parse_html_raises_on_suspiciously_short_response():
    with pytest.raises(ParseError):
        parser.parse_html("<html></html>")


def test_parse_api_json_skips_disclaimer_entry():
    payload = json.loads((FIXTURES / "remoteok_api_sample.json").read_text())
    listings = parser.parse_api_json(payload)
    assert len(listings) == 2
    assert listings[0].source == "api_fallback"
    assert listings[0].company == "Acme Corp"


def test_parse_api_json_raises_on_empty():
    with pytest.raises(EmptyResultError):
        parser.parse_api_json([{"legal": "just the disclaimer"}])
