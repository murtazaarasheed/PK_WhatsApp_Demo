"""Continuous builder (plan §7.4): one build at a time until leads run out or a STOP file appears.
A Claude usage limit means wait and retry, never pay; anything but the Pro login stops the run."""
from __future__ import annotations

import logging
import sqlite3
import subprocess
import time
from datetime import date
from pathlib import Path
from typing import Callable

from pk_pipeline import builder, expire

log = logging.getLogger(__name__)
WAIT_SECONDS = 30 * 60
NOT_PRO = "Claude is not on the Pro login — stopped to avoid charges"
LOGIN = "Claude login expired — run claude, then /login, then restart the builder"


def notify(message: str) -> None:
    log.error(message)
    try:  # macOS notification; harmless elsewhere
        subprocess.run(["osascript", "-e", f'display notification "{message}" with title "PK demo builder"'],
                       capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass


def wait_for_claude(stop: Path, sleep: Callable[[float], None]) -> bool:
    """True once Claude answers on the Pro login; False if it is not on the Pro login or STOP appears."""
    while True:
        result = builder.preflight()
        if result == "ok":
            return True
        if result in ("billing", "login"):
            notify(NOT_PRO if result == "billing" else LOGIN)
            return False
        log.info("Claude usage limit or not answering: waiting 30 minutes")
        sleep(WAIT_SECONDS)
        if stop.exists():
            return False


def run(conn: sqlite3.Connection, demos: Path, base_url: str, logs: Path,
        expire_enabled: bool = False, sleep: Callable[[float], None] = time.sleep) -> dict:
    stop = logs / "STOP"
    summary = dict(built=0, failed=0, waits=0, stopped="")
    if not wait_for_claude(stop, sleep):
        summary["stopped"] = "STOP file" if stop.exists() else "Claude not available (see notification)"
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
        elif result == "billing":
            notify(NOT_PRO)
            summary["stopped"] = "not on the Pro login"
            break
        elif result == "login":
            notify(LOGIN)
            summary["stopped"] = "Claude login expired"
            break
        else:  # usage_limit: the lead is still 'new'
            summary["waits"] += 1
            if not wait_for_claude(stop, sleep):
                summary["stopped"] = "STOP file" if stop.exists() else "Claude not available (see notification)"
                break
    if stop.exists() and not summary["stopped"]:
        summary["stopped"] = "STOP file"
    log.info("run summary: %s", summary)
    return summary
