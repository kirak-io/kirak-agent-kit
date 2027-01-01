"""
Skill trigger checks: does each prompt load the right kirak-* skill?

    python evals/runner/triggers.py            all cases, once each
    python evals/runner/triggers.py --case 3   one case (0-based index)

Each case runs `claude -p` in a scratch `kirak new` project with the plugin
loaded and only read-only tools, stops after a few turns, and records which
skills the agent invoked. Results go to evals/results/triggers-<timestamp>/.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from run import LIMIT_MARKERS, PLUGIN_DIR, RESULTS, WORK_ROOT, claude_program, summarize_stream  # noqa: E402

KIT_ROOT = Path(__file__).resolve().parents[2]
CASES = KIT_ROOT / "evals" / "triggers" / "triggers.toml"
TOOLS = ["Skill", "Read", "Glob", "Grep"]
MAX_TURNS = "4"
TIMEOUT_S = 300


def scratch_project(root: Path) -> Path:
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    subprocess.run([sys.executable, "-m", "kirak", "new", "--here", "--database", "postgres", "app"],
                   cwd=root, check=True, capture_output=True)
    return root


def run_case(prompt: str, project: Path, transcript: Path) -> dict:
    cmd = [claude_program(), "-p", prompt, "--output-format", "stream-json", "--verbose", "--max-turns", MAX_TURNS,
           "--setting-sources", "project,local", "--strict-mcp-config", "--no-session-persistence",
           "--plugin-dir", str(PLUGIN_DIR), "--allowedTools", *TOOLS]
    with open(transcript, "w", encoding="utf-8") as f:
        subprocess.run(cmd, cwd=project, stdout=f, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=TIMEOUT_S)
    return summarize_stream(transcript)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Skill trigger checks.")
    parser.add_argument("--case", type=int, action="append", default=None)
    args = parser.parse_args(argv)
    with open(CASES, "rb") as f:
        cases = tomllib.load(f)["case"]
    chosen = [(i, c) for i, c in enumerate(cases) if args.case is None or i in args.case]
    out = RESULTS / f"triggers-{datetime.now():%Y%m%d-%H%M%S}"
    out.mkdir(parents=True)
    project = scratch_project(WORK_ROOT / out.name / "app")
    rows = []
    for index, case in chosen:
        info = run_case(case["prompt"], project, out / f"case-{index}.jsonl")
        if any(marker in info.get("final", "") for marker in LIMIT_MARKERS):
            print("Stopping: usage limit.")
            break
        loaded = sorted({s.split(":")[-1] for s in info["skills"] if s})
        kirak_loaded = [s for s in loaded if s.startswith("kirak-")]
        expected = case["expect"]
        passed = (not kirak_loaded) if expected == "none" else (expected in kirak_loaded)
        rows.append({"case": index, "prompt": case["prompt"], "expect": expected, "loaded": loaded,
                     "passed": passed, "cost_usd": info.get("cost_usd")})
        print(f"[{'PASS' if passed else 'FAIL'}] {index}: expect {expected}, loaded {loaded or '-'}", flush=True)
    (out / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    lines = ["# Skill trigger results", "", "| # | Expect | Loaded | Pass | Prompt |", "|---|---|---|---|---|"]
    lines += [f"| {r['case']} | {r['expect']} | {', '.join(r['loaded']) or '-'} | {'yes' if r['passed'] else 'NO'} | "
              f"{r['prompt']} |" for r in rows]
    passed = sum(r["passed"] for r in rows)
    lines += ["", f"{passed}/{len(rows)} passed. Cost USD: {sum(r['cost_usd'] or 0 for r in rows):.2f}"]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{passed}/{len(rows)} passed: {out}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
