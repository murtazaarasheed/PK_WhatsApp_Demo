"""Settings from the environment and the repo's .env file. Relative paths are relative to the repo."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path = ROOT / ".env") -> None:
    """Read KEY=value lines into os.environ; variables already set win."""
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def path(name: str, default: str) -> Path:
    p = Path(os.path.expanduser(env(name) or default))
    return p if p.is_absolute() else ROOT / p


def db_path() -> Path:
    return path("PK_DB_PATH", "data/pk.db")


def logs_dir() -> Path:
    return ROOT / "logs"  # run_pk.sh and launchd write here too


def demos_dir() -> Path:
    return path("DEMOS_REPO", "~/Documents/Nodeform_demos")


def demo_base_url() -> str:
    return env("DEMO_BASE_URL", "https://demo.nodeformlabs.co.uk").rstrip("/")


def use_photos() -> bool:
    return env("PK_USE_PHOTOS", "1") == "1"
