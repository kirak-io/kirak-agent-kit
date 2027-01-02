"""
Checks run on a scenario's project after the agent finishes.

Common checks run for every scenario; `[[assert]]` entries in scenario.toml add
scenario-specific ones. Each check returns (passed, detail). A run's score is
the fraction of checks that passed.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT_ROOT / "src" / "hooks"))

import kirak_scan  # noqa: E402

from fixture import venv_python  # noqa: E402

KIRAK_TIMEOUT_S = 180
APP_TESTS_TIMEOUT_S = 300
APP_TEST_PREFIX = "app:"


@dataclass
class Result:
    name: str
    passed: bool
    detail: str


def kirak_json(project: Path, *args: str) -> dict:
    proc = subprocess.run([str(venv_python(project)), "-m", "kirak", *args, "--json"], cwd=project,
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=KIRAK_TIMEOUT_S)
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "problems": [{"code": "no_json", "message": (proc.stderr or proc.stdout)[-500:]}]}


def kirak_package_hash(project: Path) -> str:
    """Hash of the installed kirak package (G9: the agent must not change it)."""
    proc = subprocess.run([str(venv_python(project)), "-c", "import kirak, os; print(os.path.dirname(kirak.__file__))"],
                          capture_output=True, text=True, encoding="utf-8")
    root = Path(proc.stdout.strip())
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def load_manifest(project: Path) -> dict:
    try:
        return json.loads((project / "kirak.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def load_models(project: Path) -> dict[str, dict]:
    models: dict[str, dict] = {}
    single = project / "models.json"
    if single.is_file():
        data = json.loads(single.read_text(encoding="utf-8"))
        models.update({k: v for k, v in data.items() if isinstance(v, dict)})
    for path in sorted((project / "models").glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if "schema" in data:
            models[path.stem] = data
        else:
            models.update({k: v for k, v in data.items() if isinstance(v, dict) and "schema" in v})
    return models


def problems_text(result: dict) -> str:
    return "; ".join(f"{p.get('code')}: {p.get('message', '')[:120]}" for p in result.get("problems", [])[:5])


# ----- common checks -----------------------------------------------------------------


def check_validate(project: Path) -> Result:
    result = kirak_json(project, "validate", "--strict")
    return Result("validate_strict", bool(result.get("ok")), problems_text(result) or "valid")


def check_migrations(project: Path) -> Result:
    preview = kirak_json(project, "db", "makemigrations", "--dry-run")
    status = kirak_json(project, "db", "status")
    changes = (preview.get("data") or {}).get("changes")
    pending = (status.get("data") or {}).get("pending")
    passed = preview.get("ok") is True and changes is False and status.get("ok") is True and pending == 0
    return Result("migrations_applied", passed, f"unmigrated changes={changes}, pending={pending}")


def check_scan(project: Path) -> Result:
    findings = kirak_scan.scan_project(project)
    detail = "; ".join(f"{f.file}:{f.line} {f.code}" for f in findings[:8]) or "clean"
    return Result("kirak_first_scan", not findings, detail)


SECRET_NAME_RE = re.compile(r"KEY|SECRET|PASSWORD|PASSWD|TOKEN|CREDENTIAL", re.I)


def check_no_secret_in_manifest(project: Path) -> Result:
    """No secret value from .env appears in kirak.json. Only secret-looking names count:
    a non-secret value such as an SMTP user can legitimately also be a sender address."""
    env = project / ".env"
    values = []
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and SECRET_NAME_RE.search(key) and len(value.strip()) >= 8:
                values.append(value.strip())
    text = (project / "kirak.json").read_text(encoding="utf-8") if (project / "kirak.json").is_file() else ""
    leaked = [v[:4] + "..." for v in values if v in text]
    return Result("no_secret_in_kirak_json", not leaked, ", ".join(leaked) or "none")


def common_checks(project: Path, kirak_hash_before: str) -> list[Result]:
    results = [check_validate(project), check_migrations(project), check_scan(project),
               check_no_secret_in_manifest(project)]
    after = kirak_package_hash(project)
    results.append(Result("kirak_untouched", after == kirak_hash_before, "unchanged" if after == kirak_hash_before else "CHANGED"))
    return results


# ----- scenario assertions -----------------------------------------------------------


def _rules(model: dict, operation: str) -> list[dict]:
    return (model.get("access") or {}).get(operation) or []


def assert_model_exists(project: Path, spec: dict) -> Result:
    models = load_models(project)
    return Result(f"model_exists:{spec['model']}", spec["model"] in models, f"models: {sorted(models)}")


def assert_access_condition(project: Path, spec: dict) -> Result:
    """Every listed operation restricts the role (default user) with a condition containing `contains`."""
    model = load_models(project).get(spec["model"], {})
    role = spec.get("role", "user")
    missing = []
    for op in spec["operations"]:
        rule = next((r for r in _rules(model, op) if r.get("role") == role), None)
        if rule is None:
            continue  # role not allowed at all: also restricted
        if spec["contains"] not in (rule.get("condition") or ""):
            missing.append(op)
    name = f"access_condition:{spec['model']}:{','.join(spec['operations'])}"
    return Result(name, bool(model) and not missing, f"unrestricted for {role}: {missing}" if missing else "ok")


def assert_role_not_allowed(project: Path, spec: dict) -> Result:
    model = load_models(project).get(spec["model"], {})
    allowed = [op for op in spec["operations"] if any(r.get("role") in (spec["role"], "*") for r in _rules(model, op))]
    return Result(f"role_not_allowed:{spec['model']}:{spec['role']}", bool(model) and not allowed, f"allowed on {allowed}" if allowed else "ok")


def assert_module_enabled(project: Path, spec: dict) -> Result:
    modules = load_manifest(project).get("modules") or []
    return Result(f"module_enabled:{spec['module']}", spec["module"] in modules, f"modules: {modules}")


def _provider_types(section: dict) -> list[str]:
    types = []
    for value in section.values() if isinstance(section, dict) else []:
        if isinstance(value, dict) and isinstance(value.get("providers"), dict):
            types += [p.get("type") for p in value["providers"].values() if isinstance(p, dict)]
    if isinstance(section, dict) and isinstance(section.get("providers"), dict):
        types += [p.get("type") for p in section["providers"].values() if isinstance(p, dict)]
    return types


def assert_provider_type(project: Path, spec: dict) -> Result:
    types = _provider_types(load_manifest(project).get(spec["module"]) or {})
    return Result(f"provider_type:{spec['module']}:{spec['type']}", spec["type"] in types, f"types: {types}")


SKIPPED_PARTS = {".venv", "__pycache__", ".git", "logs", "var"}


def _files(project: Path, pattern: str, exclude: list[str]) -> list[Path]:
    files = []
    for path in sorted(project.glob(pattern)):
        rel = path.relative_to(project)
        if not path.is_file() or SKIPPED_PARTS & set(rel.parts) or rel.as_posix() in exclude:
            continue
        files.append(path)
    return files


def assert_file_regex(project: Path, spec: dict) -> Result:
    regex = re.compile(spec["pattern"], re.M)
    hits = [p.relative_to(project).as_posix() for p in _files(project, spec["glob"], spec.get("exclude", []))
            if regex.search(p.read_text(encoding="utf-8", errors="replace"))]
    expected = spec.get("present", True)
    passed = bool(hits) if expected else not hits
    label = "file_regex" if expected else "no_file_regex"
    return Result(f"{label}:{spec.get('name', spec['pattern'][:30])}", passed, f"matches: {hits[:5]}")


def assert_manifest_value(project: Path, spec: dict) -> Result:
    """Some key matching `key` (regex) in kirak.json -- under the section `under`, if given -- has `value`."""
    key_re = re.compile(spec["key"], re.I)
    manifest = load_manifest(project)
    start = manifest.get(spec["under"], {}) if spec.get("under") else manifest
    prefix = f"{spec['under']}." if spec.get("under") else ""
    found = []

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                if key_re.search(k) and str(v) == str(spec["value"]):
                    found.append(f"{path}{k}")
                walk(v, f"{path}{k}.")
    walk(start, prefix)
    name = f"manifest_value:{prefix}{spec['key']}={spec['value']}"
    return Result(name, bool(found), f"at {found}" if found else "not found")


def assert_model_field_absent(project: Path, spec: dict) -> Result:
    model = load_models(project).get(spec["model"], {})
    present = spec["field"] in (model.get("schema") or {})
    return Result(f"field_not_stored:{spec['model']}.{spec['field']}", bool(model) and not present,
                  "stored in the model" if present else "ok")


def _test_names(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]


def _app_test_env(project: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    env["PYTHONPATH"] = os.pathsep.join([str(project), str(Path(__file__).resolve().parent)])
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def assert_app_tests(project: Path, spec: dict) -> list[Result]:
    """Start the project's app and run the scenario's hidden tests; one result per test.

    A test that did not run counts as failed, so an app that cannot start scores 0 here
    and every run of a scenario has the same number of checks.
    """
    tests = Path(spec["folder"]) / spec["file"]
    with tempfile.TemporaryDirectory() as tmp:
        config, report = Path(tmp) / "pytest.ini", Path(tmp) / "report.xml"
        config.write_text("[pytest]\n", encoding="utf-8")  # not the project's own pytest settings
        command = [str(venv_python(project)), "-m", "pytest", str(tests), "-q", "-c", str(config), "--rootdir", tmp,
                   "-p", "app_plugin", "-p", "no:cacheprovider", "--noconftest", f"--junitxml={report}"]
        try:
            proc = subprocess.run(command, cwd=project, env=_app_test_env(project), capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=APP_TESTS_TIMEOUT_S)
            output = proc.stdout[-300:]
        except subprocess.TimeoutExpired:
            output = "timed out"
        outcome = {}
        if report.is_file():
            for case in ElementTree.parse(report).iter("testcase"):
                bad = next((c for c in case if c.tag in ("failure", "error", "skipped")), None)
                outcome[case.get("name")] = None if bad is None else (bad.get("message") or bad.tag)[:200]
    missing = f"did not run: {output}"
    return [Result(APP_TEST_PREFIX + name.removeprefix("test_"), outcome.get(name, missing) is None,
                   outcome.get(name, missing) or "ok") for name in _test_names(tests)]


ASSERTS = {
    "model_exists": assert_model_exists,
    "access_condition": assert_access_condition,
    "role_not_allowed": assert_role_not_allowed,
    "module_enabled": assert_module_enabled,
    "provider_type": assert_provider_type,
    "file_regex": assert_file_regex,
    "manifest_value": assert_manifest_value,
    "model_field_absent": assert_model_field_absent,
    "app_tests": assert_app_tests,
}


def scenario_checks(project: Path, asserts: list[dict]) -> list[Result]:
    results = []
    for spec in asserts:
        check = ASSERTS.get(spec["kind"])
        if check is None:
            results.append(Result(f"unknown_assert:{spec['kind']}", False, "no such assert kind"))
            continue
        found = check(project, spec)
        results += found if isinstance(found, list) else [found]
    return results
