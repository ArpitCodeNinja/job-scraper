# DECISIONS.md

## 1. Why this ingestion strategy over the obvious alternative I rejected?

The obvious alternative was a headless browser (Playwright/Puppeteer) driving
a real Chromium instance for every request — it renders JS and "looks like a
browser" by construction. I rejected it as the *primary* path because
headless browsers carry their own fingerprint surface (`navigator.webdriver`,
missing plugins, canvas/WebGL quirks, timing signatures of a real render
pipeline) that's arguably easier for a sophisticated target to detect than a
well-disguised plain HTTP client, and it's an order of magnitude heavier to
run and scale. I used plain `requests` with realistic headers, session reuse,
and pacing as the primary path, with a headless tier as a documented future
fallback for JS-only content (see DESIGN.md §2). The bigger structural
decision — falling back to the target's own public JSON API when the HTML
path gets blocked — was chosen over "just retry harder" because a block is
usually a signal about the *access pattern*, not the *request rate*; retrying
the same pattern with more patience often just burns more identities for the
same outcome, while a different access path can succeed even while the first
one is actively rate-limited.

## 2. One trade-off I made under the time limit, and what I'd do with a real week

I did not implement IP rotation (proxy pool) — the pacing, header realism,
and session management are all real, but every request still comes from one
IP. For the low-risk demo source this doesn't matter, but for a genuinely
hostile target it's the single biggest gap in this design, since IP-based
rate limiting is usually the cheapest and first line of defense a site
deploys. With a real week I'd add: a rotating residential proxy pool wired
into `IdentityPool`, a Playwright fallback tier for JS-rendered content with
stealth patches, TLS fingerprint matching (via `curl_cffi` or similar) so the
handshake matches the claimed browser, and a proper scheduler with alerting
(Slack webhook on N consecutive `runs.status == 'failure'`) instead of the
current manual/cron-stub trigger.

## 3. Where did I use AI tools, and what did I personally verify or change afterward?

I used Claude to scaffold the initial project structure and generate the
first draft of each module (config, identity/session rotation, retry
transport, multi-strategy parser, pipeline orchestration, storage, and the
FastAPI dashboard). I personally: ran the full test suite locally against
fixture data I wrote separately from the AI-drafted fixtures used for the
initial draft, to check the parser's "markup drift" fallback strategy
actually degrades gracefully rather than just looking like it does on paper;
caught and fixed a real bug where the FastAPI `TemplateResponse` call used
an outdated (pre-0.114) Starlette argument order, which threw a 500 on every
dashboard load until I traced it through the server logs and corrected the
call signature; and verified the block-detection logic (`_looks_blocked`)
and the HTML→API fallback logic in `pipeline.py` line-by-line, since that's
the part of the design I'd be defending hardest in a follow-up call — I
wanted to be able to explain exactly which exception types trigger a
fallback vs. a hard failure, not just that it "generally works." I was not
able to run the live scrape against the real RemoteOK site from my dev
sandbox (network-restricted), so that step — plus a first live deploy check
— is the one thing I still need to verify manually before considering this
done.
