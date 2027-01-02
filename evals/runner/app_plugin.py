"""
pytest plugin for a scenario's hidden tests: starts the project's app and signs in users.

Runs in the project's own venv (see checks.assert_app_tests). The agent never sees
these tests. Each test uses its own new users and rows, so data the agent left in the
database does not matter.
"""

import uuid

import pytest
from starlette.testclient import TestClient

from kirak import user_context
from kirak.core.context import as_system

PASSWORD = "Eval-Passw0rd!x"


class Session:
    """HTTP calls as one signed-in user."""

    def __init__(self, client, user_id, token):
        self.client, self.id, self.headers = client, user_id, {"Authorization": f"Bearer {token}"}

    def request(self, method, path, **kwargs):
        return self.client.request(method, path, headers=self.headers, **kwargs)

    def get(self, path, **params):
        return self.request("GET", path, params=params)

    def create(self, model, data):
        return self.request("POST", f"/{model}/create", json={"data": data})

    def update(self, model, where, data):
        return self.request("PUT", f"/{model}/update", json={"where": where, "data": data})


class App:
    def __init__(self, client):
        self.client, self.kirak = client, client.app.state.kirak
        self.admin_id = str(uuid.uuid4())

    def run(self, function, *args):
        """Run an async function in the app's own event loop."""
        return self.client.portal.call(function, *args)

    def admin(self, operation, *args, **options):
        """A facade call as an admin, for example app.admin("fetch", "orders", {"id": x})."""
        async def call():
            with user_context({"role": "admin", "user_id": self.admin_id, "token": None}):
                return await getattr(self.kirak, operation)(*args, **options)
        return self.run(call)["data"]

    def system(self, operation, *args, **options):
        async def call():
            with as_system():
                return await getattr(self.kirak, operation)(*args, **options)
        return self.run(call)["data"]

    def row(self, model, row_id):
        rows = self.admin("fetch", model, {"id": row_id})
        return rows[0] if rows else None

    def user(self, role="user"):
        # Kirak limits sign-ups per address, and every test signs up from the same one.
        self.run(self.kirak.execute_query, "DELETE FROM kirak_rate_limits")
        login = {"email": f"eval-{uuid.uuid4().hex[:12]}@example.com", "password": PASSWORD}
        created = self.client.post("/auth/register", json=login).json()
        user_id = created["data"]["user"]["user_id"]
        self.system("update", "users", {"id": user_id}, {"is_verified": True, "role": role})
        token = self.client.post("/auth/login", json=login).json()["data"]["accessToken"]
        self.client.cookies.clear()
        return Session(self.client, user_id, token)


@pytest.fixture(scope="session")
def app():
    from main import app as project_app

    with TestClient(project_app, raise_server_exceptions=False) as client:
        yield App(client)
