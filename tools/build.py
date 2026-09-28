"""
Render src/ into the installable plugin packages and marketplace files.

    python tools/build.py           write plugins/ and the marketplace files
    python tools/build.py --check   exit 1 if the committed output is not current

Output (committed; marketplaces install from git):

    plugins/kirak/                      universal package (plan 3.2)
      plugin.json                       Agent Plugins 1.0 core
      .claude-plugin/plugin.json        Claude Code manifest
      skills/<name>/                    skills with shared snippets inserted
      commands/  agents/                copied when src/ has any
      hooks/                            hook script + Claude Code hooks.json (once src/hooks has the script)
    .claude-plugin/marketplace.json     Claude Code marketplace

Other tools' sidecars (Codex, Cursor, Copilot) and the Antigravity package are
added in their own phases (plan Phases 7-10).
"""

from __future__ import annotations

import argparse
import filecmp
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    INCLUDE_RE,
    PLACEHOLDER_RE,
    REPO_ROOT,
    SKILL_FILE,
    SRC,
    iter_skill_folders,
    load_kit,
    read_text,
    shared_snippets,
)

AP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
PLUGINS_DIR = "plugins"
CLAUDE_DIR = ".claude-plugin"
MANIFEST = "plugin.json"
MARKETPLACE = "marketplace.json"
HOOK_SCRIPT = "kirak_hook.py"
HOOK_LAUNCHER = "kirak-hook.sh"
COPIED_DIRS = ("commands", "agents")

# Hook events (plan 3.3), Claude Code form. Each runs the launcher, which exits
# at once outside a Kirak project and otherwise runs kirak_hook.py with the
# project's own Python.
CLAUDE_HOOKS = (
    ("PostToolUse", "Edit|Write|MultiEdit", "post-edit"),
    ("SessionStart", None, "session-start"),
    ("PreToolUse", "Bash", "pre-bash"),
)


class BuildError(Exception):
    pass


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=True)
        f.write("\n")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def render_skill_text(text: str, snippets: dict[str, str], values: dict[str, str], where: str) -> str:
    out: list[str] = []
    for line in text.splitlines():
        match = INCLUDE_RE.match(line)
        if match is None:
            out.append(line)
            continue
        name = match.group(1)
        if name not in snippets:
            raise BuildError(f"{where}: unknown include '{name}' (no src/skills/_shared/{name}.md)")
        out.append(snippets[name])
    rendered = "\n".join(out) + "\n"
    return PLACEHOLDER_RE.sub(lambda m: values[m.group(1)], rendered)


def build_skills(root: Path, out: Path, values: dict[str, str]) -> None:
    snippets = shared_snippets(root)
    for folder in iter_skill_folders(root):
        target = out / "skills" / folder.name
        for path in sorted(folder.rglob("*")):
            if path.is_dir():
                continue
            rel = path.relative_to(folder)
            if path.suffix == ".md":
                text = render_skill_text(read_text(path), snippets, values, f"{folder.name}/{rel.as_posix()}")
                write_text(target / rel, text)
                continue
            (target / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target / rel)


def copy_dirs(root: Path, out: Path) -> None:
    for name in COPIED_DIRS:
        source = root / SRC / name
        if not source.is_dir() or not any(source.iterdir()):
            continue
        shutil.copytree(source, out / name)


def claude_hooks_config() -> dict:
    command = f'sh "${{CLAUDE_PLUGIN_ROOT}}/hooks/{HOOK_LAUNCHER}" claude'
    hooks: dict[str, list] = {}
    for event, matcher, name in CLAUDE_HOOKS:
        entry: dict = {"hooks": [{"type": "command", "command": f"{command} {name}"}]}
        if matcher is not None:
            entry = {"matcher": matcher, **entry}
        hooks.setdefault(event, []).append(entry)
    return {"hooks": hooks}


def build_hooks(root: Path, out: Path) -> None:
    source = root / SRC / "hooks"
    if not (source / HOOK_SCRIPT).is_file():
        return
    for path in sorted(source.iterdir()):
        if path.is_file() and path.suffix in (".py", ".sh"):
            (out / "hooks").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, out / "hooks" / path.name)
    write_json(out / "hooks" / "hooks.json", claude_hooks_config())


def manifest_fields(plugin: dict) -> dict:
    return {
        "name": plugin["name"],
        "version": plugin["version"],
        "description": plugin["description"],
        "author": dict(plugin["author"]),
        "homepage": plugin["homepage"],
        "repository": plugin["repository"],
        "license": plugin["license"],
        "keywords": list(plugin["keywords"]),
    }


def build_manifests(out: Path, plugin: dict) -> None:
    fields = manifest_fields(plugin)
    write_json(out / MANIFEST, {"$schema": AP_SCHEMA, **fields})
    write_json(out / CLAUDE_DIR / MANIFEST, fields)


def build_marketplaces(dest_root: Path, kit: dict) -> None:
    plugin = kit["plugin"]
    market = kit["marketplace"]
    write_json(dest_root / CLAUDE_DIR / MARKETPLACE, {
        "name": market["name"],
        "owner": {"name": market["owner"]},
        "description": market["description"],
        "plugins": [{
            "name": plugin["name"],
            "source": f"./{PLUGINS_DIR}/{plugin['name']}",
            "description": plugin["description"],
        }],
    })


def build(root: Path, dest_root: Path) -> None:
    """Render root/src into dest_root (plugins/ and the marketplace files)."""
    kit = load_kit(root)
    plugin = kit["plugin"]
    values = {"min_kirak": plugin["min_kirak"], "plugin_version": plugin["version"]}
    out = dest_root / PLUGINS_DIR / plugin["name"]
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    build_manifests(out, plugin)
    build_skills(root, out, values)
    copy_dirs(root, out)
    build_hooks(root, out)
    build_marketplaces(dest_root, kit)


def generated_paths(dest_root: Path) -> list[Path]:
    """Every file build() owns under dest_root, relative to it."""
    paths = [p for p in (dest_root / PLUGINS_DIR).rglob("*") if p.is_file()]
    marketplace = dest_root / CLAUDE_DIR / MARKETPLACE
    if marketplace.is_file():
        paths.append(marketplace)
    return sorted(p.relative_to(dest_root) for p in paths)


def stale_files(root: Path) -> list[str]:
    """Files whose committed version differs from a fresh build."""
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp)
        build(root, fresh)
        expected = set(generated_paths(fresh))
        actual = set(generated_paths(root)) if (root / PLUGINS_DIR).is_dir() else set()
        problems = [f"missing: {p.as_posix()}" for p in sorted(expected - actual)]
        problems += [f"not generated: {p.as_posix()}" for p in sorted(actual - expected)]
        for rel in sorted(expected & actual):
            if not filecmp.cmp(fresh / rel, root / rel, shallow=False):
                problems.append(f"changed: {rel.as_posix()}")
        return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--check", action="store_true", help="fail if the committed output is not current")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.check:
            problems = stale_files(args.root)
            for line in problems:
                print(line)
            if problems:
                print("Output is not current: run python tools/build.py", file=sys.stderr)
                return 1
            print("Output is current.")
            return 0
        build(args.root, args.root)
    except BuildError as exc:
        print(f"build error: {exc}", file=sys.stderr)
        return 1
    print(f"Built {PLUGINS_DIR}/ and the marketplace files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
