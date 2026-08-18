# Job Ingestion Pipeline — Demo

A job-listing ingestion pipeline built to survive a source that's actively
trying to detect and block automated clients: identity rotation, paced
requests, session management, retry/backoff, markup-drift resilience, and a
fallback to a structurally different access path (public API) when the
primary path (HTML scrape) gets blocked.

**Target source (per the assignment's scope guardrail — low-risk, public,
no ToS-violating account use):** [RemoteOK](https://remoteok.com), scraped
via its public HTML listings page with fallback to its public JSON API.

See [`docs/DESIGN.md`](docs/DESIGN.md) for the full design writeup
(detection surface, ingestion strategy, resilience, ethical line) and
[`DECISIONS.md`](DECISIONS.md) for the 1-page decisions summary.

## Project layout

```
scraper/
  config.py      — identity pool, pacing, retry/session config
  identity.py    — rotating Session/UA pool
  transport.py   — retry + backoff + block detection wrapper around requests
  parser.py      — multi-strategy HTML parser + API JSON parser
  pipeline.py    — orchestrates HTML-first, API-fallback, logs every run
  storage.py     — SQLite: listings + run log
api/
  main.py        — FastAPI dashboard + /run, /api/listings, /api/runs
  templates/     — dashboard HTML
tests/           — unit tests against local fixtures (no live network needed)
fixtures/        — sample HTML (clean + "drifted" markup) and API JSON
docs/DESIGN.md   — full design document
```

## Running locally

```bash
pip install -r requirements.txt
uvicorn api.main:app --reload --port 8000
```

Open `http://localhost:8000` — click **"Run ingestion now"** to trigger a
live pipeline run (requires outbound network access to remoteok.com), or
inspect `/api/listings` and `/api/runs` directly.

## Running tests

```bash
pip install pytest
pytest tests/ -v
```

Tests run entirely against local fixtures (`fixtures/`) — including one
with deliberately "drifted" markup (different class names) to prove the
parser's structural fallback strategy actually degrades gracefully instead
of just looking like it does on paper — and mock the network layer for
pipeline/fallback tests, so no live requests are needed to verify the core
logic.

## Deploying

**Render (recommended, free tier):**
1. Push this repo to GitHub.
2. In Render: New → Web Service → connect the repo. `render.yaml` in this
   repo configures the build/start commands automatically (Render's
   "Blueprint" flow will pick it up).
3. Once live, hit the deployed URL and click "Run ingestion now" to trigger
   a real run against RemoteOK.

**Railway:** connect the repo, Railway will detect `Procfile` automatically.

**Scheduling ongoing runs:** the commented-out `cron` service block in
`render.yaml` runs `python -m scraper.pipeline` on a schedule instead of
relying on manual dashboard clicks — enable it once you've confirmed the
pipeline works against the live site.

## Known limitation

No IP/proxy rotation — every request comes from one IP. Fine for this
low-risk demo source; the single biggest gap for a genuinely adversarial
target (see `DECISIONS.md` §2 and `docs/DESIGN.md` §2).
