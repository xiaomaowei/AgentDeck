from agentdeck_bridge.usage import (
    AntigravityUsage,
    CodexUsage,
    UsageSnapshot,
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
    assert snapshot.reset_date == "8/8"
    assert snapshot.reset_available == 1
    assert snapshot.weekly_remaining_percent == 74
    assert snapshot.reset_text.startswith("8/8 ") and ":" in snapshot.reset_text


def test_parse_usage_rejects_missing_primary_window() -> None:
    assert parse_usage({"rate_limit": {}}) is None


def test_parse_antigravity_usage_supports_ansi_and_multiple_quota_groups() -> None:
    snapshot = parse_antigravity_usage(ANTIGRAVITY_SAMPLE)

    assert snapshot is not None
    assert snapshot.provider == "antigravity"
    assert snapshot.model_label == "Gemini Flash, Gemini Pro"
    assert snapshot.weekly_remaining_percent == 96
    assert snapshot.weekly_refresh_text == "Refreshes in 141h 33m"
    assert snapshot.five_hour_remaining_percent == 78
    assert snapshot.five_hour_refresh_text == "Refreshes in 4m"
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
