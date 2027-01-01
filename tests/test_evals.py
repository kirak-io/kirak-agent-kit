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
