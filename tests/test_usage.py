import json
import sqlite3
from datetime import datetime, timezone

import pytest

from pk_pipeline.places import PlacesClient
from pk_pipeline.usage import GOOGLE_TEXT_SEARCH_HARD_CAP, CapReached, GoogleUsage


class Clock:
    def __init__(self, iso):
        self.set(iso)

    def set(self, iso):
        self.t = datetime.fromisoformat(iso).replace(tzinfo=timezone.utc)

    def __call__(self):
        return self.t


def make(clock=None, **kw):
    return GoogleUsage(sqlite3.connect(":memory:"), now=clock or Clock("2026-12-12T12:00:00"), **kw)


class FakeResp:
    def __init__(self, data=None, content=b""):
        self.status_code, self.data, self.content = 200, data or {}, content

    def json(self):
        return self.data


class FakeSession:
    """Every search page has one place and a next-page token."""

    def __init__(self):
        self.posts = self.gets = 0

    def post(self, url, **kw):
        self.posts += 1
        return FakeResp({"places": [{"id": f"p{self.posts}"}], "nextPageToken": "more"})

    def get(self, url, **kw):
        self.gets += 1
        return FakeResp(content=b"jpeg")


def test_month_follows_pacific_time_not_utc():
    clock = Clock("2027-01-01T05:00:00")  # 1 Jan in UTC, still 31 Dec in California
    u = make(clock)
    u.take("search")
    assert u._day() == "2026-12-31"
    assert u.month("search") == 1
    clock.set("2027-01-01T09:00:00")  # past Pacific midnight: Google's new month
    assert u.month("search") == 0


def test_cap_stops_mid_query_at_page_two():
    u = make(monthly_caps={"search": 1})
    session = FakeSession()
    places = PlacesClient("key", u, session=session).text_search("salon in Gulberg, Lahore, Pakistan", pages=3)
    assert [p["id"] for p in places] == ["p1"]
    assert session.posts == 1 and u.month("search") == 1


def test_no_request_when_cap_already_used():
    u = make(monthly_caps={"search": 0})
    session = FakeSession()
    with pytest.raises(CapReached):
        PlacesClient("key", u, session=session).text_search("q")
    assert session.posts == 0


def test_photo_counter_is_independent(tmp_path):
    u = make(monthly_caps={"search": 0})
    PlacesClient("key", u, session=FakeSession()).photo("places/x/photos/y", str(tmp_path / "a.jpg"))
    assert (tmp_path / "a.jpg").read_bytes() == b"jpeg"
    assert u.month("photo") == 1 and u.month("search") == 0


def test_settings_cannot_raise_the_hard_cap():
    u = make(monthly_caps={"search": 5000, "photo": 10})
    assert u.caps == {"search": GOOGLE_TEXT_SEARCH_HARD_CAP, "photo": 10}
    u.conn.execute("INSERT INTO google_usage VALUES ('search', '2026-12-01', ?)", (GOOGLE_TEXT_SEARCH_HARD_CAP,))
    with pytest.raises(CapReached, match="monthly"):
        u.take("search")


def test_daily_limit():
    u = make(daily_limit=2)
    u.take("search")
    u.take("search")
    with pytest.raises(CapReached, match="daily"):
        u.take("search")


def test_uk_searches_share_the_budget(tmp_path):
    uk = tmp_path / "sales_agent.db"
    with sqlite3.connect(uk) as c:
        c.execute("CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT, updated_at TEXT)")
        c.execute("INSERT INTO app_settings VALUES ('google_places_usage', ?, '')",
                  (json.dumps({"month": "2026-12", "month_count": 40}),))
    u = make(uk_db_path=str(uk))
    assert u.month("search") == 40 and u.remaining("search") == GOOGLE_TEXT_SEARCH_HARD_CAP - 40
    assert u.month("photo") == 0
    assert u.summary() == "Google searches this month: 40 / 950 · photos: 0 / 950"
