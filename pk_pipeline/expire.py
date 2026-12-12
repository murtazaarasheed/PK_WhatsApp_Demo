"""Demo expiry after 14 days and the Google data retention rule (plan §9)."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from pk_pipeline.builder import git
from pk_pipeline.db import now_iso

DEMO_DAYS = 14
GOOGLE_DATA_DAYS = 30
KEEP = ("replied", "interested", "won")  # a real conversation keeps its demo


def _ago(days: int, now: Optional[datetime]) -> str:
    return ((now or datetime.now(timezone.utc)) - timedelta(days=days)).replace(microsecond=0).isoformat()


def due(conn: sqlite3.Connection, now: Optional[datetime] = None) -> list[sqlite3.Row]:
    return conn.execute(f"""SELECT id, demo_slug FROM pk_leads WHERE demo_slug IS NOT NULL AND demo_expired_at IS NULL
                            AND demo_built_at < ? AND status NOT IN ({','.join('?' * len(KEEP))}) ORDER BY id""",
                        (_ago(DEMO_DAYS, now), *KEEP)).fetchall()


def expire(conn: sqlite3.Connection, demos: Path, dry_run: bool = True, now: Optional[datetime] = None) -> list[str]:
    """Remove demos older than 14 days without interest: one commit and push for the batch."""
    rows = due(conn, now)
    slugs = [r["demo_slug"] for r in rows]
    if dry_run or not rows:
        return slugs
    present = [s for s in slugs if (demos / s).exists()]
    if present:
        git(demos, "rm", "-r", "-q", "--", *present)
        git(demos, "commit", "-q", "-m", f"Expire {len(present)} PK demo(s)")
        git(demos, "push", "-q")
    stamp = now_iso()
    conn.executemany("UPDATE pk_leads SET demo_expired_at = ?, updated_at = ? WHERE id = ?",
                     [(stamp, stamp, r["id"]) for r in rows])
    conn.commit()
    return slugs


def retention(conn: sqlite3.Connection, now: Optional[datetime] = None) -> int:
    """Blank Google content on leads that never became a conversation, 30 days after it was fetched.
    The place_id stays (allowed indefinitely), so the lead can be fetched again."""
    cur = conn.execute("""UPDATE pk_leads SET name = '', maps_url = NULL, wa_number = NULL, social_url = NULL,
                            photo_names = NULL, updated_at = ?
                          WHERE status IN ('new', 'build_failed') AND name <> '' AND google_fetched_at < ?""",
                       (now_iso(), _ago(GOOGLE_DATA_DAYS, now)))
    conn.commit()
    return cur.rowcount
