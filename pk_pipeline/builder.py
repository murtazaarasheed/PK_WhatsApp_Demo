"""Build one Pakistan demo site with `claude -p` on the Claude Pro login only (plan §7, §7.5)."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sqlite3
import subprocess
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pk_pipeline.db import get_setting, now_iso, update_lead

log = logging.getLogger(__name__)

PK_MODEL = "sonnet"  # one-page sites don't need the largest model; change after reviewing the first demos
COMPANY_URL = "https://nodeformlabs.co.uk"
TEMPLATE = Path(__file__).with_name("build_prompt_pk.md")
PRODUCT = Path(__file__).with_name("product_pk.md")
# The design skill the Nodeform Labs website was built with, vendored from NodeForm_Labs_Website.
SKILL = Path(__file__).resolve().parent.parent / "skills" / "impeccable"
LAUNCHER = ".claude/skills/impeccable/scripts/impeccable"
# The design-detector hooks from NodeForm_Labs_Website/.claude/settings.local.json.
_HOOK = f'[ ! -f "${{CLAUDE_PROJECT_DIR}}/{LAUNCHER}" ] || "${{CLAUDE_PROJECT_DIR}}/{LAUNCHER}" hook'
HOOKS = {"hooks": {
    "SessionStart": [{"hooks": [{"type": "command", "command": _HOOK, "timeout": 5}]}],
    "PostToolUse": [{"matcher": "Edit|Write", "hooks": [{"type": "command", "command": _HOOK, "timeout": 5}]}],
    "Stop": [{"hooks": [{"type": "command", "command": _HOOK, "timeout": 30}]}],
}}
SITE_SUFFIXES = {".html", ".css", ".js"}  # only these, from the top of the build folder, are published
# Fixed part of the notice bar every Nodeform demo carries (same as the UK demos).
NOTICE = "Unofficial design concept by Nodeform Labs for "
BUILD_TIMEOUT = 45 * 60  # the design process (skill, roll, detector) takes longer than a plain build
# Any of these makes `claude -p` bill API credits instead of the Pro subscription.
BILLING_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
USAGE_LIMIT = re.compile(r"usage limit|limit reached|hit your limit|limit will reset", re.I)
# An expired or missing login does not fix itself: stop and tell Murtaza instead of waiting.
LOGIN_EXPIRED = re.compile(r"failed to authenticate|oauth session expired|not logged in|please run /login", re.I)
TRACKERS = re.compile(r"googletagmanager|google-analytics|gtag\(|connect\.facebook\.net|fbq\(|hotjar|clarity\.ms"
                      r"|plausible\.io|segment\.(com|io)", re.I)
RASTER = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}


def child_env() -> dict:
    return {k: v for k, v in os.environ.items() if k not in BILLING_VARS}


def claude(args: list[str], prompt: str, cwd: Optional[Path] = None, timeout: int = BUILD_TIMEOUT) -> tuple[int, str]:
    """Run `claude -p` with the billing variables stripped. Returns (exit code, stdout + stderr)."""
    p = subprocess.run([os.environ.get("CLAUDE_CLI", "claude"), "-p", *args], input=prompt, capture_output=True,
                       text=True, cwd=cwd, env=child_env(), timeout=timeout)
    return p.returncode, p.stdout + p.stderr


def stream_info(output: str) -> tuple[Optional[str], str, bool]:
    """(apiKeySource from the init line, final result text, whether Claude reported an error)."""
    source, result, is_error = None, "", False
    for line in output.splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            if source is None and "apiKeySource" in obj:
                source = obj["apiKeySource"]
            if obj.get("type") == "result":
                result, is_error = str(obj.get("result") or ""), bool(obj.get("is_error"))
    return source, result, is_error


def preflight() -> str:
    """'ok', 'billing' (not on the Pro login), 'login' (login expired) or 'wait' (usage limit or not
    answering). Anything but 'ok' stops the run."""
    try:
        _, out = claude(["--model", "haiku", "--output-format", "stream-json", "--verbose"],
                        "Reply with exactly: OK", timeout=300)
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("preflight could not run claude: %s", exc)
        return "wait"
    source, result, _ = stream_info(out)
    if source != "none":
        log.warning("preflight: apiKeySource is %r, not 'none' (the Pro login)", source)
        return "billing"
    if result.strip().rstrip(".") == "OK":
        return "ok"
    if LOGIN_EXPIRED.search(result):
        log.warning("preflight: Claude login expired: %s", result[:200])
        return "login"
    log.warning("preflight: Claude did not reply OK. Its reply: %r. End of its output: %r", result[:200], out[-500:])
    return "wait"


def slugify(text: str) -> str:
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40].strip("-") or "business"


def slug_for(lead) -> str:
    return f"{slugify(lead['name'])}-{lead['id']}"


def fill(template: str, values: dict) -> str:
    for k, v in values.items():
        template = template.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_]+\}\}", template)
    if left:
        raise ValueError(f"unfilled placeholders: {left}")
    return template


def values_for(lead) -> dict:
    return {"NAME": lead["name"], "CATEGORY": lead["category"] or "", "AREA": lead["area"] or "",
            "CITY": lead["city"] or "", "MAPS_URL": lead["maps_url"] or "", "WA_NUMBER": lead["wa_number"],
            "SOCIAL_URL": lead["social_url"] or "(none)", "COMPANY_URL": COMPANY_URL}


def prompt_for(lead) -> str:
    return fill(TEMPLATE.read_text(), values_for(lead))


def prepare(work: Path, lead) -> None:
    """Give the build folder what the Nodeform Labs site had: the impeccable skill, its design hook, a PRODUCT.md."""
    shutil.copytree(SKILL, work / ".claude" / "skills" / "impeccable")
    (work / ".claude" / "settings.json").write_text(json.dumps(HOOKS, indent=2))
    (work / ".impeccable").mkdir()
    (work / ".impeccable" / "config.json").write_text('{"buildPath": "code"}\n')
    (work / "PRODUCT.md").write_text(fill(PRODUCT.read_text(), values_for(lead)))


def site_files(work: Path) -> list[Path]:
    return sorted(p for p in work.iterdir() if p.is_file() and p.suffix in SITE_SUFFIXES)


def check_site(site: Path, wa_number: str) -> list[str]:
    index = site / "index.html"
    if not index.is_file():
        return ["no index.html"]
    html = index.read_text(errors="ignore")
    problems = []
    if not any("robots" in t.lower() and "noindex" in t.lower() for t in re.findall(r"<meta[^>]*>", html, re.I)):
        problems.append("no noindex meta")
    if 'class="notice"' not in html or NOTICE not in html:
        problems.append("no demo notice bar")
    if f"wa.me/{wa_number}" not in html:
        problems.append("no WhatsApp link")
    if TRACKERS.search(html):
        problems.append("tracker found")
    if re.search(r"<form[^>]+action\s*=\s*[\"']?\s*https?:", html, re.I):
        problems.append("form posts to a URL")
    if any(p.suffix.lower() in RASTER and not p.relative_to(site).parts[0].startswith(".") for p in site.rglob("*")):
        problems.append("image files in the site (demos use no photos)")
    return problems


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def queued_only(conn: sqlite3.Connection) -> bool:
    """Dashboard setting: build only leads queued with "Queue for demo build" (default), or every new lead."""
    return get_setting(conn, "build_queued_only", "1") == "1"


def waiting_sql(conn: sqlite3.Connection) -> str:
    return "status = 'new' AND name <> ''" + (" AND queued_at IS NOT NULL" if queued_only(conn) else "")


def next_lead(conn: sqlite3.Connection):
    return conn.execute(f"SELECT * FROM pk_leads WHERE {waiting_sql(conn)} ORDER BY id LIMIT 1").fetchone()


def build_one(conn: sqlite3.Connection, lead, demos: Path, base_url: str, logs: Path) -> str:
    """Build, check, commit and push one demo. Returns 'ok', 'fail', 'usage_limit', 'login' or 'billing'.
    'usage_limit' covers any error Claude itself reports: the lead stays queued and the run must stop."""
    slug = slug_for(lead)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    work = logs / "work" / slug
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    prepare(work, lead)
    update_lead(conn, lead["id"], status="building")
    # Bash only for the skill's own script, by relative or absolute path.
    tools = f"Read,Write,Edit,Glob,Grep,Skill,Bash({LAUNCHER}:*),Bash(./{LAUNCHER}:*),Bash({work.resolve()}/{LAUNCHER}:*)"
    args = ["--model", PK_MODEL, "--output-format", "stream-json", "--verbose", "--allowedTools", tools]
    try:
        code, out = claude(args, prompt_for(lead), cwd=work)
    except subprocess.TimeoutExpired:
        code, out = 1, "build timed out"
    (logs / "builds").mkdir(parents=True, exist_ok=True)
    (logs / "builds" / f"{slug}-{stamp}.jsonl").write_text(out)

    source, result, is_error = stream_info(out)
    if source != "none":
        (logs / "STOP").touch()
        return _fail(conn, lead, work, logs, stamp, f"not on the Pro login (apiKeySource={source})", "billing")
    lines = result.strip().splitlines()
    last = lines[-1].strip() if lines else ""
    if last != "RESULT: ok" and LOGIN_EXPIRED.search(result):
        shutil.rmtree(work, ignore_errors=True)
        update_lead(conn, lead["id"], status="new")
        return "login"
    if last != "RESULT: ok" and (is_error or USAGE_LIMIT.search(out)):
        shutil.rmtree(work, ignore_errors=True)
        update_lead(conn, lead["id"], status="new")  # never failed because of a usage limit
        return "usage_limit"
    problems = check_site(work, lead["wa_number"]) if last == "RESULT: ok" else [last or f"claude exited {code}"]
    if problems:
        return _fail(conn, lead, work, logs, stamp, "; ".join(problems), "fail")

    (demos / slug).mkdir(parents=True, exist_ok=True)
    for f in site_files(work):
        shutil.copy2(f, demos / slug / f.name)
    shutil.rmtree(work, ignore_errors=True)
    git(demos, "add", "--", slug)
    if subprocess.run(["git", "-C", str(demos), "diff", "--cached", "--quiet"]).returncode:
        git(demos, "commit", "-q", "-m", f"PK demo: {slug}")
    git(demos, "push", "-q")
    update_lead(conn, lead["id"], status="demo_ready", demo_slug=slug, demo_url=f"{base_url}/{slug}/",
                demo_built_at=now_iso(), demo_expired_at=None, notes=None, queued_at=None)
    return "ok"


def _fail(conn, lead, work: Path, logs: Path, stamp: str, reason: str, outcome: str) -> str:
    failed = logs / "failed" / f"{work.name}-{stamp}"
    failed.parent.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(work / ".claude" / "skills", ignore_errors=True)  # a 2 MB copy of the skill; no need to keep it
    shutil.move(str(work), str(failed))
    update_lead(conn, lead["id"], status="build_failed", notes=reason, queued_at=None)
    log.warning("build failed for %s: %s", work.name, reason)
    return outcome
