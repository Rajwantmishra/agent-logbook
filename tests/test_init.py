"""Tests for agent-logbook init (tool detection, instructions + MCP config
writing, idempotency, dry-run)."""

import json

from agent_logbook import init as agent_init


def test_protocol_text_strips_install_comment():
    text = agent_init.protocol_text()
    assert "<!--" not in text
    assert "long-term memory served by the" in text


def test_protocol_md_copies_stay_in_sync():
    import pathlib
    import re
    packaged = agent_init.protocol_text()
    root_raw = (pathlib.Path(__file__).parent.parent / "MEMORY_PROTOCOL.md").read_text(encoding="utf-8")
    root_stripped = re.sub(r"<!--.*?-->\n?", "", root_raw, flags=re.DOTALL).strip()
    assert packaged == root_stripped


def test_detect_tools_empty_dir(tmp_path):
    assert agent_init.detect_tools(tmp_path) == []


def test_detect_tools_claude_via_claude_md(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("hello")
    assert agent_init.detect_tools(tmp_path) == ["claude"]


def test_detect_tools_cursor_via_dir(tmp_path):
    (tmp_path / ".cursor").mkdir()
    assert agent_init.detect_tools(tmp_path) == ["cursor"]


def test_detect_tools_copilot_via_instructions(tmp_path):
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "copilot-instructions.md").write_text("hi")
    assert agent_init.detect_tools(tmp_path) == ["copilot"]


def test_detect_tools_multiple(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("hi")
    (tmp_path / ".cursor").mkdir()
    assert agent_init.detect_tools(tmp_path) == ["claude", "cursor"]


def test_write_instructions_claude_creates_and_is_idempotent(tmp_path):
    result1 = agent_init.write_instructions("claude", tmp_path, dry_run=False)
    assert "wrote" in result1
    content = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert agent_init.MARKER_START in content

    result2 = agent_init.write_instructions("claude", tmp_path, dry_run=False)
    assert "already present" in result2
    # still only one copy of the block
    assert content.count(agent_init.MARKER_START) == 1


def test_write_instructions_claude_appends_to_existing_file(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# My project\nSome existing notes.\n")
    agent_init.write_instructions("claude", tmp_path, dry_run=False)
    content = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert "Some existing notes." in content
    assert agent_init.MARKER_START in content


def test_write_instructions_cursor_creates_mdc_with_frontmatter(tmp_path):
    result = agent_init.write_instructions("cursor", tmp_path, dry_run=False)
    assert "wrote" in result
    path = tmp_path / ".cursor" / "rules" / "agent-logbook-memory.mdc"
    content = path.read_text(encoding="utf-8")
    assert content.startswith("---\n")
    assert "alwaysApply: true" in content


def test_write_instructions_dry_run_writes_nothing(tmp_path):
    result = agent_init.write_instructions("claude", tmp_path, dry_run=True)
    assert "would" in result
    assert not (tmp_path / "CLAUDE.md").exists()


def test_write_mcp_config_claude_creates_file(tmp_path):
    result = agent_init.write_mcp_config("claude", tmp_path, dry_run=False)
    assert "registered" in result
    data = json.loads((tmp_path / ".mcp.json").read_text(encoding="utf-8"))
    assert data["mcpServers"]["memory"]["command"] == "python"


def test_write_mcp_config_copilot_uses_servers_key(tmp_path):
    agent_init.write_mcp_config("copilot", tmp_path, dry_run=False)
    data = json.loads((tmp_path / ".vscode" / "mcp.json").read_text(encoding="utf-8"))
    assert "servers" in data
    assert "mcpServers" not in data
    assert data["servers"]["memory"]["args"] == agent_init.SERVER_ARGS
    assert data["servers"]["memory"]["type"] == "stdio"


def test_write_mcp_config_claude_and_copilot_include_type_stdio(tmp_path):
    agent_init.write_mcp_config("claude", tmp_path, dry_run=False)
    data = json.loads((tmp_path / ".mcp.json").read_text(encoding="utf-8"))
    assert data["mcpServers"]["memory"]["type"] == "stdio"


def test_write_mcp_config_cursor_omits_type_field(tmp_path):
    # Cursor's documented mcp.json example has no "type" key - match it exactly
    # rather than assuming all three tools share one shape.
    agent_init.write_mcp_config("cursor", tmp_path, dry_run=False)
    data = json.loads((tmp_path / ".cursor" / "mcp.json").read_text(encoding="utf-8"))
    assert "type" not in data["mcpServers"]["memory"]
    assert data["mcpServers"]["memory"]["command"] == "python"


def test_write_mcp_config_preserves_existing_servers(tmp_path):
    mcp_path = tmp_path / ".mcp.json"
    mcp_path.write_text(json.dumps({"mcpServers": {"other-tool": {"command": "node", "args": ["x.js"]}}}))
    agent_init.write_mcp_config("claude", tmp_path, dry_run=False)
    data = json.loads(mcp_path.read_text(encoding="utf-8"))
    assert "other-tool" in data["mcpServers"]
    assert "memory" in data["mcpServers"]


def test_write_mcp_config_idempotent(tmp_path):
    agent_init.write_mcp_config("claude", tmp_path, dry_run=False)
    result = agent_init.write_mcp_config("claude", tmp_path, dry_run=False)
    assert "already registered" in result


def test_write_mcp_config_dry_run_writes_nothing(tmp_path):
    result = agent_init.write_mcp_config("claude", tmp_path, dry_run=True)
    assert "would add" in result
    assert not (tmp_path / ".mcp.json").exists()


def test_write_mcp_config_invalid_json_left_untouched(tmp_path):
    mcp_path = tmp_path / ".mcp.json"
    mcp_path.write_text("{not valid json")
    result = agent_init.write_mcp_config("claude", tmp_path, dry_run=False)
    assert "isn't valid JSON" in result
    assert mcp_path.read_text(encoding="utf-8") == "{not valid json"
