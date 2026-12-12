from datetime import datetime, timedelta, timezone

from conftest import add_lead
from pk_pipeline import builder, expire
from test_builder import repo  # noqa: F401  (fixture)

NOW = datetime.now(timezone.utc)


def demo(conn, repo, pid, status, days_ago):
    (repo / pid).mkdir()
    (repo / pid / "index.html").write_text("x")
    return add_lead(conn, pid, status=status, demo_slug=pid, demo_url=f"https://d/{pid}/",
                    demo_built_at=(NOW - timedelta(days=days_ago)).isoformat())


def test_expire_dry_run_then_real(conn, repo):  # noqa: F811
    demo(conn, repo, "old", "sent", 20)
    demo(conn, repo, "keep", "interested", 20)
    demo(conn, repo, "young", "demo_ready", 3)
    builder.git(repo, "add", "-A")
    builder.git(repo, "commit", "-q", "-m", "demos")
    builder.git(repo, "push", "-q")
    assert expire.expire(conn, repo, dry_run=True) == ["old"] and (repo / "old").exists()
    assert expire.expire(conn, repo, dry_run=False) == ["old"]
    assert not (repo / "old").exists() and (repo / "keep").exists()
    assert "Expire 1 PK demo" in builder.git(repo, "log", "-1", "--format=%s", "@{u}")
    assert expire.expire(conn, repo, dry_run=False) == []


def test_retention_blanks_only_stale_unconverted(conn):
    old = (NOW - timedelta(days=31)).isoformat()
    stale = add_lead(conn, "stale", now=old)
    talked = add_lead(conn, "talked", status="replied", now=old)
    fresh = add_lead(conn, "fresh")
    assert expire.retention(conn) == 1
    rows = {r["id"]: r for r in conn.execute("SELECT * FROM pk_leads")}
    assert rows[stale]["name"] == "" and rows[stale]["wa_number"] is None and rows[stale]["place_id"] == "stale"
    assert rows[talked]["name"] and rows[fresh]["name"]
