"""Continuous builder (plan §7.4): one build at a time until the queue is empty or a STOP file appears.
The run stops as soon as Claude is unavailable: Pro usage limit, any error Claude reports, an expired login, or
anything but the Pro login. It never retries on its own; launchd or the dashboard starts the next run."""
from __future__ import annotations

import logging
import sqlite3
import subprocess
from datetime import date
from pathlib import Path

from pk_pipeline import builder, expire

log = logging.getLogger(__name__)
NOT_PRO = "Claude is not on the Pro login — stopped to avoid charges"
LOGIN = "Claude login expired — run claude, then /login, then restart the builder"
LIMIT = "Claude Pro usage limit reached (or Claude reported an error) — builder stopped, lead kept in the queue"
PREFLIGHT = {"billing": NOT_PRO, "login": LOGIN, "wait": LIMIT}
STOPS = {"billing": NOT_PRO, "login": LOGIN, "usage_limit": LIMIT}


def notify(message: str) -> None:
    log.error(message)
    try:  # macOS notification; harmless elsewhere
        subprocess.run(["osascript", "-e", f'display notification "{message}" with title "PK demo builder"'],
                       capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass


def run(conn: sqlite3.Connection, demos: Path, base_url: str, logs: Path, expire_enabled: bool = False) -> dict:
    stop = logs / "STOP"
    summary = dict(built=0, failed=0, stopped="")
    check = builder.preflight()
    if check != "ok":
        notify(PREFLIGHT[check])
        summary["stopped"] = PREFLIGHT[check]
        return summary
    builder.git(demos, "pull", "-q", "--ff-only")
    if builder.git(demos, "status", "--porcelain").strip():
        notify("Nodeform_demos has uncommitted changes — builder stopped")
        summary["stopped"] = "demos repo not clean"
        return summary
    builder.git(demos, "push", "-q")  # anything committed by a run that stopped before its push
    conn.execute("UPDATE pk_leads SET status = 'new' WHERE status = 'building'")  # a crashed build
    conn.commit()

    stamp = logs / "last_expire"
    if expire_enabled and (not stamp.exists() or stamp.read_text().strip() != date.today().isoformat()):
        log.info("expired demos: %s", expire.expire(conn, demos, dry_run=False))
        log.info("Google data blanked on %d stale leads", expire.retention(conn))
        stamp.write_text(date.today().isoformat())

    while not stop.exists():
        lead = builder.next_lead(conn)
        if lead is None:
            break
        result = builder.build_one(conn, lead, demos, base_url, logs)
        log.info("lead %s: %s", lead["id"], result)
        if result == "ok":
            summary["built"] += 1
        elif result == "fail":
            summary["failed"] += 1
        else:
            notify(STOPS[result])
            summary["stopped"] = STOPS[result]
            break
    if stop.exists() and not summary["stopped"]:
        summary["stopped"] = "STOP file"
    log.info("run summary: %s", summary)
    return summary
