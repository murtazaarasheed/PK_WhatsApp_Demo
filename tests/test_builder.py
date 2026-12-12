import json
import subprocess

import pytest

from conftest import add_lead
from pk_pipeline import builder, runner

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
    assert "Ali Salon" in text and "https://wa.me/923001234567" in text and "Use no photos at all" in text
    assert "Unofficial design concept by Nodeform Labs for Ali Salon. Not affiliated with or endorsed by Ali Salon." in text
    with pytest.raises(ValueError):
        builder.fill("{{NAME}} {{MISSING}}", {"NAME": "x"})


def test_next_lead_order_skips_blank_and_others(conn):
    add_lead(conn, "a", status="demo_ready")
    add_lead(conn, "b", name="")
    second = add_lead(conn, "c")
    add_lead(conn, "d")
    assert builder.next_lead(conn)["id"] == second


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


def test_runner_waits_out_usage_limit(conn, repo, tmp_path, monkeypatch):
    add_lead(conn, "a")
    add_lead(conn, "b")
    preflights = iter(["wait", "ok", "wait", "ok"])
    monkeypatch.setattr(builder, "preflight", lambda: next(preflights))
    outcomes = iter(["usage_limit", "ok", "ok"])

    def fake_build(conn, lead, *a):
        r = next(outcomes)
        conn.execute("UPDATE pk_leads SET status = ? WHERE id = ?", ("new" if r == "usage_limit" else "demo_ready",
                                                                     lead["id"]))
        return r
    monkeypatch.setattr(builder, "build_one", fake_build)
    sleeps = []
    summary = runner.run(conn, repo, "https://d", tmp_path / "logs", sleep=sleeps.append)
    assert summary == dict(built=2, failed=0, waits=1, stopped="") and len(sleeps) == 2


def test_runner_stops_when_not_on_pro(conn, repo, tmp_path, monkeypatch):
    add_lead(conn)
    monkeypatch.setattr(builder, "preflight", lambda: "billing")
    monkeypatch.setattr(builder, "build_one", lambda *a: pytest.fail("must not build"))
    assert runner.run(conn, repo, "https://d", tmp_path / "logs", sleep=lambda s: None)["stopped"] == \
        "Claude not available (see notification)"


def test_expired_login_stops_and_keeps_lead_queued(conn, repo, tmp_path, monkeypatch):
    out = f"{INIT_PRO}\n{result('Failed to authenticate: OAuth session expired and could not be refreshed')}"
    monkeypatch.setattr(builder, "claude", fake_claude(out, html=""))
    assert builder.preflight() == "login"
    lead = conn.execute("SELECT * FROM pk_leads WHERE id = ?", (add_lead(conn),)).fetchone()
    assert builder.build_one(conn, lead, repo, "https://d", tmp_path / "logs") == "login"
    assert conn.execute("SELECT status FROM pk_leads").fetchone()[0] == "new"
    sleeps = []
    summary = runner.run(conn, repo, "https://d", tmp_path / "logs", sleep=sleeps.append)
    assert summary["stopped"] == "Claude not available (see notification)" and not sleeps
