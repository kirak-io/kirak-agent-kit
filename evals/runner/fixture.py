"""Scenario workspaces: a fresh `kirak new` project with its own venv and database."""

from __future__ import annotations

import json
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parents[2]
WHEELS = KIT_ROOT / "evals" / ".cache" / "wheels"
PACKAGES = ["kirak[postgres,payments-stripe,notifications-ses]", "python-dotenv", "pytest", "httpx"]

# The eval database: `docker run -d --name kirak-eval-pg -e POSTGRES_PASSWORD=kirakeval
# -p 55432:5432 postgres:16` (see evals/README.md).
PG_CONTAINER = "kirak-eval-pg"
PG_PORT = 55432
PG_PASSWORD = "kirakeval"


class FixtureError(Exception):
    pass


def run(cmd: list[str], cwd: Path, timeout: int = 600) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    if proc.returncode != 0:
        raise FixtureError(f"{' '.join(cmd)} failed ({proc.returncode}):\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")
    return proc


def venv_python(project: Path) -> Path:
    if sys.platform == "win32":
        return project / ".venv" / "Scripts" / "python.exe"
    return project / ".venv" / "bin" / "python"


def base_python() -> str:
    """The interpreter the kit's own venv was made from (a real one, not a Store alias)."""
    return getattr(sys, "_base_executable", sys.executable)


def create_database(name: str) -> None:
    run(["docker", "exec", PG_CONTAINER, "psql", "-U", "postgres", "-c", f'DROP DATABASE IF EXISTS "{name}"'], KIT_ROOT)
    run(["docker", "exec", PG_CONTAINER, "psql", "-U", "postgres", "-c", f'CREATE DATABASE "{name}"'], KIT_ROOT)


def drop_database(name: str) -> None:
    subprocess.run(["docker", "exec", PG_CONTAINER, "psql", "-U", "postgres", "-c",
                    f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'], capture_output=True)


def write_env(project: Path) -> None:
    # Test-only secrets for a throwaway local database.
    from cryptography.fernet import Fernet  # installed with kirak

    lines = [
        f"DB_PASSWORD={PG_PASSWORD}",
        f"KIRAK_AUTH_JWT_SECRET_KEY={secrets.token_urlsafe(48)}",
        f"KIRAK_AUTH_VERIFICATION_KEY={Fernet.generate_key().decode()}",
    ]
    (project / ".env").write_text("\n".join(lines) + "\n", encoding="utf-8")


def point_at_eval_database(project: Path, db_name: str) -> None:
    path = project / "kirak.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["database"].update({"host": "localhost", "port": PG_PORT, "name": db_name, "user": "postgres"})
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def deep_merge(base: dict, patch: dict) -> dict:
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def make_project(project: Path, db_name: str, overlay: Path | None, init_db: bool,
                 manifest_patch: dict | None = None) -> None:
    """kirak new --here (postgres) + venv from the wheel cache + eval database.

    Order: project, database settings, .env, overlay files, initial migration,
    then manifest_patch (so a scenario can break kirak.json after the database
    exists).
    """
    if not WHEELS.is_dir():
        raise FixtureError(f"no wheel cache at {WHEELS}; see evals/README.md")
    project.mkdir(parents=True, exist_ok=True)
    run([base_python(), "-m", "venv", ".venv"], project)
    py = str(venv_python(project))
    run([py, "-m", "pip", "install", "-q", "--no-index", "--find-links", str(WHEELS), *PACKAGES], project)
    run([py, "-m", "kirak", "new", "--here", "--database", "postgres", project.name], project)
    point_at_eval_database(project, db_name)
    write_env(project)
    if overlay is not None and overlay.is_dir():
        shutil.copytree(overlay, project, dirs_exist_ok=True)
    create_database(db_name)
    if init_db:
        run([py, "-m", "kirak", "db", "init"], project)
    if manifest_patch:
        path = project / "kirak.json"
        manifest = deep_merge(json.loads(path.read_text(encoding="utf-8")), manifest_patch)
        path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
