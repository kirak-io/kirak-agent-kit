import json
import re
from pathlib import Path

import pytest

import build
from conftest import GOOD_SKILL, write

REPO = Path(__file__).resolve().parent.parent
AP_SCHEMA_FILE = REPO / "tools" / "schemas" / "agent-plugins-1.0.0-plugin.schema.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_manifests_from_kit_toml(kit):
    build.build(kit, kit)
    root = load(kit / "plugins" / "kirak" / "plugin.json")
    claude = load(kit / "plugins" / "kirak" / ".claude-plugin" / "plugin.json")
    assert root["$schema"] == build.AP_SCHEMA
    assert root["version"] == claude["version"] == "9.9.9"
    assert "$schema" not in claude
    assert claude["author"] == {"name": "Tester", "url": "https://example.test"}


def test_marketplace_points_at_the_package(kit):
    build.build(kit, kit)
    market = load(kit / ".claude-plugin" / "marketplace.json")
    assert market["name"] == "kirak"
    assert market["plugins"] == [{"name": "kirak", "source": "./plugins/kirak", "description": "Test plugin."}]
    assert "version" not in market["plugins"][0]  # plugin.json holds it


def test_skill_includes_and_placeholders(kit):
    build.build(kit, kit)
    text = (kit / "plugins" / "kirak" / "skills" / "kirak-example" / "SKILL.md").read_text(encoding="utf-8")
    assert "kirak:include" not in text
    assert "## Running Kirak" in text and "## Kirak first" in text
    assert "{{" not in text and "Needs Kirak 1.2.3" in text


def test_shared_snippets_are_not_a_skill(kit):
    build.build(kit, kit)
    assert not (kit / "plugins" / "kirak" / "skills" / "_shared").exists()


def test_skill_references_are_copied(kit):
    write(kit / "src" / "skills" / "kirak-example" / "references" / "notes.md", "Min {{min_kirak}}\n")
    build.build(kit, kit)
    ref = kit / "plugins" / "kirak" / "skills" / "kirak-example" / "references" / "notes.md"
    assert ref.read_text(encoding="utf-8") == "Min 1.2.3\n"


def test_unknown_include_fails(kit):
    write(kit / "src" / "skills" / "kirak-example" / "SKILL.md", GOOD_SKILL + "<!-- kirak:include nope -->\n")
    with pytest.raises(build.BuildError, match="unknown include 'nope'"):
        build.build(kit, kit)


def test_no_hooks_until_the_script_exists(kit):
    build.build(kit, kit)
    assert not (kit / "plugins" / "kirak" / "hooks").exists()
    write(kit / "src" / "hooks" / "kirak_hook.py", "print('hook')\n")
    write(kit / "src" / "hooks" / "kirak-hook.sh", "exit 0\n")
    build.build(kit, kit)
    hooks = load(kit / "plugins" / "kirak" / "hooks" / "hooks.json")["hooks"]
    assert set(hooks) == {"PostToolUse", "SessionStart", "PreToolUse"}
    assert "kirak-hook.sh\" claude post-edit" in hooks["PostToolUse"][0]["hooks"][0]["command"]
    assert (kit / "plugins" / "kirak" / "hooks" / "kirak_hook.py").is_file()


def test_rebuild_removes_deleted_skills(kit):
    build.build(kit, kit)
    (kit / "src" / "skills" / "kirak-example" / "SKILL.md").unlink()
    (kit / "src" / "skills" / "kirak-example").rmdir()
    build.build(kit, kit)
    assert not (kit / "plugins" / "kirak" / "skills" / "kirak-example").exists()


def test_check_reports_stale_output(kit):
    assert build.stale_files(kit) != []  # nothing built yet
    build.build(kit, kit)
    assert build.stale_files(kit) == []
    write(kit / "src" / "skills" / "kirak-example" / "SKILL.md", GOOD_SKILL + "\nMore.\n")
    assert sorted(build.stale_files(kit)) == [
        "changed: plugins/kirak-antigravity/skills/kirak-example/SKILL.md",
        "changed: plugins/kirak-cursor/skills/kirak-example/SKILL.md",
        "changed: plugins/kirak/skills/kirak-example/SKILL.md",
    ]


def test_output_is_lf_and_ascii(kit):
    build.build(kit, kit)
    for path in (kit / "plugins").rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            assert b"\r\n" not in data, path
            data.decode("ascii")


def test_root_manifest_matches_agent_plugins_schema(kit):
    jsonschema = pytest.importorskip("jsonschema")
    build.build(kit, kit)
    schema = load(AP_SCHEMA_FILE)
    jsonschema.Draft202012Validator(schema).validate(load(kit / "plugins" / "kirak" / "plugin.json"))


def test_committed_output_is_current():
    assert build.stale_files(REPO) == [], "run: python tools/build.py"


def test_antigravity_agent_gets_its_own_tool_names(kit):
    agent = "---\nname: reviewer\ntools: Read, Glob, Grep, Bash, PowerShell\n---\n\ntools: Read stays in the text.\n"
    write(kit / "src" / "agents" / "reviewer.md", agent)
    build.build(kit, kit)
    plugins = kit / "plugins"
    assert (plugins / "kirak" / "agents" / "reviewer.md").read_text(encoding="utf-8") == agent
    assert (plugins / "kirak-antigravity" / "agents" / "reviewer.md").read_text(encoding="utf-8") == agent.replace(
        "tools: Read, Glob, Grep, Bash, PowerShell", "tools: [read_file, run_command]")


def test_copilot_gets_the_agents_under_its_own_name(kit):
    write(kit / "src" / "agents" / "reviewer.md", "---\nname: reviewer\ntools: Read\n---\n\nReview.\n")
    build.build(kit, kit)
    package = kit / "plugins" / "kirak"
    copilot = package / "com.github.copilot" / "agents" / "reviewer.agent.md"
    assert copilot.read_bytes() == (package / "agents" / "reviewer.md").read_bytes()


def test_antigravity_agent_with_an_unknown_tool_fails(kit):
    write(kit / "src" / "agents" / "reviewer.md", "---\nname: reviewer\ntools: Read, Teleport\n---\n")
    with pytest.raises(build.BuildError, match="Teleport"):
        build.build(kit, kit)


def test_grok_build_has_its_own_package(kit):
    """With the shared plugin.json next to it, Grok Build loads only the skills and the MCP server."""
    write(kit / "src" / "agents" / "reviewer.md", "---\nname: reviewer\ntools: Read\n---\n\nReview.\n")
    write(kit / "src" / "commands" / "status.md", "---\ndescription: Status.\n---\n\nShow it.\n")
    build.build(kit, kit)
    package = kit / "plugins" / "kirak-cursor"
    assert not (package / "plugin.json").exists() and not (package / ".claude-plugin").exists()
    assert not (kit / "plugins" / "kirak" / ".cursor-plugin").exists()
    manifest = load(package / ".cursor-plugin" / "plugin.json")
    for name in ("skills", "agents", "commands"):
        assert (package / manifest[name]).is_dir()
    assert load(kit / ".cursor-plugin" / "marketplace.json")["plugins"][0]["source"] == "plugins/kirak-cursor"


def test_icons_are_optional_and_copied(kit):
    build.build(kit, kit)
    ag = kit / "plugins" / "kirak-antigravity"
    assert "logo" not in load(ag / "plugin.json")
    write(kit / "src" / "vendor" / "claude" / "icon.png", "png")
    write(kit / "src" / "vendor" / "antigravity" / "logo.svg", "<svg/>")
    build.build(kit, kit)
    assert (kit / "plugins" / "kirak" / ".claude-plugin" / "icon.png").read_bytes() == b"png"
    logo = load(ag / "plugin.json")["logo"]
    assert (ag / logo).read_bytes() == b"<svg/>"


def test_shared_snippets_do_not_interrupt_command_steps():
    """A snippet brings its own heading and numbers."""
    for path in (REPO / "src" / "commands").glob("*.md"):
        after = path.read_text(encoding="utf-8").partition("<!-- kirak:include")[2]
        assert not re.search(r"^\d+\. ", after, re.M), path

def test_all_tool_outputs(kit):
    write(kit / "src" / "hooks" / "kirak_hook.py", "print('hook')\n")
    write(kit / "src" / "hooks" / "kirak-hook.sh", "exit 0\n")
    write(kit / "src" / "mcp" / "kirak-mcp.sh", "exit 0\n")
    write(kit / "src" / "rules" / "kirak.md", "# Kirak\n\nRules for Kirak {{min_kirak}}.\n")
    write(kit / "src" / "vendor" / "codex" / "extension.json", '{"interface": {"displayName": "Kirak"}}\n')
    build.build(kit, kit)
    pkg = kit / "plugins" / "kirak"
    root_manifest = load(pkg / "plugin.json")
    assert root_manifest["extensions"]["com.openai"]["hooks"] == "./codex-hooks.json"
    assert load(pkg / ".mcp.json")["mcpServers"]["kirak-dev"]["args"][-1] == "${CLAUDE_PLUGIN_ROOT}\\mcp\\kirak-mcp"
    portable = load(pkg / "mcp.json")
    assert portable["$schema"] == "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
    assert portable["mcpServers"]["kirak-dev"] == {"type": "stdio", "command": "./mcp/kirak-mcp"}
    assert load(kit / "plugins" / "kirak-antigravity" / "mcp_config.json") == {
        "mcpServers": {"kirak-dev": {"command": "./mcp/kirak-mcp"}}}
    codex = load(pkg / "codex-hooks.json")["hooks"]
    assert "commandWindows" in codex["PostToolUse"][0]["hooks"][0]
    cursor_pkg = kit / "plugins" / "kirak-cursor"
    cursor = load(cursor_pkg / ".cursor-plugin" / "plugin.json")
    assert cursor["hooks"] == "./hooks/hooks.json" and cursor["rules"] == "./rules/"
    assert cursor["mcpServers"] == "./mcp.json" and "commands" not in cursor  # this kit has none
    assert load(cursor_pkg / "hooks" / "hooks.json")["version"] == 1
    mdc = (cursor_pkg / "rules" / "kirak.mdc").read_text(encoding="utf-8")
    assert mdc.startswith("---\ndescription:") and "alwaysApply: false" in mdc and "Kirak 1.2.3" in mdc
    assert (pkg / "com.github.copilot" / "hooks" / "hooks.json").is_file()
    assert "applyTo:" in (pkg / "com.github.copilot" / "rules" / "kirak.instructions.md").read_text(encoding="utf-8")
    ag = kit / "plugins" / "kirak-antigravity"
    ag_manifest = load(ag / "plugin.json")
    assert ag_manifest["displayName"] == "Kirak"
    assert len(ag_manifest["suggestedPrompts"]) == 3
    assert "$schema" not in ag_manifest
    assert (ag / "rules" / "AGENTS.md").is_file()
    assert (ag / "skills" / "kirak-example" / "SKILL.md").is_file()
    ag_hooks = load(ag / "hooks.json")["kirak"]
    assert set(ag_hooks) == {"PostToolUse", "SessionStart", "PreToolUse"}
    assert "matcher" not in ag_hooks["SessionStart"][0]  # Antigravity would skip the whole file
    for rel in build.MARKETPLACE_FILES.values():
        assert load(kit / rel)["plugins"][0]["name"] == "kirak"
