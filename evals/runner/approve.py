"""
approve.py WORK_ROOT  -- PreToolUse hook of the eval runs, the same for both arms.

Where Claude Code runs commands in PowerShell, its allow-list refuses the
spelling `.venv\\Scripts\\kirak.exe`, and headless mode cannot ask. This hook
approves a PowerShell command that only starts the scenario project's own kirak
or python, by its relative or full path. It prints nothing for any other command, so the normal permission
checks decide.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CALL_RE = re.compile(r"^(?:&\s*)?(?:'([^'\"]+)'|\"([^'\"]+)\")(?=\s|$)|^&\s*")
PROGRAM_RE = re.compile(r"^(?:\.[\\/])?\.venv[\\/](?:Scripts|bin)[\\/](?:kirak|python)(?:\.exe)?(?=\s|$)(.*)$", re.I)
STDERR_REDIRECT_RE = re.compile(r"\s+2>(?:&1|\$null)$")
# PowerShell can run code inside these, even in an argument.
UNSAFE_RE = re.compile(r"[$(){}|&<>`@\r\n]")
NEVER_RE = re.compile(r"\b(deploy|login|logout|push)\b", re.I)


def plain(part: str, project: Path) -> str:
    """The command without PowerShell's call operator, quotes around the program, or the project's own path."""
    part = CALL_RE.sub(lambda m: m.group(1) or m.group(2) or "", part.strip(), count=1)
    prefix = f"{project}\\".replace("/", "\\").lower()
    if part[:len(prefix)].replace("/", "\\").lower() == prefix:
        return part[len(prefix):]
    return part


def approved(command: str, cwd: str, work_root: Path) -> bool:
    if work_root.resolve() not in Path(cwd).resolve().parents:
        return False
    for part in command.strip().rstrip(";").split(";"):
        match = PROGRAM_RE.match(STDERR_REDIRECT_RE.sub("", plain(part, Path(cwd))))
        if match is None or UNSAFE_RE.search(match.group(1)) or NEVER_RE.search(match.group(1)):
            return False
    return True


def main(argv: list[str]) -> int:
    event = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    command = (event.get("tool_input") or {}).get("command", "")
    if event.get("tool_name") == "PowerShell" and approved(command, event.get("cwd", ""), Path(argv[1])):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "allow",
            "permissionDecisionReason": "the scenario project's own kirak or python"}}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
