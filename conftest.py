"""Isolate legacy demo fixtures from any developer database and provider configuration."""
import os
import tempfile

_sandbox = tempfile.TemporaryDirectory(prefix="splitlink-tests-")
os.environ.update(SPLITLINK_PROFILE="demo", PAYPAL_MODE="mock", USE_MOCK_PAYPAL="true",
                  DATABASE_URL=f"sqlite:///{_sandbox.name}/suite.db", AUTO_SEED_DEMO_DATA="true",
                  ACTIVE_LLM_PROVIDER="gemini", GEMINI_API_KEY="", GROQ_API_KEY="", ANTHROPIC_API_KEY="")

import pytest


@pytest.fixture(scope="session", autouse=True)
def create_schema():
    from backend.database import init_db
    init_db()
