# agent-logbook — Implementation Guide

A local, SQLite-backed long-term memory for AI assistants, served over MCP. The context window stays small (working memory); durable knowledge lives in a queryable database (long-term memory). The model writes *distillations* — one-or-two-sentence structured rows — never transcripts.

## Project layout

```
agent-logbook/
├── pyproject.toml              # pip-installable, 3 entry points (below)
├── src/agent_logbook/
│   ├── db.py                   # all storage logic (pure sqlite3, no deps)
│   ├── server.py               # MCP stdio server (FastMCP), 7 tools
│   ├── init.py                 # `agent-logbook-init`: detect + wire up a tool
│   ├── viewer.py                # `agent-logbook-viewer`: multi-project HTML report
│   └── MEMORY_PROTOCOL.md      # packaged copy init.py reads at runtime
├── tests/                      # pure-Python, no MCP needed to run them
├── MEMORY_PROTOCOL.md          # human-readable copy (kept in sync, see test_init.py)
├── mcp.json.example            # sample .mcp.json for Claude Code
├── IMPLEMENTATION_GUIDE.md
└── TESTING_GUIDE.md
```

Three console scripts ship with the package: `agent-logbook` (the MCP server
itself — this is what gets registered and launched by whatever tool you're
using), `agent-logbook-init` (one-time setup), and `agent-logbook-viewer` (the
report generator). They're deliberately separate binaries rather than
subcommands of one CLI, so that adding init/viewer behavior can never risk
regressing the actual registered server invocation.

## How it works

There is one table, `memories`, holding five types of row: `fact`, `decision`, `task`, `question`, `note`. Each row carries an optional `entity` slug (what it's about), a `salience` score, and a `superseded_by` pointer. An FTS5 virtual table mirrors the content for full-text search, kept in sync by triggers.

Four mechanisms do the real work. **Budgeted recall**: `recall(query, budget_tokens)` ranks matches by BM25 relevance weighted by salience and stops adding rows once the token budget is spent, so retrieval cost stays flat no matter how old the project gets. **Salience decay and reinforcement**: every server start applies a decay tick; every retrieval bumps the retrieved rows, so useful memories stay hot and noise sinks toward the floor (0.1) without ever being deleted. **Supersession chains**: nothing is overwritten — `supersede(old_id, new_content)` inserts a new row and links the old one to it; recall only ever returns chain heads, and `memory_history(id)` replays the evolution. **Write-time contradiction detection**: `remember()` checks for a live memory with the same type and entity before writing; on conflict it refuses and returns the existing rows, forcing an explicit choice — supersede, ask the user, or `force=true` to keep both.

## Getting started (2 minutes, or 10 if you do it by hand)

Step 1 — install. From the project root:

```bash
pip install -e .
```

This gives you three commands — `agent-logbook`, `agent-logbook-init`, `agent-logbook-viewer` — and makes `python -m agent_logbook.server` work. Requires Python 3.10+ and installs only the `mcp` package.

Step 2 — run `agent-logbook-init` in the project you want memory enabled for. It detects Claude Code (`CLAUDE.md`/`.claude/`/`.mcp.json`), Cursor (`.cursor/`), or GitHub Copilot (`.github/copilot-instructions.md`/`.vscode/mcp.json`) and, for each one it finds, writes both the MCP server registration and the behavioral protocol text — merging into any existing config rather than overwriting it, and safe to rerun (idempotent). Run `agent-logbook-init --dry-run` first if you want to see what it would touch before it touches anything, or `--tool cursor` (etc.) to force one instead of auto-detecting.

If none of those three are in use, `init` prints the protocol text and a generic MCP config snippet instead. Doing it by hand looks like this (Claude Code shown; the shape is the same for the others, see the table in README.md):

```bash
claude mcp add --scope project --transport stdio memory -- \
    python -m agent_logbook.server --db .agent-logbook/logbook.db
```

Or copy `mcp.json.example` to `.mcp.json` and edit. Add `.agent-logbook/*.db*` to `.gitignore` (the WAL creates sidecar files). Restart Claude Code or use `/mcp` to reconnect after config changes — a running session does not pick up edits. Check the server connected with `claude mcp list`, and note that Claude Code will ask permission on first tool use. Then paste `MEMORY_PROTOCOL.md`'s contents into `CLAUDE.md` yourself — this is the step people skip when doing it manually, and then wonder why memory sits unused: the tools only work if the model is told *when* to call them.

For Claude Desktop instead of Claude Code, add the same stdio command under `mcpServers` in `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`).

Step 3 — verify. Start a session and say "remember that we decided to use SQLite for storage, entity db-choice". Then start a *new* session and ask "what did we decide about storage?" — the answer should come from `recall`, not from context.

## Making it reusable

One database file per project, passed via `--db` (or the `MEM_DB_PATH` env var). The server binary is shared; the memory is isolated. `agent-logbook-init` defaults new registrations to `.agent-logbook/logbook.db` — deliberately not `.claude/`, since the same db is meant to be shared across whichever agentic tool you're using that day, not siloed per tool. (Existing setups using `.claude/logbook.db` keep working unchanged — it's just a `--db` argument.)

Portability across AIs comes from keeping the intelligence in the server, not the prompt: conflict checks, budget enforcement, and chain management all live in `db.py`, so any MCP-compatible client gets the same guarantees regardless of how well its model behaves. The DB itself is a plain SQLite file — inspectable with any SQLite browser, greppable, backupable, and never locked to a vendor.

## Exploring what's been stored

`agent-logbook-viewer [db paths...] [--dir folder] [--out report.html]` generates a single self-contained HTML file (no server, no external JS) comparing however many project databases it's given: a savings-metrics table (`recall_count`, `avg_tokens_per_recall`, `total_tokens_served`, `live_corpus_tokens`, `savings_ratio`), three bar charts built from the same numbers, and — per project — a searchable table of every live memory. Useful both for auditing what an agent actually chose to remember, and for eyeballing whether the savings claim holds up on your own projects rather than just the ones in the README.

## Roadmap after v0

The natural next additions, in order of payoff: a semantic fallback using `sqlite-vec` for vague queries that FTS misses (add an embeddings column, query FTS first, vectors only when FTS returns nothing); an uncommitted-work nudge where `recall` responses include "N turns since last remember()" to fight the model's tendency to forget committing; per-entity memory summaries generated when a chain grows past ~10 links; and widening `agent-logbook-init`'s auto-detection past Claude Code/Cursor/Copilot as other MCP clients' config conventions stabilize.
