# Design Document — Job Listing Ingestion Pipeline

## 0. Scope note

Per the assignment's scope guardrail, the live demo runs against a
low-risk, public source (RemoteOK — a job board with no login wall and a
documented public API) rather than a platform like LinkedIn where scraping
would breach a real account's ToS. The architecture below is written to
generalize to a harder target; the specific evasion techniques described
are the same class of technique that would be needed for LinkedIn/Indeed,
just exercised here against a source where getting them wrong costs
nothing but a failed test run.

---

## 1. Detection surface

What actually gives an automated client away, roughly in order of how
cheap it is for the target site to check:

| Signal | What it looks like | How this design accounts for it |
|---|---|---|
| **Missing/generic headers** | Bare `User-Agent`, no `Accept-Language`, no `Sec-Fetch-*` | `config.random_headers()` sends a full, internally-consistent browser header set, not just a UA string |
| **Static/stale User-Agent** | Same UA on every request, or an outdated one that flags as "known bot" | UA drawn from a small rotating pool (`config.USER_AGENTS`), refreshed periodically in a real deployment |
| **No cookie/session continuity** | Every request looks like a fresh incognito tab | `Identity` wraps a `requests.Session`, reused across several requests, then retired — mimicking a real visit rather than either "one session forever" or "no session at all" |
| **Uniform request timing** | Requests fired at a fixed interval (e.g. exactly every 2.000s) | `jittered_delay()` randomizes 4–11s between requests; no fixed cadence |
| **Burst-then-silence pattern** | Ten requests in one second, then nothing for an hour | Pacing is applied per-request, not just between batches |
| **IP-based rate limiting** | Many requests from one IP in a short window | Out of scope for this demo (would need a proxy/residential-IP pool in production — see §2) but the pacing and identity rotation are designed to slot in front of one |
| **TLS/HTTP fingerprinting (JA3, header order)** | `requests`' TLS handshake doesn't match a real Chrome/Firefox fingerprint | Not solved by `requests` alone; noted as a known gap, see §2 "what I'd do with more time" |
| **Headless browser fingerprints** (`navigator.webdriver`, missing plugins, canvas/WebGL anomalies) | N/A here — this pipeline uses plain HTTP requests, not a headless browser, specifically to avoid this entire signal class | If a target requires JS rendering, this becomes the dominant concern; see §2 |
| **CAPTCHA / interstitial challenge pages** | Response body contains a challenge instead of content | `transport._looks_blocked()` scans for CAPTCHA markers and treats them as a block signal, not a parse failure |
| **Behavioral signals** (no mouse movement, no scroll, instant form fills) | Only relevant to JS-rendered/headless flows | Not applicable to the current HTTP-only approach |

---

## 2. Ingestion strategy

**Core approach:** plain HTTP requests (not a headless browser) against
the rendered HTML page, styled to look like a real browser visit —
rotating identity, paced, session-aware — with a **fallback to a
different access pattern entirely** (the public JSON API) when the
primary path gets blocked.

- **Rotation:** identities (UA + header set + session) rotate every
  `REQUESTS_PER_IDENTITY` (8) requests, or immediately if a block is
  detected (`IdentityPool.force_rotate`). Neither "rotate every request"
  nor "never rotate" mimics a real user — both are themselves
  fingerprints.
- **Pacing:** every request sleeps a random 4–11s first. This is
  deliberately conservative; for a real production job board scrape at
  scale, this would be tuned against the specific target's observed
  rate-limit thresholds.
- **Session/identity management:** see `scraper/identity.py`. Each
  identity is a `requests.Session`, so cookies set by the target persist
  naturally across its lifetime, the way a browser tab would.
- **Fallback (plan B):** `scraper/pipeline.py` tries the HTML source
  first; on `BlockedError`, `EmptyResultError`, or `ParseError` after
  retries, it fails over to the public API endpoint. This is the direct
  answer to "what's your plan B when the primary approach gets shut down
  in a week" — the fallback isn't a retry of the same method, it's a
  structurally different access path, so whatever triggered the block
  on path A doesn't necessarily apply to path B.
- **What I'd add for a genuinely hostile target (LinkedIn-class):**
  - A **residential/rotating proxy pool**, since IP-based rate limiting
    is the cheapest and most common block a target site can apply, and
    no amount of header/timing polish fixes a burned IP.
  - A **headless browser (Playwright) fallback tier** for any content
    that's JS-rendered, with stealth patches (`navigator.webdriver`
    removal, consistent canvas fingerprint) — only used when plain HTTP
    can't get the content, since headless browsers are themselves easier
    to fingerprint than a bare HTTP client.
  - **TLS fingerprint matching** (e.g. `curl_cffi` or similar) so the
    handshake matches the claimed User-Agent's real browser, not
    Python's default `requests`/OpenSSL fingerprint.

---

## 3. Resilience

Three failure modes, each with a distinct response:

1. **Markup changes overnight.** `parser.py` tries an ordered list of
   selector strategies (`STRATEGIES`), from most specific to a looser
   structural fallback that matches on DOM shape (rows containing two
   headings and a link) rather than exact class names. A cosmetic
   rebrand that only changes class names still parses; a genuine
   structural change raises `EmptyResultError`, which is loud, not
   silent — see `storage.log_run`.
2. **Rate-limited / blocked mid-run.** `transport.fetch()` retries with
   exponential backoff, forces an identity rotation on any block signal,
   and after exhausting retries raises `BlockedError` — which
   `pipeline.run_once()` catches to trigger the API fallback.
3. **Empty response.** Distinguished from "zero jobs today" by checking
   both response length and by treating zero-parsed-rows as an error
   condition (`EmptyResultError`) rather than a valid empty result — a
   real job board is essentially never actually empty, so an empty parse
   is almost always a signal that something broke, not that nothing's
   hiring.

**What keeps the pipeline from silently failing:** every run — success,
fallback, or total failure — is written to the `runs` table via
`storage.log_run()`, including the specific error string. The dashboard
(`/`) surfaces this directly: a string of `failure` rows is visible at a
glance, not buried in a log file nobody's tailing. In production this
`runs` table is what an alert (Slack webhook, PagerDuty) would key off
of — e.g. "3 consecutive failures with source_used=none."

---

## 4. Where I'd stop

Every major job board's ToS prohibits automated scraping in some form.
The practical and ethical line I draw:

- **No login-walled scraping of a real account.** Automating a
  logged-in session against LinkedIn/Indeed risks that account (and by
  extension, whoever's identity is behind it) getting permanently banned,
  and it's the clearest ToS violation — this is exactly what the
  assignment's scope guardrail is telling me not to do, and I'd hold that
  line in a real job too, not just for this demo.
- **Public, unauthenticated, robots.txt-permitting sources are fair
  game** for the *technique* (rotation, pacing, fallback), even if I
  wouldn't point the finished pipeline at a ToS-prohibited target without
  a business/legal conversation first — scraping being *technically*
  possible isn't the same as it being sanctioned.
- **Rate limits are a signal to respect, not just evade.** The pacing in
  this design is meant to look human, not to blast a target as fast as
  possible while staying just under a threshold — a target's stated rate
  limit is information about what load they're willing to serve, and
  hammering right up against it (even undetected) degrades their service
  for other users.
- **If a target explicitly CAPTCHA-walls a request, I don't solve the
  CAPTCHA.** Treating a CAPTCHA as a hard stop (fail over to the
  fallback source, or fail the run loudly) rather than as a puzzle to
  defeat is a deliberate design choice, not just a time-boxing shortcut.
- In a real production system, I'd want **an explicit data-partnership or
  API agreement** with any source we depend on for the ongoing product,
  not just a scraper — scraping-as-primary-data-source is inherently
  fragile (see §3) and adversarial by nature, and it doesn't scale as a
  long-term strategy the way a real integration does.
