"""Google Sheet "PK Leads" that Khadeeja works through (plan §8, §10, §11)."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote

from pk_pipeline.db import update_lead

TAB, HOWTO_TAB = "Leads", "How to"
HEADERS = ["Lead ID", "Business", "Category", "Area", "Google Maps", "Demo site", "Send on WhatsApp",
           "Status", "Date sent", "Notes", "Demo expires"]
STATUS_TO_DB = {"To send": "demo_ready", "Sent": "sent", "Replied": "replied", "Interested": "interested",
                "Won": "won", "Lost": "lost", "Do not contact": "dnc"}
# Statuses the sheet owns. A lead that is new/building/build_failed is being (re)built: the sheet doesn't touch it.
SHEET_MANAGED = set(STATUS_TO_DB.values()) - {"dnc"}
DEMO_DAYS = 14
DELETE_AFTER_DAYS = 30

MESSAGE = """Hi {name} team! 👋

I'm Khadeeja from Nodeform Labs. I found {name} on Google Maps and noticed you don't have a website yet, so we made a free sample site for you to see what it could look like:

{demo_url}

If you like it, I'd be happy to chat about making it yours with your own photos, menu/services and details. No obligation at all 😊

(If you'd prefer not to hear from us, just reply STOP and we won't message again.)"""

HOW_TO = [
    "How to work through the Leads tab",
    "Use WhatsApp Business on the separate SIM. Fill in the profile: name, \"Nodeform Labs\" in the description, a "
    "profile photo. A blank profile gets blocked more often.",
    "Warm-up: week 1 at most 10 messages a day, week 2 at most 20, then at most 30. Spread them through the day.",
    "Tap \"Send message\", check the text, send it unchanged. Then set Status to Sent and fill in Date sent.",
    "One message only: no follow-ups to people who don't reply.",
    "If someone replies STOP, set Status to \"Do not contact\". They will never be messaged again.",
    "If two or more people block or report in a day, stop for 2 days and tell Murtaza.",
    "When someone is interested: collect their photos, logo, services, prices and hours over WhatsApp, set Status to "
    "Interested. Murtaza builds the final site.",
]


class SheetError(Exception):
    pass


def _link(url: str, label: str) -> str:
    return f'=HYPERLINK("{url.replace(chr(34), "%22")}","{label}")'


def message(lead) -> str:
    return MESSAGE.format(name=lead["name"], demo_url=lead["demo_url"])


def wa_link(lead) -> str:
    return f"https://wa.me/{lead['wa_number']}?text={quote(message(lead))}"


def new_row(lead) -> list:
    expires = (datetime.fromisoformat(lead["demo_built_at"]) + timedelta(days=DEMO_DAYS)).date().isoformat()
    return [lead["id"], lead["name"], lead["category"] or "", f"{lead['area']}, {lead['city']}",
            _link(lead["maps_url"] or "", "Open in Maps"), _link(lead["demo_url"], "View demo"),
            _link(wa_link(lead), "Send message"), "To send", "", "", expires]


def sync(conn: sqlite3.Connection, ws, now: Optional[datetime] = None) -> dict:
    """Read Khadeeja's columns back, mark expired demos, delete old dead rows, append new demos.
    ``ws`` is a gspread Worksheet (or anything with the same four methods)."""
    now = now or datetime.now(timezone.utc)
    delete_before = (now - timedelta(days=DELETE_AFTER_DAYS)).replace(microsecond=0).isoformat()
    counts = dict(read_back=0, expired=0, deleted=0, added=0)
    updates, deletes, on_sheet = [], [], set()
    rows = ws.get_all_values()
    if _repair(conn, ws, rows):
        rows = ws.get_all_values()
    # A business row without a readable Lead ID can't be matched: it would be appended again and Khadeeja's
    # status (even "Do not contact") never read back. Refuse to sync until the sheet is fixed.
    bad = [(i, r) for i, r in enumerate(rows[1:], start=2) if any(c.strip() for c in r[1:]) and
           not r[0].strip().isdigit()]
    if bad:
        raise SheetError(f"Leads tab row(s) {', '.join(str(i) for i, _ in bad[:10])} have no Lead ID in column A "
                         f"and couldn't be matched to a lead (row {bad[0][0]} reads {[c for c in bad[0][1] if c][:6]}). "
                         f"Nothing was synced. Fix or delete those rows, then sync again.")
    for i, r in enumerate(rows[1:], start=2):
        r = r + [""] * (len(HEADERS) - len(r))
        if not r[0].strip().isdigit():
            continue
        lead = conn.execute("SELECT * FROM pk_leads WHERE id = ?", (int(r[0]),)).fetchone()
        if lead is None:
            continue
        on_sheet.add(lead["id"])
        status, sent, notes = r[7].strip(), r[8].strip(), r[9].strip()
        if lead["status"] == "dnc":  # do-not-contact is permanent, wherever it was set
            if status != "Do not contact":
                updates.append({"range": f"H{i}", "values": [["Do not contact"]]})
        elif lead["status"] in SHEET_MANAGED:
            fields = {}
            if STATUS_TO_DB.get(status, lead["status"]) != lead["status"]:
                fields["status"] = STATUS_TO_DB[status]
            if sent != (lead["sent_at"] or ""):
                fields["sent_at"] = sent or None
            if notes != (lead["notes"] or ""):
                fields["notes"] = notes or None
            if fields:
                update_lead(conn, lead["id"], **fields)
                counts["read_back"] += 1
        if lead["demo_expired_at"]:
            if r[5] != "expired":
                updates.append({"range": f"F{i}", "values": [["expired"]]})
                counts["expired"] += 1
            if status in ("To send", "Lost") and lead["demo_expired_at"] < delete_before:
                deletes.append(i)
    if updates:
        ws.batch_update(updates, value_input_option="USER_ENTERED")
    for i in sorted(deletes, reverse=True):  # bottom-up so row numbers stay valid
        ws.delete_rows(i)
    counts["deleted"] = len(deletes)
    new = [new_row(lead) for lead in conn.execute(
        "SELECT * FROM pk_leads WHERE status = 'demo_ready' AND demo_url IS NOT NULL AND demo_expired_at IS NULL "
        "ORDER BY demo_built_at, id") if lead["id"] not in on_sheet]
    if new:
        ws.append_rows(new, value_input_option="USER_ENTERED", table_range="A1")  # always start at column A
    counts["added"] = len(new)
    return counts


def _edits(r: list, off: int = 0) -> tuple:
    """Khadeeja's Status, Date sent and Notes from a row whose columns sit ``off`` places to the right."""
    r = r + [""] * (len(HEADERS) + off - len(r))
    return r[7 + off].strip(), r[8 + off].strip(), r[9 + off].strip()


def _untouched(e: tuple) -> bool:
    return e[0] in ("", "To send") and not e[1] and not e[2]


def _repair(conn: sqlite3.Connection, ws, rows: list) -> bool:
    """Fix business rows with no Lead ID in column A, e.g. written a column to the right or left over from before
    a duplicate fix. The lead is found from the demo link behind the row's cells, or else from a business name
    that names exactly one lead with a demo. A row whose lead is already on the sheet is merged into that row
    (Khadeeja's edits kept) and deleted; any other row is rewritten in the right columns. Returns True if the
    sheet changed. Rows it can't place are left for sync to refuse."""
    blank = [i for i, r in enumerate(rows[1:], start=2) if any(c.strip() for c in r[1:]) and not r[0].strip().isdigit()]
    if not blank:
        return False
    formulas = ws.get_all_values(value_render_option="FORMULA")  # the links behind "View demo" / "Send message"
    where = {int(r[0]): i for i, r in enumerate(rows[1:], start=2) if r and r[0].strip().isdigit()}
    with_demo = conn.execute("SELECT * FROM pk_leads WHERE demo_url IS NOT NULL").fetchall()
    updates, deletes = [], []
    for i in blank:
        r = rows[i - 1]
        f = " ".join(map(str, formulas[i - 1])) if i - 1 < len(formulas) else ""  # numbers come back as int
        found = [x for x in with_demo if x["demo_url"] in f or quote(x["demo_url"]) in f]
        if len(found) != 1:
            cells = {c.strip() for c in r}
            found = [x for x in with_demo if x["name"] in cells]
        if len(found) != 1:
            continue
        lead = found[0]
        off = r.index(lead["name"]) - 1 if lead["name"] in r else 0
        mine = _edits(r, max(off, 0))
        if lead["id"] in where:  # a duplicate: keep the row that has the ID
            j = where[lead["id"]]
            theirs = _edits(rows[j - 1])
            if not _untouched(mine) and _untouched(theirs):
                updates.append({"range": f"H{j}:J{j}", "values": [list(mine)]})
            elif not _untouched(mine) and mine != theirs:
                continue  # two different sets of edits: a person has to choose
            deletes.append(i)
        else:
            row = new_row(lead) if lead["demo_built_at"] else [lead["id"], lead["name"]] + [""] * 9
            row[7:10] = [mine[0] or "To send", mine[1], mine[2]]
            if lead["demo_expired_at"]:
                row[5] = "expired"
            last = chr(64 + max(len(HEADERS), len(r)))
            updates.append({"range": f"A{i}:{last}{i}", "values": [row + [""] * (len(r) - len(row))]})
            where[lead["id"]] = i
    if updates:
        ws.batch_update(updates, value_input_option="USER_ENTERED")
    for i in sorted(deletes, reverse=True):
        ws.delete_rows(i)
    return bool(updates or deletes)


def open_spreadsheet(sa_json: str, sheet_id: str):
    import gspread  # only needed when a real sheet is used

    return gspread.service_account(filename=sa_json).open_by_key(sheet_id)


def setup(sh, sa_email: str) -> None:
    """One-time layout: headers, Status dropdown, hidden Lead ID, frozen header, protected script columns,
    and the How-to tab. Skipped if the Leads tab already has headers."""
    titles = [w.title for w in sh.worksheets()]
    ws = sh.worksheet(TAB) if TAB in titles else sh.add_worksheet(TAB, rows=1000, cols=len(HEADERS))
    if ws.row_values(1):
        return
    ws.update([HEADERS], "A1")
    sid = ws.id
    cols = lambda a, b: {"sheetId": sid, "startColumnIndex": a, "endColumnIndex": b}  # noqa: E731
    sh.batch_update({"requests": [
        {"setDataValidation": {"range": {**cols(7, 8), "startRowIndex": 1}, "rule": {
            "condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": s} for s in STATUS_TO_DB]},
            "showCustomUi": True, "strict": True}}},
        {"updateDimensionProperties": {"range": {"sheetId": sid, "dimension": "COLUMNS", "startIndex": 0,
                                                 "endIndex": 1}, "properties": {"hiddenByUser": True},
                                       "fields": "hiddenByUser"}},
        {"updateSheetProperties": {"properties": {"sheetId": sid, "gridProperties": {"frozenRowCount": 1}},
                                   "fields": "gridProperties.frozenRowCount"}},
        *({"addProtectedRange": {"protectedRange": {"range": cols(a, b), "description": "Written by the script",
                                                    "editors": {"users": [sa_email]}}}} for a, b in ((0, 7), (10, 11))),
    ]})
    how = sh.worksheet(HOWTO_TAB) if HOWTO_TAB in titles else sh.add_worksheet(HOWTO_TAB, rows=20, cols=1)
    how.update([[line] for line in HOW_TO], "A1")
