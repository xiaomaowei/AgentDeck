from typing import Any

from agentdeck_bridge.usage import (
    AntigravityUsage,
    CodexUsage,
    UsageSnapshot,
    _strip_terminal_control,
    bounded_append,
    parse_antigravity_usage,
    parse_usage,
)

ANTIGRAVITY_SAMPLE = """
\x1b[36mGEMINI MODELS\x1b[0m
  Models within this group: Gemini Flash, Gemini Pro
Weekly Limit Remaining
[████████████████████████████████████████████████] 96.26%
96% remaining · Refreshes in 141h 33m
Five Hour Limit Remaining
[████████████████████████████████████████        ] 78.19%
78% remaining · Refreshes in 4m
CLAUDE AND GPT MODELS
Models within this group: Claude Opus, Claude Sonnet, GPT-OSS
Weekly Limit Remaining
[████████████████████████████████████████████████] 100.00%
Quota available
"""


def test_parse_usage_creates_idle_screen_snapshot() -> None:
    snapshot = parse_usage(
        {
            "rate_limit": {
                "primary_window": {
                    "used_percent": 26,
                    "reset_at": 1786190400,
                }
            },
            "rate_limit_reset_credits": {
                "available_count": 1,
                "applicable_available_count": 0,
            },
        }
    )

    assert snapshot is not None
    assert snapshot.remaining_percent == 74
    assert type(snapshot.remaining_percent) is int
    assert snapshot.reset_date == "8/8"
    assert snapshot.reset_available == 1
    assert snapshot.weekly_remaining_percent == 74
    assert type(snapshot.weekly_remaining_percent) is int
    assert snapshot.reset_text.startswith("8/8 ") and ":" in snapshot.reset_text


def test_parse_usage_rejects_missing_primary_window() -> None:
    assert parse_usage({"rate_limit": {}}) is None


def test_parse_antigravity_usage_supports_ansi_and_multiple_quota_groups() -> None:
    snapshot = parse_antigravity_usage(ANTIGRAVITY_SAMPLE)

    assert snapshot is not None
    assert snapshot.provider == "antigravity"
    assert snapshot.model_label == "Gemini Flash, Gemini Pro"
    assert snapshot.remaining_percent == 96
    assert type(snapshot.remaining_percent) is int
    assert snapshot.weekly_remaining_percent == 96
    assert type(snapshot.weekly_remaining_percent) is int
    assert snapshot.weekly_refresh_text == "Refreshes in 141h 33m"
    assert snapshot.five_hour_remaining_percent == 78
    assert type(snapshot.five_hour_remaining_percent) is int
    assert snapshot.five_hour_refresh_text == "Refreshes in 4m"
    assert snapshot.gemini_five_hour_remaining_percent == 78.19
    assert type(snapshot.gemini_five_hour_remaining_percent) is float
    assert snapshot.buckets[0].remaining_percent == 96.26
    assert type(snapshot.buckets[0].remaining_percent) is float
    assert snapshot.buckets[-1].label == "CLAUDE AND GPT MODELS weekly"
    assert snapshot.buckets[-1].refresh_text == "Quota available"


async def test_antigravity_usage_caches_successful_runner_result() -> None:
    calls = 0

    def runner() -> str:
        nonlocal calls
        calls += 1
        return ANTIGRAVITY_SAMPLE

    usage = AntigravityUsage(runner=runner)
    first = await usage.current()
    second = await usage.current()

    assert first == second
    assert calls == 1


async def test_antigravity_usage_keeps_last_snapshot_after_runner_failure() -> None:
    results = iter([ANTIGRAVITY_SAMPLE, None])
    usage = AntigravityUsage(runner=lambda: next(results))

    first = usage._current()
    usage._fetched_at = 0
    usage._retry_at = 0
    second = usage._current()

    assert first is not None
    assert second == first


def test_usage_retries_after_an_empty_first_fetch() -> None:
    snapshot = UsageSnapshot(remaining_percent=74, reset_date="8/8", reset_available=1)
    results = iter([None, snapshot])
    usage = CodexUsage()
    usage._fetch = lambda: next(results)  # type: ignore[method-assign]

    assert usage._current() is None
    usage._retry_at = 0
    assert usage._current() == snapshot


def test_antigravity_usage_rejects_non_quota_runner_output() -> None:
    usage = AntigravityUsage(runner=lambda: "The /usage command shows quota information.")

    assert usage._fetch() is None


def test_bounded_append_preserves_short_buffer() -> None:
    buf = bounded_append("hello ", "world", max_length=100)
    assert buf == "hello world"


def test_bounded_append_truncates_front_when_capacity_exceeded() -> None:
    buf = bounded_append("abcdef", "ghij", max_length=5)
    assert buf == "fghij"


def test_bounded_append_preserves_cross_chunk_ansi_sequences() -> None:
    chunk1 = "text \x1b["
    chunk2 = "31mRED\x1b[0m text"
    combined = bounded_append(chunk1, chunk2, max_length=100)
    assert _strip_terminal_control(combined) == "text RED text"


CLAUDE_ONLY_SAMPLE = """
CLAUDE AND GPT MODELS
Models within this group: Claude Opus, Claude Sonnet, GPT-OSS
Weekly Limit Remaining
[████████████████████████████████████████        ] 100.00%
100% remaining · Quota available
Five Hour Limit Remaining
[████████████████████████████████████████        ] 100.00%
100% remaining · Quota available
"""


async def test_antigravity_usage_merges_partial_snapshot_preserving_cached_provider() -> None:
    results = iter([ANTIGRAVITY_SAMPLE, CLAUDE_ONLY_SAMPLE])
    usage = AntigravityUsage(runner=lambda: next(results))

    first = await usage.current()
    assert first is not None
    assert first.gemini_five_hour_remaining_percent == 78.19
    assert first.gemini_five_hour_refresh_text == "Refreshes in 4m"

    usage.invalidate()
    second = await usage.current()
    assert second is not None
    assert second.gemini_five_hour_remaining_percent == 78.19
    assert second.gemini_five_hour_refresh_text == "Refreshes in 4m"
    assert second.claude_five_hour_remaining_percent == 100.0


def test_antigravity_usage_run_cli_waits_for_dual_providers(monkeypatch: Any) -> None:
    import sys
    from unittest.mock import MagicMock

    gemini_chunk = """
? for shortcuts
GEMINI MODELS
Weekly Limit Remaining
96% remaining
Five Hour Limit Remaining
78% remaining
"""
    claude_weekly_chunk = """
CLAUDE AND GPT MODELS
Weekly Limit Remaining
100% remaining
"""
    claude_five_hour_chunk = """
Five Hour Limit Remaining
85% remaining
"""

    mock_process = MagicMock()
    mock_process.isalive.side_effect = [True, True, True, False]
    mock_process.read.side_effect = [gemini_chunk, claude_weekly_chunk, claude_five_hour_chunk, ""]

    class MockPtyProcess:
        @classmethod
        def spawn(cls, *args: Any, **kwargs: Any) -> MagicMock:
            return mock_process

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("os.name", "nt")

    import winpty

    monkeypatch.setattr(winpty, "PtyProcess", MockPtyProcess)

    usage = AntigravityUsage(timeout=5.0)
    output = usage._run_cli()

    assert "GEMINI MODELS" in output
    assert "CLAUDE AND GPT MODELS" in output
    assert "Five Hour Limit Remaining" in output
    assert "85% remaining" in output


CONTAMINATED_GEMINI_SAMPLE = """
? for shortcuts · ? help · Gemini 3.6 Flash · mediuGEMINI MODELS
  Models within this group: Gemini Flash, Gemini Pro
Weekly Limit Remaining
[████████████████████████████████████████████████] 66.00%
66% remaining · Refreshes in 84h 53m
Five Hour Limit Remaining
[████████████████████████████████████████        ] 73.00%
73% remaining · Refreshes in 3h 1m
CLAUDE AND GPT MODELS
  Models within this group: Claude Opus, Claude Sonnet, GPT-OSS
Weekly Limit Remaining
[████████████████████████████████████████████████] 100.00%
100% remaining · Quota available
Five Hour Limit Remaining
[████████████████████████████████████████        ] 85.00%
85% remaining · Quota available
"""


def test_parse_antigravity_usage_handles_contaminated_gemini_heading() -> None:
    snapshot = parse_antigravity_usage(CONTAMINATED_GEMINI_SAMPLE)

    assert snapshot is not None
    assert snapshot.provider == "antigravity"
    assert snapshot.model_label == "Gemini Flash, Gemini Pro"
    assert snapshot.gemini_five_hour_remaining_percent == 73.0
    assert snapshot.gemini_five_hour_refresh_text == "Refreshes in 3h 1m"
    assert snapshot.claude_five_hour_remaining_percent == 85.0
    assert snapshot.claude_five_hour_refresh_text == "Quota available"
    assert snapshot.five_hour_remaining_percent == 73
    assert snapshot.weekly_remaining_percent == 66
