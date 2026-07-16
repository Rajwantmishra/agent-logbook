"""Tests for the agent-logbook viewer (report generation, no browser needed)."""

from agent_logbook import db as memdb
from agent_logbook import viewer


def _make_db(tmp_path, name, entries):
    db_path = tmp_path / name / ".claude" / "logbook.db"
    db_path.parent.mkdir(parents=True)
    conn = memdb.connect(str(db_path))
    for type_, content, entity in entries:
        memdb.remember(conn, type_, content, entity=entity)
    conn.close()
    return db_path


def test_discover_dbs_explicit_paths(tmp_path):
    db_path = _make_db(tmp_path, "proj-a", [("fact", "hello", "x")])
    found = viewer.discover_dbs([str(db_path)], None)
    assert found == {"proj-a": str(db_path)}


def test_discover_dbs_via_dir(tmp_path):
    _make_db(tmp_path, "proj-a", [("fact", "a", "x")])
    _make_db(tmp_path, "proj-b", [("fact", "b", "y")])
    found = viewer.discover_dbs([], str(tmp_path))
    assert set(found.keys()) == {"proj-a", "proj-b"}


def test_discover_dbs_finds_new_default_agent_logbook_path(tmp_path):
    db_path = tmp_path / "proj-c" / ".agent-logbook" / "logbook.db"
    db_path.parent.mkdir(parents=True)
    memdb.connect(str(db_path)).close()
    found = viewer.discover_dbs([], str(tmp_path))
    assert found == {"proj-c": str(db_path)}


def test_discover_dbs_agent_logbook_path_wins_over_legacy_claude_path(tmp_path):
    # If a project somehow has both, the current-convention path should win.
    new_path = tmp_path / "proj-d" / ".agent-logbook" / "logbook.db"
    new_path.parent.mkdir(parents=True)
    memdb.connect(str(new_path)).close()
    old_path = tmp_path / "proj-d" / ".claude" / "logbook.db"
    old_path.parent.mkdir(parents=True)
    memdb.connect(str(old_path)).close()
    found = viewer.discover_dbs([], str(tmp_path))
    assert found == {"proj-d": str(new_path)}


def test_collect_returns_stats_and_memories(tmp_path):
    db_path = _make_db(tmp_path, "proj-a", [("decision", "use sqlite", "db-choice")])
    data = viewer.collect(str(db_path))
    assert data["stats"]["total"] == 1
    assert len(data["memories"]) == 1
    assert data["memories"][0]["content"] == "use sqlite"


def test_render_html_includes_project_names_and_memories(tmp_path):
    db_path = _make_db(tmp_path, "proj-a", [("fact", "auth uses jwt", "auth")])
    projects = {"proj-a": viewer.collect(str(db_path))}
    out = viewer.render_html(projects)
    assert "proj-a" in out
    assert "auth uses jwt" in out
    assert "savings ratio" in out.lower()


def test_render_html_handles_empty_project(tmp_path):
    db_path = tmp_path / "empty" / ".claude" / "logbook.db"
    db_path.parent.mkdir(parents=True)
    conn = memdb.connect(str(db_path))
    conn.close()
    projects = {"empty": viewer.collect(str(db_path))}
    out = viewer.render_html(projects)
    assert "no live memories" in out
