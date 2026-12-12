"""Pakistan leads web page (plan §6). Start with:  streamlit run pk_pipeline/dashboard.py"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # streamlit runs this file as a script

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from pk_pipeline import builder, config, leads, sheet  # noqa: E402
from pk_pipeline.__main__ import do_sync, places_for, usage_for  # noqa: E402
from pk_pipeline.db import connect, set_setting  # noqa: E402

CATEGORIES = ["beauty salon", "barber", "restaurant", "café", "bakery", "tailor", "boutique", "dental clinic",
              "pharmacy", "gym", "tuition centre", "mobile repair", "car workshop", "real estate agent",
              "furniture shop", "printing", "photographer", "event decorator"]

config.load_env()
st.set_page_config(page_title="Pakistan leads", page_icon="🇵🇰", layout="wide")
conn = connect(config.db_path())
logs = config.logs_dir()
usage = usage_for(conn)
st.title("🇵🇰 Pakistan leads")
st.caption(usage.summary())

# --- A. Find leads -------------------------------------------------------------------------------------------
st.header("Find leads")
city = st.text_input("City", placeholder="Lahore")
areas = [a.strip() for a in st.text_area("Areas (one per line)", placeholder="Gulberg\nDHA Phase 5").splitlines()
         if a.strip()]
chosen = st.multiselect("Categories", CATEGORIES)
chosen += [c.strip() for c in st.text_input("Other categories (comma-separated)").split(",") if c.strip()]
pages = st.number_input("Results pages per query", 1, 3, 1)
_, most = leads.plan_run(city, areas, chosen, int(pages))
remaining = usage.remaining("search")
daily = st.number_input("Daily limit for this run", 1, max(remaining, 1), min(max(remaining, 1), 30),
                        help="Google searches allowed today, including this run. Never more than the monthly cap.")
st.write(f"This run will use up to **{most}** of your remaining **{remaining}** free Google searches this month.")
if not config.env("GOOGLE_MAPS_API_KEY"):
    st.warning("GOOGLE_MAPS_API_KEY is not set in .env")
if st.button("Run", disabled=not (city and most) or most > remaining or not config.env("GOOGLE_MAPS_API_KEY")):
    bar = st.progress(0.0)
    counts = leads.discover(conn, places_for(conn, int(daily)), city, areas, chosen, int(pages),
                            progress=lambda i, n: bar.progress(i / n))
    st.success(f"Scanned {counts['scanned']} · no website {counts['no_website']} · mobile {counts['mobile']} · "
               f"chains skipped {counts['chains']} · new {counts['new']} · already known {counts['duplicates']}"
               + (" · stopped: Google cap reached" if counts["cap_reached"] else ""))

# --- B. Leads table ------------------------------------------------------------------------------------------
st.header("Leads")
df = pd.read_sql("SELECT id, name, category, area, city, status, maps_url, demo_url, notes FROM pk_leads "
                 "WHERE name <> '' ORDER BY id DESC", conn)
c1, c2, c3 = st.columns(3)
for col, field in ((c1, "status"), (c2, "city"), (c3, "category")):
    picked = col.multiselect(field.title(), sorted(df[field].dropna().unique()))
    if picked:
        df = df[df[field].isin(picked)]
df.insert(0, "select", False)
edited = st.data_editor(df, hide_index=True, disabled=[c for c in df.columns if c != "select"], column_config={
    "maps_url": st.column_config.LinkColumn("Maps", display_text="Open"),
    "demo_url": st.column_config.LinkColumn("Demo", display_text="View")})
selected = [int(i) for i in edited.loc[edited["select"], "id"]]
a1, a2 = st.columns(2)
if a1.button("Mark do-not-contact", disabled=not selected):
    leads.mark_dnc(conn, selected)
    st.rerun()
if a2.button("Queue for demo build / rebuild", disabled=not selected):
    st.info(f"Queued {leads.queue_build(conn, selected)} (do-not-contact leads are never queued)")

# --- C. Demo builds ------------------------------------------------------------------------------------------
st.header("Demo builds")
only = st.toggle("Only build leads I queued", value=builder.queued_only(conn),
                 help="On: the builder (here and the scheduled runs) builds only leads you queued in the table above. "
                      "Off: it builds every new lead it found.")
if only != builder.queued_only(conn):
    set_setting(conn, "build_queued_only", "1" if only else "0")
waiting = conn.execute(f"SELECT COUNT(*) FROM pk_leads WHERE {builder.waiting_sql(conn)}").fetchone()[0]
running = subprocess.run(["pgrep", "-f", "pk_pipeline run"], capture_output=True).returncode == 0
st.write(f"**{waiting}** {'queued ' if only else ''}leads waiting for a demo · builder is **{'running' if running else 'stopped'}**")
stop = logs / "STOP"
b1, b2 = st.columns(2)
if b1.button("Start continuous builder", disabled=running):
    stop.unlink(missing_ok=True)
    subprocess.Popen(["/bin/bash", str(config.ROOT / "run_pk.sh")], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    st.rerun()
if b2.button("Stop after current build", disabled=not running):
    logs.mkdir(parents=True, exist_ok=True)
    stop.touch()
runs = sorted(logs.glob("pk-run-*.log"))
if runs:
    st.code("\n".join(runs[-1].read_text(errors="ignore").splitlines()[-30:]), language="text")

# --- D. Google Sheet -----------------------------------------------------------------------------------------
st.header("Google Sheet")
last = logs / "last_sync"
st.write(f"Last sync: {last.read_text() if last.exists() else 'never'}")
if config.env("PK_SHEET_ID"):
    st.markdown(f"[Open the sheet](https://docs.google.com/spreadsheets/d/{config.env('PK_SHEET_ID')})")
    if st.button("Sync now"):
        try:
            st.success(do_sync(conn))
        except sheet.SheetError as exc:
            st.error(str(exc))
else:
    st.warning("PK_SHEET_ID is not set in .env")
