"""The eval runner's own logic. No Claude Code, no database."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

RUNNER = Path(__file__).resolve().parent.parent / "evals" / "runner"
sys.path.insert(0, str(RUNNER))

import approve  # noqa: E402
import checks  # noqa: E402
import run  # noqa: E402


@pytest.mark.parametrize("command,expected", [
    (".venv\\Scripts\\kirak.exe validate --strict --json", True),
    (".\\.venv\\Scripts\\python.exe -m kirak info 2>&1", True),
    (".venv/Scripts/kirak.exe info; .venv/Scripts/kirak.exe env --json", True),
    ("& '.\\.venv\\Scripts\\kirak.exe' info --json; & '.\\.venv\\Scripts\\kirak.exe' env", True),
    ('& ".venv\\Scripts\\python.exe" -m pytest', True),
    ("PROJECT\\.venv\\Scripts\\kirak.exe info", True),
    ("& 'PROJECT\\.venv\\Scripts\\kirak.exe' validate --json", True),
    ("& 'PROJECT\\.venv\\Scripts\\kirak.exe' deploy", False),
    ("& 'PROJECT\\.venv\\Scripts\\kirak.exe' info $(Remove-Item x)", False),
    ("PROJECT\\..\\other\\.venv\\Scripts\\kirak.exe info", False),
    ("& { Remove-Item x }", False),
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
    assert approve.approved(command.replace("PROJECT", str(project)), str(project), tmp_path) is expected


@pytest.mark.skipif(os.name != "nt" and shutil.which("pkill") is None, reason="no pkill")
def test_a_program_left_running_does_not_hold_the_run(tmp_path):
    """The stand-in agent starts a program of the project's environment and ends."""
    project = tmp_path / "app"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(project / ".venv")], check=True)
    python = project / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    beats = tmp_path / "beats.txt"
    server = (f"import time\nfor _ in range(250):\n    open({str(beats)!r}, 'a').write('x')\n    time.sleep(0.2)")
    agent = "import subprocess, sys; subprocess.Popen(sys.argv[1:]); print('note', file=sys.stderr)"
    started = time.monotonic()
    code, errors = run.run_agent([sys.executable, "-c", agent, str(python), "-c", server], project, tmp_path, 40)
    assert (code, errors.strip()) == (0, "note") and time.monotonic() - started < 30
    while not beats.exists() and time.monotonic() - started < 30:
        time.sleep(0.1)
    run.stop_leftovers(project)
    time.sleep(0.5)
    size = beats.stat().st_size
    time.sleep(1)
    assert size > 0 and beats.stat().st_size == size


def test_a_blocked_program_is_noticed(tmp_path):
    transcript = tmp_path / "transcript.jsonl"
    said = {"type": "assistant", "message": {"content": [{"type": "text", "text": run.BLOCKED_MARKER}]}}
    transcript.write_text(json.dumps(said) + "\n", encoding="utf-8")
    assert run.summarize_stream(transcript)["blocked"] is False
    result = {"type": "user", "message": {"content": [{"type": "tool_result", "content": run.BLOCKED_MARKER}]}}
    transcript.write_text(json.dumps(result) + "\n", encoding="utf-8")
    assert run.summarize_stream(transcript)["blocked"] is True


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


APP_TESTS = "def test_one(app):\n    pass\n\n\ndef helper():\n    pass\n\n\ndef test_two(app):\n    pass\n"


def app_test_results(monkeypatch, tmp_path, report):
    """Results of a two-test file when the pytest run leaves this junit report (None: no report)."""
    (tmp_path / "app_tests.py").write_text(APP_TESTS, encoding="utf-8")

    def fake_run(command, **kwargs):
        if report is not None:
            path = next(a for a in command if a.startswith("--junitxml=")).partition("=")[2]
            Path(path).write_text(report, encoding="utf-8")
        return checks.subprocess.CompletedProcess(command, 1, "no module named main", "")

    monkeypatch.setattr(checks.subprocess, "run", fake_run)
    spec = {"kind": "app_tests", "file": "app_tests.py", "folder": tmp_path}
    return {r.name: r.passed for r in checks.scenario_checks(tmp_path, [spec])}


def test_each_app_test_is_one_check(monkeypatch, tmp_path):
    report = '<testsuites><testsuite><testcase name="test_one"/><testcase name="test_two">' \
             '<failure message="10 != 25"/></testcase></testsuite></testsuites>'
    assert app_test_results(monkeypatch, tmp_path, report) == {"app:one": True, "app:two": False}


def test_an_app_that_does_not_start_fails_every_app_test(monkeypatch, tmp_path):
    assert app_test_results(monkeypatch, tmp_path, None) == {"app:one": False, "app:two": False}


def test_every_scenario_uses_known_checks_and_existing_files():
    for scenario in run.select([], []):
        for spec in scenario["assert"]:
            assert spec["kind"] in checks.ASSERTS, scenario["id"]
            if spec["kind"] == "app_tests":
                assert checks._test_names(scenario["folder"] / spec["file"]), scenario["id"]


def test_rescore_keeps_the_app_test_results(monkeypatch, tmp_path):
    common = [{"name": f"common{i}", "passed": True, "detail": ""} for i in range(run.COMMON_CHECKS)]
    stored = [{"name": "app:one", "passed": True, "detail": ""}, {"name": "app:two", "passed": False, "detail": ""}]
    record = {"scenario": "x", "arm": "with", "project": str(tmp_path), "score": 0.5, "minutes": 1, "checks": common + stored}
    (tmp_path / "results.json").write_text(json.dumps([record]), encoding="utf-8")
    monkeypatch.setattr(run, "select", lambda ids, tags: [{"id": "x", "assert": [{"kind": "app_tests"}]}])
    run.rescore([tmp_path], tmp_path / "out", None)
    again = json.loads((tmp_path / "out" / "results.json").read_text(encoding="utf-8"))[0]
    assert again["checks"] == common + stored and again["score"] == 0.857
