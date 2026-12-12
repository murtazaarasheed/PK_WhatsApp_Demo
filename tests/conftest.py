import pytest

from pk_pipeline.db import connect, now_iso


@pytest.fixture
def conn():
    return connect(":memory:")


def add_lead(conn, place_id="p1", name="Ali Salon", status="new", wa="923001234567", **extra):
    now = extra.pop("now", now_iso())
    cols = dict(place_id=place_id, name=name, category="beauty salon", area="Gulberg", city="Lahore",
                maps_url="https://maps.google.com/?cid=1", wa_number=wa, status=status, photo_names="[]",
                google_fetched_at=now, created_at=now, updated_at=now, **extra)
    cur = conn.execute(f"INSERT INTO pk_leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                       tuple(cols.values()))
    conn.commit()
    return cur.lastrowid
