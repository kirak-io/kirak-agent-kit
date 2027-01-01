"""Customers that are in the database before the model changes."""

import os
import sys

sys.path.insert(0, os.getcwd())

from starlette.testclient import TestClient

from kirak import user_context
from main import app


async def add_customers():
    with user_context({"role": "admin", "user_id": None, "token": None}):
        await app.state.kirak.create("customers", [
            {"name": f"Customer {i}", "email": f"customer{i}@example.com", "phone": f"+91 90000 {i:05}"} for i in range(40)])
        await app.state.kirak.delete("customers", {"email": "customer39@example.com"})


with TestClient(app) as client:
    client.portal.call(add_customers)
