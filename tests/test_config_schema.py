import json
from pathlib import Path

import jsonschema

from src.config import load_settings


def test_load_settings_defaults(monkeypatch):
    monkeypatch.setattr("src.config.load_dotenv", lambda *a, **kw: False)
    for var in (
        "ANTHROPIC_API_KEY",
        "CLAUDE_MODEL",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "NIRNAY_DB_PATH",
        "LLM_TIMEOUT_SECONDS",
        "CONFIDENCE_THRESHOLD",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = load_settings()

    assert settings.claude_model == "claude-sonnet-5-5"
    assert settings.gemini_model == "gemini-3.8-flash"
    assert settings.confidence_threshold == 0.65
    assert settings.db_path == "nirnay.db"
    assert settings.llm_timeout_seconds == 15.0
    assert settings.anthropic_api_key == ""
    assert settings.gemini_api_key == ""


def test_trace_schema_is_valid_json_schema():
    schema_path = Path("schemas/decision_trace.schema.json")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.Draft7Validator.check_schema(schema)
