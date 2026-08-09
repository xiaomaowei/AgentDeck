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
                        "remaining_percent": 96.25,
                        "refresh_text": "Refreshes in 141h 33m",
                    }
                ],
                "models": ["Sol High", "Claude Sonnet 4.6"],
            },
        }
    )


def test_dual_provider_usage_payload_matches_schema() -> None:
    root = Path(__file__).parents[2]
    schema = json.loads((root / "protocol" / "agentdeck-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.validate(
        {
            "version": "1.0",
            "type": "state",
            "id": "evt_usage_dual",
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
                "codex_usage": {
                    "weekly_remaining_percent": 80,
                    "reset_text": "8/10 14:30",
                    "reset_date": "8/10",
                    "reset_available": 0,
                },
                "antigravity_usage": {
                    "weekly_remaining_percent": 96,
                    "weekly_refresh_text": "Refreshes in 141h 33m",
                    "five_hour_remaining_percent": 78,
                    "five_hour_refresh_text": "Refreshes in 4m",
                    "gemini_five_hour_remaining_percent": 63.56,
                    "gemini_five_hour_refresh_text": "Refreshes in 4h 30m",
                    "claude_five_hour_remaining_percent": 78.19,
                    "claude_five_hour_refresh_text": "Refreshes in 1h 32m",
                },
            },
        }
    )


def test_recent_events_payload_matches_schema() -> None:
    root = Path(__file__).parents[2]
    schema = json.loads((root / "protocol" / "agentdeck-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.validate(
        {
            "version": "1.0",
            "type": "state",
            "id": "evt_recent_events",
            "timestamp": None,
            "payload": {
                "agent": "codex",
                "project": "AgentDeck",
                "status": "working",
                "message": "執行了指令",
                "elapsed": 10,
                "requires_action": False,
                "actions": [],
                "target_id": None,
                "recent_events": [
                    {"kind": "command", "label": "執行了指令"},
                    {"kind": "command", "label": "完成了指令"},
                    {"kind": "reply", "label": "已回覆", "content": "Here is the result.\nDone."},
                    {"kind": "status", "label": "Task started"},
                ],
            },
        }
    )


def test_legacy_payload_without_recent_events_matches_schema() -> None:
    root = Path(__file__).parents[2]
    schema = json.loads((root / "protocol" / "agentdeck-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.validate(
        {
            "version": "1.0",
            "type": "state",
            "id": "evt_legacy_payload",
            "timestamp": None,
            "payload": {
                "agent": "codex",
                "project": "AgentDeck",
                "status": "working",
                "message": "Working",
                "elapsed": 12,
                "requires_action": False,
                "actions": [],
                "target_id": None,
            },
        }
    )


def test_complete_current_turn_payload_matches_schema() -> None:
    root = Path(__file__).parents[2]
    schema = json.loads((root / "protocol" / "agentdeck-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.validate(
        {
            "version": "1.0",
            "type": "state",
            "id": "evt_current_turn",
            "timestamp": None,
            "payload": {
                "agent": "codex",
                "project": "AgentDeck",
                "status": "working",
                "message": "Working",
                "elapsed": 10,
                "requires_action": False,
                "actions": [],
                "target_id": None,
                "current_turn": {
                    "id": "turn_123",
                    "started_at": "2026-08-08T23:45:00Z",
                    "prompt": "Fix bug",
                    "items": [
                        {
                            "id": "comm_1",
                            "timestamp": "2026-08-08T23:45:01Z",
                            "kind": "commentary",
                            "phase": "delivered",
                            "label": "Commentary",
                            "content": "Analyzing...",
                        },
                        {
                            "id": "tool_1",
                            "timestamp": "2026-08-08T23:45:02Z",
                            "kind": "tool",
                            "phase": "completed",
                            "label": "已完成 指令",
                        },
                    ],
                },
            },
        }
    )


def test_current_turn_null_matches_schema() -> None:
    root = Path(__file__).parents[2]
    schema = json.loads((root / "protocol" / "agentdeck-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.validate(
        {
            "version": "1.0",
            "type": "state",
            "id": "evt_current_turn_null",
            "timestamp": None,
            "payload": {
                "agent": "codex",
                "project": "AgentDeck",
                "status": "idle",
                "message": "Idle",
                "elapsed": 0,
                "requires_action": False,
                "actions": [],
                "target_id": None,
                "current_turn": None,
            },
        }
    )


def test_malformed_current_turn_rejected_by_schema() -> None:
    root = Path(__file__).parents[2]
    schema = json.loads((root / "protocol" / "agentdeck-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    import pytest
    from jsonschema.exceptions import ValidationError

    with pytest.raises(ValidationError):
        validator.validate(
            {
                "version": "1.0",
                "type": "state",
                "id": "evt_malformed_turn",
                "timestamp": None,
                "payload": {
                    "agent": "codex",
                    "project": "AgentDeck",
                    "status": "working",
                    "message": "Working",
                    "elapsed": 0,
                    "requires_action": False,
                    "actions": [],
                    "target_id": None,
                    "current_turn": {},  # Empty object missing required fields
                },
            }
        )
