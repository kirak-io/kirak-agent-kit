"""
Run eval scenarios with and without the Kirak plugin.

    python evals/runner/run.py --scenario 01-blog --arm without --arm with
    python evals/runner/run.py --tag baseline --arm without --runs 1

Each run: a fresh `kirak new` project in ~/.kirak-evals/ (own venv from the
wheel cache, own PostgreSQL database), then `claude -p` with the scenario prompt -- with the
plugin (`--plugin-dir plugins/kirak`) or without -- then the checks in
checks.py. Results go to evals/results/<timestamp>/ as results.json and
summary.md.

Runs are NOT sandboxed: the agent runs as you, confined only by the tool
allow-list below and its working directory. Run only scenarios from this repo.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import checks  # noqa: E402
import fixture  # noqa: E402

KIT_ROOT = fixture.KIT_ROOT
SCENARIOS = KIT_ROOT / "evals" / "scenarios"
RESULTS = KIT_ROOT / "evals" / "results"
# Workspaces live outside every repository, so no parent CLAUDE.md or AGENTS.md
# (such as this kit's own) leaks into either arm.
WORK_ROOT = Path(os.environ.get("KIRAK_EVAL_WORKDIR", Path.home() / ".kirak-evals"))
APPROVE = Path(__file__).resolve().parent / "approve.py"
PLUGIN_DIR = KIT_ROOT / "plugins" / "kirak"
ARMS = ("without", "with", "docs-index")
LIMIT_MARKERS = ("hit your session limit", "usage limit", "rate limit", "Failed to authenticate")

# Smart App Control on Windows blocks some of the unsigned programs pip creates.
BLOCKED_MARKER = "Application Control policy has blocked"

DOCS_INDEX_SECTION = """
## Kirak Docs Index (ask `kirak` CLI or read these topics before guessing)
- Models & Access: `kirak schema --print model` (`indexes` required, `tenant` key, `renamed_from`, `access.fields.<f>.write_error`)
- Migrations: `kirak db makemigrations --dry-run|--check|--empty|--merge`, `kirak db migrate`, `kirak db status --deployed`
- Modules & Providers: `kirak modules [NAME] --json`, `kirak providers MODULE [TYPE] --json`, `kirak catalog --json` (`project.required_extras`)
- Integrations: `integrations` module (no `default_provider`, `profile` infers `type`), `kirak integrations list|check --json`
- AI Agents & MCP: `kirak schema --print agent|mcp`, `tools` map (`operation`, `fixed`, `params`, `requires_confirmation`), `kirak mcp inspect`
- Custom Logic & Auth: `src/` (`src.register`), async/sync `before_*` hooks reject, `@kirak.transaction()`, `kirak.on_commit()`, `kirak.auth.issue_code`/`consume_code`
- Deploy: `kirak login --no-wait|--wait`, `kirak deploy --options|--no-input --no-wait`, `kirak logs --deploy ID`, `kirak env push`, `kirak upgrade check`
"""


# What the agent may do. Everything else is denied (headless mode never prompts).
ALLOWED_TOOLS = [
    "Read", "Write", "Edit", "MultiEdit", "Glob", "Grep", "Skill", "TodoWrite",
    # Same allow-list for both arms. Both spellings of the venv path (with and without ./),
    # since agents use either; a mismatch silently denies every kirak command in headless mode.
    "Bash(.venv/Scripts/kirak.exe:*)", "Bash(.venv\\Scripts\\kirak.exe:*)", "Bash(.venv/bin/kirak:*)",
    "Bash(./.venv/Scripts/kirak.exe:*)", "Bash(.\\.venv\\Scripts\\kirak.exe:*)", "Bash(./.venv/bin/kirak:*)",
    "Bash(.venv/Scripts/python.exe:*)", "Bash(.venv\\Scripts\\python.exe:*)", "Bash(.venv/bin/python:*)",
    "Bash(./.venv/Scripts/python.exe:*)", "Bash(.\\.venv\\Scripts\\python.exe:*)", "Bash(./.venv/bin/python:*)",
    "Bash(kirak:*)", "Bash(python -m kirak:*)", "Bash(uv run kirak:*)",
    "Bash(ls:*)", "Bash(cat:*)", "Bash(pwd)", "Bash(find:*)", "Bash(head:*)", "Bash(grep:*)",
]
DEV_MCP_TOOLS = "mcp__kirak-dev"  # every tool of the plugin's server, which is read-only


def load_scenario(folder: Path) -> dict:
    with open(folder / "scenario.toml", "rb") as f:
        data = tomllib.load(f)
    data["folder"] = folder
    for spec in data.get("assert", []):
        spec["folder"] = folder
    return data


def select(ids: list[str], tags: list[str]) -> list[dict]:
    scenarios = [load_scenario(p) for p in sorted(SCENARIOS.iterdir()) if (p / "scenario.toml").is_file()]
    if ids:
        scenarios = [s for s in scenarios if s["id"] in ids or s["folder"].name in ids]
    if tags:
        scenarios = [s for s in scenarios if set(tags) & set(s.get("tags", []))]
    return [s for s in scenarios if not s.get("manual")]


def claude_program() -> str:
    """The Claude Code program itself.

    npm on Windows installs claude.cmd, which cuts a prompt at its first line break.
    """
    found = shutil.which("claude")
    if found is None:
        raise SystemExit("Claude Code is not on PATH.")
    if Path(found).suffix.lower() not in (".cmd", ".bat"):
        return found
    program = Path(found).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
    if not program.is_file():
        raise SystemExit(f"{found} is a script, and there is no {program}. Put the folder of claude.exe on PATH.")
    return str(program)


def approval_settings() -> str:
    hook = {"type": "command", "command": sys.executable, "args": ["-I", str(APPROVE), str(WORK_ROOT)]}
    return json.dumps({"hooks": {"PreToolUse": [{"matcher": "PowerShell", "hooks": [hook]}]}})


def plugin_mcp_config() -> str:
    """The plugin's own MCP servers, for --mcp-config.

    --strict-mcp-config keeps your own servers out of a run, and the plugin's with them.
    """
    config = (PLUGIN_DIR / ".mcp.json").read_text(encoding="utf-8")
    plugin_dir = json.dumps(str(PLUGIN_DIR))[1:-1]  # escaped for use inside a JSON string
    return config.replace("${CLAUDE_PLUGIN_ROOT}", plugin_dir)


def claude_command(scenario: dict, arm: str, model: str | None) -> list[str]:
    cmd = [claude_program(), "-p", scenario["prompt"], "--output-format", "stream-json", "--verbose",
           "--max-turns", str(scenario.get("max_turns", 60)),
           "--setting-sources", "project,local", "--strict-mcp-config", "--no-session-persistence",
           "--settings", approval_settings(), "--allowedTools", *ALLOWED_TOOLS]
    if arm == "with":
        cmd += [DEV_MCP_TOOLS, "--mcp-config", plugin_mcp_config(), "--plugin-dir", str(PLUGIN_DIR)]
    if model:
        cmd += ["--model", model]
    return cmd


def summarize_stream(path: Path) -> dict:
    """Cost, turns, skills used and the final text from the stream-json transcript."""
    info = {"cost_usd": None, "turns": None, "skills": [], "tool_calls": 0, "mcp_servers": {}, "mcp_calls": 0,
            "final": "", "is_error": None, "blocked": False}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            info["mcp_servers"] = {s.get("name"): s.get("status") for s in event.get("mcp_servers", [])}
        if event.get("type") == "user" and BLOCKED_MARKER in line:
            info["blocked"] = True
        if event.get("type") == "assistant":
            for block in event.get("message", {}).get("content", []):
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    info["tool_calls"] += 1
                    if str(block.get("name", "")).startswith("mcp__"):
                        info["mcp_calls"] += 1
                    if block.get("name") == "Skill":
                        info["skills"].append(str(block.get("input", {}).get("skill", "")))
        if event.get("type") == "result":
            info.update(cost_usd=event.get("total_cost_usd"), turns=event.get("num_turns"),
                        final=str(event.get("result", ""))[-1500:], is_error=event.get("is_error"),
                        subtype=event.get("subtype"))
    return info


def agent_failed(record: dict, returncode: int) -> bool:
    """The agent could not work at all. Running out of turns is a result, not a failure."""
    if record.get("subtype") == "error_max_turns":
        record["hit_max_turns"] = True
        return False
    return bool(record.get("is_error")) or returncode != 0 or record.get("turns") is None


def stop_leftovers(project: Path) -> None:
    """Stop the programs of the project's own environment that the agent left running, such as its server."""
    venv = str(project / ".venv")
    if os.name == "nt":
        script = ("Get-CimInstance Win32_Process | Where-Object { @($_.ExecutablePath, $_.CommandLine) | Where-Object"
                  " { \"$_\".TrimStart('\"').StartsWith($env:EVAL_VENV, 'OrdinalIgnoreCase') } }"
                  " | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")
        command = ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]
    elif shutil.which("pkill") is None:
        return
    else:
        command = ["pkill", "-f", f"^{re.escape(venv)}/"]
    subprocess.run(command, env={**os.environ, "EVAL_VENV": venv + os.sep}, stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=60)


def run_agent(command: list[str], project: Path, run_dir: Path, timeout_s: float) -> tuple[int, str]:
    """Output goes to files: a program the agent leaves running would keep a pipe open, and the
    runner would wait for it until the time limit."""
    errors = run_dir / "stderr.txt"
    with open(run_dir / "transcript.jsonl", "w", encoding="utf-8") as out, open(errors, "w", encoding="utf-8") as err:
        proc = subprocess.run(command, cwd=project, stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=timeout_s)
    return proc.returncode, errors.read_text(encoding="utf-8", errors="replace")


def run_once(scenario: dict, arm: str, index: int, out: Path, model: str | None, agent: bool = True) -> dict:
    run_dir = out / scenario["id"] / f"{arm}-{index}"
    run_dir.mkdir(parents=True, exist_ok=True)
    project = WORK_ROOT / out.name / scenario["id"] / f"{arm}-{index}" / "app"
    db_name = f"eval_{scenario['id'].replace('-', '_')}_{arm}_{index}_{int(time.time())}"
    record: dict = {"scenario": scenario["id"], "arm": arm, "run": index, "project": str(project)}
    started = time.time()
    try:
        patch, setup = (json.loads(scenario.get(key, "null")) for key in ("manifest_patch", "manifest_setup"))
        fixture.make_project(project, db_name, scenario["folder"] / "files", scenario.get("init_db", True), patch, setup)
        if arm == "docs-index":
            agents_md = project / "AGENTS.md"
            agents_md.write_text(agents_md.read_text(encoding="utf-8") + "\n" + DOCS_INDEX_SECTION.strip() + "\n", encoding="utf-8")
        before = checks.kirak_package_hash(project)
        if agent:
            try:
                code, errors = run_agent(claude_command(scenario, arm, model), project, run_dir,
                                         60 * scenario.get("timeout_minutes", 25))
            finally:
                stop_leftovers(project)
            record["claude_exit"] = code
            record["claude_stderr"] = errors[-1000:]
            record.update(summarize_stream(run_dir / "transcript.jsonl"))
            if agent_failed(record, code):
                message = f"{record.get('final', '')} {errors}"
                record["error"] = f"agent failed: {message.strip()[:300]}"
                record["score"] = None
                record["stopped"] = any(marker in message for marker in LIMIT_MARKERS)
            elif record["blocked"]:
                record["error"] = "Windows blocked a program of the project (Smart App Control), so the run does not count"
                record["score"] = None
        if record.get("score", 0) is not None:
            results = checks.common_checks(project, before) + checks.scenario_checks(project, scenario.get("assert", []))
            record["checks"] = [asdict(r) for r in results]
            record["score"] = round(sum(r.passed for r in results) / len(results), 3)
    except fixture.FixtureError as exc:
        record["error"] = f"fixture: {str(exc)[-2000:]}"
        record["score"] = None
    except subprocess.TimeoutExpired:
        record["error"] = "agent timed out"
        record["score"] = 0.0
    finally:
        fixture.drop_database(db_name)
    record["minutes"] = round((time.time() - started) / 60, 1)
    return record


def write_summary(out: Path, records: list[dict], model: str | None) -> None:
    lines = [f"# Eval results {out.name}", "", f"Model: {model or 'default'}", "",
             "| Scenario | Arm | Score | Failed checks | Skills | MCP servers | Tool calls | MCP calls | Cost USD | Min |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in records:
        failed = ", ".join(c["name"] for c in r.get("checks", []) if not c["passed"]) or ("ERROR" if r.get("error") else "-")
        if r.get("hit_max_turns"):
            failed += " [ran out of turns]"
        skills = ", ".join(sorted(set(r.get("skills", [])))) or "-"
        servers = ", ".join(f"{name} ({status})" for name, status in r.get("mcp_servers", {}).items()) or "-"
        cost = f"{r['cost_usd']:.2f}" if isinstance(r.get("cost_usd"), (int, float)) else "-"
        score = "ERR" if r["score"] is None else f"{r['score']:.2f}"
        lines.append(f"| {r['scenario']} | {r['arm']} | {score} | {failed} | {skills} | {servers} | "
                     f"{r.get('tool_calls', '-')} | {r.get('mcp_calls', '-')} | {cost} | {r['minutes']} |")
    by_arm: dict[str, list[float]] = {}
    for r in records:
        if r["score"] is not None:
            by_arm.setdefault(r["arm"], []).append(r["score"])
    errors = sum(1 for r in records if r["score"] is None)
    lines += ["", "Mean score (runs that finished): "
              + (", ".join(f"{arm} {sum(v) / len(v):.2f} ({len(v)} runs)" for arm, v in by_arm.items()) or "none")
              + (f"; {errors} run(s) errored and are excluded" if errors else "")]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


COMMON_CHECKS = 5  # checks.common_checks() results come first in each record


def rescore(result_dirs: list[Path], out: Path, model: str | None) -> int:
    """Re-apply the current scenario asserts to finished runs (their project folders are kept).

    Common checks and app tests need the run's database, which is gone, so their stored
    results are reused.
    """
    scenarios = {s["id"]: s for s in select([], [])}
    records = []
    for folder in result_dirs:
        for record in json.loads((folder / "results.json").read_text(encoding="utf-8")):
            project = Path(record["project"])
            scenario = scenarios.get(record["scenario"])
            if any(marker in (record.get("final") or "") for marker in LIMIT_MARKERS):
                record.update(score=None, error="agent failed: usage limit (recorded before the runner flagged it)")
            if record.get("score") is None or scenario is None or not project.is_dir():
                records.append(record)
                continue
            common = record["checks"][:COMMON_CHECKS]
            # File-only common checks can be recomputed; the rest needed the run's database.
            static = {"no_secret_in_kirak_json": checks.check_no_secret_in_manifest,
                      "kirak_first_scan": checks.check_scan}
            common = [asdict(static[c["name"]](project)) if c["name"] in static else c for c in common]
            stored = [c for c in record["checks"] if c["name"].startswith(checks.APP_TEST_PREFIX)]
            asserts = [spec for spec in scenario.get("assert", []) if spec["kind"] != "app_tests"]
            fresh = [asdict(r) for r in checks.scenario_checks(project, asserts)]
            record["checks"] = common + fresh + stored
            record["score"] = round(sum(c["passed"] for c in record["checks"]) / len(record["checks"]), 3)
            records.append(record)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    write_summary(out, records, model)
    print(f"Rescored {len(records)} runs: {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Kirak agent-kit eval scenarios.")
    parser.add_argument("--scenario", action="append", default=[], help="scenario id (repeatable)")
    parser.add_argument("--tag", action="append", default=[], help="only scenarios with this tag")
    parser.add_argument("--arm", action="append", choices=ARMS, help="with and/or without the plugin")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--model", default=None, help="model for the agent (default: Claude Code's)")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--no-agent", action="store_true", help="build fixtures and run the checks only (tests the harness)")
    parser.add_argument("--rescore", type=Path, nargs="+", default=None,
                        help="results folders to re-check with the current scenario asserts (no agent runs)")
    args = parser.parse_args(argv)

    if args.rescore:
        target = args.out or RESULTS / f"rescore-{datetime.now():%Y%m%d-%H%M%S}"
        return rescore(args.rescore, target, args.model)

    scenarios = select(args.scenario, args.tag)
    if not scenarios:
        print("No scenarios selected.", file=sys.stderr)
        return 2
    arms = args.arm or list(ARMS)
    out = args.out or RESULTS / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for scenario in scenarios:
        for arm in arms:
            for index in range(1, args.runs + 1):
                print(f"[{datetime.now():%H:%M:%S}] {scenario['id']} {arm} #{index} ...", flush=True)
                record = run_once(scenario, arm, index, out, args.model, agent=not args.no_agent)
                records.append(record)
                score = "ERR" if record["score"] is None else f"{record['score']:.2f}"
                print(f"    score {score} in {record['minutes']} min"
                      + (f" ERROR {record['error'][:200]}" if record.get("error") else ""), flush=True)
                (out / "results.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
                write_summary(out, records, args.model)
                if record.get("stopped"):
                    print("Stopping: the agent cannot run (usage limit or login). Re-run the rest later.", flush=True)
                    print(f"Results: {out}")
                    return 1
    print(f"Results: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
