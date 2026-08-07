import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


def test_protocol_examples_match_schema() -> None:
    root = Path(__file__).parents[2]
    schema = json.loads((root / "protocol" / "agentdeck-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())

    for example in (root / "protocol" / "examples").glob("*.json"):
        validator.validate(json.loads(example.read_text()))


def test_provider_usage_state_fields_match_schema() -> None:
    root = Path(__file__).parents[2]
    schema = json.loads((root / "protocol" / "agentdeck-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.validate(
        {
            "version": "1.0",
            "type": "state",
            "id": "evt_usage",
            "timestamp": None,
            "payload": {
                "agent": "codex",
                "project": "AgentDeck",
                "status": "idle",
                "message": "Waiting",
                "elapsed": 0,
                "requires_action": False,
                "actions": [],
                "target_id": None,
                "usage_provider": "antigravity",
                "usage_model_label": "Gemini Flash, Gemini Pro",
                "usage_weekly_remaining_percent": 96,
                "usage_weekly_refresh_text": "Refreshes in 141h 33m",
                "usage_five_hour_remaining_percent": 78,
                "usage_five_hour_refresh_text": "Refreshes in 4m",
                "usage_buckets": [
                    {
                        "label": "GEMINI MODELS weekly",
                        "remaining_percent": 96,
                        "refresh_text": "Refreshes in 141h 33m",
                    }
                ],
            },
        }
    )
