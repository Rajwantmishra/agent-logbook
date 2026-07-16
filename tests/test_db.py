"""Tests for the agent-logbook core (no MCP dependency needed — pure sqlite3)."""

import pytest

from agent_logbook import db as memdb


@pytest.fixture()
def conn():
    c = memdb.connect(":memory:")
    yield c
    c.close()


# ---------------------------------------------------------------- write path

def test_remember_writes_and_returns_id(conn):
    r = memdb.remember(conn, "fact", "The API uses snake_case for all JSON keys.", entity="api-style")
    assert r.written and r.id is not None


def test_remember_rejects_bad_type(conn):
    with pytest.raises(ValueError):
        memdb.remember(conn, "vibe", "not a valid type")


def test_remember_rejects_empty_content(conn):
    with pytest.raises(ValueError):
        memdb.remember(conn, "fact", "   ")


def test_conflict_blocks_write_without_force(conn):
    memdb.remember(conn, "decision", "Use Postgres for the main store.", entity="db-choice")
    r = memdb.remember(conn, "decision", "Use SQLite for the main store.", entity="db-choice")
    assert not r.written
    assert r.id is None
    assert len(r.conflicts) == 1
    assert "Postgres" in r.conflicts[0].content


def test_conflict_force_keeps_both(conn):
    memdb.remember(conn, "fact", "Service A talks to Service B.", entity="topology")
    r = memdb.remember(conn, "fact", "Service A also talks to Service C.", entity="topology", force=True)
    assert r.written
    live = conn.execute(
        "SELECT count(*) c FROM memories WHERE entity='topology' AND superseded_by IS NULL"
    ).fetchone()["c"]
    assert live == 2


def test_no_conflict_across_different_entities_or_types(conn):
    memdb.remember(conn, "decision", "Use Postgres.", entity="db-choice")
    r1 = memdb.remember(conn, "decision", "Use React.", entity="frontend")
    r2 = memdb.remember(conn, "fact", "db-choice was contentious.", entity="db-choice")
    assert r1.written and r2.written


# -------------------------------------------------------------- supersession

def test_supersede_creates_chain_and_hides_old_from_recall(conn):
    r = memdb.remember(conn, "decision", "Use Postgres for the main store.", entity="db-choice")
    new_id = memdb.supersede(conn, r.id, "Use SQLite for the main store (simpler ops).")
    results = memdb.recall(conn, "main store database")
    contents = [m.content for m in results]
    assert any("SQLite" in c for c in contents)
    assert not any("Postgres" in c for c in contents)
    assert new_id != r.id


def test_supersede_refuses_non_head(conn):
    r = memdb.remember(conn, "fact", "v1", entity="thing")
    mid = memdb.supersede(conn, r.id, "v2")
    memdb.supersede(conn, mid, "v3")
    with pytest.raises(ValueError):
        memdb.supersede(conn, r.id, "v4 branching from old node")


def test_history_walks_full_chain(conn):
    r = memdb.remember(conn, "fact", "v1", entity="thing")
    m = memdb.supersede(conn, r.id, "v2")
    memdb.supersede(conn, m, "v3")
    chain = memdb.history(conn, r.id)
    assert [c.content for c in chain] == ["v1", "v2", "v3"]


# -------------------------------------------------------------------- recall

def test_recall_matches_relevant_only(conn):
    memdb.remember(conn, "fact", "Auth tokens expire after 15 minutes.", entity="auth")
    memdb.remember(conn, "fact", "The logo is blue.", entity="branding")
    results = memdb.recall(conn, "authentication token expiry")
    assert len(results) >= 1
    assert all("logo" not in m.content for m in results)


def test_recall_respects_token_budget(conn):
    for i in range(30):
        memdb.remember(conn, "note", f"deploy pipeline note number {i}: " + "x" * 400, force=True)
    results = memdb.recall(conn, "deploy pipeline note", budget_tokens=300)
    total = sum(memdb.estimate_tokens(m.content) for m in results)
    assert total <= 300
    assert len(results) >= 1


def test_recall_bumps_salience(conn):
    r = memdb.remember(conn, "fact", "Deploys happen from the main branch only.", entity="deploy")
    before = conn.execute("SELECT salience FROM memories WHERE id=?", (r.id,)).fetchone()[0]
    memdb.recall(conn, "deploy branch")
    after = conn.execute("SELECT salience FROM memories WHERE id=?", (r.id,)).fetchone()[0]
    assert after > before


def test_recall_type_filter(conn):
    memdb.remember(conn, "fact", "Payments run through Stripe.", entity="payments")
    memdb.remember(conn, "task", "Add Stripe webhook retries.", entity="payments-task")
    only_tasks = memdb.recall(conn, "Stripe payments", types=["task"])
    assert all(m.type == "task" for m in only_tasks)


def test_recall_handles_hostile_query_strings(conn):
    memdb.remember(conn, "fact", "Rate limit is 100 rps.", entity="rate-limit")
    # FTS5 operators / punctuation must not crash
    assert memdb.recall(conn, 'rate" OR limit* NEAR( -bad') is not None
    assert memdb.recall(conn, "!!! ???") == []


# ------------------------------------------------------- tasks and questions

def test_list_open_and_set_status(conn):
    r = memdb.remember(conn, "task", "Write integration tests for recall.", entity="testing")
    assert len(memdb.list_open(conn)) == 1
    memdb.set_status(conn, r.id, "done")
    assert memdb.list_open(conn) == []


def test_dropped_memories_never_recalled(conn):
    r = memdb.remember(conn, "note", "Temporary scaffolding note about widgets.")
    memdb.set_status(conn, r.id, "dropped")
    assert memdb.recall(conn, "scaffolding widgets") == []


# --------------------------------------------------------------------- decay

def test_decay_reduces_salience_with_floor(conn):
    r = memdb.remember(conn, "fact", "Something old.", entity="old")
    for _ in range(500):
        memdb.decay(conn)
    s = conn.execute("SELECT salience FROM memories WHERE id=?", (r.id,)).fetchone()[0]
    assert 0.1 <= s < 1.0


def test_stats(conn):
    memdb.remember(conn, "fact", "A fact.")
    memdb.remember(conn, "task", "A task.")
    s = memdb.stats(conn)
    assert s["total"] == 2 and s["live"] == 2 and s["open_tasks"] == 1


# -------------------------------------------------------------------- metrics

def test_recall_logs_metrics_row(conn):
    memdb.remember(conn, "fact", "Auth tokens expire after 15 minutes.", entity="auth")
    results = memdb.recall(conn, "authentication token expiry")
    row = conn.execute(
        "SELECT op, tokens, rows FROM metrics WHERE op='recall' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert row["op"] == "recall"
    assert row["rows"] == len(results)
    assert row["tokens"] == sum(memdb.estimate_tokens(m.content) for m in results)


def test_remember_logs_metrics_only_on_write(conn):
    memdb.remember(conn, "decision", "Use Postgres for the main store.", entity="db-choice")
    n_after_first = conn.execute(
        "SELECT count(*) c FROM metrics WHERE op='remember'"
    ).fetchone()["c"]
    assert n_after_first == 1

    r = memdb.remember(conn, "decision", "Use SQLite for the main store.", entity="db-choice")
    assert not r.written
    n_after_conflict = conn.execute(
        "SELECT count(*) c FROM metrics WHERE op='remember'"
    ).fetchone()["c"]
    assert n_after_conflict == 1  # conflict-blocked write logs nothing


def test_supersede_logs_metrics(conn):
    r = memdb.remember(conn, "fact", "v1", entity="thing")
    memdb.supersede(conn, r.id, "v2")
    n = conn.execute("SELECT count(*) c FROM metrics WHERE op='supersede'").fetchone()["c"]
    assert n == 1


def test_stats_metrics_with_data(conn):
    memdb.remember(conn, "fact", "Auth tokens expire after 15 minutes.", entity="auth")
    memdb.remember(conn, "fact", "The logo is blue.", entity="branding")
    memdb.recall(conn, "authentication token expiry")
    memdb.recall(conn, "logo color")
    s = memdb.stats(conn)
    assert s["recall_count"] == 2
    assert s["avg_tokens_per_recall"] == s["total_tokens_served"] / 2
    assert s["live_corpus_tokens"] > 0
    assert s["savings_ratio"] == round(s["live_corpus_tokens"] / s["avg_tokens_per_recall"], 1)


def test_stats_metrics_empty_db_safe(conn):
    s = memdb.stats(conn)
    assert s["recall_count"] == 0
    assert s["avg_tokens_per_recall"] == 0
    assert s["total_tokens_served"] == 0
    assert s["savings_ratio"] is None


def test_all_live_excludes_superseded_and_dropped(conn):
    r = memdb.remember(conn, "fact", "v1", entity="thing")
    memdb.supersede(conn, r.id, "v2")
    r2 = memdb.remember(conn, "note", "temp note")
    memdb.set_status(conn, r2.id, "dropped")
    memdb.remember(conn, "decision", "kept decision", entity="keeper")

    live = memdb.all_live(conn)
    contents = [m.content for m in live]
    assert "v2" in contents
    assert "v1" not in contents
    assert "temp note" not in contents
    assert "kept decision" in contents


def test_metrics_table_migration_safety(tmp_path):
    """A pre-existing DB created before the metrics table existed must still
    open cleanly (IF NOT EXISTS schema is applied on every connect)."""
    db_path = str(tmp_path / "legacy.db")
    c = memdb.connect(db_path)
    c.execute("DROP TABLE metrics")
    c.commit()
    c.close()

    c2 = memdb.connect(db_path)
    memdb.remember(c2, "fact", "Still works after reopening.", entity="migration")
    s = memdb.stats(c2)
    assert s["total"] == 1
    c2.close()
