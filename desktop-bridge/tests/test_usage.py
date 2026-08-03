from agentdeck_bridge.usage import UsageSnapshot, parse_usage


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

    assert snapshot == UsageSnapshot(remaining_percent=74, reset_date="8/8", reset_available=1)


def test_parse_usage_rejects_missing_primary_window() -> None:
    assert parse_usage({"rate_limit": {}}) is None
