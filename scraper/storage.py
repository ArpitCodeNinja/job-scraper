"""
Minimal SQLite storage: listings + a run log. The run log is what makes
failures visible instead of silent — every attempt, its source (html vs
fallback), outcome, and error gets recorded.
"""
import json
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT,
    url TEXT UNIQUE,
    source TEXT,
    tags TEXT,
    first_seen REAL,
    last_seen REAL
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at REAL,
    finished_at REAL,
    status TEXT,          -- success | fallback_success | failure
    source_used TEXT,     -- html | api_fallback | none
    listings_found INTEGER,
    error TEXT
);
"""


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    return conn


def upsert_listings(listings):
    conn = get_conn()
    now = time.time()
    with conn:
        for l in listings:
            conn.execute(
                """
                INSERT INTO listings (title, company, location, url, source, tags, first_seen, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    last_seen=excluded.last_seen,
                    source=excluded.source
                """,
                (l.title, l.company, l.location, l.url, l.source,
                 json.dumps(l.tags), now, now),
            )
    conn.close()


def log_run(started_at, finished_at, status, source_used, listings_found, error=None):
    conn = get_conn()
    with conn:
        conn.execute(
            """
            INSERT INTO runs (started_at, finished_at, status, source_used, listings_found, error)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (started_at, finished_at, status, source_used, listings_found, error),
        )
    conn.close()


def recent_runs(limit=20):
    conn = get_conn()
    cur = conn.execute(
        "SELECT started_at, finished_at, status, source_used, listings_found, error "
        "FROM runs ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    rows = cur.fetchall()
    conn.close()
    cols = ["started_at", "finished_at", "status", "source_used", "listings_found", "error"]
    return [dict(zip(cols, r)) for r in rows]


def all_listings(limit=200):
    conn = get_conn()
    cur = conn.execute(
        "SELECT title, company, location, url, source, tags, last_seen "
        "FROM listings ORDER BY last_seen DESC LIMIT ?",
        (limit,),
    )
    rows = cur.fetchall()
    conn.close()
    cols = ["title", "company", "location", "url", "source", "tags", "last_seen"]
    out = []
    for r in rows:
        d = dict(zip(cols, r))
        d["tags"] = json.loads(d["tags"]) if d["tags"] else []
        out.append(d)
    return out


def seed_initial_data_if_empty():
    """Seed initial sample data if the listings table is empty (e.g. on fresh Render deploy)."""
    if all_listings(limit=1):
        return
    fixtures_file = Path(__file__).parent.parent / "fixtures" / "remoteok_api_sample.json"
    if fixtures_file.exists():
        try:
            from . import parser
            data = json.loads(fixtures_file.read_text())
            listings = parser.parse_api_json(data)
            upsert_listings(listings)
            log_run(
                started_at=time.time(),
                finished_at=time.time(),
                status="seed_initial",
                source_used="fixture_seed",
                listings_found=len(listings),
                error=None,
            )
        except Exception:
            pass

