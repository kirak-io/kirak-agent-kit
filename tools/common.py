"""Shared helpers for tools/build.py and tools/lint.py (stdlib only, Python 3.11+)."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC = "src"
KIT_FILE = "kit.toml"
SKILLS_DIR = "skills"
SHARED_DIR = "_shared"
SKILL_FILE = "SKILL.md"

# A line holding only <!-- kirak:include NAME --> is replaced by src/skills/_shared/NAME.md.
INCLUDE_RE = re.compile(r"^<!--\s*kirak:include\s+([a-z0-9-]+)\s*-->\s*$")
# {{min_kirak}} and {{plugin_version}} in skill text are replaced from kit.toml.
PLACEHOLDER_RE = re.compile(r"\{\{\s*(min_kirak|plugin_version)\s*\}\}")
FRONTMATTER_FENCE = "---"


@dataclass
class Skill:
    name: str
    folder: Path
    frontmatter: dict[str, str]
    body_start: int  # 1-based line number where the body starts
    lines: list[str]


def load_kit(root: Path) -> dict:
    with open(root / SRC / KIT_FILE, "rb") as f:
        return tomllib.load(f)


def skills_root(root: Path) -> Path:
    return root / SRC / SKILLS_DIR


def iter_skill_folders(root: Path) -> list[Path]:
    base = skills_root(root)
    if not base.is_dir():
        return []
    return sorted(p for p in base.iterdir() if p.is_dir() and p.name != SHARED_DIR)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_frontmatter(lines: list[str]) -> tuple[dict[str, str] | None, int]:
    """Parse the simple `key: value` frontmatter SKILL.md uses.

    Returns (fields, body_start_line). fields is None when there is no frontmatter.
    Values are single-line strings; that is all the Agent Skills format needs here.
    """
    if not lines or lines[0].strip() != FRONTMATTER_FENCE:
        return None, 1
    fields: dict[str, str] = {}
    for index, line in enumerate(lines[1:], start=2):
        if line.strip() == FRONTMATTER_FENCE:
            return fields, index + 1
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        if not sep:
            fields.setdefault("__invalid__", line.strip())
            continue
        fields[key.strip()] = value.strip().strip('"').strip("'")
    return None, 1


def load_skill(folder: Path) -> Skill | None:
    path = folder / SKILL_FILE
    if not path.is_file():
        return None
    lines = read_text(path).splitlines()
    frontmatter, body_start = parse_frontmatter(lines)
    return Skill(folder.name, folder, frontmatter or {}, body_start, lines)


def shared_snippets(root: Path) -> dict[str, str]:
    base = skills_root(root) / SHARED_DIR
    if not base.is_dir():
        return {}
    return {p.stem: read_text(p).rstrip("\n") for p in sorted(base.glob("*.md"))}
