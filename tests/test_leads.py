import sqlite3

from conftest import add_lead
from pk_pipeline import leads
from pk_pipeline.usage import GoogleUsage


def place(pid, name="Shop", status="OPERATIONAL", web="", intl="+92 300 1234567", national=""):
    return {"id": pid, "displayName": {"text": name}, "businessStatus": status, "websiteUri": web,
            "internationalPhoneNumber": intl, "nationalPhoneNumber": national,
            "googleMapsUri": f"https://maps.google.com/?q={pid}", "photos": [{"name": f"places/{pid}/photos/a"}]}


class FakeClient:
    def __init__(self, places):
        self.places, self.calls = places, []

    def text_search(self, query, pages=1):
        self.calls.append(query)
        return self.places


FIXTURE = [
    place("website", web="https://alisalon.pk"),
    place("social", web="https://m.facebook.com/alisalon", intl="+92 301 1111111"),
    place("landline", intl="+92 42 35761234"),
    place("national", intl="", national="0302 2222222"),
    place("closed", status="CLOSED_PERMANENTLY", intl="+92 303 3333333"),
    *(place(f"chain{i}", intl="+92 304 4444444") for i in range(3)),
    place("known", intl="+92 305 5555555"),
    place("dnc", intl="+92 306 6666666"),
]


def test_mobile_and_social_rules():
    assert leads.mobile({"internationalPhoneNumber": "+92 300 1234567"}) == "923001234567"
    assert leads.mobile({"nationalPhoneNumber": "0300-1234567"}) == "923001234567"
    assert leads.mobile({"internationalPhoneNumber": "+92 42 35761234"}) is None
    assert leads.social_only("https://www.instagram.com/x") and leads.social_only("https://business.site/x")
    assert not leads.social_only("https://notfacebook.com")


def test_plan_run():
    assert leads.plan_run("Lahore", ["Gulberg", "DHA"], ["barber", "bakery", "gym"], 2) == (6, 12)
    assert leads.queries("Lahore", ["Gulberg"], ["barber"])[0][2] == "barber in Gulberg, Lahore, Pakistan"


def test_discover_filters(conn):
    add_lead(conn, "known", name="Known")
    add_lead(conn, "dnc", name="Blocked", status="dnc")
    counts = leads.discover(conn, FakeClient(FIXTURE), "Lahore", ["Gulberg"], ["beauty salon"])
    rows = {r["place_id"]: r for r in conn.execute("SELECT * FROM pk_leads")}
    assert set(rows) == {"known", "dnc", "social", "national"}
    assert rows["social"]["social_url"] == "https://m.facebook.com/alisalon"
    assert rows["national"]["wa_number"] == "923022222222"
    assert rows["national"]["photo_names"] == '["places/national/photos/a"]'
    assert rows["dnc"]["status"] == "dnc" and rows["dnc"]["name"] == "Blocked"
    assert counts == dict(scanned=10, no_website=8, mobile=7, chains=3, new=2, duplicates=2, cap_reached=0)


def test_blanked_lead_is_filled_again(conn):
    add_lead(conn, "national", name="")
    leads.discover(conn, FakeClient([place("national", name="Back")]), "Lahore", ["Gulberg"], ["x"])
    assert conn.execute("SELECT name FROM pk_leads").fetchone()[0] == "Back"


def test_cap_stops_the_run():
    from pk_pipeline.places import PlacesClient
    from pk_pipeline.db import connect

    c = connect(":memory:")
    usage = GoogleUsage(sqlite3.connect(":memory:"), monthly_caps={"search": 0})
    counts = leads.discover(c, PlacesClient("key", usage), "Lahore", ["A", "B"], ["x"])
    assert counts["cap_reached"] == 1 and counts["scanned"] == 0


def test_queue_never_requeues_dnc(conn):
    a, b = add_lead(conn, "a", status="build_failed"), add_lead(conn, "b", status="dnc")
    assert leads.queue_build(conn, [a, b]) == 1
    leads.mark_dnc(conn, [a])
    assert {r[0] for r in conn.execute("SELECT status FROM pk_leads")} == {"dnc"}
