# agent-logbook — Implementation Guide

A local, SQLite-backed long-term memory for AI assistants, served over MCP. The context window stays small (working memory); durable knowledge lives in a queryable database (long-term memory). The model writes *distillations* — one-or-two-sentence structured rows — never transcripts.

## Project layout

```
agent-logbook/
├── pyproject.toml              # pip-installable, entry point: agent-logbook
├── src/agent_logbook/
│   ├── db.py                   # all storage logic (pure sqlite3, no deps)
│   └── server.py               # MCP stdio server (FastMCP), 7 tools
├── tests/test_db.py            # 18 tests, pure-Python, no MCP needed
├── MEMORY_PROTOCOL.md          # paste into your CLAUDE.md / system prompt
├── mcp.json.example            # sample .mcp.json for Claude Code
├── IMPLEMENTATION_GUIDE.md
└── TESTING_GUIDE.md
```

## How it works

There is one table, `memories`, holding five types of row: `fact`, `decision`, `task`, `question`, `note`. Each row carries an optional `entity` slug (what it's about), a `salience` score, and a `superseded_by` pointer. An FTS5 virtual table mirrors the content for full-text search, kept in sync by triggers.

Four mechanisms do the real work. **Budgeted recall**: `recall(query, budget_tokens)` ranks matches by BM25 relevance weighted by salience and stops adding rows once the token budget is spent, so retrieval cost stays flat no matter how old the project gets. **Salience decay and reinforcement**: every server start applies a decay tick; every retrieval bumps the retrieved rows, so useful memories stay hot and noise sinks toward the floor (0.1) without ever being deleted. **Supersession chains**: nothing is overwritten — `supersede(old_id, new_content)` inserts a new row and links the old one to it; recall only ever returns chain heads, and `memory_history(id)` replays the evolution. **Write-time contradiction detection**: `remember()` checks for a live memory with the same type and entity before writing; on conflict it refuses and returns the existing rows, forcing an explicit choice — supersede, ask the user, or `force=true` to keep both.

## Getting started (10 minutes)

Step 1 — install. From the project root:

```bash
pip install -e .
```

This gives you a `agent-logbook` command and makes `python -m agent_logbook.server` work. Requires Python 3.10+ and installs only the `mcp` package.

Step 2 — register with Claude Code. Project scope writes to `.mcp.json` at the repo root, which you commit so the whole team gets it:

```bash
claude mcp add --scope project --transport stdio memory -- \
    python -m agent_logbook.server --db .claude/logbook.db
```

Or copy `mcp.json.example` to `.mcp.json` and edit. Add `.claude/logbook.db*` to `.gitignore` (the WAL creates sidecar files). Restart Claude Code or use `/mcp` to reconnect after config changes — a running session does not pick up edits. Check the server connected with `claude mcp list`, and note that Claude Code will ask permission on first tool use.

For Claude Desktop instead, add the same stdio command under `mcpServers` in `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`).

Step 3 — install the behavioral protocol. Paste the contents of `MEMORY_PROTOCOL.md` into your project's `CLAUDE.md` (Claude Code) or project instructions (Claude.ai). This is the step people skip and then wonder why memory sits unused: the tools only work if the model is told *when* to call them.

Step 4 — verify. Start a session and say "remember that we decided to use SQLite for storage, entity db-choice". Then start a *new* session and ask "what did we decide about storage?" — the answer should come from `recall`, not from context.

## Making it reusable

One database file per project, passed via `--db` (or the `MEM_DB_PATH` env var). The server binary is shared; the memory is isolated. A sensible convention is `.claude/logbook.db` inside each repo, or `~/.mem/<project>/logbook.db` if you'd rather keep it out of the working tree.

Because the package has an entry point, once you publish it (or install it with `pipx install .`), registering it in any new project is one line: `claude mcp add --scope project --transport stdio memory -- agent-logbook --db .claude/logbook.db`. The protocol snippet travels with it — keep `MEMORY_PROTOCOL.md` in the package and paste it per project.

Portability across AIs comes from keeping the intelligence in the server, not the prompt: conflict checks, budget enforcement, and chain management all live in `db.py`, so any MCP-compatible client gets the same guarantees regardless of how well its model behaves. The DB itself is a plain SQLite file — inspectable with any SQLite browser, greppable, backupable, and never locked to a vendor.

## Roadmap after v0

The natural v2 additions, in order of payoff: a semantic fallback using `sqlite-vec` for vague queries that FTS misses (add an embeddings column, query FTS first, vectors only when FTS returns nothing); a tiny CLI (`agent-logbook search "auth"`, `agent-logbook log`) so humans can audit what the AI stored, which builds trust fast; an uncommitted-work nudge where `recall` responses include "N turns since last remember()" to fight the model's tendency to forget committing; and per-entity memory summaries generated when a chain grows past ~10 links.
