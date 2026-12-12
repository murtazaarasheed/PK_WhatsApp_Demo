"""Google Places request counters that keep the pipeline inside Google's free monthly allowance (plan §4).

Counts are stored per Pacific-time day, because Google resets its free allowance at midnight
US Pacific on the 1st, not at UTC midnight. The month total is the sum of that month's days.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Callable, Optional
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")

# Hard monthly caps, below the free 1,000 Enterprise requests (50 spare for miscounts).
# Settings may lower these but can never raise them.
GOOGLE_TEXT_SEARCH_HARD_CAP = 950
GOOGLE_PHOTO_HARD_CAP = 950
HARD_CAPS = {"search": GOOGLE_TEXT_SEARCH_HARD_CAP, "photo": GOOGLE_PHOTO_HARD_CAP}
DEFAULT_DAILY_LIMIT = 30

SCHEMA = """CREATE TABLE IF NOT EXISTS google_usage (
  kind TEXT NOT NULL,   -- search | photo
  day TEXT NOT NULL,    -- Pacific-time date, YYYY-MM-DD
  count INTEGER NOT NULL,
  PRIMARY KEY (kind, day)
)"""


class CapReached(Exception):
    """A Google request was refused because a daily or monthly cap is used up."""


class GoogleUsage:
    def __init__(self, conn: sqlite3.Connection, monthly_caps: Optional[dict] = None,
                 daily_limit: int = DEFAULT_DAILY_LIMIT, uk_db_path: Optional[str] = None,
                 now: Optional[Callable[[], datetime]] = None):
        self.conn = conn
        conn.execute(SCHEMA)
        self.caps = {k: min(int((monthly_caps or {}).get(k, cap)), cap) for k, cap in HARD_CAPS.items()}
        self.daily_limit = daily_limit
        self.uk_db_path = uk_db_path
        self.now = now or (lambda: datetime.now(PACIFIC))

    def _day(self) -> str:
        return self.now().astimezone(PACIFIC).date().isoformat()

    def today(self, kind: str) -> int:
        row = self.conn.execute("SELECT count FROM google_usage WHERE kind = ? AND day = ?",
                                (kind, self._day())).fetchone()
        return row[0] if row else 0

    def month(self, kind: str) -> int:
        row = self.conn.execute("SELECT COALESCE(SUM(count), 0) FROM google_usage WHERE kind = ? AND day LIKE ?",
                                (kind, self._day()[:7] + "-%")).fetchone()
        return row[0] + (self._uk_month() if kind == "search" else 0)

    def _uk_month(self) -> int:
        """UK searches this month from Sales_Workflow's DB (same key and billing account), read-only."""
        if not self.uk_db_path:
            return 0
        try:
            with sqlite3.connect(f"file:{self.uk_db_path}?mode=ro", uri=True) as uk:
                row = uk.execute("SELECT value FROM app_settings WHERE key = 'google_places_usage'").fetchone()
        except sqlite3.Error:
            return 0
        data = json.loads(row[0]) if row else {}
        # shortcut: Sales_Workflow keys its month on UTC, so in the first hours of a UTC month its count has
        # already reset while Google's month has not; counted as long as it is not from an older month.
        return int(data.get("month_count", 0)) if str(data.get("month", "")) >= self._day()[:7] else 0

    def remaining(self, kind: str) -> int:
        return max(0, self.caps[kind] - self.month(kind))

    def take(self, kind: str) -> None:
        """Count one request before it is made, or raise CapReached."""
        if self.month(kind) >= self.caps[kind]:
            raise CapReached(f"Google {kind} monthly cap reached ({self.caps[kind]})")
        if self.today(kind) >= self.daily_limit:
            raise CapReached(f"Google {kind} daily limit reached ({self.daily_limit})")
        self.conn.execute("INSERT INTO google_usage(kind, day, count) VALUES (?, ?, 1) "
                          "ON CONFLICT(kind, day) DO UPDATE SET count = count + 1", (kind, self._day()))
        self.conn.commit()

    def summary(self) -> str:
        return (f"Google searches this month: {self.month('search')} / {self.caps['search']} · "
                f"photos: {self.month('photo')} / {self.caps['photo']}")
