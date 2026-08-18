import sys
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parent.parent))

import scraper.storage as storage

# Point storage at a throwaway DB for tests
storage.DB_PATH = Path("/tmp/test_pipeline.db")
storage.DB_PATH.unlink(missing_ok=True)

from scraper import pipeline
from scraper.exceptions import BlockedError

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _fake_response(text=None, json_data=None, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text or ""
    resp.json.return_value = json_data
    return resp


def test_pipeline_falls_back_to_api_when_html_blocked():
    """If the HTML source is blocked, the pipeline should transparently
    fail over to the API and still report success."""
    html_resp = _fake_response(status_code=403, text="Please verify you are a human")
    import json as _json
    api_payload = _json.loads((FIXTURES / "remoteok_api_sample.json").read_text())
    api_resp = _fake_response(json_data=api_payload)

    with patch("scraper.pipeline.fetch") as mock_fetch:
        # First call (HTML) raises BlockedError after internal retries;
        # second call (API fallback) succeeds.
        mock_fetch.side_effect = [BlockedError("status=403"), api_resp]
        result = pipeline.run_once()

    assert result["status"] == "fallback_success"
    assert result["source_used"] == "api_fallback"
    assert result["listings_found"] == 2


def test_pipeline_reports_failure_when_both_sources_down():
    with patch("scraper.pipeline.fetch") as mock_fetch:
        mock_fetch.side_effect = [BlockedError("status=403"), BlockedError("status=503")]
        result = pipeline.run_once()

    assert result["status"] == "failure"
    assert result["source_used"] == "none"
    assert result["listings_found"] == 0


def test_pipeline_success_via_html_logs_run():
    html = (FIXTURES / "remoteok_sample.html").read_text()
    html_resp = _fake_response(text=html)

    with patch("scraper.pipeline.fetch") as mock_fetch:
        mock_fetch.return_value = html_resp
        result = pipeline.run_once()

    assert result["status"] == "success"
    assert result["source_used"] == "html"
    assert result["listings_found"] == 2

    runs = storage.recent_runs(limit=1)
    assert runs[0]["status"] == "success"
