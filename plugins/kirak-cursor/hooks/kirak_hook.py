"""
kirak_hook.py TOOL EVENT PROJECT_ROOT  -- the kit's hook logic.

Run by kirak-hook.sh with the project's own Python, so `python -m kirak` is the
project's Kirak. Reads the coding tool's event JSON on stdin, decides, and
writes the tool's reply on stdout. Never fails the tool: any problem ends in
silence (exit 0, no output).

Events (tool-neutral names; each tool maps its own):
    post-edit      H1 validate after a Kirak file edit, H2 migration reminder,
                   H6 Kirak-first scan of edited Python
    session-start  H3 short project context and the guardrails
    pre-bash       H4 ask before destructive kirak commands,
                   H5 allow read-only kirak commands (opt-in)

Python 3.9+, standard library only.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kirak_scan  # noqa: E402

VALIDATE_TIMEOUT_S = 20
DRY_RUN_TIMEOUT_S = 30
INFO_TIMEOUT_S = 20
MAX_PROBLEMS = 20
MAX_TEXT = 2000
LOCAL_HOSTS = {"", "localhost", "127.0.0.1", "::1", "0.0.0.0", "host.docker.internal"}
# H5 is opt-in: Claude Code passes plugin options as CLAUDE_PLUGIN_OPTION_<KEY>.
AUTO_ALLOW_ENV = ("CLAUDE_PLUGIN_OPTION_AUTO_ALLOW_READONLY", "KIRAK_HOOK_AUTO_ALLOW_READONLY")
TRUE_VALUES = {"1", "true", "yes", "on"}

KIRAK_JSON_RE = re.compile(
    r"^(kirak(\.local)?\.json|models\.json|models/.+\.json|agents/[^/]+\.json|mcp/[^/]+\.json|integrations/[^/]+\.json)$"
)
SKIP_PY_PARTS = kirak_scan.SKIP_DIRS

GUARDRAILS = """Kirak first: build with kirak.json, models and access rules, modules and providers, hooks,
then custom routes; plain Python last. Data only through the kirak facade (kirak.fetch/create/...) and
kirak.graphql() -- never an own database connection or raw SQL. Own routes run as their caller; jobs
as guest unless the task sets run_as. Never use as_system() to fix a permission error: fix the model's
access rules. Check providers (kirak providers MODULE --json) before writing
integration code; none fits -> write a Kirak provider. Settings in kirak.json (custom: for app settings),
only secrets in .env. Every model gets an access block; validate with kirak validate --strict --code --json.
Never change the installed Kirak. Use the kirak-* skills."""

# ----- running kirak -----------------------------------------------------------------


def kirak(root: Path, args: List[str], timeout: int) -> Optional[dict]:
    """The project's kirak with --json; None when it cannot answer."""
    try:
        proc = subprocess.run([sys.executable, "-m", "kirak", *args, "--json"], cwd=str(root),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def summarize_problems(problems: List[dict], severity: str) -> Tuple[int, str]:
    chosen = [p for p in problems if p.get("severity", "error") == severity]
    lines = []
    for p in chosen[:MAX_PROBLEMS]:
        where = p.get("file") or ""
        if p.get("path"):
            where = f"{where} {p['path']}".strip()
        lines.append(f"- {p.get('code')}: {p.get('message', '')}" + (f" ({where})" if where else ""))
    if len(chosen) > MAX_PROBLEMS:
        lines.append(f"- ... {len(chosen) - MAX_PROBLEMS} more: run kirak validate --strict --json")
    return len(chosen), "\n".join(lines)


def cap(text: str) -> str:
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 20] + "\n... (truncated)"


# ----- paths -------------------------------------------------------------------------


def project_relative(raw: str, root: Path, cwd: Optional[str]) -> Optional[str]:
    """The edited file's path relative to the project root, or None.

    The tool's absolute path is not trusted (Claude Code reported \\tmp\\claude\\...
    for a real C:\\Users\\... path, docs/tool-matrix.md), so fall back to matching
    the part after the project folder's name.
    """
    if not raw:
        return None
    text = raw.replace("\\", "/")
    looks_absolute = text.startswith("/") or re.match(r"^[A-Za-z]:/", text) is not None
    candidates = [Path(text)] if looks_absolute else [Path(cwd or root) / text]
    for candidate in candidates:
        try:
            return candidate.resolve().relative_to(root.resolve()).as_posix()
        except (ValueError, OSError):
            continue
    marker = f"/{root.name}/"
    if marker in text:
        return text.rsplit(marker, 1)[1]
    if not looks_absolute:
        return text[2:] if text.startswith("./") else text
    return None


# ----- H1 / H2 / H6: after an edit -----------------------------------------------------


def state_file(root: Path) -> Path:
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.environ.get("PLUGIN_DATA") or tempfile.gettempdir()
    key = hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:16]
    return Path(base) / f"kirak-hook-{key}.json"


def migration_reminder(root: Path) -> Optional[str]:
    """H2: remind once per distinct pending SQL, not after every edit."""
    preview = kirak(root, ["db", "makemigrations", "--dry-run"], DRY_RUN_TIMEOUT_S)
    data = (preview or {}).get("data") or {}
    if not data.get("changes"):
        return None
    digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    path = state_file(root)
    try:
        seen = json.loads(path.read_text(encoding="utf-8")).get("dry_run")
    except (OSError, json.JSONDecodeError):
        seen = None
    if seen == digest:
        return None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"dry_run": digest}), encoding="utf-8")
    except OSError:
        pass
    notes = "; ".join((data.get("notes") or [])[:8])
    return ("Kirak: the models now differ from the last migration" + (f" ({notes})" if notes else "")
            + ". Review `kirak db makemigrations --dry-run --json`, then `kirak db makemigrations <name>` "
              "and `kirak db migrate` (local database only; ask before anything destructive).")


def after_edit(root: Path, rel_paths: List[str]) -> Tuple[Optional[str], Optional[str]]:
    """Returns (blocking_feedback, context) for the edited files."""
    kirak_files = [p for p in rel_paths if KIRAK_JSON_RE.match(p)]
    py_files = [p for p in rel_paths if p.endswith(".py") and not (SKIP_PY_PARTS & set(p.split("/")[:-1]))]
    block = None
    context: List[str] = []
    if kirak_files:
        result = kirak(root, ["validate", "--strict"], VALIDATE_TIMEOUT_S)
        if result is not None:
            problems = result.get("problems") or []
            errors, error_text = summarize_problems(problems, "error")
            # Warnings not about the edited files (e.g. unset env vars) would repeat on every edit.
            edited = [p for p in problems if p.get("file") in kirak_files]
            warnings, warning_text = summarize_problems(edited, "warning")
            if errors:
                block = (f"Kirak validate found {errors} error(s) after editing {', '.join(kirak_files)}. "
                         f"Fix them before continuing:\n{error_text}")
            elif warnings:
                context.append(f"Kirak validate: {warnings} warning(s):\n{warning_text}")
            # Models and kirak.json both change the schema: enabling a module adds its tables.
            if not errors:
                reminder = migration_reminder(root)
                if reminder:
                    context.append(reminder)
    findings = []
    for rel in py_files:
        path = root / rel
        if path.is_file():
            findings.extend(kirak_scan.scan_file(path, root))
    if findings:
        lines = [f"- {f.file}:{f.line} [{f.rule}] {f.message}" for f in findings[:MAX_PROBLEMS]]
        context.append("Kirak-first check of the edited Python:\n" + "\n".join(lines))
    return (cap(block) if block else None), (cap("\n\n".join(context)) if context else None)


# ----- H3: session start ---------------------------------------------------------------


def has_dev_mcp() -> bool:
    """Whether version 2 of the mcp package is installed, without the slow import."""
    spec = importlib.util.find_spec("mcp")
    folders = (spec.submodule_search_locations if spec else None) or []
    return any((Path(folder) / "server" / "mcpserver").is_dir() for folder in folders)


def version_and_stale_schemas(root: Path) -> Tuple[Optional[str], List[str]]:
    """Ask the installed Kirak directly: starting its CLI takes over a second, and a coding
    tool may send the first message before a slow hook has answered."""
    try:
        version = importlib.import_module("kirak").__version__
        stale = importlib.import_module("kirak.schemas").stale_exports(root, version)
        return version, [path.relative_to(root).as_posix() for path in stale]
    except Exception:  # not installed, or a version without this function
        info = kirak(root, ["info"], INFO_TIMEOUT_S) or {}
        schemas = (info.get("data") or {}).get("schemas") or {}
        return info.get("kirak_version"), schemas.get("stale") or []


def session_context(root: Path) -> str:
    version, stale = version_and_stale_schemas(root)
    parts = [f"This is a Kirak project (Kirak {version or 'unknown'}, root {root.name}/). Read AGENTS.md and KIRAK.md."]
    if stale:
        parts.append(f"The schemas in .kirak/ are from another Kirak version ({', '.join(stale)}): run `kirak schema`.")
    if version is None:
        parts.append("`kirak info --json` did not answer; check the project's environment.")
    # The coding tool only reports a closed connection, not the reason.
    if not has_dev_mcp():
        parts.append("The optional kirak-dev MCP server cannot start: the project's environment lacks "
                     '"kirak[dev-mcp]". Use the kirak CLI with --json instead; if the developer asks '
                     "about the server, tell them to install that extra.")
    parts.append(GUARDRAILS)
    return cap("\n".join(parts))


# ----- H4 / H5: before a shell command --------------------------------------------------

# Parentheses and braces too: PowerShell can run code inside them, even in an argument.
SHELL_META_RE = re.compile(r"[;&|<>`(){}\n\r]")
READ_ONLY_FLAGS = {
    "--json", "--strict", "--code", "--dry-run", "--check", "--file", "--override", "--extras",
    "--dir", "-d", "--env-names-file", "--print", "--options", "--deployed", "--instance",
    "--deploy", "--app", "--lines", "-n", "--kind", "-k",
}


def kirak_args(command: str) -> Optional[List[str]]:
    """The arguments after `kirak` for a single, plain kirak invocation; None otherwise."""
    if SHELL_META_RE.search(command):
        return None
    try:
        tokens = shlex.split(command.replace("\\", "/"))
    except ValueError:
        return None
    if not tokens:
        return None
    first = tokens[0].lower()
    if first.endswith(("/kirak", "/kirak.exe", "kirak.exe")) or first == "kirak":
        return tokens[1:]
    if tuple(tokens[:3]) == ("uv", "run", "kirak"):
        return tokens[3:]
    if first.endswith(("python", "python.exe", "python3")) and tokens[1:3] == ["-m", "kirak"]:
        return tokens[3:]
    return None


def is_read_only(args: List[str]) -> bool:
    if args in (["--version"], ["-V"]):
        return True
    words = [a for a in args if not a.startswith("-")]
    flags = [a.split("=", 1)[0] for a in args if a.startswith("-")]
    if any(f not in READ_ONLY_FLAGS for f in flags):
        return False
    if not words:
        return False
    head = words[0]
    if head in ("info", "modules", "providers", "catalog", "validate"):
        return True
    if head == "env":
        return words == ["env"]
    if head == "schema":
        return "--print" in flags
    if head == "deploy":
        return words == ["deploy"] and "--options" in flags
    if head == "logs":
        return words == ["logs"]
    if head == "integrations":
        return words == ["integrations", "list"]
    if head == "mcp":
        return len(words) >= 2 and words[1] == "inspect"
    if head == "upgrade":
        return words == ["upgrade", "check"]
    if head == "db" and len(words) > 1:
        if words[1] == "status":
            return True
        if words[1] == "makemigrations":
            return "--dry-run" in flags or "--check" in flags
    return False


def database_is_local(root: Path) -> bool:
    host = ""
    for name in ("kirak.json", "kirak.local.json"):
        try:
            data = json.loads((root / name).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        host = str((data.get("database") or {}).get("host", host) or host)
    return host.strip().lower() in LOCAL_HOSTS


DESTRUCTIVE_RE = re.compile(r"\bkirak(\.exe)?\b.*\bdb\s+(reset|migrate)\b")
DEPLOY_RE = re.compile(r"\bkirak(\.exe)?\b.*\bdeploy\b")
ENV_PUSH_RE = re.compile(r"\bkirak(\.exe)?\b.*\benv\s+push\b")
UPGRADE_APPLY_RE = re.compile(r"\bkirak(\.exe)?\b.*\bupgrade\b.*--apply\b")


def before_command(root: Path, command: str) -> Tuple[Optional[str], str]:
    """Returns (decision, reason): decision is 'ask', 'allow' or None (no opinion)."""
    normalized = command.replace("\\", "/")
    match = DESTRUCTIVE_RE.search(normalized)
    if match:
        verb = match.group(2)
        if verb == "reset":
            return "ask", "kirak db reset drops every table. Only on a local database, and only when the developer asked for it."
        if not database_is_local(root):
            return "ask", f"kirak db {verb} would change a database that is not local ({'kirak.json'} database.host). Confirm with the developer first."
        return None, ""
    if ENV_PUSH_RE.search(normalized):
        return "ask", "kirak env push uploads secrets from .env to Kirak Studio. Confirm with the developer first."
    if UPGRADE_APPLY_RE.search(normalized):
        return "ask", "kirak upgrade --apply modifies project files. Confirm with the developer first."
    args = kirak_args(command)
    if DEPLOY_RE.search(normalized):
        if args is not None and is_read_only(args):
            pass  # `kirak deploy --options` is read-only
        elif "--allow-data-loss" in normalized:
            return "ask", "kirak deploy --allow-data-loss permanently drops tables or columns in the live database. Confirm the exact drops with the developer first."
        elif "--discard-studio-changes" in normalized:
            return "ask", "kirak deploy --discard-studio-changes overwrites Studio UI changes. Confirm with the developer first."
        else:
            return "ask", "kirak deploy deploys to a live public endpoint. Confirm with the developer first."
    auto_allow = any(os.environ.get(name, "").strip().lower() in TRUE_VALUES for name in AUTO_ALLOW_ENV)
    if auto_allow and args is not None and is_read_only(args):
        return "allow", "read-only kirak command"
    return None, ""


# ----- tool adapters ---------------------------------------------------------------------
#
# Each tool's hooks config calls this script with the tool's name and a
# tool-neutral event name. Parsing and reply shapes per tool are recorded in
# docs/tool-matrix.md ("verified" for Claude Code; the others from vendor docs
# until their hands-on check).

PATCH_FILE_RE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.M)
EDIT_TOOL_RE = re.compile(r"edit|write|create|patch|replace|insert", re.I)


def tool_input_of(event: dict):
    return (event.get("tool_input") or event.get("toolInput")
            or (event.get("toolCall") or {}).get("args") or {})  # toolCall: Antigravity


def is_edit(event: dict) -> bool:
    """Copilot and Cursor also send reads and searches; an event without a tool name counts as an edit."""
    name = event.get("tool_name") or event.get("toolName") or (event.get("toolCall") or {}).get("name")
    return not name or EDIT_TOOL_RE.search(str(name)) is not None


def edited_paths(event: dict) -> List[str]:
    """Edited file paths from any tool's payload (Write/Edit, apply_patch, Cursor, Antigravity)."""
    tool_input = tool_input_of(event)
    paths = []
    if isinstance(tool_input, dict):
        for key in ("file_path", "path", "target_file", "filePath", "Path"):
            if tool_input.get(key):
                paths.append(str(tool_input[key]))
        for key in ("command", "patch", "input"):
            value = tool_input.get(key)
            if isinstance(value, str) and "*** " in value:
                paths += PATCH_FILE_RE.findall(value)
    elif isinstance(tool_input, str):
        paths += PATCH_FILE_RE.findall(tool_input)
    if event.get("file_path"):
        paths.append(str(event["file_path"]))
    return [p.strip() for p in paths if p and p.strip()]


def command_of(event: dict) -> str:
    tool_input = tool_input_of(event)
    if isinstance(tool_input, dict):
        for key in ("command", "CommandLine", "commandLine", "cmd"):
            if tool_input.get(key):
                value = tool_input[key]
                return " ".join(value) if isinstance(value, list) else str(value)
    return str(event.get("command") or "")


def deny_instead_of_ask(decision: Optional[str], reason: str) -> Tuple[Optional[str], str]:
    """For tools that run the command anyway when the answer is "ask"."""
    if decision != "ask":
        return decision, reason
    return "deny", f"{reason} This tool cannot ask for a confirmation, so the developer has to run the command in a terminal."


def claude_reply(name: str, block: Optional[str], context: Optional[str], decision: Optional[str] = None,
                 reason: str = "") -> Optional[dict]:
    if name == "post-edit":
        if block:
            reply: Dict = {"decision": "block", "reason": block}
            if context:
                reply["hookSpecificOutput"] = {"hookEventName": "PostToolUse", "additionalContext": context}
            return reply
        if context:
            return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}
        return None
    if name == "session-start":
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}
    if name == "pre-bash" and decision:
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                       "permissionDecisionReason": reason}}
    return None


def copilot_reply(name: str, block: Optional[str], context: Optional[str], decision: Optional[str] = None,
                  reason: str = "") -> Optional[dict]:
    """Claude Code's decisions, but Copilot reads the context only at the top level."""
    if name == "pre-bash":
        return claude_reply(name, block, context, decision, reason)
    reply: Dict = {"decision": "block", "reason": block} if block else {}
    if context:
        reply["additionalContext"] = context
    return reply or None


def codex_reply(name: str, block: Optional[str], context: Optional[str], decision: Optional[str] = None,
                reason: str = "") -> Optional[dict]:
    """Claude Code's shape, without "ask"."""
    return claude_reply(name, block, context, *deny_instead_of_ask(decision, reason))


def cursor_reply(name: str, block: Optional[str], context: Optional[str], decision: Optional[str] = None,
                 reason: str = "") -> Optional[dict]:
    """Cursor: postToolUse and sessionStart take additional_context; beforeShellExecution a permission."""
    if name in ("post-edit", "session-start"):
        text = "\n\n".join(t for t in (block, context) if t)
        return {"additional_context": text} if text else None
    if name == "pre-bash" and decision:
        decision, reason = deny_instead_of_ask(decision, reason)
        return {"permission": decision, "user_message": reason, "agent_message": reason}
    return None


def antigravity_reply(name: str, block: Optional[str], context: Optional[str], decision: Optional[str] = None,
                      reason: str = "") -> Optional[dict]:
    """Antigravity: a decision, a message at the start, or a new text for the tool's result."""
    text = "\n\n".join(t for t in (block, context) if t)
    if name == "session-start" and text:
        return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}
    if name == "post-edit" and text:
        return {"overwriteResult": text}
    if name == "pre-bash" and decision:
        # A plain "ask" does not stop the command there.
        return {"decision": "force_ask" if decision == "ask" else decision, "reason": reason}
    return None


REPLIES = {"claude": claude_reply, "codex": codex_reply, "copilot": copilot_reply,
           "cursor": cursor_reply, "antigravity": antigravity_reply}


def handle(tool: str, name: str, root: Path, event: dict) -> Optional[dict]:
    reply = REPLIES.get(tool)
    if reply is None:
        return None
    if name == "post-edit":
        if not is_edit(event):
            return None
        cwd = event.get("cwd") or (event.get("workspacePaths") or [None])[0]
        rel = [r for r in (project_relative(p, root, cwd) for p in edited_paths(event)) if r]
        if not rel:
            return None
        block, context = after_edit(root, rel)
        answer = reply(name, block, context)
        if answer and "overwriteResult" in answer:  # it replaces the tool's own result, so keep that
            answer["overwriteResult"] = f"{event.get('result') or ''}\n\n{answer['overwriteResult']}".strip()
        return answer
    if name == "session-start":
        return reply(name, None, session_context(root))
    if name == "pre-bash":
        decision, reason = before_command(root, command_of(event))
        return reply(name, None, None, decision, reason)
    return None


def main(argv: List[str]) -> int:
    if len(argv) != 4:
        return 0
    tool, name, root = argv[1], argv[2], Path(argv[3])
    try:
        # Bytes, not text: Windows would decode the tool's UTF-8 with the system code page.
        event = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
    except ValueError:
        return 0
    try:
        reply = handle(tool, name, root, event)
    except Exception:  # a hook must never break the coding tool
        return 0
    if reply:
        sys.stdout.write(json.dumps(reply))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
