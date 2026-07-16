"""agent-logbook init: detect an agentic coding tool in the current project
and wire up both the memory-protocol instructions and the MCP server
registration for it. Claude Code, Cursor, and GitHub Copilot are detected
and handled automatically; anything else falls back to printing the raw
protocol text and a generic MCP config snippet to adapt by hand.

Run:  agent-logbook-init [--dir PATH] [--tool claude|cursor|copilot|manual] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import re
from importlib import resources
from pathlib import Path

MARKER_START = "<!-- agent-logbook:memory-protocol:start -->"
MARKER_END = "<!-- agent-logbook:memory-protocol:end -->"

DEFAULT_DB_PATH = ".agent-logbook/logbook.db"
SERVER_ARGS = ["-m", "agent_logbook.server", "--db", DEFAULT_DB_PATH]

# (relative config path, top-level key the server list lives under, whether
# to include a "type": "stdio" field — Claude Code and VS Code/Copilot's
# documented examples include it; Cursor's documented example does not, so
# we match each tool's own convention rather than assuming they're uniform)
MCP_CONFIG = {
    "claude": (".mcp.json", "mcpServers", True),
    "cursor": (".cursor/mcp.json", "mcpServers", False),
    "copilot": (".vscode/mcp.json", "servers", True),
}


def protocol_text() -> str:
    """The packaged copy of MEMORY_PROTOCOL.md, stripped of its own
    installation-instructions comment (that's for humans browsing the repo,
    not for embedding into a target project's instructions file)."""
    raw = resources.files("agent_logbook").joinpath("MEMORY_PROTOCOL.md").read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->\n?", "", raw, flags=re.DOTALL).strip()


def _wrapped_block() -> str:
    return f"\n{MARKER_START}\n{protocol_text()}\n{MARKER_END}\n"


# ---------------------------------------------------------------- detection

def detect_tools(root: Path) -> list[str]:
    """Which of the tools we know about already have a footprint in this
    project. Order is stable (claude, cursor, copilot) for predictable output."""
    found = []
    if (root / "CLAUDE.md").exists() or (root / ".claude").is_dir() or (root / ".mcp.json").exists():
        found.append("claude")
    if (root / ".cursor").is_dir():
        found.append("cursor")
    if (root / ".github" / "copilot-instructions.md").exists() or (root / ".vscode" / "mcp.json").exists():
        found.append("copilot")
    return found


# ------------------------------------------------------------- instructions

def _append_markdown_block(path: Path, dry_run: bool) -> str:
    """Append the marker-wrapped protocol block to a markdown file, creating
    it if needed. Idempotent: a second run is a no-op."""
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if MARKER_START in existing:
        return f"{path}: already present, no change"
    if dry_run:
        return f"{path}: would {'create' if not path.exists() else 'append to'} (protocol block)"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        if existing and not existing.endswith("\n"):
            f.write("\n")
        f.write(_wrapped_block())
    return f"{path}: wrote protocol block"


def write_instructions(tool: str, root: Path, dry_run: bool) -> str:
    if tool == "claude":
        return _append_markdown_block(root / "CLAUDE.md", dry_run)
    if tool == "copilot":
        return _append_markdown_block(root / ".github" / "copilot-instructions.md", dry_run)
    if tool == "cursor":
        path = root / ".cursor" / "rules" / "agent-logbook-memory.mdc"
        if path.exists():
            return f"{path}: already present, no change"
        if dry_run:
            return f"{path}: would create (protocol rule file)"
        path.parent.mkdir(parents=True, exist_ok=True)
        frontmatter = "---\ndescription: agent-logbook memory protocol\nalwaysApply: true\n---\n\n"
        path.write_text(frontmatter + protocol_text() + "\n", encoding="utf-8")
        return f"{path}: wrote protocol rule file"
    raise ValueError(f"unknown tool: {tool}")


# --------------------------------------------------------------- mcp config

def write_mcp_config(tool: str, root: Path, dry_run: bool) -> str:
    """Merge a 'memory' server entry into the tool's MCP config file,
    preserving any other servers already registered there."""
    rel_path, key, include_type = MCP_CONFIG[tool]
    path = root / rel_path

    existing: dict = {}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return f"{path}: exists but isn't valid JSON — left untouched, add the 'memory' server manually"

    servers = existing.get(key, {})
    if "memory" in servers:
        return f"{path}: 'memory' server already registered, no change"
    if dry_run:
        return f"{path}: would add 'memory' server under \"{key}\""

    entry = {"command": "python", "args": SERVER_ARGS}
    if include_type:
        entry = {"type": "stdio", **entry}
    servers["memory"] = entry
    existing[key] = servers
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    return f"{path}: registered 'memory' server under \"{key}\""


# --------------------------------------------------------------------- cli

MANUAL_MESSAGE = """No supported tool detected in {root} (or none matched --tool).

Do it by hand:
1. Paste the block below into whatever file your tool reads for custom
   instructions (Claude Code: CLAUDE.md. Cursor: .cursor/rules/*.mdc.
   Copilot: .github/copilot-instructions.md. Something else: check its docs).
2. Register the MCP server yourself: command "python", args
   ["-m", "agent_logbook.server", "--db", "{db_path}"] — the exact config
   file and top-level key (mcpServers vs servers) depend on the tool; see
   README.md for the three we already know.

{marker_start}
{protocol}
{marker_end}
"""


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Wire up agent-logbook's memory protocol and MCP registration for the agentic tool(s) in this project."
    )
    parser.add_argument("--dir", default=".", help="Project directory (default: current directory)")
    parser.add_argument("--tool", choices=["claude", "cursor", "copilot", "manual"],
                         help="Force a specific tool instead of auto-detecting")
    parser.add_argument("--dry-run", action="store_true", help="Show what would change without writing anything")
    args = parser.parse_args()

    root = Path(args.dir).resolve()

    if args.tool == "manual":
        print(MANUAL_MESSAGE.format(root=root, db_path=DEFAULT_DB_PATH, marker_start=MARKER_START,
                                     protocol=protocol_text(), marker_end=MARKER_END))
        return

    tools = [args.tool] if args.tool else detect_tools(root)
    if not tools:
        print(MANUAL_MESSAGE.format(root=root, db_path=DEFAULT_DB_PATH, marker_start=MARKER_START,
                                     protocol=protocol_text(), marker_end=MARKER_END))
        return

    for tool in tools:
        print(f"[{tool}]")
        print("  " + write_instructions(tool, root, args.dry_run))
        print("  " + write_mcp_config(tool, root, args.dry_run))

    if args.dry_run:
        print("\n(dry run — nothing was written; rerun without --dry-run to apply)")


if __name__ == "__main__":
    main()
