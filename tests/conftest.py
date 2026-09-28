import sys
import textwrap
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

KIT_TOML = """\
[plugin]
name = "kirak"
version = "9.9.9"
description = "Test plugin."
min_kirak = "1.2.3"
homepage = "https://example.test"
repository = "https://example.test/repo"
license = "Apache-2.0"
keywords = ["kirak"]

[plugin.author]
name = "Tester"
url = "https://example.test"

[marketplace]
name = "kirak"
owner = "Tester"
description = "Test marketplace."
"""

GOOD_SKILL = """\
---
name: kirak-example
description: Use when testing the kit. Shows the expected skill shape.
---

# Example

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

Run `kirak validate --json` after every edit. Needs Kirak {{min_kirak}}.

## Verify

`kirak validate --json` reports no errors.
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text), encoding="utf-8", newline="\n")


@pytest.fixture
def kit(tmp_path: Path) -> Path:
    """A minimal kit source tree with one valid skill."""
    write(tmp_path / "src" / "kit.toml", KIT_TOML)
    write(tmp_path / "src" / "skills" / "_shared" / "run-kirak.md", "## Running Kirak\n\nNeeds Kirak {{min_kirak}}.\n")
    write(tmp_path / "src" / "skills" / "_shared" / "kirak-first.md", "## Kirak first\n\nNever write raw SQL (`execute_query`).\n")
    write(tmp_path / "src" / "skills" / "kirak-example" / "SKILL.md", GOOD_SKILL)
    return tmp_path
