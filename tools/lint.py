"""
Check the kit's source against the content rules (plan Section 3.4).

    python tools/lint.py                 report problems as text
    python tools/lint.py --json          one JSON document: {"ok", "problems"}
    python tools/lint.py --kirak "CMD"   how to run kirak for the facts checks
                                         (default: this Python -m kirak)

Every problem has a stable code. Exit code 0: no errors (warnings allowed);
1: errors; 2: usage error.

The copied-facts checks read the facts from `kirak catalog --json` -- the same
source the skills send agents to -- so a skill that repeats a fact is caught
without a hand-kept list. Without kirak they are skipped with a warning.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    INCLUDE_RE,
    REPO_ROOT,
    SHARED_DIR,
    SKILL_FILE,
    SRC,
    iter_skill_folders,
    load_skill,
    parse_frontmatter,
    read_text,
    shared_snippets,
    skills_root,
)

ERROR = "error"
WARNING = "warning"

NAME_PREFIX = "kirak-"
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_DESCRIPTION = 1024
MAX_SKILL_LINES = 300
# Agent Skills frontmatter keys; vendor-only keys belong in src/vendor/.
ALLOWED_FRONTMATTER = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
REQUIRED_INCLUDES = ("run-kirak", "kirak-first")
VERIFY_HEADING_RE = re.compile(r"^##\s+Verify\s*$")

TEXT_SUFFIXES = {".md", ".toml", ".json", ".py", ".sh", ".txt", ".mdc", ".yaml", ".yml"}

# Principle 5 / G9: never point agents at Kirak's own code.
KIRAK_EDIT_RE = re.compile(r"site-packages[/\\]kirak|\b(edit|patch|fork|monkeypatch)(ing)?\s+(kirak-core|the kirak package)", re.I)
# G2: raw SQL is never taught. Only the guardrail snippet may name it (to forbid it).
RAW_SQL_RE = re.compile(r"\bexecute_query\b|\bexecute_many\b")
RAW_SQL_ALLOWED = {f"{SHARED_DIR}/kirak-first.md", f"{SHARED_DIR}/review-checklist.md"}
# Env var names are facts: `kirak env` and `kirak providers` give them.
ENV_VAR_RE = re.compile(r"\b(?:KIRAK|SOCIAL_AUTH)_[A-Z0-9_<>]+")
TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
BACKTICK_RE = re.compile(r"`([^`]+)`")
# More than this many provider types in one table row = a copied provider table.
MAX_PROVIDER_TYPES_PER_ROW = 1
# This many field types in backticks on one line = a copied field type list.
FIELD_TYPE_LIST_MIN = 4
KIRAK_TIMEOUT_S = 60


@dataclass
class Problem:
    code: str
    severity: str
    file: str
    line: int
    message: str


@dataclass
class Facts:
    provider_types: set[str]
    field_types: set[str]
    env_vars: set[str]


@dataclass
class Surface:
    cli: dict[str, dict[str, list[str]]]
    mcp_tools: dict[str, list[str]]
    schemas: dict[str, dict[str, list[str]]]
    agents_md: str


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


# ----- facts & surface ---------------------------------------------------------------


def load_facts(kirak_cmd: list[str]) -> Facts | None:
    try:
        proc = subprocess.run([*kirak_cmd, "catalog", "--json"], capture_output=True, text=True,
                              encoding="utf-8", timeout=KIRAK_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return facts_from_catalog(json.loads(proc.stdout)["data"])


def load_surface(kirak_cmd: list[str]) -> Surface | None:
    surface_script = Path(__file__).resolve().parent / "surface.py"
    if not surface_script.is_file():
        return None
    # Derive the Python interpreter from kirak_cmd when it is `[python, -m, kirak]`.
    if len(kirak_cmd) >= 3 and kirak_cmd[1:3] == ["-m", "kirak"]:
        cmd = [kirak_cmd[0], str(surface_script)]
    elif kirak_cmd == ["no-such-kirak-command"]:
        return None
    else:
        cmd = [sys.executable, str(surface_script)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=KIRAK_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    try:
        return surface_from_dict(json.loads(proc.stdout))
    except (json.JSONDecodeError, KeyError, TypeError):
        return None


def surface_from_dict(data: dict) -> Surface:
    return Surface(
        cli=data.get("cli") or {},
        mcp_tools=data.get("mcp_tools") or {},
        schemas=data.get("schemas") or {},
        agents_md=data.get("agents_md") or "",
    )


def facts_from_catalog(data: dict) -> Facts:
    provider_types: set[str] = set()
    for module in data.get("modules", []):
        for kind in module.get("provider_kinds") or []:
            for provider in kind.get("providers") or []:
                provider_types.add(provider["type"])
    env_vars = {name for p in data.get("ai_model_providers", []) for name in p.get("api_key_env") or []}
    field_types = set(data.get("core", {}).get("field_types", []))
    return Facts(provider_types, field_types, env_vars)


# ----- checks ------------------------------------------------------------------------


def check_ascii(root: Path) -> list[Problem]:
    problems: list[Problem] = []
    for path in sorted((root / SRC).rglob("*")):
        if not path.is_file() or path.suffix not in TEXT_SUFFIXES:
            continue
        for number, line in enumerate(read_text(path).splitlines(), start=1):
            bad = next((ch for ch in line if ord(ch) > 127), None)
            if bad is not None:
                problems.append(Problem("ascii", ERROR, rel(root, path), number,
                                        f"non-ASCII character U+{ord(bad):04X}; use an ASCII substitute"))
    return problems


def check_frontmatter(root: Path, folder: Path) -> list[Problem]:
    skill = load_skill(folder)
    path = rel(root, folder / SKILL_FILE)
    if skill is None:
        return [Problem("skill_file_missing", ERROR, rel(root, folder), 0, f"no {SKILL_FILE}")]
    if not skill.frontmatter:
        return [Problem("frontmatter_missing", ERROR, path, 1, "SKILL.md must start with --- frontmatter ---")]
    fm = skill.frontmatter
    problems: list[Problem] = []
    for key in sorted(set(fm) - ALLOWED_FRONTMATTER):
        problems.append(Problem("frontmatter_key", ERROR, path, 1, f"unknown frontmatter key '{key}'"))
    name = fm.get("name", "")
    if name != folder.name:
        problems.append(Problem("name_mismatch", ERROR, path, 1, f"name '{name}' must equal the folder name '{folder.name}'"))
    if not name.startswith(NAME_PREFIX) or not NAME_RE.match(name):
        problems.append(Problem("name_format", ERROR, path, 1, f"name must be kebab-case and start with '{NAME_PREFIX}'"))
    description = fm.get("description", "")
    if not description:
        problems.append(Problem("description_missing", ERROR, path, 1, "description is required (what the skill does and when to use it)"))
    elif len(description) > MAX_DESCRIPTION:
        problems.append(Problem("description_length", ERROR, path, 1, f"description is {len(description)} characters; at most {MAX_DESCRIPTION}"))
    return problems


def check_structure(root: Path, folder: Path, snippets: dict[str, str]) -> list[Problem]:
    skill = load_skill(folder)
    if skill is None:
        return []
    path = rel(root, folder / SKILL_FILE)
    problems: list[Problem] = []
    body = skill.lines[skill.body_start - 1:]
    if not any(VERIFY_HEADING_RE.match(line) for line in body):
        problems.append(Problem("verify_missing", ERROR, path, 0, "every skill ends with a '## Verify' section"))
    included = set()
    for number, line in enumerate(skill.lines, start=1):
        match = INCLUDE_RE.match(line)
        if match is None:
            continue
        included.add(match.group(1))
        if match.group(1) not in snippets:
            problems.append(Problem("include_unknown", ERROR, path, number,
                                    f"no src/skills/{SHARED_DIR}/{match.group(1)}.md"))
    for name in REQUIRED_INCLUDES:
        if name not in included:
            problems.append(Problem("include_missing", ERROR, path, 0, f"missing <!-- kirak:include {name} -->"))
    if len(skill.lines) > MAX_SKILL_LINES:
        problems.append(Problem("skill_too_long", WARNING, path, 0,
                                f"{len(skill.lines)} lines; move detail to references/ (at most {MAX_SKILL_LINES})"))
    return problems


CONTENT_DIRS = ("skills", "commands", "agents", "rules")


def skill_text_files(root: Path) -> list[Path]:
    """Everything the agent reads: skills, commands, subagents and rules."""
    files: list[Path] = []
    for name in CONTENT_DIRS:
        base = root / SRC / name
        if base.is_dir():
            files += [p for p in base.rglob("*.md") if p.is_file()]
    return sorted(files)


def check_content(root: Path, facts: Facts | None) -> list[Problem]:
    problems: list[Problem] = []
    base = skills_root(root)
    for path in skill_text_files(root):
        name = rel(root, path)
        in_skills = path.relative_to(base).as_posix() if path.is_relative_to(base) else name
        for number, line in enumerate(read_text(path).splitlines(), start=1):
            if KIRAK_EDIT_RE.search(line):
                problems.append(Problem("kirak_edit", ERROR, name, number,
                                        "skills never send agents into Kirak's own code (G9)"))
            if RAW_SQL_RE.search(line) and in_skills not in RAW_SQL_ALLOWED:
                problems.append(Problem("raw_sql", ERROR, name, number,
                                        "raw SQL is never taught; use the CRUD operations or kirak.graphql() (G2)"))
            for match in ENV_VAR_RE.finditer(line):
                problems.append(Problem("copied_env_var", ERROR, name, number,
                                        f"'{match.group(0)}' is a fact; tell the agent to run `kirak env --json`"))
            if facts is not None:
                problems.extend(check_line_facts(name, number, line, facts))
    return problems


def check_line_facts(name: str, number: int, line: str, facts: Facts) -> list[Problem]:
    problems: list[Problem] = []
    for env in sorted(facts.env_vars):
        if re.search(rf"\b{re.escape(env)}\b", line):
            problems.append(Problem("copied_env_var", ERROR, name, number,
                                    f"'{env}' is a fact; tell the agent to run `kirak env --json`"))
    if TABLE_ROW_RE.match(line):
        words = set(re.findall(r"[a-z0-9][a-z0-9_-]*", line.lower()))
        found = sorted(words & facts.provider_types)
        if len(found) > MAX_PROVIDER_TYPES_PER_ROW:
            problems.append(Problem("copied_provider_table", ERROR, name, number,
                                    f"provider types {found} in a table; tell the agent to run `kirak providers MODULE --json`"))
    ticked = {token.strip() for token in BACKTICK_RE.findall(line)}
    types = sorted(ticked & facts.field_types)
    if len(types) >= FIELD_TYPE_LIST_MIN:
        problems.append(Problem("copied_field_types", ERROR, name, number,
                                f"field type list {types}; tell the agent to run `kirak schema --print model`"))
    return problems


def check_commands(root: Path) -> list[Problem]:
    """Commands are typed by the developer. Claude Code also offers them to the model like skills;
    an auto-invoked /kirak-status once replaced a whole task (evals, 2026-09-28)."""
    problems: list[Problem] = []
    base = root / SRC / "commands"
    for path in sorted(base.glob("*.md")) if base.is_dir() else []:
        frontmatter, _ = parse_frontmatter(read_text(path).splitlines())
        if (frontmatter or {}).get("disable-model-invocation") != "true":
            problems.append(Problem("command_model_invocable", ERROR, rel(root, path), 1,
                                    "commands need 'disable-model-invocation: true' in their frontmatter"))
    return problems


MCP_TOOL_RE = re.compile(r"\bkirak_[a-z][a-z0-9_]*\b")
NON_MCP_KIRAK_IDS = {
    "kirak_version", "kirak_migrations", "kirak_rate_limits",
    "kirak_hook", "kirak_scan", "kirak_core", "kirak_dev", "kirak_app",
}
PLACEHOLDER_RE = re.compile(r"^(?:<.*>|\[.*\]|\.\.\.|[A-Z][A-Z0-9_]*)$")
JSON_FENCE_RE = re.compile(r"```json\s*\n(.*?)```", re.DOTALL)


def _is_placeholder(token: str) -> bool:
    return bool(PLACEHOLDER_RE.match(token)) or "<" in token or ">" in token or "|" in token


def _check_cli_span(name: str, number: int, span: str, surface: Surface) -> list[Problem]:
    text = span.strip()
    if text.startswith("uv run "):
        text = text[len("uv run "):].strip()
    if not (text == "kirak" or text.startswith("kirak ")):
        return []
    try:
        tokens = shlex.split(text)
    except ValueError:
        return []
    if not tokens or tokens[0] != "kirak":
        return []
    tokens = tokens[1:]
    if not tokens:
        return []

    problems: list[Problem] = []
    cur = ""
    i = 0
    # Walk command/subcommand words until flags or placeholders.
    while i < len(tokens):
        tok = tokens[i]
        if tok.startswith("-") or _is_placeholder(tok):
            break
        entry = surface.cli.get(cur)
        if entry is None:
            break
        subs = entry.get("subcommands") or []
        if tok in subs:
            cur = f"{cur} {tok}".strip()
            i += 1
            continue
        # If `cur` is a group with subcommands (e.g. `db`, `dev`, `integrations`, `mcp`),
        # an unknown word here is an unknown subcommand (unless it's a leaf command with args).
        if subs or cur == "":
            cmd_label = f"kirak {cur} {tok}".strip()
            problems.append(Problem("unknown_command", ERROR, name, number,
                                    f"unknown command '{cmd_label}' (not in installed Kirak CLI)"))
            return problems
        break

    valid_flags = set((surface.cli.get(cur) or {}).get("flags") or [])
    for tok in tokens[i:]:
        if not tok.startswith("-") or tok in ("-", "--"):
            continue
        flag = tok.split("=", 1)[0]
        if _is_placeholder(flag) or flag == "--...":
            continue
        if flag not in valid_flags:
            cmd_label = f"kirak {cur}".strip()
            problems.append(Problem("unknown_flag", ERROR, name, number,
                                    f"unknown flag '{flag}' for '{cmd_label}'"))
    return problems


def _infer_schema_kind(obj: dict) -> str | None:
    keys = set(obj.keys())
    if ("schema" in keys or "table" in keys) and ("access" in keys or "schema" in keys):
        return "model"
    if "modules" in keys and "database" in keys:
        return "manifest"
    if "instructions" in keys and "tools" in keys:
        return "agent"
    if "tools" in keys and "name" in keys and "instructions" not in keys:
        return "mcp"
    return None


def check_surface(root: Path, surface: Surface) -> list[Problem]:
    problems: list[Problem] = []
    agents_uses_src = "`src/`" in surface.agents_md and "`hooks/`" not in surface.agents_md
    for path in skill_text_files(root):
        name = rel(root, path)
        text = read_text(path)
        lines = text.splitlines()
        for number, line in enumerate(lines, start=1):
            for match in BACKTICK_RE.finditer(line):
                problems.extend(_check_cli_span(name, number, match.group(1), surface))
            for match in MCP_TOOL_RE.finditer(line):
                tool_name = match.group(0)
                if tool_name in NON_MCP_KIRAK_IDS:
                    continue
                if tool_name not in surface.mcp_tools:
                    problems.append(Problem("unknown_mcp_tool", ERROR, name, number,
                                            f"unknown Dev MCP tool '{tool_name}'"))
            if agents_uses_src and re.search(r"`hooks/`", line):
                problems.append(Problem("agents_md_conflict", ERROR, name, number,
                                        "references `hooks/`, but kirak-core AGENTS.md uses `src/`"))
        for block_match in JSON_FENCE_RE.finditer(text):
            raw = block_match.group(1).strip()
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            kind = _infer_schema_kind(obj)
            if kind is None or kind not in surface.schemas:
                continue
            allowed = set(surface.schemas[kind].get("top_level") or []) | {"$schema"}
            line_no = text[:block_match.start()].count("\n") + 1
            for key in sorted(set(obj.keys()) - allowed):
                problems.append(Problem("unknown_schema_key", ERROR, name, line_no,
                                        f"unknown {kind} key '{key}'"))
    return problems


def lint(root: Path, facts: Facts | None, surface: Surface | None = None) -> list[Problem]:
    problems = check_ascii(root) + check_commands(root)
    snippets = shared_snippets(root)
    for folder in iter_skill_folders(root):
        problems += check_frontmatter(root, folder)
        problems += check_structure(root, folder, snippets)
    problems += check_content(root, facts)
    if surface is not None:
        problems += check_surface(root, surface)
    if facts is None:
        problems.append(Problem("facts_unchecked", WARNING, SRC, 0,
                                "kirak not available: copied-fact checks skipped (install kirak or pass --kirak)"))
    return problems


# ----- output ------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the kit's source against its content rules.")
    parser.add_argument("--json", action="store_true", help="write one JSON document")
    parser.add_argument("--kirak", default=None, help="command that runs kirak (default: this Python -m kirak)")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    kirak_cmd = shlex.split(args.kirak) if args.kirak else [sys.executable, "-m", "kirak"]
    facts = load_facts(kirak_cmd)
    surface = load_surface(kirak_cmd)
    problems = lint(args.root, facts, surface)
    errors = [p for p in problems if p.severity == ERROR]
    if args.json:
        print(json.dumps({"ok": not errors, "problems": [asdict(p) for p in problems]}, indent=2))
    else:
        for p in problems:
            where = f"{p.file}:{p.line}" if p.line else p.file
            print(f"{where}: {p.severity} {p.code}: {p.message}")
        print(f"{len(errors)} error(s), {len(problems) - len(errors)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
