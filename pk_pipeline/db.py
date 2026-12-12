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
  photo_names TEXT,                        -- JSON list, used once at build time
  status TEXT NOT NULL DEFAULT 'new',      -- new | building | demo_ready | build_failed | sent | replied
                                           -- | interested | won | lost | dnc
  demo_url TEXT, demo_slug TEXT, demo_built_at TEXT,
  demo_expired_at TEXT,                    -- set when the demo is removed (§9)
  sent_at TEXT, notes TEXT,
  google_fetched_at TEXT NOT NULL,         -- for the retention rule (§9)
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_pk_leads_status ON pk_leads(status);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(path: str | Path) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def update_lead(conn: sqlite3.Connection, lead_id: int, **fields) -> None:
    fields["updated_at"] = now_iso()
    conn.execute(f"UPDATE pk_leads SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                 (*fields.values(), lead_id))
    conn.commit()
