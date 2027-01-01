"""The generated hook and MCP commands, run in the shells the coding tools use."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "plugins" / "kirak"
DEPLOY = {"tool_input": {"command": "kirak deploy --message caf\u00e9"}}

needs_sh = pytest.mark.skipif(shutil.which("sh") is None, reason="no sh")
needs_windows = pytest.mark.skipif(os.name != "nt", reason="Windows only")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def handler(hooks_file: str, event: str) -> dict:
    return load(PACKAGE / hooks_file)["hooks"][event][0]["hooks"][0]


def with_root(text: str) -> str:
    return re.sub(r"\$\{(CLAUDE_)?PLUGIN_ROOT\}", lambda _: str(PACKAGE), text)


def run(command: list, cwd: Path, event: dict, **env: str) -> subprocess.CompletedProcess:
    clean = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", "CURSOR_PROJECT_DIR")}
    return subprocess.run(command, cwd=cwd, input=json.dumps(event, ensure_ascii=False).encode("utf-8"),
                          capture_output=True, timeout=60, env={**clean, **env})


def powershell(line: str) -> list:
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", line]


def permission(proc: subprocess.CompletedProcess) -> str:
    return json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"]


@pytest.fixture(scope="module")
def project(tmp_path_factory) -> Path:
    """A Kirak project with its own Python, in a folder with a space; the guard needs no kirak."""
    root = tmp_path_factory.mktemp("with space") / "app"
    root.mkdir()
    (root / "kirak.json").write_text("{}", encoding="utf-8")
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(root / ".venv")], check=True)
    return root


# ----- Claude Code: one command line for sh and PowerShell -------------------------------------


@needs_sh
def test_claude_hook_in_sh(project, tmp_path):
    line = with_root(handler("hooks/hooks.json", "PreToolUse")["command"]).replace("\\", "/")
    assert permission(run(["sh", "-c", line], project, DEPLOY)) == "ask"
    outside = run(["sh", "-c", line], tmp_path, DEPLOY)
    assert (outside.returncode, outside.stdout, outside.stderr) == (0, b"", b"")


@needs_windows
def test_claude_hook_in_powershell(project, tmp_path):
    line = with_root(handler("hooks/hooks.json", "PreToolUse")["command"])
    assert permission(run(powershell(line), project, DEPLOY)) == "ask"
    outside = run(powershell(line), tmp_path, DEPLOY)
    assert (outside.returncode, outside.stdout, outside.stderr) == (0, b"", b"")


def test_claude_guard_covers_both_shell_tools():
    matcher = load(PACKAGE / "hooks" / "hooks.json")["hooks"]["PreToolUse"][0]["matcher"]
    assert re.fullmatch(matcher, "Bash") and re.fullmatch(matcher, "PowerShell")


# ----- Copilot: refuses the tool call when a hook fails, so the hook must never fail -------------


@needs_sh
def test_copilot_hook_in_sh(project, tmp_path):
    line = with_root(handler("com.github.copilot/hooks/hooks.json", "PreToolUse")["bash"]).replace("\\", "/")
    assert permission(run(["sh", "-c", line], project, DEPLOY)) == "ask"
    assert run(["sh", "-c", line.replace("kirak-hook.sh", "missing.sh")], tmp_path, DEPLOY).returncode == 0


@needs_windows
def test_copilot_hook_in_powershell(project, tmp_path):
    line = with_root(handler("com.github.copilot/hooks/hooks.json", "PreToolUse")["powershell"])
    assert permission(run(powershell(line), project, DEPLOY)) == "ask"
    assert run(powershell(line), tmp_path, DEPLOY).returncode == 0
    assert run(powershell(line.replace("kirak-hook.ps1", "missing.ps1")), tmp_path, DEPLOY).returncode == 0


# ----- the PowerShell launcher passes the event through unchanged --------------------------------


@needs_windows
@pytest.mark.parametrize("code_page", ["437", "65001"])
def test_powershell_launcher_on_any_code_page(project, code_page):
    script = PACKAGE / "hooks" / "kirak-hook.ps1"
    line = f'chcp {code_page} >nul & powershell -NoProfile -ExecutionPolicy Bypass -File "{script}" codex pre-bash'
    proc = subprocess.run(line, shell=True, cwd=project, capture_output=True, timeout=60,
                          input=json.dumps(DEPLOY, ensure_ascii=False).encode("utf-8"))
    assert permission(proc) == "ask"


# ----- the Claude Code MCP server ------------------------------------------------------------------


def mcp_command(shell: str) -> list:
    server = load(PACKAGE / ".mcp.json")["mcpServers"]["kirak-dev"]
    assert server["command"] == "${COMSPEC:-sh}"
    return [shell, *(with_root(arg) for arg in server["args"])]


@needs_windows
def test_mcp_server_starts_through_cmd(tmp_path):
    proc = run(mcp_command(os.environ["COMSPEC"]), tmp_path, {})
    assert proc.returncode == 1 and b"not in a Kirak project" in proc.stderr


@pytest.mark.skipif(os.name == "nt", reason="Windows always uses cmd")
def test_mcp_server_starts_through_sh(tmp_path):
    proc = run(mcp_command("sh"), tmp_path, {})
    assert proc.returncode == 1 and b"not in a Kirak project" in proc.stderr
