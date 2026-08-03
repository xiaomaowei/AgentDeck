"""Local Codex usage snapshot for the idle device screen."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import Any
from urllib.request import Request, urlopen

USAGE_URL = "https://chatgpt.com/backend-api/wham/usage"
CACHE_SECONDS = 60.0


@dataclass(frozen=True, slots=True)
class UsageSnapshot:
    remaining_percent: int
    reset_date: str
    reset_available: int


def parse_usage(payload: dict[str, Any]) -> UsageSnapshot | None:
    rate_limit = payload.get("rate_limit")
    if not isinstance(rate_limit, dict):
        return None
    primary_window = rate_limit.get("primary_window")
    if not isinstance(primary_window, dict):
        return None
    used_percent = primary_window.get("used_percent")
    reset_at = primary_window.get("reset_at")
    if not isinstance(used_percent, int) or not isinstance(reset_at, int):
        return None

    reset_credits = payload.get("rate_limit_reset_credits")
    available = 0
    if isinstance(reset_credits, dict):
        available = reset_credits.get("available_count", 0)
    if not isinstance(available, int):
        available = 0

    reset = datetime.fromtimestamp(reset_at, UTC).astimezone()
    return UsageSnapshot(
        remaining_percent=max(0, min(100, 100 - used_percent)),
        reset_date=f"{reset.month}/{reset.day}",
        reset_available=max(0, available),
    )


class CodexUsage:
    """Reads the local Codex sign-in only when an idle update needs it."""

    def __init__(self) -> None:
        self._snapshot: UsageSnapshot | None = None
        self._fetched_at = 0.0

    async def current(self) -> UsageSnapshot | None:
        return await asyncio.to_thread(self._current)

    def _current(self) -> UsageSnapshot | None:
        if monotonic() - self._fetched_at < CACHE_SECONDS:
            return self._snapshot
        self._fetched_at = monotonic()
        snapshot = self._fetch()
        if snapshot is not None:
            self._snapshot = snapshot
        return self._snapshot

    @staticmethod
    def _fetch() -> UsageSnapshot | None:
        try:
            auth_path = Path.home() / ".codex" / "auth.json"
            auth = json.loads(auth_path.read_text(encoding="utf-8"))
            token = auth["tokens"]["access_token"]
            if not isinstance(token, str) or not token:
                return None
            request = Request(USAGE_URL, headers={"Authorization": f"Bearer {token}"})
            with urlopen(request, timeout=5) as response:  # noqa: S310 - fixed HTTPS endpoint
                payload = json.load(response)
            return parse_usage(payload) if isinstance(payload, dict) else None
        except (KeyError, OSError, TypeError, ValueError):
            return None
