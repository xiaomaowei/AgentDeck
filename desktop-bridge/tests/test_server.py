"""Regression tests for server.py event-driven usage refresh logic."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aiohttp.test_utils import TestClient, TestServer

from agentdeck_bridge.models import AgentState, AgentStatus
from agentdeck_bridge.server import BridgeService, BridgeSettings
from agentdeck_bridge.usage import UsageSnapshot

# ---------------------------------------------------------------------------
# Minimal fakes
# ---------------------------------------------------------------------------


class _FakeUsb:
    connected = False
    port = None

    async def send_json(self, data: dict[str, Any]) -> bool:
        return True


class _CountingUsage:
    """Usage reader that counts how many times current() was called."""

    def __init__(self, snap: UsageSnapshot) -> None:
        self._snap = snap
        self.calls = 0
        self._snapshot: UsageSnapshot | None = None
        self._fetched_at: float | None = None

    def invalidate(self) -> None:
        self._fetched_at = None

    async def current(self) -> UsageSnapshot:
        self.calls += 1
        self._snapshot = self._snap
        return self._snap


def _make_state(
    status: AgentStatus = AgentStatus.WORKING,
    project_id: str = "C:/work/Proj",
) -> AgentState:
    return AgentState(
        agent="codex",
        session_id="sess-1",
        project="Proj",
        conversation_name=None,
        status=status,
        message="msg",
        started_at=datetime.now(UTC),
        project_id=project_id,
    )


# ---------------------------------------------------------------------------
# Pure predicate unit tests
# ---------------------------------------------------------------------------


def test_is_completed_state_true_for_completed() -> None:
    state = _make_state(AgentStatus.COMPLETED)
    assert BridgeService._is_completed_state(state) is True


def test_is_completed_state_false_for_working() -> None:
    state = _make_state(AgentStatus.WORKING)
    assert BridgeService._is_completed_state(state) is False


def test_has_any_zero_percent_codex_weekly_zero() -> None:
    snap = UsageSnapshot(
        remaining_percent=0, reset_date="", reset_available=0, weekly_remaining_percent=0
    )
    assert BridgeService._has_any_zero_percent(snap, None) is True


def test_has_any_zero_percent_codex_weekly_nonzero() -> None:
    snap = UsageSnapshot(
        remaining_percent=50, reset_date="", reset_available=0, weekly_remaining_percent=50
    )
    assert BridgeService._has_any_zero_percent(snap, None) is False


def test_has_any_zero_percent_ag_weekly_zero() -> None:
    snap = UsageSnapshot(
        remaining_percent=0,
        reset_date="",
        reset_available=0,
        weekly_remaining_percent=0,
        provider="antigravity",
    )
    assert BridgeService._has_any_zero_percent(None, snap) is True


def test_has_any_zero_percent_ag_gemini_zero() -> None:
    snap = UsageSnapshot(
        remaining_percent=80,
        reset_date="",
        reset_available=0,
        weekly_remaining_percent=80,
        provider="antigravity",
        gemini_five_hour_remaining_percent=0,
        claude_five_hour_remaining_percent=50,
    )
    assert BridgeService._has_any_zero_percent(None, snap) is True


def test_has_any_zero_percent_ag_claude_zero() -> None:
    snap = UsageSnapshot(
        remaining_percent=80,
        reset_date="",
        reset_available=0,
        weekly_remaining_percent=80,
        provider="antigravity",
        gemini_five_hour_remaining_percent=60,
        claude_five_hour_remaining_percent=0,
    )
    assert BridgeService._has_any_zero_percent(None, snap) is True


def test_has_any_zero_percent_all_positive() -> None:
    codex = UsageSnapshot(
        remaining_percent=70,
        reset_date="",
        reset_available=0,
        weekly_remaining_percent=70,
    )
    ag = UsageSnapshot(
        remaining_percent=80,
        reset_date="",
        reset_available=0,
        weekly_remaining_percent=80,
        provider="antigravity",
        gemini_five_hour_remaining_percent=60,
        claude_five_hour_remaining_percent=45,
    )
    assert BridgeService._has_any_zero_percent(codex, ag) is False


# ---------------------------------------------------------------------------
# Integration: Stop/completed state schedules refresh without blocking
# ---------------------------------------------------------------------------


async def test_completed_state_triggers_event_refresh() -> None:
    """When a Stop hook is POSTed to /api/v1/hooks/codex:

    1. HTTP response 200 + {} returns immediately without waiting for background refresh.
    2. A background refresh task (_background_refresh_usage) is scheduled.
    """
    service = BridgeService(BridgeSettings(usb_enabled=False))

    from time import monotonic

    fresh_snap = UsageSnapshot(
        remaining_percent=80,
        reset_date="8/8",
        reset_available=0,
        weekly_remaining_percent=80,
    )
    service.usage._snapshot = fresh_snap  # type: ignore[attr-defined]
    service.usage._fetched_at = monotonic()  # type: ignore[attr-defined]
    service.antigravity_usage._snapshot = fresh_snap  # type: ignore[attr-defined]
    service.antigravity_usage._fetched_at = monotonic()  # type: ignore[attr-defined]

    started_event = asyncio.Event()
    release_event = asyncio.Event()
    calls = 0

    async def fake_background_refresh_usage() -> None:
        nonlocal calls
        calls += 1
        service._refreshing_usage = True
        started_event.set()
        try:
            await release_event.wait()
        finally:
            service._refreshing_usage = False

    service._background_refresh_usage = fake_background_refresh_usage  # type: ignore[assignment]

    app = service.create_app()
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        payload = {
            "hook_event_name": "Stop",
            "session_id": "sess-completed",
            "cwd": str(Path.cwd()),
            "last_assistant_message": "Task completed successfully.",
        }

        resp = await asyncio.wait_for(
            client.post("/api/v1/hooks/codex", json=payload),
            timeout=2.0,
        )
        assert resp.status == 200
        data = await resp.json()
        assert data == {}

        await asyncio.wait_for(started_event.wait(), timeout=2.0)
        assert started_event.is_set()
        assert calls == 1
    finally:
        release_event.set()
        await asyncio.sleep(0.01)
        await client.close()


async def test_zero_percent_snapshot_schedules_refresh() -> None:
    """When cache is fresh but shows 0%, a background refresh is scheduled.

    Covers the _has_any_zero_percent branch inside _attach_idle_usage.
    """
    service = BridgeService(BridgeSettings(usb_enabled=False))

    from time import monotonic

    zero_snap = UsageSnapshot(
        remaining_percent=0,
        reset_date="",
        reset_available=0,
        weekly_remaining_percent=0,
    )
    service.usage._snapshot = zero_snap  # type: ignore[attr-defined]
    service.usage._fetched_at = monotonic()  # type: ignore[attr-defined]
    service.antigravity_usage._snapshot = zero_snap  # type: ignore[attr-defined]
    service.antigravity_usage._fetched_at = monotonic()  # type: ignore[attr-defined]

    started_event = asyncio.Event()
    release_event = asyncio.Event()
    calls = 0

    async def fake_background_refresh_usage() -> None:
        nonlocal calls
        calls += 1
        service._refreshing_usage = True
        started_event.set()
        try:
            await release_event.wait()
        finally:
            service._refreshing_usage = False

    service._background_refresh_usage = fake_background_refresh_usage  # type: ignore[assignment]

    app = service.create_app()
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        payload = {
            "hook_event_name": "PreToolUse",
            "session_id": "sess-zero",
            "cwd": str(Path.cwd()),
            "tool_name": "Bash",
            "tool_input": {"command": "echo zero test"},
        }

        resp = await client.post("/api/v1/hooks/codex", json=payload)
        assert resp.status == 200

        await asyncio.wait_for(started_event.wait(), timeout=2.0)
        assert started_event.is_set()
        assert calls == 1
    finally:
        release_event.set()
        await asyncio.sleep(0.01)
        await client.close()


async def test_non_completed_all_positive_no_extra_refresh() -> None:
    """Non-completed state with fresh, all >0 usage must NOT schedule an extra event refresh."""
    service = BridgeService(BridgeSettings(usb_enabled=False))

    from time import monotonic

    positive_codex = UsageSnapshot(
        remaining_percent=75,
        reset_date="8/8",
        reset_available=0,
        weekly_remaining_percent=75,
    )
    positive_ag = UsageSnapshot(
        remaining_percent=80,
        reset_date="",
        reset_available=0,
        provider="antigravity",
        weekly_remaining_percent=80,
        gemini_five_hour_remaining_percent=70,
        claude_five_hour_remaining_percent=65,
    )
    service.usage._snapshot = positive_codex  # type: ignore[attr-defined]
    service.usage._fetched_at = monotonic()  # type: ignore[attr-defined]
    service.antigravity_usage._snapshot = positive_ag  # type: ignore[attr-defined]
    service.antigravity_usage._fetched_at = monotonic()  # type: ignore[attr-defined]

    calls = 0

    async def fake_background_refresh_usage() -> None:
        nonlocal calls
        calls += 1

    service._background_refresh_usage = fake_background_refresh_usage  # type: ignore[assignment]

    app = service.create_app()
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        working_payload = {
            "hook_event_name": "PreToolUse",
            "session_id": "sess-positive",
            "cwd": str(Path.cwd()),
            "tool_name": "Bash",
            "tool_input": {"command": "echo positive test"},
        }
        resp = await client.post("/api/v1/hooks/codex", json=working_payload)
        assert resp.status == 200

        await asyncio.sleep(0.05)

        assert calls == 0, f"Expected exactly 0 background refresh calls, got {calls}"
        assert not service._refreshing_usage, "refreshing_usage guard should be clear"
    finally:
        await client.close()


# ---------------------------------------------------------------------------
# Original regression: non-formal project permission request returns immediately
# ---------------------------------------------------------------------------


async def test_non_formal_project_permission_request_returns_immediately() -> None:
    service = BridgeService(BridgeSettings(usb_enabled=False))
    formal_state = AgentState(
        agent="codex",
        session_id="sess-formal",
        project="FormalProject",
        conversation_name=None,
        status=AgentStatus.WORKING,
        message="Running",
        started_at=datetime.now(UTC),
        project_id="C:/work/FormalProject",
    )
    await service.store.upsert(formal_state)

    app = service.create_app()
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        payload = {
            "hook_event_name": "PermissionRequest",
            "session_id": "sess-temp",
            "turn_id": "turn-1",
            "cwd": None,
            "tool_name": "Bash",
            "tool_input": {"description": "Temp command"},
        }

        resp = await client.post("/api/v1/hooks/codex", json=payload)
        assert resp.status == 200
        data = await resp.json()
        assert data == {}

        assert len(service.approvals._pending) == 0

        current = await service.store.current()
        assert current is formal_state
    finally:
        await client.close()
