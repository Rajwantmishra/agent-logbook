# agent-logbook

Local SQLite long-term memory for AI assistants, served over MCP.
Context window = working memory. This database = long-term memory.

Every decision logged, nothing erased: agent-logbook writes distilled facts and
decisions to a plain SQLite file as your assistant works, ranks them by
relevance and salience so retrieval stays cheap no matter how old the project
gets, and keeps a full supersession chain when something changes — so you can
always ask "why did we think that before."

## Install

```bash
pip install agent-logbook
```

## Quickstart

Register the server with Claude Code (project scope, shared via `.mcp.json`):

```bash
claude mcp add --scope project --transport stdio memory -- \
    python -m agent_logbook.server --db .claude/logbook.db
```

Then paste `MEMORY_PROTOCOL.md` into your project's `CLAUDE.md`.

Docs: [IMPLEMENTATION_GUIDE.md](IMPLEMENTATION_GUIDE.md) (architecture + setup)
and [TESTING_GUIDE.md](TESTING_GUIDE.md) (3-layer test strategy).

## Development

```bash
pip install -e ".[dev]" && pytest
```
