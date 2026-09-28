"""
Kirak-first scan of project Python (plan 3.3 hook H6, guardrails G2, G4-G6).

Finds code that goes around Kirak: an own database connection, raw SQL, a vendor
SDK used outside a Kirak provider class, settings read from the environment.
Used by the post-edit hook (warnings to the agent) and by the eval checks.

Python 3.9+, standard library only.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Set

# Third-party names, not Kirak facts (plan 3.8): the kit may carry them.
DB_MODULES = {
    "asyncpg", "psycopg", "psycopg2", "pymysql", "aiomysql", "mysql", "MySQLdb",
    "sqlite3", "aiosqlite", "sqlalchemy", "peewee", "tortoise", "databases", "pony", "sqlmodel",
}
VENDOR_SDK_MODULES = {
    # payments
    "stripe", "braintree", "paypalrestsdk", "paypalcheckoutsdk", "razorpay", "square", "adyen", "mollie",
    # messaging
    "twilio", "sendgrid", "mailgun", "postmarker", "vonage", "plivo", "messagebird", "firebase_admin",
    "pusher", "slack_sdk", "telegram", "smtplib",
    # storage / cloud
    "boto3", "botocore", "aioboto3", "google.cloud.storage", "azure.storage", "cloudinary", "minio",
    # AI and vectors
    "openai", "anthropic", "google.generativeai", "google.genai", "cohere", "mistralai", "groq",
    "pinecone", "qdrant_client", "weaviate", "chromadb", "voyageai",
    # jobs
    "celery", "rq", "dramatiq", "apscheduler",
}
RAW_SQL_CALLS = {"execute_query", "execute_many"}
SECRET_WORDS = ("KEY", "SECRET", "TOKEN", "PASSWORD", "PASSWD", "PASS", "CREDENTIAL", "PRIVATE", "SIGNING", "SALT")
DB_SETTING_RE = re.compile(r"^(DATABASE|DB|POSTGRES|PG|MYSQL)_?(URL|URI|HOST|PORT|NAME|USER|DSN)?$")
SKIP_DIRS = {".venv", "venv", "env", "migrations", "node_modules", "__pycache__", ".git", ".kirak", "site-packages"}


@dataclass
class Finding:
    code: str
    rule: str
    file: str
    line: int
    message: str


def _top(module: str) -> str:
    return module.split(".")[0]


def _matches(module: str, names: Set[str]) -> Optional[str]:
    for name in names:
        if module == name or module.startswith(name + "."):
            return name
    return None


def _kirak_names(tree: ast.AST) -> Set[str]:
    """Names imported from kirak modules (candidate provider base classes)."""
    names: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and _top(node.module) == "kirak":
            names.update(alias.asname or alias.name for alias in node.names)
    return names


def _is_provider_module(tree: ast.AST) -> bool:
    """True when the file defines a class based on something imported from kirak."""
    kirak_names = _kirak_names(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for base in node.bases:
            name = base.id if isinstance(base, ast.Name) else getattr(base, "attr", None)
            if name in kirak_names:
                return True
    return False


def _imported_modules(tree: ast.AST) -> Iterable[tuple]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, node.lineno
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module, node.lineno


def _env_name(call: ast.Call) -> Optional[str]:
    """The literal name read by os.getenv("X") / os.environ.get("X"), else None."""
    func = call.func
    if not isinstance(func, ast.Attribute) or not call.args:
        return None
    arg = call.args[0]
    if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str)):
        return None
    owner = func.value
    if func.attr == "getenv" and isinstance(owner, ast.Name) and owner.id == "os":
        return arg.value
    if func.attr == "get" and isinstance(owner, ast.Attribute) and owner.attr == "environ":
        return arg.value
    return None


def _environ_subscript(node: ast.Subscript) -> Optional[str]:
    value = node.value
    if not (isinstance(value, ast.Attribute) and value.attr == "environ"):
        return None
    key = node.slice
    if isinstance(key, ast.Index):  # Python 3.8 AST shape
        key = key.value  # type: ignore[attr-defined]
    if isinstance(key, ast.Constant) and isinstance(key.value, str):
        return key.value
    return None


def _env_finding(name: str, file: str, line: int) -> Optional[Finding]:
    upper = name.upper()
    if DB_SETTING_RE.match(upper):
        return Finding("env_database", "G2", file, line,
                       f"reads the database setting '{name}' from the environment; use the kirak facade "
                       "(kirak.fetch, kirak.create, ...) instead of connecting yourself")
    if any(word in upper for word in SECRET_WORDS):
        return None
    return Finding("env_setting", "G6", file, line,
                   f"reads the setting '{name}' from the environment; settings go in kirak.json, "
                   "only secrets in .env")


def scan_source(source: str, file: str) -> List[Finding]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    findings: List[Finding] = []
    provider_module = _is_provider_module(tree)
    for module, line in _imported_modules(tree):
        db = _matches(module, DB_MODULES)
        if db is not None:
            findings.append(Finding("db_driver", "G2", file, line,
                                    f"imports '{module}': data goes through the kirak facade and "
                                    "kirak.graphql(), never an own database connection"))
            continue
        sdk = _matches(module, VENDOR_SDK_MODULES)
        if sdk is not None and not provider_module:
            findings.append(Finding("vendor_sdk", "G4", file, line,
                                    f"imports '{module}' outside a Kirak provider class: use a provider "
                                    "(`kirak providers MODULE --json`), or write one (G5)"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
            if name in RAW_SQL_CALLS:
                findings.append(Finding("raw_sql", "G2", file, node.lineno,
                                        f"'{name}' runs raw SQL, which skips the access rules; use the "
                                        "CRUD operations or kirak.graphql()"))
            env = _env_name(node)
            if env is not None:
                finding = _env_finding(env, file, node.lineno)
                if finding is not None:
                    findings.append(finding)
        elif isinstance(node, ast.Subscript):
            env = _environ_subscript(node)
            if env is not None:
                finding = _env_finding(env, file, node.lineno)
                if finding is not None:
                    findings.append(finding)
    return sorted(findings, key=lambda f: (f.file, f.line, f.code))


def project_python_files(root: Path) -> List[Path]:
    files = []
    for path in sorted(root.rglob("*.py")):
        parts = set(path.relative_to(root).parts[:-1])
        if parts & SKIP_DIRS:
            continue
        files.append(path)
    return files


def scan_file(path: Path, root: Path) -> List[Finding]:
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    return scan_source(source, path.relative_to(root).as_posix())


def scan_project(root: Path) -> List[Finding]:
    findings: List[Finding] = []
    for path in project_python_files(root):
        findings.extend(scan_file(path, root))
    return findings
