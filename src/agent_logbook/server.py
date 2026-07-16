"""agent-logbook MCP server (stdio transport).

Run:  python -m agent_logbook.server --db /path/to/logbook.db
Or:   MEM_DB_PATH=/path/to/logbook.db python -m agent_logbook.server

Register with Claude Code (project scope, shared via .mcp.json):
  claude mcp add --scope project --transport stdio memory -- \
      python -m agent_logbook.server --db .claude/logbook.db
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from mcp.server.fastmcp import FastMCP

from agent_logbook import db as memdb

mcp = FastMCP("logbook")
_conn = None  # initialized in main()


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


@mcp.tool()
def recall(query: str, budget_tokens: int = 1500, types: list[str] | None = None) -> str:
    """Retrieve relevant long-term memories for the current task. Call this at
    the START of any task before doing work. Returns ranked memories (facts,
    decisions, open tasks/questions) within a token budget, plus a count of
    open items. `query` should be a few keywords describing the task."""
    memories = memdb.recall(_conn, query, budget_tokens=budget_tokens, types=types)
    open_items = memdb.list_open(_conn)
    return _dumps({
        "memories": [m.to_dict() for m in memories],
        "open_items_count": len(open_items),
        "hint": "Call list_open() to see open tasks/questions." if open_items else None,
    })


@mcp.tool()
def remember(type: str, content: str, entity: str | None = None, force: bool = False) -> str:
    """Persist ONE distilled memory after completing a work block. `type` is one
    of: fact, decision, task, question, note. `content` must be 1-2 sentences,
    self-contained, in past/declarative form (a distillation — never a raw
    transcript). `entity` is a short slug for what it concerns (e.g. 'auth',
    'db-choice'). If a live memory already exists for the same type+entity,
    this returns a CONFLICT without writing — then either supersede(old_id,...)
    to update it, ask the user which stands, or retry with force=true to keep
    both."""
    result = memdb.remember(_conn, type=type, content=content, entity=entity, force=force)
    if not result.written:
        return _dumps({
            "written": False,
            "conflict": True,
            "existing": [m.to_dict() for m in result.conflicts],
            "instruction": "Do not silently overwrite. Use supersede(old_id, new_content) "
                           "if this replaces the old memory; ask the user if unclear; "
                           "or call remember(..., force=true) to keep both.",
        })
    return _dumps({"written": True, "id": result.id})


@mcp.tool()
def supersede(old_id: int, new_content: str) -> str:
    """Replace an outdated memory with an updated one. The old memory is kept
    in the chain for history (never deleted). Use this when a decision or fact
    has changed."""
    new_id = memdb.supersede(_conn, old_id, new_content)
    return _dumps({"superseded": old_id, "new_id": new_id})


@mcp.tool()
def list_open(type: str | None = None) -> str:
    """List open tasks and questions (optionally filter by type: 'task' or
    'question'). Call when planning what to do next."""
    items = memdb.list_open(_conn, type=type)
    return _dumps({"open": [m.to_dict() for m in items]})


@mcp.tool()
def set_status(memory_id: int, status: str) -> str:
    """Mark a task/question as 'done' or 'dropped' (or reopen with 'open')."""
    memdb.set_status(_conn, memory_id, status)
    return _dumps({"id": memory_id, "status": status})


@mcp.tool()
def memory_history(memory_id: int) -> str:
    """Show the full supersession chain for a memory — how a fact/decision
    evolved over time. Useful for 'why did we think X before?' questions."""
    chain = memdb.history(_conn, memory_id)
    return _dumps({"chain": [m.to_dict() for m in chain]})


@mcp.tool()
def memory_stats() -> str:
    """Counts of total/live memories and open items. Cheap health check.
    Also reports token-usage metrics: recall_count, avg_tokens_per_recall,
    total_tokens_served (lifetime tokens returned by recall), live_corpus_tokens
    (estimated tokens across all live memories), and savings_ratio (live_corpus_tokens
    / avg_tokens_per_recall — roughly how many recalls it would take to read the
    whole corpus instead of a budgeted slice; null if no recalls have happened yet)."""
    return _dumps(memdb.stats(_conn))


def main() -> None:
    global _conn
    parser = argparse.ArgumentParser(description="agent-logbook MCP server")
    parser.add_argument("--db", default=os.environ.get("MEM_DB_PATH", "logbook.db"),
                        help="Path to the SQLite memory file (default: $MEM_DB_PATH or ./logbook.db)")
    args = parser.parse_args()

    db_dir = os.path.dirname(os.path.abspath(args.db))
    os.makedirs(db_dir, exist_ok=True)
    _conn = memdb.connect(args.db)

    # One decay tick per server start ≈ per session.
    memdb.decay(_conn)

    print(f"agent-logbook serving {args.db}", file=sys.stderr)
    mcp.run()  # stdio transport


if __name__ == "__main__":
    main()
