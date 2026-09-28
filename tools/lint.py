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


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


# ----- facts -------------------------------------------------------------------------


def load_facts(kirak_cmd: list[str]) -> Facts | None:
    try:
        proc = subprocess.run([*kirak_cmd, "catalog", "--json"], capture_output=True, text=True,
                              encoding="utf-8", timeout=KIRAK_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return facts_from_catalog(json.loads(proc.stdout)["data"])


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


def lint(root: Path, facts: Facts | None) -> list[Problem]:
    problems = check_ascii(root) + check_commands(root)
    snippets = shared_snippets(root)
    for folder in iter_skill_folders(root):
        problems += check_frontmatter(root, folder)
        problems += check_structure(root, folder, snippets)
    problems += check_content(root, facts)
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
    problems = lint(args.root, facts)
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
