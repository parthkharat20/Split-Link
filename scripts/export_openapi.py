"""Export the research API definition without starting a server or opening a database."""
import json
import os
from pathlib import Path

if __name__ == "__main__":
    os.environ.update(SPLITLINK_PROFILE="research", PAYPAL_MODE="mock", ACTIVE_LLM_PROVIDER="mock",
                      GEMINI_API_KEY="", GROQ_API_KEY="", ANTHROPIC_API_KEY="", DATABASE_URL="sqlite://")
    from backend.main import app

    target = Path("build/openapi.json")
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n")
