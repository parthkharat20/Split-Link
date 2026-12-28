"""Verify the slot invariant and exercise the research API with different rotation depths."""
from datetime import date
import json
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory

from formal.settlement import prove
from monitor.correspondence import project
from scripts.research_demo import workflow

DEPTHS = (1, 2, 3, 4, 8, 16)


def run():
    obligations = prove()
    traces = []
    with TemporaryDirectory() as tmp:
        token = secrets.token_urlsafe(36)
        os.environ.update(SPLITLINK_PROFILE="research", SPLITLINK_API_TOKEN=token,
            SPLITLINK_MERCHANT_KEY_SEED=secrets.token_hex(32), DATABASE_URL=f"sqlite:///{tmp}/run.db",
            PAYPAL_MODE="mock", AUTO_SEED_DEMO_DATA="false", ACTIVE_LLM_PROVIDER="mock",
            GROQ_API_KEY="", GEMINI_API_KEY="", ANTHROPIC_API_KEY="", USE_MOCK_PAYPAL="true")
        from fastapi.testclient import TestClient
        from backend.evidence import get_merchant_keypair
        from backend.main import app, get_current_date
        app.dependency_overrides[get_current_date] = lambda: date(2026, 12, 2)
        with TestClient(app, headers={"Authorization": "Bearer " + token}) as client:
            for depth in DEPTHS:
                events = workflow(client, get_merchant_keypair()[1], rotations=depth)
                steps = project(events, [0, 1, 2])
                if ([s["action"] for s in steps] != ["capture"] + ["rotated"]*depth + ["capture"]
                        or [s["paid"] for s in steps] != [[0, 1]]*(depth+1)+[[0, 1, 2]]
                        or steps[-1]["epoch"] != depth):
                    raise ValueError(f"Unexpected projection at depth {depth}")
                traces.append(dict(depth=depth, events=events, projection=steps))
    return dict(obligations=obligations, traces=traces)


if __name__ == "__main__":
    out = Path("build/correspondence.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(run(), indent=2, sort_keys=True)+"\n")
    print("Checked slot induction and API traces at", DEPTHS)
