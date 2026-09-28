import json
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
    assert build.stale_files(kit) == ["changed: plugins/kirak/skills/kirak-example/SKILL.md"]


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
