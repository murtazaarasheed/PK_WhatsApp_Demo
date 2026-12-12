"""Command line for the Pakistan pipeline. Run ``python -m pk_pipeline --help``."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone

from pk_pipeline import builder, config, expire, leads, runner, sheet
from pk_pipeline.db import connect
from pk_pipeline.places import PlacesClient
from pk_pipeline.usage import DEFAULT_DAILY_LIMIT, GoogleUsage


def usage_for(conn, daily_limit: int = DEFAULT_DAILY_LIMIT) -> GoogleUsage:
    # SALES_WORKFLOW_DB is optional and opened read-only, so UK searches share the cap.
    return GoogleUsage(conn, daily_limit=daily_limit, uk_db_path=config.env("SALES_WORKFLOW_DB") or None)


def places_for(conn, daily_limit: int = DEFAULT_DAILY_LIMIT) -> PlacesClient:
    return PlacesClient(config.env("GOOGLE_MAPS_API_KEY"), usage_for(conn, daily_limit))


def open_sheet():
    return sheet.open_spreadsheet(str(config.path("GOOGLE_SA_JSON", "secrets/sheets-sa.json")),
                                  config.env("PK_SHEET_ID"))


def do_sync(conn) -> dict:
    counts = sheet.sync(conn, open_sheet().worksheet(sheet.TAB))
    (config.logs_dir() / "last_sync").parent.mkdir(parents=True, exist_ok=True)
    (config.logs_dir() / "last_sync").write_text(datetime.now(timezone.utc).replace(microsecond=0).isoformat())
    return counts


def split(text: str) -> list[str]:
    return [x.strip() for x in text.split(",") if x.strip()]


def main(argv: list[str]) -> int:
    config.load_env()
    p = argparse.ArgumentParser(prog="python -m pk_pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("usage", help="Google requests used this month")
    d = sub.add_parser("discover", help="find leads (uses Google searches)")
    d.add_argument("--city", required=True)
    d.add_argument("--areas", required=True, help="comma-separated")
    d.add_argument("--categories", required=True, help="comma-separated")
    d.add_argument("--pages", type=int, default=1)
    b = sub.add_parser("build", help="build one demo by hand")
    b.add_argument("--lead", type=int, help="lead id (default: the next new lead)")
    sub.add_parser("preflight", help="check Claude answers on the Pro login")
    sub.add_parser("run", help="continuous builder (normally started by run_pk.sh)")
    sub.add_parser("sync", help="sync the Google Sheet")
    sub.add_parser("sheet-setup", help="one-time sheet layout")
    e = sub.add_parser("expire", help="remove demos older than 14 days without interest")
    e.add_argument("--dry-run", action="store_true")
    sub.add_parser("retention", help="blank Google data on stale leads")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    conn = connect(config.db_path())
    logs, demos, base = config.logs_dir(), config.demos_dir(), config.demo_base_url()

    if args.cmd == "usage":
        print(usage_for(conn).summary())
    elif args.cmd == "discover":
        if not config.env("GOOGLE_MAPS_API_KEY"):
            print(f"GOOGLE_MAPS_API_KEY is not set: add it to {config.ROOT / '.env'}", file=sys.stderr)
            return 1
        queries, most = leads.plan_run(args.city, split(args.areas), split(args.categories), args.pages)
        usage = usage_for(conn)
        print(f"{queries} queries, up to {most} of {usage.remaining('search')} remaining Google searches")
        print(json.dumps(leads.discover(conn, places_for(conn), args.city, split(args.areas),
                                        split(args.categories), args.pages)))
        print(usage.summary())
    elif args.cmd == "build":
        lead = (conn.execute("SELECT * FROM pk_leads WHERE id = ?", (args.lead,)).fetchone() if args.lead
                else builder.next_lead(conn))
        if lead is None:
            print("no lead to build")
            return 1
        if lead["status"] == "dnc" or not lead["name"]:
            print("lead is do-not-contact or has no data")
            return 1
        if builder.preflight() != "ok":
            print("Claude is not ready on the Pro login: run python3 -m pk_pipeline preflight for the reason")
            return 1
        result = builder.build_one(conn, lead, demos, base, logs)
        print(result, conn.execute("SELECT demo_url, notes FROM pk_leads WHERE id = ?", (lead["id"],)).fetchone()[:])
        return 0 if result == "ok" else 1
    elif args.cmd == "preflight":
        result = builder.preflight()
        print(result)
        return 0 if result == "ok" else 1
    elif args.cmd == "run":
        try:
            summary = runner.run(conn, demos, base, logs,
                                 expire_enabled=config.env("PK_EXPIRE_ENABLED") == "1")
        except Exception as exc:  # noqa: BLE001 - tell Murtaza, launchd restarts the runner later
            runner.notify(f"Builder crashed: {exc}")
            raise
        if config.env("PK_SHEET_ID"):
            print(do_sync(conn))
        return 1 if summary["stopped"] not in ("", "STOP file") else 0
    elif args.cmd == "sync":
        print(do_sync(conn))
    elif args.cmd == "sheet-setup":
        sa = json.loads(config.path("GOOGLE_SA_JSON", "secrets/sheets-sa.json").read_text())["client_email"]
        sheet.setup(open_sheet(), sa)
        print("sheet ready; share it with", sa, "(Editor) and with Khadeeja")
    elif args.cmd == "expire":
        slugs = expire.expire(conn, demos, dry_run=args.dry_run)
        print(("would remove: " if args.dry_run else "removed: ") + (", ".join(slugs) or "nothing"))
    elif args.cmd == "retention":
        print(f"blanked Google data on {expire.retention(conn)} leads")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
