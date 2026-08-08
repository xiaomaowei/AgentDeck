import json
from typing import Any

from agentdeck_bridge.adapters.codex import CodexAdapter
from agentdeck_bridge.hook import MAX_PAYLOAD_BYTES, compact_payload


def test_post_tool_use_removes_tool_response() -> None:
    raw_event: dict[str, Any] = {
        "hook_event_name": "PostToolUse",
        "session_id": "s1",
        "tool_name": "view_file",
        "tool_response": {"content": "X" * 100000},
    }
    result_bytes = compact_payload(raw_event)
    result = json.loads(result_bytes.decode("utf-8"))

    assert "tool_response" not in result
    assert result.get("_tool_response_omitted") is True
    assert result.get("_tool_response_bytes", 0) > 100000
    assert len(result_bytes) < MAX_PAYLOAD_BYTES


def test_retains_command_and_model_detection_data() -> None:
    raw_event: dict[str, Any] = {
        "hook_event_name": "PreToolUse",
        "session_id": "s1",
        "tool_name": "run_command",
        "tool_input": {
            "command": "agy --model gemini-3.6-flash --prompt 'do something'",
            "extra_large_field": "Y" * 70000,
        },
    }
    result_bytes = compact_payload(raw_event)
    result = json.loads(result_bytes.decode("utf-8"))

    assert "extra_large_field" not in result["tool_input"]
    assert "gemini-3.6-flash" in result["tool_input"]["command"]

    adapter = CodexAdapter()
    update = adapter.translate(result)
    assert any("gemini" in m.lower() for m in update.state.models)


def test_retains_update_plan_steps() -> None:
    raw_event: dict[str, Any] = {
        "hook_event_name": "PreToolUse",
        "session_id": "s1",
        "tool_name": "update_plan",
        "tool_input": {
            "plan": [
                {"step": "Step 1: Setup", "status": "completed"},
                {"step": "Step 2: Build", "status": "in_progress"},
            ],
            "unneeded_payload": "Z" * 70000,
        },
    }
    result_bytes = compact_payload(raw_event)
    result = json.loads(result_bytes.decode("utf-8"))

    assert len(result["tool_input"]["plan"]) == 2
    assert result["tool_input"]["plan"][0]["step"] == "Step 1: Setup"

    adapter = CodexAdapter()
    update = adapter.translate(result)
    assert update.state.steps == ("Step 1: Setup", "Step 2: Build")
    assert update.state.current_step == 2


def test_retains_permission_request_summary_data() -> None:
    raw_event: dict[str, Any] = {
        "hook_event_name": "PermissionRequest",
        "session_id": "s1",
        "tool_name": "run_command",
        "tool_input": {
            "command": "pytest --tb=short",
            "description": "Run tests",
        },
    }
    result_bytes = compact_payload(raw_event)
    result = json.loads(result_bytes.decode("utf-8"))

    assert result["tool_input"]["command"] == "pytest --tb=short"
    assert result["tool_input"]["description"] == "Run tests"

    adapter = CodexAdapter()
    update = adapter.translate(result)
    assert update.state.requires_action is True
    assert "pytest" in update.state.recent_events[0].label


def test_ultra_large_unicode_payload_remains_valid_json_under_60k() -> None:
    large_unicode_string = "測試資料繁體中文🚀" * 15000
    raw_event: dict[str, Any] = {
        "hook_event_name": "UserPromptSubmit",
        "session_id": "s1",
        "prompt": large_unicode_string,
        "last_assistant_message": large_unicode_string,
        "tool_input": {"command": large_unicode_string},
    }
    result_bytes = compact_payload(raw_event)

    decoded_str = result_bytes.decode("utf-8")
    result = json.loads(decoded_str)

    assert len(result_bytes) <= MAX_PAYLOAD_BYTES
    assert isinstance(result, dict)


def test_small_events_unaffected() -> None:
    raw = b'{"hook_event_name": "SessionStart", "session_id": "s1"}'
    parsed = json.loads(raw)
    result_bytes = compact_payload(parsed, raw_bytes=raw)

    assert result_bytes == raw


def test_small_pre_tool_use_extra_args_preserved_byte_for_byte() -> None:
    raw = (
        b'{"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "custom", '
        b'"tool_input": {"command": "echo 123", "extra_arg": "unprojected_value", "flag": true}}'
    )
    parsed = json.loads(raw)
    result_bytes = compact_payload(parsed, raw_bytes=raw)

    assert result_bytes == raw
    result = json.loads(result_bytes.decode("utf-8"))
    assert result["tool_input"]["extra_arg"] == "unprojected_value"


def test_non_post_tool_use_with_tool_response_field_retained_byte_for_byte() -> None:
    raw = (
        b'{"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "custom", '
        b'"tool_response": {"content": "small response"}, "extra_field": "keep"}'
    )
    parsed = json.loads(raw)
    result_bytes = compact_payload(parsed, raw_bytes=raw)

    assert result_bytes == raw
    result = json.loads(result_bytes.decode("utf-8"))
    assert result["tool_response"] == {"content": "small response"}
    assert "_tool_response_omitted" not in result


def test_post_tool_use_removes_response_retains_small_tool_input_extra_args() -> None:
    raw_event: dict[str, Any] = {
        "hook_event_name": "PostToolUse",
        "session_id": "s1",
        "tool_name": "custom_tool",
        "tool_input": {"command": "echo hi", "extra_arg": "keep_me"},
        "tool_response": {"content": "X" * 10000},
    }
    raw = json.dumps(raw_event, ensure_ascii=False).encode("utf-8")
    result_bytes = compact_payload(raw_event, raw_bytes=raw)
    result = json.loads(result_bytes.decode("utf-8"))

    assert "tool_response" not in result
    assert result.get("_tool_response_omitted") is True
    assert result["tool_input"]["extra_arg"] == "keep_me"
    assert len(result_bytes) <= MAX_PAYLOAD_BYTES


def test_huge_toplevel_steps_compacted_under_60k() -> None:
    raw_event: dict[str, Any] = {
        "hook_event_name": "PreToolUse",
        "session_id": "s1",
        "steps": ["步驟 " + "A" * 300 for _ in range(500)],
    }
    result_bytes = compact_payload(raw_event)
    result = json.loads(result_bytes.decode("utf-8"))

    assert len(result_bytes) <= MAX_PAYLOAD_BYTES
    assert isinstance(result, dict)
    assert len(result.get("steps", [])) <= 20
    assert all(len(s) <= 200 for s in result.get("steps", []))


def test_huge_unknown_nested_field_compacted_under_60k() -> None:
    raw_event: dict[str, Any] = {
        "hook_event_name": "PreToolUse",
        "session_id": "s1",
        "unknown_nested": {"deep": ["X" * 1000 for _ in range(200)]},
    }
    result_bytes = compact_payload(raw_event)
    result = json.loads(result_bytes.decode("utf-8"))

    assert len(result_bytes) <= MAX_PAYLOAD_BYTES
    assert isinstance(result, dict)


def test_fallback_minimal_payload_guarantee() -> None:
    raw_event: dict[str, Any] = {
        "hook_event_name": "UserPromptSubmit",
        "session_id": "s1" * 100,
        "cwd": "C:\\" + "path\\" * 50,
        "model": "gpt-4o" * 50,
        "tool_name": "custom_tool" * 50,
        "huge_field": "🚀" * 100000,
    }
    result_bytes = compact_payload(raw_event)
    result = json.loads(result_bytes.decode("utf-8"))

    assert len(result_bytes) <= MAX_PAYLOAD_BYTES
    assert isinstance(result, dict)
    assert "hook_event_name" in result
