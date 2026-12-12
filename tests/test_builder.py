import json
import sqlite3
import subprocess

import pytest

from conftest import add_lead
from pk_pipeline import builder, leads, runner
from pk_pipeline.db import connect, set_setting

INIT_PRO = json.dumps({"type": "system", "subtype": "init", "apiKeySource": "none"})
INIT_API = json.dumps({"type": "system", "subtype": "init", "apiKeySource": "ANTHROPIC_API_KEY"})
GOOD_HTML = ('<html><head><meta content="noindex, nofollow" name="robots"></head><body>'
             '<div class="notice" role="note"><p>Unofficial design concept by Nodeform Labs for Ali Salon.</p></div><a href="https://wa.me/923001234567">Chat</a></body></html>')


def result(text):
    return json.dumps({"type": "result", "result": text})


@pytest.fixture
def repo(tmp_path):
    """A demos repo with a bare remote, so commit and push really run."""
    remote, demos = tmp_path / "remote.git", tmp_path / "demos"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(demos)], check=True, capture_output=True)
    for k, v in (("user.email", "t@example.com"), ("user.name", "t")):
        subprocess.run(["git", "-C", str(demos), "config", k, v], check=True)
    (demos / "README").write_text("demos")
    builder.git(demos, "add", "README")
    builder.git(demos, "commit", "-q", "-m", "init")
    builder.git(demos, "push", "-q", "-u", "origin", "HEAD")
    return demos


def fake_claude(output, html=GOOD_HTML, seen=None):
    def run(args, prompt, cwd=None, timeout=0):
        if seen is not None:
            seen.append(prompt)
        if cwd and html:
            (cwd / "index.html").write_text(html)
        return 0, output
    return run


def test_child_env_drops_billing_vars(monkeypatch):
    for var in builder.BILLING_VARS:
        monkeypatch.setenv(var, "x")
    monkeypatch.setenv("HOME_OK", "1")
    env = builder.child_env()
    assert not set(builder.BILLING_VARS) & set(env) and env["HOME_OK"] == "1"


def test_fill_and_prompt(conn):
    lead = conn.execute("SELECT * FROM pk_leads WHERE id = ?", (add_lead(conn),)).fetchone()
    text = builder.prompt_for(lead)
    assert "Ali Salon" in text and "https://wa.me/923001234567" in text and "no photos at all" in text and "impeccable" in text
    assert "Unofficial design concept by Nodeform Labs for Ali Salon. Not affiliated with or endorsed by Ali Salon." in text
    with pytest.raises(ValueError):
        builder.fill("{{NAME}} {{MISSING}}", {"NAME": "x"})


def test_next_lead_order_skips_blank_and_others(conn):
    set_setting(conn, "build_queued_only", "0")
    add_lead(conn, "a", status="demo_ready")
    add_lead(conn, "b", name="")
    second = add_lead(conn, "c")
    add_lead(conn, "d")
    assert builder.next_lead(conn)["id"] == second


def test_queued_only_is_the_default(conn):
    add_lead(conn, "a")
    later = add_lead(conn, "b")
    assert builder.queued_only(conn) and builder.next_lead(conn) is None
    leads.queue_build(conn, [later])
    assert builder.next_lead(conn)["id"] == later
    set_setting(conn, "build_queued_only", "0")
    assert builder.next_lead(conn)["id"] == later - 1


def test_old_database_gets_queued_at(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE pk_leads (id INTEGER PRIMARY KEY, place_id TEXT NOT NULL UNIQUE, name TEXT NOT NULL,"
                  " status TEXT NOT NULL DEFAULT 'new')")
    assert "queued_at" in {r[1] for r in connect(path).execute("PRAGMA table_info(pk_leads)")}


def test_check_site(tmp_path):
    (tmp_path / "index.html").write_text(GOOD_HTML)
    assert builder.check_site(tmp_path, "923001234567") == []
    (tmp_path / "index.html").write_text("<html><script src='https://www.googletagmanager.com/x'></script>"
                                         "<form action='https://x.com'></form></html>")
    (tmp_path / "shop.jpg").write_bytes(b"x")
    assert len(builder.check_site(tmp_path, "923001234567")) == 6


def test_good_build_commits_and_pushes(conn, repo, tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(builder, "claude", fake_claude(f"{INIT_PRO}\n{result('Done.\nRESULT: ok')}", seen=seen))
    lead_id = add_lead(conn)
    lead = conn.execute("SELECT * FROM pk_leads WHERE id = ?", (lead_id,)).fetchone()
    assert builder.build_one(conn, lead, repo, "https://demo.example", tmp_path / "logs") == "ok"
    row = conn.execute("SELECT * FROM pk_leads WHERE id = ?", (lead_id,)).fetchone()
    assert row["status"] == "demo_ready" and row["demo_url"] == f"https://demo.example/ali-salon-{lead_id}/"
    assert builder.git(repo, "rev-parse", "HEAD") == builder.git(repo, "rev-parse", "@{u}")  # pushed
    assert (repo / f"ali-salon-{lead_id}" / "index.html").exists() and len(seen) == 1


def test_build_folder_has_the_design_skill_and_only_the_site_is_published(conn, repo, tmp_path, monkeypatch):
    setup = {}

    def run(args, prompt, cwd=None, timeout=0):
        setup.update(skill=(cwd / builder.LAUNCHER).is_file(), product=(cwd / "PRODUCT.md").read_text(),
                     hooks=json.loads((cwd / ".claude" / "settings.json").read_text()), tools=args[args.index("--allowedTools") + 1])
        (cwd / "index.html").write_text(GOOD_HTML)
        (cwd / "style.css").write_text("body{}")
        (cwd / ".impeccable" / "brief.md").write_text("contract")
        return 0, f"{INIT_PRO}\n{result('RESULT: ok')}"
    monkeypatch.setattr(builder, "claude", run)
    lead_id = add_lead(conn)
    lead = conn.execute("SELECT * FROM pk_leads WHERE id = ?", (lead_id,)).fetchone()
    assert builder.build_one(conn, lead, repo, "https://demo.example", tmp_path / "logs") == "ok"
    assert setup["skill"] and "Ali Salon" in setup["product"] and "{{" not in setup["product"]
    assert {"SessionStart", "PostToolUse", "Stop"} <= set(setup["hooks"]["hooks"])
    assert "Skill" in setup["tools"] and "Bash(.claude/skills/impeccable/scripts/impeccable:*)" in setup["tools"]
    assert "Bash," not in setup["tools"]  # never unrestricted Bash
    published = sorted(p.name for p in (repo / f"ali-salon-{lead_id}").iterdir())
    assert published == ["index.html", "style.css"]


def test_api_key_billing_fails_build_and_stops(conn, repo, tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "claude", fake_claude(f"{INIT_API}\n{result('RESULT: ok')}"))
    lead = conn.execute("SELECT * FROM pk_leads WHERE id = ?", (add_lead(conn),)).fetchone()
    assert builder.build_one(conn, lead, repo, "https://d", tmp_path / "logs") == "billing"
    assert (tmp_path / "logs" / "STOP").exists()
    assert conn.execute("SELECT status FROM pk_leads").fetchone()[0] == "build_failed"
    assert not list(repo.glob("ali-salon-*"))


def test_usage_limit_leaves_lead_new(conn, repo, tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "claude", fake_claude(f"{INIT_PRO}\nClaude AI usage limit reached|1765000000",
                                                       html=""))
    lead = conn.execute("SELECT * FROM pk_leads WHERE id = ?", (add_lead(conn),)).fetchone()
    assert builder.build_one(conn, lead, repo, "https://d", tmp_path / "logs") == "usage_limit"
    assert conn.execute("SELECT status FROM pk_leads").fetchone()[0] == "new"


def test_bad_site_fails_and_is_kept_for_review(conn, repo, tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "claude", fake_claude(f"{INIT_PRO}\n{result('RESULT: ok')}", html="<html></html>"))
    lead = conn.execute("SELECT * FROM pk_leads WHERE id = ?", (add_lead(conn),)).fetchone()
    assert builder.build_one(conn, lead, repo, "https://d", tmp_path / "logs") == "fail"
    row = conn.execute("SELECT status, notes FROM pk_leads").fetchone()
    assert row["status"] == "build_failed" and "noindex" in row["notes"]
    assert list((tmp_path / "logs" / "failed").iterdir())


def queue_all(conn):
    leads.queue_build(conn, [r[0] for r in conn.execute("SELECT id FROM pk_leads")])


def test_runner_stops_at_usage_limit_and_keeps_lead_queued(conn, repo, tmp_path, monkeypatch):
    add_lead(conn, "a")
    add_lead(conn, "b")
    queue_all(conn)
    monkeypatch.setattr(builder, "preflight", lambda: "ok")
    out = f"{INIT_PRO}\n" + json.dumps({"type": "result", "is_error": True, "result": "Something we never saw"})
    monkeypatch.setattr(builder, "claude", fake_claude(out, html=""))
    summary = runner.run(conn, repo, "https://d", tmp_path / "logs")
    assert summary == dict(built=0, failed=0, stopped=runner.LIMIT)
    assert [r[0] for r in conn.execute("SELECT status FROM pk_leads")] == ["new", "new"]
    assert builder.next_lead(conn) is not None  # still queued for the next run


def test_runner_does_not_start_at_usage_limit(conn, repo, tmp_path, monkeypatch):
    add_lead(conn)
    queue_all(conn)
    monkeypatch.setattr(builder, "preflight", lambda: "wait")
    monkeypatch.setattr(builder, "build_one", lambda *a: pytest.fail("must not build"))
    assert runner.run(conn, repo, "https://d", tmp_path / "logs")["stopped"] == runner.LIMIT


def test_runner_stops_when_not_on_pro(conn, repo, tmp_path, monkeypatch):
    add_lead(conn)
    queue_all(conn)
    monkeypatch.setattr(builder, "preflight", lambda: "billing")
    monkeypatch.setattr(builder, "build_one", lambda *a: pytest.fail("must not build"))
    assert runner.run(conn, repo, "https://d", tmp_path / "logs")["stopped"] == runner.NOT_PRO


def test_expired_login_stops_and_keeps_lead_queued(conn, repo, tmp_path, monkeypatch):
    out = f"{INIT_PRO}\n{result('Failed to authenticate: OAuth session expired and could not be refreshed')}"
    monkeypatch.setattr(builder, "claude", fake_claude(out, html=""))
    assert builder.preflight() == "login"
    lead = conn.execute("SELECT * FROM pk_leads WHERE id = ?", (add_lead(conn),)).fetchone()
    assert builder.build_one(conn, lead, repo, "https://d", tmp_path / "logs") == "login"
    assert conn.execute("SELECT status FROM pk_leads").fetchone()[0] == "new"
    assert runner.run(conn, repo, "https://d", tmp_path / "logs")["stopped"] == runner.LOGIN


def test_runner_builds_queue_then_stops(conn, repo, tmp_path, monkeypatch):
    add_lead(conn, "a")
    add_lead(conn, "b")
    leads.queue_build(conn, [2])
    monkeypatch.setattr(builder, "preflight", lambda: "ok")
    monkeypatch.setattr(builder, "claude", fake_claude(f"{INIT_PRO}\n{result('RESULT: ok')}"))
    assert runner.run(conn, repo, "https://d", tmp_path / "logs") == dict(built=1, failed=0, stopped="")
    rows = dict(conn.execute("SELECT id, status FROM pk_leads").fetchall())
    assert rows == {1: "new", 2: "demo_ready"}  # the unqueued lead was left alone
