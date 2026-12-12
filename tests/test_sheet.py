from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import pytest

from conftest import add_lead
from pk_pipeline import leads, sheet
from test_leads import FakeClient, place

NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)


class FakeWorksheet:
    def __init__(self):
        self.rows = [list(sheet.HEADERS)]

    def get_all_values(self, value_render_option=None):
        if value_render_option == "FORMULA":  # like Google: numbers come back as numbers
            return [[int(c) if c.isdigit() else c for c in r] for r in self.rows]
        return [list(r) for r in self.rows]

    def append_rows(self, rows, value_input_option=None, table_range=None):
        self.rows += [[str(x) for x in r] for r in rows]

    def batch_update(self, updates, value_input_option=None):
        for u in updates:
            start = u["range"].split(":")[0]
            col, row = ord(start[0]) - 65, int(start[1:])
            r = self.rows[row - 1]
            for k, v in enumerate(u["values"][0]):
                r += [""] * (col + k + 1 - len(r))
                r[col + k] = str(v)

    def delete_rows(self, i):
        del self.rows[i - 1]

    def set(self, lead_id, col, value):
        row = next(r for r in self.rows if r[0] == str(lead_id))
        row[sheet.HEADERS.index(col)] = value


def ready(conn, pid, days_ago=1, **extra):
    built = (NOW - timedelta(days=days_ago)).isoformat()
    return add_lead(conn, pid, status="demo_ready", demo_url=f"https://demo.example/{pid}/", demo_slug=pid,
                    demo_built_at=built, **extra)


def test_append_and_message(conn):
    a = ready(conn, "a")
    add_lead(conn, "b")  # no demo yet: not on the sheet
    ws = FakeWorksheet()
    assert sheet.sync(conn, ws, NOW)["added"] == 1
    row = ws.rows[1]
    assert row[0] == str(a) and row[3] == "Gulberg, Lahore" and row[7] == "To send" and row[10] == "2026-12-25"
    assert "Open in Maps" in row[4] and "View demo" in row[5]
    text = unquote(row[6].split("?text=")[1].split('"')[0])
    assert text.startswith("Hi Ali Salon team!") and "https://demo.example/a/" in text and "reply STOP" in text
    assert sheet.sync(conn, ws, NOW)["added"] == 0  # not added twice


def test_repeated_sync_never_duplicates(conn):
    ready(conn, "a")
    ws = FakeWorksheet()
    for _ in range(3):
        sheet.sync(conn, ws, NOW)
    assert len(ws.rows) == 2


def test_row_without_lead_id_stops_sync(conn):
    ready(conn, "a")
    ws = FakeWorksheet()
    ws.rows.append(["", "Unknown Shop", "beauty salon"] + [""] * 8)  # e.g. pasted by hand: no such lead
    with pytest.raises(sheet.SheetError, match="row\\(s\\) 2 have no Lead ID"):
        sheet.sync(conn, ws, NOW)
    assert len(ws.rows) == 2  # nothing appended
    ws.rows[1][1] = "Ali Salon"  # a name that matches one lead with a demo: its ID is filled in
    assert sheet.sync(conn, ws, NOW)["added"] == 0 and ws.rows[1][0] == "1" and len(ws.rows) == 2


def test_blank_lead_id_is_repaired_from_the_demo_link(conn):
    a, b = ready(conn, "a"), ready(conn, "b")
    ws = FakeWorksheet()
    sheet.sync(conn, ws, NOW)
    ws.set(a, "Status", "Sent")
    for r in ws.rows[1:]:
        r[0] = ""  # both IDs lost; both rows are "Ali Salon", so only the demo link tells them apart
    counts = sheet.sync(conn, ws, NOW)
    assert [r[0] for r in ws.rows[1:]] == [str(a), str(b)] and counts["added"] == 0 and counts["read_back"] == 1
    assert conn.execute("SELECT status FROM pk_leads WHERE id = ?", (a,)).fetchone()[0] == "sent"


def test_shifted_row_is_rewritten_in_place(conn):
    a = ready(conn, "a")
    ws = FakeWorksheet()
    sheet.sync(conn, ws, NOW)
    ws.set(a, "Status", "Sent")
    ws.rows[1] = [""] + ws.rows[1]  # written one column to the right
    sheet.sync(conn, ws, NOW)
    assert len(ws.rows) == 2 and ws.rows[1][0] == str(a) and ws.rows[1][7] == "Sent" and ws.rows[1][11] == ""
    assert conn.execute("SELECT status FROM pk_leads WHERE id = ?", (a,)).fetchone()[0] == "sent"


def test_the_real_sheet_two_leads_shifted_right_and_duplicated(conn):
    a, b = ready(conn, "a"), ready(conn, "b")
    ws = FakeWorksheet()
    sheet.sync(conn, ws, NOW)
    shifted = [[""] + r for r in ws.rows[1:]]
    ws.rows[1:] = shifted + [list(r) for r in shifted]  # as on Murtaza's sheet: rows 2-5, IDs in column B
    counts = sheet.sync(conn, ws, NOW)
    assert [r[0] for r in ws.rows[1:]] == [str(a), str(b)] and counts["added"] == 0
    assert all(r[7] == "To send" and r[11:] in ([], [""]) for r in ws.rows[1:])


def test_old_duplicate_is_merged_into_the_row_with_the_id(conn):
    a = ready(conn, "a")
    ws = FakeWorksheet()
    sheet.sync(conn, ws, NOW)
    old = list(ws.rows[1])
    old[0], old[7], old[9] = "", "Sent", "spoke to owner"  # the original row, edited, that lost its ID
    ws.rows.insert(1, old)
    sheet.sync(conn, ws, NOW)
    assert len(ws.rows) == 2 and ws.rows[1][0] == str(a) and ws.rows[1][7] == "Sent" and ws.rows[1][9] == "spoke to owner"


def test_status_read_back_and_dnc(conn):
    a, b = ready(conn, "a"), ready(conn, "b")
    ws = FakeWorksheet()
    sheet.sync(conn, ws, NOW)
    ws.set(a, "Status", "Interested")
    ws.set(a, "Date sent", "2026-12-11")
    ws.set(a, "Notes", "wants menu")
    ws.set(b, "Status", "Do not contact")
    assert sheet.sync(conn, ws, NOW)["read_back"] == 2
    rows = {r["id"]: r for r in conn.execute("SELECT * FROM pk_leads")}
    assert (rows[a]["status"], rows[a]["sent_at"], rows[a]["notes"]) == ("interested", "2026-12-11", "wants menu")
    assert rows[b]["status"] == "dnc"
    ws.set(b, "Status", "To send")  # DNC is permanent: the sheet is put back
    sheet.sync(conn, ws, NOW)
    assert next(r for r in ws.rows if r[0] == str(b))[7] == "Do not contact"


def test_dnc_never_reappears_after_rediscovery(conn):
    b = ready(conn, "b")
    ws = FakeWorksheet()
    sheet.sync(conn, ws, NOW)
    ws.set(b, "Status", "Do not contact")
    sheet.sync(conn, ws, NOW)
    ws.rows = ws.rows[:1]  # someone deletes the row
    leads.discover(conn, FakeClient([place("b")]), "Lahore", ["Gulberg"], ["x"])
    assert leads.queue_build(conn, [b]) == 0
    assert sheet.sync(conn, ws, NOW)["added"] == 0
    assert conn.execute("SELECT status FROM pk_leads WHERE id = ?", (b,)).fetchone()[0] == "dnc"


def test_rebuild_in_progress_is_not_overwritten(conn):
    a = ready(conn, "a")
    ws = FakeWorksheet()
    sheet.sync(conn, ws, NOW)
    leads.queue_build(conn, [a])
    sheet.sync(conn, ws, NOW)
    assert conn.execute("SELECT status FROM pk_leads").fetchone()[0] == "new"


def test_expired_marked_then_deleted_after_30_days(conn):
    a = ready(conn, "a", demo_expired_at=(NOW - timedelta(days=2)).isoformat())
    b = ready(conn, "b", demo_expired_at=(NOW - timedelta(days=40)).isoformat())
    ws = FakeWorksheet()
    ws.append_rows([sheet.new_row(r) for r in conn.execute("SELECT * FROM pk_leads ORDER BY id")])
    counts = sheet.sync(conn, ws, NOW)
    assert counts["expired"] == 2 and counts["deleted"] == 1
    assert [r[0] for r in ws.rows[1:]] == [str(a)] and ws.rows[1][5] == "expired"
    assert b
