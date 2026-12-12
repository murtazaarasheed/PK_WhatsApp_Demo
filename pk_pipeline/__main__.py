"""Command line: ``python -m pk_pipeline usage`` prints this month's Google counters."""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

from pk_pipeline.usage import GoogleUsage


def connect(path: str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)


def usage_from_env() -> GoogleUsage:
    # PK_DB_PATH: this pipeline's DB. SALES_WORKFLOW_DB: optional, read-only, so UK searches share the cap.
    return GoogleUsage(connect(os.environ.get("PK_DB_PATH", "data/pk.db")),
                       uk_db_path=os.environ.get("SALES_WORKFLOW_DB") or None)


def main(argv: list[str]) -> int:
    if argv[:1] == ["usage"]:
        print(usage_from_env().summary())
        return 0
    print("usage: python -m pk_pipeline usage", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
