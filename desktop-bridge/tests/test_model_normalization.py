"""Tests for model normalization, model history tracking, and Antigravity per-provider parsing."""

import json

from agentdeck_bridge.adapters.codex import CodexAdapter
from agentdeck_bridge.models import (
    AntigravityUsageData,
    extract_agy_model,
    get_model_base_name,
    has_effort_suffix,
    normalize_model_slug,
)
from agentdeck_bridge.usage import _clamp_percent, parse_antigravity_usage

# --- normalize_model_slug


def test_normalize_sol_bare() -> None:
    assert normalize_model_slug("gpt-5.6-sol") == "Sol"


def test_normalize_sol_high() -> None:
    assert normalize_model_slug("gpt-5.6-sol", effort="high") == "Sol High"


def test_normalize_sol_medium() -> None:
    assert normalize_model_slug("gpt-5.6-sol", effort="medium") == "Sol Medium"


def test_normalize_sol_low() -> None:
    assert normalize_model_slug("gpt-5.6-sol", effort="low") == "Sol Low"


def test_normalize_luna_and_terra_with_explicit_effort_mapping() -> None:
    assert normalize_model_slug("gpt-5.6-luna", effort="high") == "Luna High"
    assert normalize_model_slug("gpt-5.6-terra", effort="medium") == "Terra Medium"
    assert normalize_model_slug("gpt-5.6-luna", effort="low") == "Luna Low"


def test_normalize_gemini_36_flash() -> None:
    assert normalize_model_slug("gemini-3.6-flash") == "Gemini 3.6 Flash"
    assert normalize_model_slug("gemini-3-6-flash") == "Gemini 3.6 Flash"


def test_normalize_gemini_36_flash_effort_ignored() -> None:
    assert normalize_model_slug("gemini-3.6-flash", effort="high") == "Gemini 3.6 Flash"
    assert normalize_model_slug("gemini-3.6-flash-high") == "Gemini 3.6 Flash"
    assert normalize_model_slug("gemini-3.6-flash-medium") == "Gemini 3.6 Flash"
    assert normalize_model_slug("gemini-3.6-flash-low") == "Gemini 3.6 Flash"


def test_normalize_claude_sonnet_46() -> None:
    assert normalize_model_slug("claude-sonnet-4-6") == "Claude Sonnet 4.6"


def test_normalize_claude_sonnet_45() -> None:
    assert normalize_model_slug("claude-sonnet-4-5") == "Claude Sonnet 4.5"


def test_normalize_empty_slug_returns_empty() -> None:
    assert normalize_model_slug("") == ""
    assert normalize_model_slug("   ") == ""


def test_normalize_unknown_slug_fallback() -> None:
    result = normalize_model_slug("some-unknown-model-xyz")
    assert len(result) > 0


# --- extract_agy_model


def test_extract_agy_model_full_command() -> None:
    assert extract_agy_model("agy --model gemini-3.6-flash-high do task") == "gemini-3.6-flash-high"


def test_extract_agy_model_equals_and_quoted_forms() -> None:
    assert extract_agy_model("agy --model=gemini-3.6-flash") == "gemini-3.6-flash"
    assert extract_agy_model('agy --model="claude-sonnet-4-6"') == "claude-sonnet-4-6"
    assert extract_agy_model("agy --model='claude-sonnet-4-5'") == "claude-sonnet-4-5"


def test_extract_agy_model_takes_last_candidate_from_full_command() -> None:
    command = """agy --model gemini-3.6-flash
prompt --model fake-claude
agy --model='claude-sonnet-4-5'
agy --model=\"claude-sonnet-4-6\" -p @'
agy --model fake-inside-here-string
'@"""  # prompt/here-string candidates must not replace the final real model
    assert extract_agy_model(command) == "claude-sonnet-4-6"


def test_extract_agy_model_not_agy_returns_none() -> None:
    assert extract_agy_model("python script.py --model gpt-4") is None


def test_extract_agy_model_no_model_flag_returns_none() -> None:
    assert extract_agy_model("agy ask something") is None


def test_extract_agy_model_none_returns_none() -> None:
    assert extract_agy_model(None) is None


# --- Model history in CodexAdapter


def test_codex_adapter_model_from_event_slug() -> None:
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "sess-model-1",
            "cwd": "C:/work/AgentDesk",
            "tool_name": "Bash",
            "model": "gpt-5.6-sol",
        }
    )
    assert "Sol" in update.state.models


def test_codex_adapter_model_from_event_slug_with_high_effort() -> None:
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "sess-model-effort",
            "cwd": "C:/work/AgentDesk",
            "tool_name": "Bash",
            "model": "gpt-5.6-sol",
            "effort": "high",
        }
    )
    assert "Sol High" in update.state.models


def test_codex_adapter_same_hook_event_accumulates_two_models() -> None:
    update = CodexAdapter().translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "sess-two-models",
            "cwd": "C:/work/AgentDesk",
            "tool_name": "Bash",
            "model": "gpt-5.6-sol",
            "effort": "high",
            "tool_input": {"command": "agy --model claude-sonnet-4-6"},
        }
    )
    assert update.state.models == ("Sol High", "Claude Sonnet 4.6")


def test_codex_adapter_model_from_agy_command() -> None:
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "sess-agy-1",
            "cwd": "C:/work/AgentDesk",
            "tool_name": "Bash",
            "tool_input": {"command": "agy --model gemini-3.6-flash-high"},
        }
    )
    assert "Gemini 3.6 Flash" in update.state.models


def test_codex_adapter_multi_model_dedup_per_session() -> None:
    adapter = CodexAdapter()
    session_id = "sess-dedup-model"
    common = {"session_id": session_id, "cwd": "C:/work/AgentDesk", "tool_name": "Bash"}
    for _ in range(3):
        adapter.translate(
            {
                **common,
                "hook_event_name": "PreToolUse",
                "tool_input": {"command": "agy --model claude-sonnet-4-6"},
            }
        )
    last = adapter.translate(
        {
            **common,
            "hook_event_name": "PostToolUse",
            "tool_input": {"command": "agy --model claude-sonnet-4-6"},
        }
    )
    assert last.state.models.count("Claude Sonnet 4.6") == 1


def test_codex_adapter_multi_model_ordered() -> None:
    adapter = CodexAdapter()
    session_id = "sess-order-model"
    common = {"session_id": session_id, "cwd": "C:/work/AgentDesk", "tool_name": "Bash"}
    adapter.translate(
        {
            **common,
            "hook_event_name": "PreToolUse",
            "tool_input": {"command": "agy --model gemini-3.6-flash-high"},
        }
    )
    adapter.translate(
        {
            **common,
            "hook_event_name": "PostToolUse",
            "tool_input": {"command": "agy --model claude-sonnet-4-6"},
        }
    )
    last = adapter.translate({**common, "hook_event_name": "PreToolUse", "model": "gpt-5.6-sol"})
    models = last.state.models
    assert models[0] == "Gemini 3.6 Flash"
    assert models[1] == "Claude Sonnet 4.6"
    assert models[2] == "Sol"


def test_codex_adapter_session_end_clears_model_history() -> None:
    adapter = CodexAdapter()
    session_id = "sess-end-model"
    common = {"session_id": session_id, "cwd": "C:/work/AgentDesk", "tool_name": "Bash"}
    adapter.translate(
        {
            **common,
            "hook_event_name": "PreToolUse",
            "tool_input": {"command": "agy --model gemini-3.6-flash-high"},
        }
    )
    adapter.translate({**common, "hook_event_name": "SessionEnd"})
    after = adapter.translate({**common, "hook_event_name": "PreToolUse"})
    assert len(after.state.models) == 0


def test_codex_adapter_model_history_is_bounded_and_labels_are_limited(tmp_path) -> None:
    adapter = CodexAdapter()
    common = {
        "hook_event_name": "PreToolUse",
        "session_id": "sess-bounded-models",
        "cwd": "C:/work/AgentDesk",
        "tool_name": "Bash",
    }
    last = None
    for index in range(10):
        last = adapter.translate({**common, "model": f"custom-model-{index}-with-a-long-name"})

    assert last is not None
    assert len(last.state.models) == 8
    assert all(len(label) <= 32 for label in last.state.models)


def test_transcript_effort_accepts_only_bounded_turn_context_payload(tmp_path) -> None:
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        "\n".join(
            json.dumps(record)
            for record in (
                {"type": "user_message", "payload": {"effort": "high"}},
                {"type": "turn_context", "effort": "high"},
                {"type": "turn_context", "payload": {"effort": "low"}},
            )
        ),
        encoding="utf-8",
    )

    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "sess-transcript-effort",
            "cwd": "C:/work/AgentDesk",
            "model": "gpt-5.6-sol",
            "transcript_path": str(transcript),
        }
    )

    assert update.state.models == ("Sol Low",)


def test_get_model_base_name_and_has_effort_suffix() -> None:
    assert get_model_base_name("Luna High") == "Luna"
    assert get_model_base_name("Luna Medium") == "Luna"
    assert get_model_base_name("Luna Low") == "Luna"
    assert get_model_base_name("Luna") == "Luna"
    assert get_model_base_name("Gemini 3.6 Flash") == "Gemini 3.6 Flash"
    assert get_model_base_name("Claude Sonnet 4.6") == "Claude Sonnet 4.6"

    assert has_effort_suffix("Luna High") is True
    assert has_effort_suffix("Sol Low") is True
    assert has_effort_suffix("Luna") is False
    assert has_effort_suffix("Gemini 3.6 Flash") is False


def test_codex_adapter_effort_then_bare_does_not_duplicate() -> None:
    adapter = CodexAdapter()
    common = {"session_id": "sess-effort-bare", "cwd": "C:/work/AgentDesk", "tool_name": "Bash"}

    # 1. Receive model with effort -> "Luna High"
    u1 = adapter.translate(
        {
            **common,
            "hook_event_name": "PreToolUse",
            "model": "gpt-5.6-luna",
            "effort": "high",
        }
    )
    assert u1.state.models == ("Luna High",)

    # 2. Receive model without effort -> should NOT append "Luna"
    u2 = adapter.translate(
        {
            **common,
            "hook_event_name": "PostToolUse",
            "model": "gpt-5.6-luna",
        }
    )
    assert u2.state.models == ("Luna High",)


def test_codex_adapter_bare_then_effort_upgrades_in_place() -> None:
    adapter = CodexAdapter()
    common = {"session_id": "sess-bare-effort", "cwd": "C:/work/AgentDesk", "tool_name": "Bash"}

    # 1. Receive model without effort -> "Luna"
    u1 = adapter.translate(
        {
            **common,
            "hook_event_name": "PreToolUse",
            "model": "gpt-5.6-luna",
        }
    )
    assert u1.state.models == ("Luna",)

    # 2. Receive model with effort -> upgraded in place to "Luna High"
    u2 = adapter.translate(
        {
            **common,
            "hook_event_name": "PostToolUse",
            "model": "gpt-5.6-luna",
            "effort": "high",
        }
    )
    assert u2.state.models == ("Luna High",)


def test_codex_adapter_bare_then_effort_preserves_position_with_other_models() -> None:
    adapter = CodexAdapter()
    common = {"session_id": "sess-order-upgrade", "cwd": "C:/work/AgentDesk", "tool_name": "Bash"}

    # 1. Bare model "Luna"
    adapter.translate({**common, "hook_event_name": "PreToolUse", "model": "gpt-5.6-luna"})
    # 2. Another model "Gemini 3.6 Flash"
    adapter.translate(
        {
            **common,
            "hook_event_name": "PreToolUse",
            "tool_input": {"command": "agy --model gemini-3.6-flash"},
        }
    )
    # 3. Another model "Claude Sonnet 4.6"
    adapter.translate(
        {
            **common,
            "hook_event_name": "PreToolUse",
            "tool_input": {"command": "agy --model claude-sonnet-4-6"},
        }
    )
    # 4. Effort model "gpt-5.6-luna" with high effort
    u4 = adapter.translate(
        {
            **common,
            "hook_event_name": "PostToolUse",
            "model": "gpt-5.6-luna",
            "effort": "high",
        }
    )

    assert u4.state.models == ("Luna High", "Gemini 3.6 Flash", "Claude Sonnet 4.6")


# --- AntigravityUsageData payload decimal formatting


def test_antigravity_usage_data_payload_decimal_percent() -> None:
    data = AntigravityUsageData(
        weekly_remaining_percent=96,
        gemini_five_hour_remaining_percent=63.56,
        gemini_five_hour_refresh_text="Refreshes in 4h 30m",
        claude_five_hour_remaining_percent=78.1,
        claude_five_hour_refresh_text="Refreshes in 1h 32m",
    )
    p = data.payload()
    assert p["gemini_five_hour_remaining_percent"] == 63.56
    assert p["claude_five_hour_remaining_percent"] == 78.1


def test_antigravity_usage_data_payload_integer_percent() -> None:
    data = AntigravityUsageData(
        weekly_remaining_percent=96,
        gemini_five_hour_remaining_percent=0.0,
        claude_five_hour_remaining_percent=100.0,
    )
    p = data.payload()
    assert p["gemini_five_hour_remaining_percent"] == 0.0
    assert p["claude_five_hour_remaining_percent"] == 100.0


# --- _clamp_percent decimal preservation


def test_clamp_percent_preserves_decimals() -> None:
    assert _clamp_percent(63.56) == 63.56
    assert _clamp_percent(78.1) == 78.1


def test_clamp_percent_strips_trailing_zeros() -> None:
    assert _clamp_percent(78.10) == 78.1
    assert _clamp_percent(100.00) == 100.0
    assert _clamp_percent(0.0) == 0.0


def test_clamp_percent_clamps_bounds() -> None:
    assert _clamp_percent(-5.0) == 0.0
    assert _clamp_percent(105.0) == 100.0


# --- parse_antigravity_usage per-provider Gemini/Claude extraction

ANTIGRAVITY_MULTI_PROVIDER_SAMPLE = r"""
GEMINI MODELS
  Models within this group: Gemini Flash, Gemini Pro
Weekly Limit Remaining
96% remaining · Refreshes in 141h 33m
Five Hour Limit Remaining
63.56% remaining · Refreshes in 4h 30m
CLAUDE AND GPT MODELS
Models within this group: Claude Opus, Claude Sonnet, GPT-OSS
Weekly Limit Remaining
Quota available
Five Hour Limit Remaining
78.19% remaining · Refreshes in 1h 32m
"""


def test_parse_antigravity_gemini_five_hour_decimal() -> None:
    snapshot = parse_antigravity_usage(ANTIGRAVITY_MULTI_PROVIDER_SAMPLE)
    assert snapshot is not None
    assert snapshot.gemini_five_hour_remaining_percent == 63.56
    assert snapshot.gemini_five_hour_refresh_text == "Refreshes in 4h 30m"


def test_parse_antigravity_claude_five_hour_decimal() -> None:
    snapshot = parse_antigravity_usage(ANTIGRAVITY_MULTI_PROVIDER_SAMPLE)
    assert snapshot is not None
    assert snapshot.claude_five_hour_remaining_percent == 78.19
    assert snapshot.claude_five_hour_refresh_text == "Refreshes in 1h 32m"


def test_parse_antigravity_no_claude_returns_none() -> None:
    sample = """
GEMINI MODELS
Five Hour Limit Remaining
63.56% remaining · Refreshes in 4h 30m
Weekly Limit Remaining
96% remaining · Refreshes in 141h 33m
"""
    snapshot = parse_antigravity_usage(sample)
    assert snapshot is not None
    assert snapshot.gemini_five_hour_remaining_percent == 63.56
    assert snapshot.claude_five_hour_remaining_percent is None
