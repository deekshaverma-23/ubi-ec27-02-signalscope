"""
Pytest fixtures for SignalScope unit and integration suites.
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://signalscope:testpassword@localhost:5432/signalscope_test",
)
os.environ.setdefault("JWT_SECRET_KEY", "ci_test_secret_key_minimum_32_characters_long")

from backend.app.db.init_db import init_database
from backend.app.db.seed import seed_demo_users
from backend.app.main import app


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    init_database()
    seed_demo_users()
    yield


@pytest.fixture()
def client() -> TestClient:
    with TestClient(app) as c:
        yield c
