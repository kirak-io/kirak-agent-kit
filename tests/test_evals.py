"""The eval runner's own logic. No Claude Code, no database."""

import json
import sys
from pathlib import Path

import pytest

RUNNER = Path(__file__).resolve().parent.parent / "evals" / "runner"
sys.path.insert(0, str(RUNNER))

import approve  # noqa: E402
import run  # noqa: E402


@pytest.mark.parametrize("command,expected", [
    (".venv\\Scripts\\kirak.exe validate --strict --json", True),
    (".\\.venv\\Scripts\\python.exe -m kirak info 2>&1", True),
    (".venv/Scripts/kirak.exe info; .venv/Scripts/kirak.exe env --json", True),
    (".venv\\Scripts\\kirak.exe info; Remove-Item x", False),
    (".venv\\Scripts\\kirak.exe info $(Remove-Item x)", False),
    (".venv\\Scripts\\kirak.exe info | Out-File x", False),
    (".venv\\Scripts\\kirak.exe info\nRemove-Item x", False),
    (".venv\\Scripts\\kirak.exe deploy", False),
    ("C:\\other\\.venv\\Scripts\\kirak.exe info", False),
    ("", False),
])
def test_approves_only_the_projects_own_programs(tmp_path, command, expected):
    project = tmp_path / "run" / "app"
    project.mkdir(parents=True)
    assert approve.approved(command, str(project), tmp_path) is expected


def test_approves_nothing_outside_the_work_folder(tmp_path):
    (tmp_path / "work").mkdir()
    assert not approve.approved(".venv\\Scripts\\kirak.exe info", str(tmp_path), tmp_path / "work")


def test_npm_script_is_replaced_by_the_program(monkeypatch, tmp_path):
    script = tmp_path / "claude.cmd"
    monkeypatch.setattr(run.shutil, "which", lambda name: str(script))
    with pytest.raises(SystemExit, match="claude.exe"):
        run.claude_program()
    program = tmp_path / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
    program.parent.mkdir(parents=True)
    program.touch()
    assert run.claude_program() == str(program)
    monkeypatch.setattr(run.shutil, "which", lambda name: "/usr/bin/claude")
    assert run.claude_program() == "/usr/bin/claude"


def test_both_arms_get_the_same_approvals(monkeypatch):
    monkeypatch.setattr(run, "claude_program", lambda: "claude")
    scenario = {"prompt": "x"}
    without, with_kit = (run.claude_command(scenario, arm, None) for arm in ("without", "with"))
    assert with_kit[:len(without)] == without
    settings = json.loads(without[without.index("--settings") + 1])
    assert settings["hooks"]["PreToolUse"][0]["hooks"][0]["args"][-1] == str(run.WORK_ROOT)


def test_only_the_plugin_arm_gets_the_dev_mcp_server(monkeypatch):
    monkeypatch.setattr(run, "claude_program", lambda: "claude")
    commands = {arm: run.claude_command({"prompt": "x"}, arm, None) for arm in run.ARMS}
    with_kit = commands.pop("with")
    servers = json.loads(with_kit[with_kit.index("--mcp-config") + 1])["mcpServers"]
    assert list(servers) == ["kirak-dev"]
    assert servers["kirak-dev"]["args"][-1] == str(run.PLUGIN_DIR) + "\\mcp\\kirak-mcp"
    assert run.DEV_MCP_TOOLS in with_kit
    for command in commands.values():
        assert "--strict-mcp-config" in command
        assert "--mcp-config" not in command and run.DEV_MCP_TOOLS not in command


def test_summary_shows_the_mcp_server_and_its_calls(tmp_path):
    events = [
        {"type": "system", "subtype": "init", "mcp_servers": [{"name": "kirak-dev", "status": "connected"}]},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "mcp__kirak-dev__kirak_project_info", "input": {}},
            {"type": "tool_use", "name": "Read", "input": {}}]}},
    ]
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
    info = run.summarize_stream(transcript)
    assert (info["tool_calls"], info["mcp_calls"]) == (2, 1)
    old = {"scenario": "01", "arm": "with", "score": 1.0, "minutes": 1}  # recorded before the MCP columns
    run.write_summary(tmp_path, [{**old, **info}, old], None)
    rows = [line for line in (tmp_path / "summary.md").read_text(encoding="utf-8").splitlines() if line.startswith("| 01")]
    assert "| kirak-dev (connected) | 2 | 1 |" in rows[0]
    assert "| - | - | - |" in rows[1]
