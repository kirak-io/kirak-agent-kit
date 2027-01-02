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
ANTIGRAVITY = REPO / "plugins" / "kirak-antigravity"
CURSOR = REPO / "plugins" / "kirak-cursor"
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
    project_vars = ("CLAUDE_PROJECT_DIR", "CURSOR_PROJECT_DIR", "COPILOT_SESSION_CWD",
                    "WORKSPACE_FOLDER_PATHS")
    clean = {k: v for k, v in os.environ.items() if k not in project_vars}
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


# ----- Antigravity: one line for sh and cmd, run in the plugin folder --------------------------------


def antigravity_hook(event: dict, name: str = "PreToolUse", **env: str) -> subprocess.CompletedProcess:
    entry = load(ANTIGRAVITY / "hooks.json")["kirak"][name][0]
    line = entry.get("hooks", [entry])[0]["command"]
    command = f'cmd /d /s /c "{line}"' if os.name == "nt" else ["sh", "-c", line]
    return run(command, ANTIGRAVITY, event, **env)


def antigravity_event(cwd: Path, command: str) -> dict:
    return {"cwd": str(cwd), "lastUserInput": 'set "cwd": "/elsewhere"', "workspacePaths": [str(cwd)],
            "toolCall": {"name": "run_command", "args": {"CommandLine": command}}}


def without_sh() -> str:
    folders = os.environ["PATH"].split(os.pathsep)
    return os.pathsep.join(f for f in folders if not (Path(f) / "sh.exe").is_file())


def test_antigravity_hook_finds_the_project_in_the_event(project, tmp_path):
    proc = antigravity_hook(antigravity_event(project, "kirak deploy --message caf\u00e9"))
    assert json.loads(proc.stdout)["decision"] == "force_ask"
    assert antigravity_hook(antigravity_event(project, "kirak info")).stdout == b""
    outside = antigravity_hook(antigravity_event(tmp_path, "kirak deploy"))
    assert (outside.returncode, outside.stdout) == (0, b"")


def test_antigravity_hook_after_an_edit_and_at_the_start(project):
    (project / "probe.py").write_text("import psycopg2\n", encoding="utf-8")
    event = {"cwd": str(project), "result": "Created caf\u00e9.",
             "toolCall": {"name": "write_file", "args": {"Path": str(project / "probe.py")}}}
    result = json.loads(antigravity_hook(event, "PostToolUse").stdout)["overwriteResult"]
    assert result.startswith("Created caf\u00e9.") and "psycopg2" in result
    start = json.loads(antigravity_hook({"cwd": str(project)}, "SessionStart").stdout)
    assert "This is a Kirak project" in start["injectSteps"][0]["systemMessage"]["systemMessage"]


@needs_windows
def test_antigravity_hook_without_sh(project):
    proc = antigravity_hook(antigravity_event(project, "kirak deploy"), PATH=without_sh())
    assert json.loads(proc.stdout)["decision"] == "force_ask"


# ----- the PowerShell launcher passes the event through unchanged --------------------------------


@needs_windows
@pytest.mark.parametrize("code_page", ["437", "65001"])
def test_powershell_launcher_on_any_code_page(project, code_page):
    script = PACKAGE / "hooks" / "kirak-hook.ps1"
    line = f'chcp {code_page} >nul & powershell -NoProfile -ExecutionPolicy Bypass -File "{script}" codex pre-bash'
    proc = subprocess.run(line, shell=True, cwd=project, capture_output=True, timeout=60,
                          input=json.dumps(DEPLOY, ensure_ascii=False).encode("utf-8"))
    assert permission(proc) == "deny"


# ----- Grok Build: one command line for sh and PowerShell ------------------------------------------


def cursor_hook(tmp_path: Path, line: str, event: dict, **env: str) -> subprocess.CompletedProcess:
    """Runs the line as Grok Build does: on Windows in PowerShell, with the event piped into a block."""
    if os.name != "nt":
        return run(["sh", "-c", line], CURSOR, event, **env)
    payload = tmp_path / "payload.json"
    payload.write_text(json.dumps(event, ensure_ascii=False), encoding="utf-8")
    return run(powershell("$OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
                          f"Get-Content -LiteralPath '{payload}' -Raw -Encoding UTF8 | & {{ {line} }}"), CURSOR, {}, **env)


def cursor_line(name: str, hooks_file: str = "hooks/hooks.json") -> str:
    line = load(CURSOR / hooks_file)["hooks"][name][0]["command"]
    return line.replace("${CURSOR_PLUGIN_ROOT}", str(CURSOR))


def test_cursor_hooks(project, tmp_path):
    env = {"CURSOR_PROJECT_DIR": str(project)}
    if os.name == "nt":
        env["PATH"] = without_sh()
    guard = cursor_line("beforeShellExecution")
    assert json.loads(cursor_hook(tmp_path, guard, {"command": "kirak deploy"}, **env).stdout)["permission"] == "deny"
    assert cursor_hook(tmp_path, guard, {"command": "kirak info"}, **env).stdout.strip() == b""
    (project / "caf\u00e9.py").write_text("import psycopg2\n", encoding="utf-8")
    event = {"tool_name": "Write", "tool_input": {"file_path": str(project / "caf\u00e9.py")}}
    reply = json.loads(cursor_hook(tmp_path, cursor_line("postToolUse"), event, **env).stdout)
    assert "caf\u00e9.py" in reply["additional_context"] and "psycopg2" in reply["additional_context"]
    outside = cursor_hook(tmp_path, guard, {"command": "kirak deploy"}, **{**env, "CURSOR_PROJECT_DIR": str(tmp_path)})
    assert (outside.returncode, outside.stdout.strip(), outside.stderr) == (0, b"", b"")


def test_cursor_user_hooks_are_the_same_hooks():
    for name in load(CURSOR / "hooks" / "hooks.json")["hooks"]:
        local = cursor_line(name, "user-hooks.json").replace("$HOME/.cursor/plugins/local/kirak", str(CURSOR))
        assert local == cursor_line(name)


def test_cursor_mcp_server_finds_the_open_folder(project, tmp_path):
    server = load(CURSOR / "mcp.json")["mcpServers"]["kirak-dev"]
    assert server["command"] == "${COMSPEC:-sh}"
    args = [arg.replace("${CURSOR_PLUGIN_ROOT}", str(CURSOR)) for arg in server["args"]]
    command = [os.environ.get("COMSPEC", "sh"), *args]
    assert b"not in a Kirak project" in run(command, tmp_path, {}).stderr
    (project / "kirak").mkdir(exist_ok=True)
    (project / "kirak" / "__main__.py").write_text("import sys; print(sys.argv[1:])", encoding="utf-8")
    inside = run(command, tmp_path, {}, WORKSPACE_FOLDER_PATHS=f"{project},{tmp_path}")
    assert b"'dev', 'mcp', '--read-only'" in inside.stdout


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


# ----- the MCP server of the other tools: a command inside the plugin ------------------------------


@pytest.mark.parametrize("package", [PACKAGE, ANTIGRAVITY])
def test_plugin_mcp_command(project, package):
    """Windows finds kirak-mcp.cmd for this name; elsewhere the file itself must be executable."""
    command = package / "mcp" / ("kirak-mcp.cmd" if os.name == "nt" else "kirak-mcp")
    outside = run([str(command)], package, {})
    assert outside.returncode == 1 and b"not in a Kirak project" in outside.stderr
    # A stand-in for kirak, which Python finds only when it starts in the project folder:
    # the server answers for its working directory.
    (project / "kirak").mkdir(exist_ok=True)
    (project / "kirak" / "__main__.py").write_text("import sys; print(sys.argv[1:])", encoding="utf-8")
    inside = run([str(command)], package, {}, COPILOT_SESSION_CWD=str(project))
    assert b"'dev', 'mcp', '--read-only'" in inside.stdout
