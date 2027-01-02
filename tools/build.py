"""
Render src/ into the installable plugin packages and marketplace files.

    python tools/build.py           write plugins/ and the marketplace files
    python tools/build.py --check   exit 1 if the committed output is not current

Output (committed; marketplaces install from git):

    plugins/kirak/                          universal package
      plugin.json                           Agent Plugins 1.0 core + extensions.com.openai (Codex)
      .claude-plugin/                       Claude Code manifest and icon
      skills/<name>/                        skills with shared snippets inserted
      commands/  agents/                    commands and the reviewer subagent
      hooks/                                hook scripts + hooks.json (Claude Code)
      codex-hooks.json                      Codex hooks
      com.github.copilot/                   Copilot hooks, instructions and agents
    plugins/kirak-antigravity/              Antigravity package (own format)
    plugins/kirak-cursor/                   Grok Build (formerly Cursor) package
    .claude-plugin/marketplace.json         Claude Code marketplace
    .agents/plugins/marketplace.json        Codex marketplace
    .cursor-plugin/marketplace.json         Cursor marketplace
    .github/plugin/marketplace.json         Copilot CLI marketplace

Only Claude Code is checked hands-on; the other tools' files follow their vendor
docs until their check (docs/tool-matrix.md).
"""

from __future__ import annotations

import argparse
import filecmp
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    INCLUDE_RE,
    PLACEHOLDER_RE,
    REPO_ROOT,
    SRC,
    iter_skill_folders,
    load_kit,
    read_text,
    shared_snippets,
)

AP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
AP_MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
ANTIGRAVITY_SCHEMA = "https://antigravity.google/schemas/v1/plugin.json"
PLUGINS_DIR = "plugins"
CLAUDE_DIR = ".claude-plugin"
CURSOR_DIR = ".cursor-plugin"
COPILOT_DIR = "com.github.copilot"
MANIFEST = "plugin.json"
MARKETPLACE = "marketplace.json"
HOOK_SCRIPT = "kirak_hook.py"
HOOK_FILES = (".py", ".sh", ".ps1")
MCP_FILES = (".sh", ".ps1", ".cmd")
MCP_COMMAND = "kirak-mcp"
COPIED_DIRS = ("commands", "agents")
RULE_SOURCE = "rules/kirak.md"
ANTIGRAVITY_SUFFIX = "-antigravity"
CURSOR_SUFFIX = "-cursor"
# Claude Code tool name -> Antigravity's. It has no search or list tool, so the shell does that.
ANTIGRAVITY_TOOLS = {"Read": "read_file", "Glob": "run_command", "Grep": "run_command",
                     "Bash": "run_command", "PowerShell": "run_command"}
AGENT_TOOLS_RE = re.compile(r"\A(---\n(?:(?!---\n).*\n)*?tools: )(.+)$", re.M)
ICON = "icon.png"
LOGO = "logo.svg"
ANTIGRAVITY_TIMEOUT_S = 60  # its default of 30 is too short for validate plus the migration preview

# Paths of the generated marketplace files, relative to the repository root.
MARKETPLACE_FILES = {
    "claude": Path(CLAUDE_DIR) / MARKETPLACE,
    "codex": Path(".agents") / "plugins" / MARKETPLACE,
    "cursor": Path(CURSOR_DIR) / MARKETPLACE,
    "copilot": Path(".github") / "plugin" / MARKETPLACE,
}

# Hook events per tool: (tool event, matcher or None, kit event).
# kirak_hook.py filters by edited path and command itself, so a tool without a
# known tool-name matcher gets none.
HOOK_EVENTS = {
    "claude": (("PostToolUse", "Edit|Write|MultiEdit", "post-edit"),
               ("SessionStart", None, "session-start"),
               ("PreToolUse", "Bash|PowerShell", "pre-bash")),
    "codex": (("PostToolUse", "apply_patch|Edit|Write", "post-edit"),
              ("SessionStart", None, "session-start"),
              ("PreToolUse", "Bash|shell|exec_command", "pre-bash")),
    "copilot": (("PostToolUse", None, "post-edit"),
                ("SessionStart", None, "session-start"),
                ("PreToolUse", None, "pre-bash")),
    "cursor": (("postToolUse", None, "post-edit"),
               ("sessionStart", None, "session-start"),
               ("beforeShellExecution", None, "pre-bash")),
    "antigravity": (("PostToolUse", "write_file|edit_file", "post-edit"),
                    ("SessionStart", None, "session-start"),
                    ("PreToolUse", "run_command", "pre-bash")),
}
# The plugin-root variable each tool expands in hook commands.
ROOT_VARS = {
    "claude": "${CLAUDE_PLUGIN_ROOT}",
    "codex": "${PLUGIN_ROOT}",
    "copilot": "${PLUGIN_ROOT}",
    "cursor": "${CURSOR_PLUGIN_ROOT}",
}
# Where the README puts the Grok Build package. sh and PowerShell both expand $HOME.
CURSOR_LOCAL_ROOT = "$HOME/.cursor/plugins/local/kirak"
# Files that sit under the package's rules/ and apply when Kirak files are in play.
RULE_GLOBS = [
    "kirak.json",
    "kirak.local.json",
    "models/**/*.json",
    "agents/*.json",
    "mcp/*.json",
    "integrations/*.json",
    "src/**/*.py",
]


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


def render_tree(source: Path, target: Path, snippets: dict[str, str], values: dict[str, str], label: str) -> None:
    """Copy a folder; Markdown gets the shared includes and placeholders."""
    for path in sorted(source.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(source)
        if path.suffix == ".md":
            write_text(target / rel, render_skill_text(read_text(path), snippets, values, f"{label}/{rel.as_posix()}"))
            continue
        (target / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target / rel)


def build_skills(root: Path, out: Path, values: dict[str, str]) -> None:
    snippets = shared_snippets(root)
    for folder in iter_skill_folders(root):
        render_tree(folder, out / "skills" / folder.name, snippets, values, folder.name)


def copy_dirs(root: Path, out: Path, values: dict[str, str]) -> None:
    snippets = shared_snippets(root)
    for name in COPIED_DIRS:
        source = root / SRC / name
        if source.is_dir():
            render_tree(source, out / name, snippets, values, name)


def build_copilot_agents(out: Path) -> None:
    """Copilot does not load agents/NAME.md, only NAME.agent.md in its own folder."""
    for path in sorted((out / "agents").glob("*.md")):
        write_text(out / COPILOT_DIR / "agents" / f"{path.stem}.agent.md", read_text(path))


# ----- hooks -------------------------------------------------------------------------------


def hook_command(tool: str, event: str) -> str:
    return f'sh "{ROOT_VARS[tool]}/hooks/kirak-hook.sh" {tool} {event}'


def windows_hook_command(tool: str, event: str) -> str:
    return (f'powershell -NoProfile -ExecutionPolicy Bypass -File '
            f'"{ROOT_VARS[tool]}/hooks/kirak-hook.ps1" {tool} {event}')


def powershell_hook_command(tool: str, event: str) -> str:
    """For a tool that already runs the hook in PowerShell, so no second, slow start is needed.

    Windows runs no script files by default. The variable allows them in this process only;
    it does not change the user's or the machine's execution policy.
    """
    return (f"$env:PSExecutionPolicyPreference='Bypass'; "
            f'& "{ROOT_VARS[tool]}/hooks/kirak-hook.ps1" {tool} {event}')


def any_shell_hook_command(tool: str, event: str) -> str:
    """One line for sh and PowerShell: Claude Code has no per-system command and, on
    Windows without Git Bash, runs hooks in PowerShell.

    PowerShell reads `# as a plain # and <# ... #> as a comment, so it skips the sh part.
    sh reads `# <#` as an empty command, and exec leaves before the PowerShell part.
    """
    return (f"echo `# <#` >/dev/null; exec {hook_command(tool, event)} "
            f"#> | Out-Null; {powershell_hook_command(tool, event)}")


def hook_handler(tool: str, event: str) -> dict:
    if tool == "claude":
        return {"type": "command", "command": any_shell_hook_command(tool, event)}
    if tool == "copilot":
        # Copilot refuses the tool call when a PreToolUse hook fails, so never report a failure.
        return {"type": "command", "bash": f"{hook_command(tool, event)} || true",
                "powershell": f"{powershell_hook_command(tool, event)}; exit 0"}
    return {"type": "command", "command": hook_command(tool, event),
            "commandWindows": windows_hook_command(tool, event)}


def claude_style_hooks(tool: str) -> dict:
    """Claude Code's hooks.json shape; Codex and Copilot use the same one."""
    hooks: dict[str, list] = {}
    for event, matcher, name in HOOK_EVENTS[tool]:
        entry: dict = {"hooks": [hook_handler(tool, name)]}
        if matcher is not None:
            entry = {"matcher": matcher, **entry}
        hooks.setdefault(event, []).append(entry)
    return {"hooks": hooks}


def cursor_hook_command(plugin_root: str, event: str) -> str:
    """One line for sh and PowerShell, as in any_shell_hook_command.

    On Windows, Grok Build runs the line in PowerShell inside a block that gets the event as
    $input. Only a program started from there gets it as its stdin.
    """
    script = f"{plugin_root}/hooks/kirak-hook"
    return (f'echo `# <#` >/dev/null; exec sh "{script}.sh" cursor {event} #> | Out-Null; '
            f'$input | powershell -NoProfile -ExecutionPolicy Bypass -File "{script}.ps1" cursor {event}')


def cursor_hooks(plugin_root: str) -> dict:
    return {"version": 1, "hooks": {event: [{"command": cursor_hook_command(plugin_root, name)}]
                                    for event, _, name in HOOK_EVENTS["cursor"]}}


def antigravity_hook_command(event: str) -> str:
    """One line for sh (macOS, Linux) and cmd (Windows), which both know ||.

    Antigravity runs it in the plugin folder and expands no plugin-root variable in it.
    """
    return (f"sh ./hooks/kirak-hook.sh antigravity {event} || "
            f"powershell -NoProfile -ExecutionPolicy Bypass -File ./hooks/kirak-hook.ps1 antigravity {event}")


def antigravity_hooks(plugin_name: str) -> dict:
    """Antigravity names each group of hooks at the top level."""
    hooks: dict[str, list] = {}
    for event, matcher, name in HOOK_EVENTS["antigravity"]:
        entry = {"type": "command", "command": antigravity_hook_command(name), "timeout": ANTIGRAVITY_TIMEOUT_S}
        # SessionStart takes no matcher group; one wrong entry makes Antigravity skip the whole file.
        hooks.setdefault(event, []).append(entry if matcher is None else {"matcher": matcher, "hooks": [entry]})
    return {plugin_name: hooks}


def copy_hook_scripts(root: Path, out: Path) -> bool:
    source = root / SRC / "hooks"
    if not (source / HOOK_SCRIPT).is_file():
        return False
    for path in sorted(source.iterdir()):
        if path.is_file() and path.suffix in HOOK_FILES:
            (out / "hooks").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, out / "hooks" / path.name)
    return True


def copy_mcp_scripts(root: Path, out: Path) -> bool:
    source = root / SRC / "mcp"
    if not (source / "kirak-mcp.sh").is_file():
        return False
    for path in sorted(source.iterdir()):
        if path.is_file() and path.suffix in MCP_FILES:
            (out / "mcp").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, out / "mcp" / path.name)
    command = source / MCP_COMMAND
    if command.is_file():
        shutil.copyfile(command, out / "mcp" / MCP_COMMAND)
        (out / "mcp" / MCP_COMMAND).chmod(0o755)
    return True


def portable_mcp_config() -> dict:
    """Agent Plugins 1.0: the command is a plain name or a ./ path in the plugin, without variables."""
    return {"$schema": AP_MCP_SCHEMA,
            "mcpServers": {"kirak-dev": {"type": "stdio", "command": f"./mcp/{MCP_COMMAND}"}}}


def shell_mcp_config(tool: str) -> dict:
    """COMSPEC is set only on Windows, so cmd starts kirak-mcp.cmd there and sh kirak-mcp.sh elsewhere.

    cmd ignores everything before /c. sh gets the same path as $1 and turns it into its own form.
    """
    script = "exec sh \"$(printf %s \"$1\" | tr '\\\\' /).sh\""
    path = ROOT_VARS[tool] + "\\mcp\\kirak-mcp"
    return {"mcpServers": {"kirak-dev": {"command": "${COMSPEC:-sh}", "args": ["-c", script, "/c", path]}}}


def build_mcp(root: Path, out: Path) -> None:
    if not copy_mcp_scripts(root, out):
        return
    write_json(out / ".mcp.json", shell_mcp_config("claude"))
    write_json(out / "mcp.json", portable_mcp_config())


def build_hooks(root: Path, out: Path) -> None:
    if not copy_hook_scripts(root, out):
        return
    write_json(out / "hooks" / "hooks.json", claude_style_hooks("claude"))
    write_json(out / "codex-hooks.json", claude_style_hooks("codex"))
    write_json(out / COPILOT_DIR / "hooks" / "hooks.json", claude_style_hooks("copilot"))


# ----- rules ---------------------------------------------------------------------------------


def rule_body(root: Path, values: dict[str, str]) -> str | None:
    path = root / SRC / RULE_SOURCE
    if not path.is_file():
        return None
    return render_skill_text(read_text(path), shared_snippets(root), values, RULE_SOURCE)


def build_cursor_rule(root: Path, out: Path, values: dict[str, str]) -> None:
    body = rule_body(root, values)
    if body is None:
        return
    description = "Kirak project rules: run the project's kirak, Kirak first, validate after edits."
    write_text(out / "rules" / "kirak.mdc",
               f"---\ndescription: {description}\nglobs: {','.join(RULE_GLOBS)}\nalwaysApply: false\n---\n\n{body}")


def build_rules(root: Path, out: Path, values: dict[str, str]) -> None:
    body = rule_body(root, values)
    if body is None:
        return
    write_text(out / COPILOT_DIR / "rules" / "kirak.instructions.md",
               f"---\napplyTo: \"{','.join(RULE_GLOBS)}\"\n---\n\n{body}")


# ----- manifests and marketplaces ------------------------------------------------------------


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


def vendor_json(root: Path, tool: str, name: str) -> dict:
    """Tool-specific manifest keys from src/vendor/<tool>/<name>, merged into that tool's manifest."""
    path = root / SRC / "vendor" / tool / name
    return json.loads(read_text(path)) if path.is_file() else {}


def build_manifests(root: Path, out: Path, plugin: dict, has_hooks: bool) -> None:
    fields = manifest_fields(plugin)
    extensions = {}
    codex = vendor_json(root, "codex", "extension.json")
    if codex:
        if has_hooks:
            codex["hooks"] = "./codex-hooks.json"
        extensions["com.openai"] = codex
    root_manifest = {"$schema": AP_SCHEMA, **fields}
    if extensions:
        root_manifest["extensions"] = extensions
    write_json(out / MANIFEST, root_manifest)
    write_json(out / CLAUDE_DIR / MANIFEST, {**fields, **vendor_json(root, "claude", MANIFEST)})
    copy_vendor_file(root, "claude", ICON, out / CLAUDE_DIR / ICON)


def build_cursor(root: Path, dest_root: Path, plugin: dict, values: dict[str, str]) -> None:
    """A package of its own: next to an Agent Plugins 1.0 plugin.json, Grok Build loads only
    the skills and the MCP server."""
    out = dest_root / PLUGINS_DIR / f"{plugin['name']}{CURSOR_SUFFIX}"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    build_skills(root, out, values)
    copy_dirs(root, out, values)
    build_cursor_rule(root, out, values)
    manifest = {**manifest_fields(plugin), "skills": "./skills/"}
    for name in (*COPIED_DIRS, "rules"):
        if (out / name).is_dir():
            manifest[name] = f"./{name}/"
    if copy_hook_scripts(root, out):
        manifest["hooks"] = "./hooks/hooks.json"
        write_json(out / "hooks" / "hooks.json", cursor_hooks(ROOT_VARS["cursor"]))
        # For accounts where Grok Build does not run a plugin's hooks: the user copies this file.
        write_json(out / "user-hooks.json", cursor_hooks(CURSOR_LOCAL_ROOT))
    if copy_mcp_scripts(root, out):
        manifest["mcpServers"] = "./mcp.json"
        write_json(out / "mcp.json", shell_mcp_config("cursor"))
    write_json(out / CURSOR_DIR / MANIFEST, {**manifest, **vendor_json(root, "cursor", MANIFEST)})


def antigravity_agent(text: str, where: str) -> str:
    """Antigravity takes the tools as a list, under its own names."""
    def rename(match: re.Match) -> str:
        names = [name.strip() for name in match.group(2).split(",")]
        unknown = [name for name in names if name not in ANTIGRAVITY_TOOLS]
        if unknown:
            raise BuildError(f"{where}: no Antigravity name for the tool {', '.join(unknown)}")
        renamed = dict.fromkeys(ANTIGRAVITY_TOOLS[name] for name in names)
        return f"{match.group(1)}[{', '.join(renamed)}]"

    return AGENT_TOOLS_RE.sub(rename, text)


def copy_vendor_file(root: Path, tool: str, name: str, target: Path) -> bool:
    source = root / SRC / "vendor" / tool / name
    if not source.is_file():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return True


def build_antigravity(root: Path, dest_root: Path, plugin: dict, values: dict[str, str]) -> None:
    """Antigravity has its own plugin format (no Agent Plugins 1.0 support found)."""
    out = dest_root / PLUGINS_DIR / f"{plugin['name']}{ANTIGRAVITY_SUFFIX}"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    manifest = {
        "name": plugin["name"],
        "displayName": "Kirak",
        "description": plugin["description"],
        "version": plugin["version"],
        "author": dict(plugin["author"]),
        "homepage": plugin["homepage"],
        "repository": plugin["repository"],
        "suggestedPrompts": [
            "Design a new Kirak model with owner-only access rules and indexes",
            "Check this Kirak project's validation, migrations, and environment setup",
            "Review my Kirak models, hooks, and custom routes against the checklist",
        ],
    }
    if copy_vendor_file(root, "antigravity", LOGO, out / "assets" / LOGO):
        manifest["logo"] = f"assets/{LOGO}"
    write_json(out / MANIFEST, manifest)
    build_skills(root, out, values)
    agents_src = root / SRC / "agents"
    if agents_src.is_dir():
        render_tree(agents_src, out / "agents", shared_snippets(root), values, "agents")
        for path in sorted((out / "agents").glob("*.md")):
            write_text(path, antigravity_agent(read_text(path), f"agents/{path.name}"))
    body = rule_body(root, values)
    if body is not None:
        write_text(out / "rules" / "AGENTS.md", body)
    if copy_hook_scripts(root, out):
        write_json(out / "hooks.json", antigravity_hooks(plugin["name"]))
    if copy_mcp_scripts(root, out):
        write_json(out / "mcp_config.json", {"mcpServers": {"kirak-dev": {"command": f"./mcp/{MCP_COMMAND}"}}})


def build_marketplaces(dest_root: Path, kit: dict) -> None:
    plugin = kit["plugin"]
    market = kit["marketplace"]
    name = plugin["name"]
    source = f"./{PLUGINS_DIR}/{name}"
    entry = {"name": name, "source": source, "description": plugin["description"]}
    owner = {"name": market["owner"]}
    write_json(dest_root / MARKETPLACE_FILES["claude"], {
        "name": market["name"], "owner": owner, "description": market["description"], "plugins": [entry]})
    write_json(dest_root / MARKETPLACE_FILES["copilot"], {
        "name": market["name"], "owner": owner, "description": market["description"], "plugins": [entry]})
    write_json(dest_root / MARKETPLACE_FILES["cursor"], {
        "name": market["name"], "owner": owner, "metadata": {"description": market["description"]},
        "plugins": [{"name": name, "source": f"{PLUGINS_DIR}/{name}{CURSOR_SUFFIX}", "description": plugin["description"]}]})
    write_json(dest_root / MARKETPLACE_FILES["codex"], {
        "name": market["name"], "interface": {"displayName": "Kirak"},
        "plugins": [{"name": name, "source": {"source": "local", "path": source},
                     "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                     "category": "Coding"}]})


def build(root: Path, dest_root: Path) -> None:
    """Render root/src into dest_root (plugins/ and the marketplace files)."""
    kit = load_kit(root)
    plugin = kit["plugin"]
    values = {"min_kirak": plugin["min_kirak"], "plugin_version": plugin["version"]}
    out = dest_root / PLUGINS_DIR / plugin["name"]
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    build_skills(root, out, values)
    copy_dirs(root, out, values)
    build_copilot_agents(out)
    build_rules(root, out, values)
    build_hooks(root, out)
    build_mcp(root, out)
    build_manifests(root, out, plugin, (out / "hooks").is_dir())
    build_cursor(root, dest_root, plugin, values)
    build_antigravity(root, dest_root, plugin, values)
    build_marketplaces(dest_root, kit)


def generated_paths(dest_root: Path) -> list[Path]:
    """Every file build() owns under dest_root, relative to it."""
    paths = [p for p in (dest_root / PLUGINS_DIR).rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    paths += [dest_root / rel for rel in MARKETPLACE_FILES.values() if (dest_root / rel).is_file()]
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
