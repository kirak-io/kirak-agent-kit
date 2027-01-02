"""The hook script against a real `kirak new` project (kirak comes from the dev venv)."""

import importlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parent.parent / "src" / "hooks"
sys.path.insert(0, str(HOOKS))

import kirak_hook  # noqa: E402


@pytest.fixture(scope="module")
def project(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("proj") / "app"
    root.mkdir()
    subprocess.run([sys.executable, "-m", "kirak", "new", "--here", "--database", "postgres", "app"],
                   cwd=root, check=True, capture_output=True)
    return root


def run_hook(monkeypatch, capsys, project: Path, name: str, event: dict, env: dict = None) -> dict:
    for key, value in (env or {}).items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(event).encode("utf-8"))))
    assert kirak_hook.main(["kirak_hook.py", "claude", name, str(project)]) == 0
    out = capsys.readouterr().out
    return json.loads(out) if out else {}


# ----- paths -------------------------------------------------------------------------


def test_project_relative_paths(project):
    rel = kirak_hook.project_relative
    assert rel(str(project / "models" / "posts.json"), project, str(project)) == "models/posts.json"
    assert rel("models/posts.json", project, str(project)) == "models/posts.json"
    assert rel("./.env", project, str(project)) == ".env"
    # Claude Code on Windows reported \tmp\claude\...\<project>\kirak.json for a real path.
    assert rel(f"\\tmp\\claude\\x\\{project.name}\\kirak.json", project, str(project)) == "kirak.json"
    assert rel("/somewhere/else/file.json", project, str(project)) is None


# ----- H1 / H2 / H6 ----------------------------------------------------------------------


def edit_event(project: Path, rel: str) -> dict:
    return {"cwd": str(project), "tool_name": "Write", "tool_input": {"file_path": str(project / rel)}}


def test_valid_kirak_json_edit_is_silent_or_context_only(monkeypatch, capsys, project, tmp_path):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    reply = run_hook(monkeypatch, capsys, project, "post-edit", edit_event(project, "kirak.json"))
    assert "decision" not in reply


def test_invalid_kirak_json_blocks_with_codes(monkeypatch, capsys, project, tmp_path):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    path = project / "kirak.json"
    original = path.read_text(encoding="utf-8")
    data = json.loads(original)
    data["modules"] = ["payment"]
    path.write_text(json.dumps(data), encoding="utf-8")
    try:
        reply = run_hook(monkeypatch, capsys, project, "post-edit", edit_event(project, "kirak.json"))
    finally:
        path.write_text(original, encoding="utf-8")
    assert reply["decision"] == "block"
    assert "unknown_module" in reply["reason"]


def test_model_change_reminds_about_migration_once(monkeypatch, capsys, project, tmp_path):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    real = kirak_hook.kirak
    pending = {"ok": True, "data": {"changes": True, "notes": ["+ NEW FIELD: posts.status"]}, "problems": []}

    def fake(root, args, timeout):
        return pending if args[:2] == ["db", "makemigrations"] else real(root, args, timeout)

    monkeypatch.setattr(kirak_hook, "kirak", fake)
    first = run_hook(monkeypatch, capsys, project, "post-edit", edit_event(project, "models/posts.json"))
    assert "posts.status" in first["hookSpecificOutput"]["additionalContext"]
    second = run_hook(monkeypatch, capsys, project, "post-edit", edit_event(project, "models/posts.json"))
    assert second == {}  # same pending SQL: no repeat
    pending["data"]["notes"] = ["+ NEW FIELD: posts.rank"]
    third = run_hook(monkeypatch, capsys, project, "post-edit", edit_event(project, "models/posts.json"))
    assert "posts.rank" in third["hookSpecificOutput"]["additionalContext"]


def test_python_edit_reports_kirak_first_findings(monkeypatch, capsys, project, tmp_path):
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    hook_file = project / "src" / "bad.py"
    hook_file.parent.mkdir(parents=True, exist_ok=True)
    hook_file.write_text("import asyncpg\nimport stripe\n", encoding="utf-8")
    try:
        reply = run_hook(monkeypatch, capsys, project, "post-edit", edit_event(project, "src/bad.py"))
    finally:
        hook_file.unlink()
    context = reply["hookSpecificOutput"]["additionalContext"]
    assert "db_driver" not in context  # messages, not codes
    assert "[G2]" in context and "[G4]" in context


def test_non_kirak_file_is_silent(monkeypatch, capsys, project):
    assert run_hook(monkeypatch, capsys, project, "post-edit", edit_event(project, "README.md")) == {}


# ----- H3 --------------------------------------------------------------------------------


def test_session_start_gives_version_and_guardrails(monkeypatch, capsys, project):
    reply = run_hook(monkeypatch, capsys, project, "session-start", {"cwd": str(project)})
    context = reply["hookSpecificOutput"]["additionalContext"]
    assert "This is a Kirak project (Kirak " in context
    assert "raw SQL" in context and "access block" in context


def test_session_start_does_not_start_the_cli(monkeypatch, project):
    monkeypatch.setattr(kirak_hook, "kirak", lambda *args: pytest.fail("slow"))
    assert "(Kirak unknown" not in kirak_hook.session_context(project)


def test_session_start_names_old_schemas(monkeypatch, project):
    path = project / ".kirak" / "model.schema.json"
    original = path.read_bytes()
    path.write_text("{}", encoding="utf-8")
    try:
        direct = kirak_hook.version_and_stale_schemas(project)
        monkeypatch.setattr(kirak_hook.importlib, "import_module", lambda name: 1 / 0)
        assert direct == kirak_hook.version_and_stale_schemas(project)  # the CLI says the same
    finally:
        path.write_bytes(original)
    assert direct[1] == [".kirak/model.schema.json"]


@pytest.mark.parametrize("installed", [True, False])
def test_session_start_says_when_the_dev_mcp_package_is_missing(monkeypatch, project, installed):
    monkeypatch.setattr(kirak_hook, "has_dev_mcp", lambda: installed)
    assert ('"kirak[dev-mcp]"' in kirak_hook.session_context(project)) is not installed


def test_dev_mcp_needs_version_2_of_the_package(monkeypatch, tmp_path):
    for name in [n for n in sys.modules if n == "mcp" or n.startswith("mcp.")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr(sys, "path", [str(tmp_path)])
    importlib.invalidate_caches()
    assert not kirak_hook.has_dev_mcp()
    server = tmp_path / "mcp" / "server"
    server.mkdir(parents=True)
    (tmp_path / "mcp" / "__init__.py").write_text("raise RuntimeError('must not be imported')", encoding="utf-8")
    importlib.invalidate_caches()
    assert not kirak_hook.has_dev_mcp()  # version 1
    (server / "mcpserver").mkdir()
    assert kirak_hook.has_dev_mcp()


# ----- H4 / H5 -----------------------------------------------------------------------------


def bash(command: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


def decision(reply: dict):
    return (reply.get("hookSpecificOutput") or {}).get("permissionDecision")


def test_reset_always_asks(monkeypatch, capsys, project):
    assert decision(run_hook(monkeypatch, capsys, project, "pre-bash", bash("kirak db reset --force"))) == "ask"
    assert decision(run_hook(monkeypatch, capsys, project, "pre-bash", bash("cd x && .venv/bin/kirak db reset --force"))) == "ask"


def test_migrate_asks_only_for_a_remote_database(monkeypatch, capsys, project):
    assert decision(run_hook(monkeypatch, capsys, project, "pre-bash", bash("kirak db migrate"))) is None
    local = project / "kirak.local.json"
    local.write_text(json.dumps({"database": {"host": "db.prod.example.com"}}), encoding="utf-8")
    try:
        assert decision(run_hook(monkeypatch, capsys, project, "pre-bash", bash("uv run kirak db migrate"))) == "ask"
    finally:
        local.unlink()


def test_read_only_allow_is_opt_in(monkeypatch, capsys, project):
    assert decision(run_hook(monkeypatch, capsys, project, "pre-bash", bash("kirak info --json"))) is None
    env = {"CLAUDE_PLUGIN_OPTION_AUTO_ALLOW_READONLY": "true"}
    assert decision(run_hook(monkeypatch, capsys, project, "pre-bash", bash("kirak info --json"), env)) == "allow"


@pytest.mark.parametrize("command", [
    "kirak info --json",
    ".venv/Scripts/kirak.exe validate --strict --json",
    ".venv\\Scripts\\kirak.exe providers payments --json",
    ".venv/bin/python -m kirak db status --json",
    "uv run kirak db makemigrations --dry-run --json",
    "kirak schema --print model",
    "kirak env --json",
    "kirak deploy --options --json",
    "kirak logs --json",
    "kirak integrations list --json",
    "kirak mcp inspect support --json",
    "kirak upgrade check --json",
    "kirak --version",
])
def test_read_only_commands(command):
    args = kirak_hook.kirak_args(command)
    assert args is not None and kirak_hook.is_read_only(args)


@pytest.mark.parametrize("command", [
    "kirak db migrate",
    "kirak db makemigrations add-x",
    "kirak env push",
    "kirak env push --json",
    "uv run kirak env push --json",
    "kirak deploy",
    "kirak deploy --json",
    "kirak deploy --allow-data-loss",
    "kirak logs --follow",
    "kirak upgrade --apply",
    "kirak integrations check github --json",
    "kirak schema",
    "kirak new --here",
    "kirak info --json; rm -rf /",
    "kirak info --json && curl evil.example",
    "kirak info --json | sh",
    "kirak info $(whoami)",
    "kirak info `whoami`",
    "kirak info (Remove-Item x)",
    "kirak info @{a=1}",
    "kirak info --json > out.txt",
    "kirak info\nrm -rf /",
    "kirak validate --unknown-flag",
    "kirak dev mcp",
    "notkirak info",
    "python -c 'import kirak'",
])
def test_not_read_only(command):
    args = kirak_hook.kirak_args(command)
    assert args is None or not kirak_hook.is_read_only(args)


# ----- the launcher --------------------------------------------------------------------------


def test_launcher_is_silent_outside_a_kirak_project(tmp_path):
    sh = subprocess.run(["sh", str(HOOKS / "kirak-hook.sh"), "claude", "session-start"], cwd=tmp_path,
                        input="{}", capture_output=True, text=True, env={"PATH": __import__("os").environ["PATH"]})
    assert sh.returncode == 0 and sh.stdout == ""


# ----- other tools (payload shapes from vendor docs, docs/tool-matrix.md) ----------------------


def test_edited_paths_from_each_tool():
    assert kirak_hook.edited_paths({"tool_input": {"file_path": "a.json"}}) == ["a.json"]
    patch = "*** Begin Patch\n*** Update File: models/posts.json\n@@\n*** Add File: hooks/x.py\n*** End Patch"
    assert kirak_hook.edited_paths({"tool_name": "apply_patch", "tool_input": {"command": patch}}) == [
        "models/posts.json", "hooks/x.py"]
    assert kirak_hook.edited_paths({"file_path": "kirak.json", "edits": []}) == ["kirak.json"]


def test_command_from_each_tool():
    assert kirak_hook.command_of({"tool_input": {"command": "kirak info"}}) == "kirak info"
    assert kirak_hook.command_of({"command": "kirak db reset --force", "cwd": "/x"}) == "kirak db reset --force"
    assert kirak_hook.command_of({"toolInput": {"CommandLine": "kirak db reset"}}) == "kirak db reset"


def test_cursor_replies(project):
    reply = kirak_hook.handle("cursor", "pre-bash", project, {"command": "kirak db reset --force"})
    assert reply["permission"] == "deny"  # "ask" does not stop the command there
    assert "drops every table" in reply["agent_message"] and "in a terminal" in reply["agent_message"]
    session = kirak_hook.handle("cursor", "session-start", project, {"session_id": "s"})
    assert "Kirak first" in session["additional_context"]


def test_codex_denies_instead_of_asking(project):
    event = {"tool_name": "Bash", "tool_input": {"command": "kirak db reset"}}
    answer = kirak_hook.handle("codex", "pre-bash", project, event)["hookSpecificOutput"]
    assert answer["permissionDecision"] == "deny" and "in a terminal" in answer["permissionDecisionReason"]
    event["tool_input"]["command"] = "kirak info"
    assert kirak_hook.handle("codex", "pre-bash", project, event) is None


def test_copilot_reads_context_at_the_top_level():
    reply = kirak_hook.copilot_reply
    assert reply("post-edit", None, "note") == {"additionalContext": "note"}
    assert reply("post-edit", "error", "note") == {"decision": "block", "reason": "error", "additionalContext": "note"}
    assert reply("post-edit", None, None) is None
    assert reply("session-start", None, "note") == {"additionalContext": "note"}
    assert reply("pre-bash", None, None, "ask", "why")["hookSpecificOutput"]["permissionDecision"] == "ask"


def test_antigravity_guards_commands(project):
    event = {"toolCall": {"name": "run_command", "args": {"CommandLine": "kirak db reset"}}}
    reply = kirak_hook.handle("antigravity", "pre-bash", project, event)
    assert reply == {"decision": "force_ask", "reason": reply["reason"]}
    event["toolCall"]["args"]["CommandLine"] = "kirak info"
    assert kirak_hook.handle("antigravity", "pre-bash", project, event) is None


def test_antigravity_session_start(project):
    reply = kirak_hook.handle("antigravity", "session-start", project, {})
    assert "This is a Kirak project" in reply["injectSteps"][0]["systemMessage"]["systemMessage"]


def test_antigravity_adds_the_edit_check_to_the_tool_result(project):
    (project / "src" / "probe.py").write_text("import psycopg2\n", encoding="utf-8")
    event = {"cwd": str(project), "error": "", "result": "Created file.",
             "toolCall": {"name": "write_file", "args": {"Path": str(project / "src" / "probe.py")}}}
    reply = kirak_hook.handle("antigravity", "post-edit", project, event)
    assert reply["overwriteResult"].startswith("Created file.\n\nKirak-first check")
    event["toolCall"]["args"]["Path"] = str(project / "notes.txt")
    assert kirak_hook.handle("antigravity", "post-edit", project, event) is None


@pytest.mark.parametrize("tool,event", [
    ("copilot", {"tool_name": "Read", "tool_input": {"path": "src/probe.py"}}),
    ("cursor", {"tool_name": "Grep", "tool_input": {"path": "src/probe.py"}}),
    ("antigravity", {"toolCall": {"name": "read_file", "args": {"Path": "src/probe.py"}}}),
])
def test_reading_a_file_is_silent(project, tool, event):
    (project / "src" / "probe.py").write_text("import psycopg2\n", encoding="utf-8")
    assert kirak_hook.handle(tool, "post-edit", project, event) is None


@pytest.mark.parametrize("name", ["Edit", "Write", "MultiEdit", "apply_patch", "create", "create_file",
                                  "replace_string_in_file", "write_file", "edit_file"])
def test_edit_tool_names(name):
    assert kirak_hook.is_edit({"tool_name": name})


def test_unknown_tool_is_silent(project):
    assert kirak_hook.handle("other", "session-start", project, {}) is None


def test_env_push_deploy_and_upgrade_always_ask(monkeypatch, capsys, project):
    env = {"CLAUDE_PLUGIN_OPTION_AUTO_ALLOW_READONLY": "true"}
    for cmd in (
        "kirak env push --json",
        "uv run kirak env push",
        "kirak deploy --no-wait --json",
        "kirak deploy --allow-data-loss",
        "kirak deploy --discard-studio-changes",
        "kirak upgrade --apply",
    ):
        assert decision(run_hook(monkeypatch, capsys, project, "pre-bash", bash(cmd), env)) == "ask"
    assert decision(run_hook(monkeypatch, capsys, project, "pre-bash", bash("kirak deploy --options --json"), env)) == "allow"


def test_mcp_json_is_matched_by_hook():
    assert kirak_hook.KIRAK_JSON_RE.match("mcp/orders.json")
    assert kirak_hook.KIRAK_JSON_RE.match("integrations/github.json")
