# agent-logbook — Testing Guide

There are three layers to test, and they fail in different ways: the storage core (deterministic, unit-testable), the MCP wiring (integration), and the model's behavior (the hard one — does the AI actually use the tools correctly?).

## Layer 1 — storage core (automated, included)

The suite (`tests/test_db.py`, `tests/test_init.py`, `tests/test_viewer.py`) runs with zero MCP dependency — `test_db.py` against in-memory SQLite, `test_init.py`/`test_viewer.py` against real temp-directory fixtures:

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest tests/ -v
```

All 47 tests currently pass. What `test_db.py` covers, and why each matters:

**Write path.** Valid writes return ids; invalid types and empty content raise. The critical cases are the conflict tests: writing a second live `decision` for the same entity must be *blocked* and must return the existing row (`test_conflict_blocks_write_without_force`), while `force=true` keeps both (`test_conflict_force_keeps_both`). If conflict detection silently breaks, the system degrades into exactly the contradictory-memory mess it was built to prevent — treat these tests as load-bearing.

**Supersession.** Superseding hides the old row from recall but preserves it (`test_supersede_creates_chain_and_hides_old_from_recall`), refuses to branch from a non-head node (`test_supersede_refuses_non_head`), and `history()` replays the full chain oldest-to-newest (`test_history_walks_full_chain`). That last test caught a real bug during development — the chain walker followed pointers backwards — which is a good reminder that graph-walking code always deserves a test.

**Recall.** Relevant rows match while unrelated ones don't; prefix matching makes "token" find "tokens". The budget test writes 30 large notes and asserts the sum of estimated tokens in the result never exceeds the budget — this is the property that keeps context cost flat forever, so if you change `estimate_tokens`, rerun it. Retrieval must bump salience; hostile query strings full of FTS5 operators (`"`, `*`, `NEAR(`) must not crash the parser; dropped memories must never resurface.

**Lifecycle.** Open tasks appear in `list_open` and disappear when marked done; 500 decay ticks never push salience below the 0.1 floor (memories fade, never vanish).

## Layer 2 — MCP integration (manual, 5 minutes)

First, a smoke test that the server exposes its tools without starting a client:

```bash
.venv/bin/python -c "
import asyncio
from agent_logbook import server
print([t.name for t in asyncio.run(server.mcp.list_tools())])"
```

Expected: `['recall', 'remember', 'supersede', 'list_open', 'set_status', 'memory_history', 'memory_stats']`.

Then test the live protocol with the MCP Inspector, which gives you a UI to call each tool by hand:

```bash
npx @modelcontextprotocol/inspector python -m agent_logbook.server --db /tmp/test.db
```

Walk this sequence in the Inspector: call `remember` with a decision → note the id; call `remember` again with a different decision, same entity → verify you get the conflict payload, not a write; call `supersede` with the old id → call `recall` and confirm only the new content returns; call `memory_history` on either id and confirm the full chain. Finally, in Claude Code itself, run `claude mcp list` to confirm the server shows as connected, and `/mcp` inside a session to check status.

## Layer 3 — behavioral testing (the one that actually matters)

The storage can be perfect and the system still fails if the model doesn't call the tools at the right moments. Test these five scenarios by hand after installing the protocol into CLAUDE.md, each in a *fresh* session so nothing rides along in context:

**Cold-start recall.** Session 1: make a decision explicitly ("we're going with JWT auth, remember it"). Session 2, fresh: ask "how are we handling auth?" Pass = the answer cites the memory; fail = the model guesses or says it doesn't know. If it fails, the protocol text isn't strong enough — make the "call recall at task start" instruction the first line.

**Unprompted commit.** Do a work block that produces a decision *without* saying "remember this". Check `memory_stats` afterwards. Models under-commit far more often than they over-commit; if counts don't grow, add the nudge pattern from the roadmap.

**Contradiction handling.** After storing "use Postgres", tell the model "actually let's use SQLite". Pass = it hits the conflict, then either supersedes or asks you which stands. Fail = two live contradictory decisions (check with `memory_stats` and a manual query).

**Distillation quality.** Open the DB and read what was stored: `sqlite3 .agent-logbook/logbook.db "SELECT type, entity, content FROM memories ORDER BY id DESC LIMIT 10"` (or run `agent-logbook-viewer` for a browsable view across projects). Rows should be one or two self-contained sentences. Paragraph-length rows mean the model is storing transcript, not distillation — tighten the `remember` instruction in the protocol.

**Budget discipline.** After a few weeks of real use, verify `recall` responses stay small even as the DB grows. This is the whole point of the architecture; if it holds, you've won.

Keep a simple scorecard (scenario × pass/fail) and rerun after any change to the protocol text — prompt changes regress silently, and this is the only way to notice.

## Regression habits

Run the pytest suite in CI on every change; it takes under a second. Before changing `db.py` schema, copy a production `memory.db` aside and verify the new code opens it (the schema uses `IF NOT EXISTS` throughout, so additive changes are safe; renames are not). And once the system has real data you care about, back up the single `.db` file — that's the entire state.
