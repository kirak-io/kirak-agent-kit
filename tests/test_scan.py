import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "hooks"))

import kirak_scan  # noqa: E402


def codes(source: str) -> list:
    return [f.code for f in kirak_scan.scan_source(source, "x.py")]


def test_clean_code():
    assert codes("from kirak.core.context import set_user_context\nx = 1\n") == []


def test_db_driver_imports():
    assert codes("import asyncpg\n") == ["db_driver"]
    assert codes("from sqlalchemy import create_engine\n") == ["db_driver"]
    assert codes("import psycopg2.extras\n") == ["db_driver"]


def test_raw_sql_calls():
    assert codes("async def f(kirak):\n    await kirak.execute_query('SELECT 1')\n") == ["raw_sql"]
    assert codes("async def f(db):\n    await db.execute_many('x', [])\n") == ["raw_sql"]


def test_vendor_sdk_outside_provider():
    assert codes("import stripe\n") == ["vendor_sdk"]
    assert codes("from twilio.rest import Client\n") == ["vendor_sdk"]


def test_vendor_sdk_inside_a_kirak_provider_is_fine():
    source = (
        "import httpx\nimport boto3\n"
        "from kirak.notifications.providers.base import BaseSMSProvider\n"
        "class MySMS(BaseSMSProvider):\n    pass\n"
    )
    assert codes(source) == []


def test_env_reads():
    assert codes("import os\nt = os.getenv('ACME_TIMEOUT')\n") == ["env_setting"]
    assert codes("import os\nt = os.environ.get('FEATURE_X')\n") == ["env_setting"]
    assert codes("import os\nt = os.environ['DATABASE_URL']\n") == ["env_database"]
    assert codes("import os\nk = os.environ['ACME_API_KEY']\n") == []
    assert codes("import os\nk = os.getenv('STRIPE_SECRET')\n") == []


def test_syntax_error_is_silent():
    assert codes("def (:\n") == []


def test_project_scan_skips_venv_and_migrations(tmp_path):
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "x.py").write_text("import asyncpg\n")
    (tmp_path / "migrations").mkdir()
    (tmp_path / "migrations" / "m.py").write_text("import asyncpg\n")
    (tmp_path / "hooks").mkdir()
    (tmp_path / "hooks" / "h.py").write_text("import asyncpg\n")
    assert [f.file for f in kirak_scan.scan_project(tmp_path)] == ["hooks/h.py"]
