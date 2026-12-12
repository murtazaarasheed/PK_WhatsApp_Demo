"""The pipeline's own SQLite database: the pk_leads table (plan §5.2)."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS pk_leads (
  id INTEGER PRIMARY KEY,
  place_id TEXT NOT NULL UNIQUE,          -- storable indefinitely under Google's terms
  name TEXT NOT NULL,                      -- '' once blanked by the retention rule
  category TEXT, area TEXT, city TEXT,
  maps_url TEXT,                           -- googleMapsUri
  wa_number TEXT,                          -- E.164 without +, e.g. 923001234567
  social_url TEXT,                         -- websiteUri when it is only Facebook/Instagram/etc.
  status TEXT NOT NULL DEFAULT 'new',      -- new | building | demo_ready | build_failed | sent | replied
                                           -- | interested | won | lost | dnc
  demo_url TEXT, demo_slug TEXT, demo_built_at TEXT,
  demo_expired_at TEXT,                    -- set when the demo is removed (§9)
  sent_at TEXT, notes TEXT,
  queued_at TEXT,                          -- set by "Queue for demo build"
  google_fetched_at TEXT NOT NULL,         -- for the retention rule (§9)
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_pk_leads_status ON pk_leads(status);
CREATE TABLE IF NOT EXISTS pk_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(path: str | Path) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    if "queued_at" not in {r[1] for r in conn.execute("PRAGMA table_info(pk_leads)")}:  # databases made before it
        conn.execute("ALTER TABLE pk_leads ADD COLUMN queued_at TEXT")
    return conn


def get_setting(conn: sqlite3.Connection, key: str, default: str) -> str:
    row = conn.execute("SELECT value FROM pk_settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT INTO pk_settings(key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
    conn.commit()


def update_lead(conn: sqlite3.Connection, lead_id: int, **fields) -> None:
    fields["updated_at"] = now_iso()
    conn.execute(f"UPDATE pk_leads SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                 (*fields.values(), lead_id))
    conn.commit()
