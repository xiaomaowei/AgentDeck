import asyncio
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any

import agentdeck_bridge.server as server_module
from agentdeck_bridge.models import AgentState, AgentStatus, DeviceAction
from agentdeck_bridge.server import BridgeService, BridgeSettings
from agentdeck_bridge.usage import UsageSnapshot


class FakeUsb:
    connected = True
    port = "COM3"

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []

    async def send_json(self, data: dict[str, Any]) -> bool:
        self.messages.append(data)
        return True


class FakeUsage:
    async def current(self) -> UsageSnapshot:
        return UsageSnapshot(remaining_percent=74, reset_date="8/8", reset_available=1)


class CountingUsage(FakeUsage):
    def __init__(self) -> None:
        self.calls = 0

    async def current(self) -> UsageSnapshot:
        self.calls += 1
        return await super().current()


class FakeAntigravityUsage:
    async def current(self) -> UsageSnapshot:
        return UsageSnapshot(
            remaining_percent=96,
            reset_date="",
            reset_available=0,
            provider="antigravity",
            model_label="Gemini Flash",
            weekly_remaining_percent=96,
            weekly_refresh_text="Refreshes in 141h 33m",
            five_hour_remaining_percent=78,
            five_hour_refresh_text="Refreshes in 4m",
        )


class UnavailableAntigravityUsage:
    async def current(self) -> None:
        return None


def make_state(session_id: str, project_id: str) -> AgentState:
    return AgentState(
        agent="codex",
        session_id=session_id,
        project=project_id.rsplit("/", maxsplit=1)[-1],
        conversation_name=None,
        status=AgentStatus.WORKING,
        message="Working",
        started_at=datetime.now(UTC),
        project_id=project_id,
    )


async def test_usb_next_action_changes_session_and_sends_result() -> None:
    service = BridgeService()
    usb = FakeUsb()
    service.usb = usb  # type: ignore[assignment]
    first = await service.store.upsert(make_state("one", "C:/work/alpha"))
    await service.store.upsert(make_state("two", "C:/work/alpha"))

    await service._handle_usb_message(
        {
            "version": "1.0",
            "type": "action",
            "id": "action-1",
            "timestamp": None,
            "payload": {"action": "next", "target_id": None},
        }
    )

    assert await service.store.current() is first
    assert [message["type"] for message in usb.messages] == ["action_result", "state"]


async def test_usb_next_project_action_changes_project() -> None:
    service = BridgeService()
    usb = FakeUsb()
    service.usb = usb  # type: ignore[assignment]
    first = await service.store.upsert(make_state("one", "C:/work/alpha"))
    await service.store.upsert(make_state("two", "C:/work/bravo"))

    await service._handle_usb_message(
        {
            "version": "1.0",
            "type": "action",
            "id": "action-1",
            "timestamp": None,
            "payload": {"action": "next_project", "target_id": None},
        }
    )

    assert await service.store.current() is first


async def test_usb_ping_receives_pong() -> None:
    service = BridgeService()
    usb = FakeUsb()
    service.usb = usb  # type: ignore[assignment]

    await service._handle_usb_message(
        {
            "version": "1.0",
            "type": "ping",
            "id": "ping-1",
            "timestamp": None,
            "payload": {},
        }
    )

    assert [message["type"] for message in usb.messages] == ["pong"]


async def test_usb_pong_is_ignored() -> None:
    service = BridgeService()
    usb = FakeUsb()
    service.usb = usb  # type: ignore[assignment]

    await service._handle_usb_message(
        {
            "version": "1.0",
            "type": "pong",
            "id": "pong-1",
            "timestamp": None,
            "payload": {},
        }
    )

    assert usb.messages == []


async def test_idle_state_includes_usage_snapshot() -> None:
    service = BridgeService()
    service.usage = FakeUsage()  # type: ignore[assignment]
    state = make_state("one", "C:/work/alpha")
    state.status = AgentStatus.IDLE

    await service._attach_idle_usage(state)

    assert state.payload()["usage_remaining_percent"] == 74
    assert state.payload()["usage_reset_date"] == "8/8"
    assert state.payload()["usage_reset_available"] == 1


async def test_usb_usage_action_adds_usage_to_active_state() -> None:
    service = BridgeService()
    service.usage = FakeUsage()  # type: ignore[assignment]
    usb = FakeUsb()
    service.usb = usb  # type: ignore[assignment]
    state = await service.store.upsert(make_state("one", "C:/work/alpha"))

    await service._handle_usb_message(
        {
            "version": "1.0",
            "type": "action",
            "id": "action-1",
            "timestamp": None,
            "payload": {"action": "usage", "target_id": None},
        }
    )

    assert state.payload()["usage_remaining_percent"] == 74
    assert usb.messages[-1]["type"] == "state"
    assert usb.messages[-1]["payload"]["usage_provider"] == "codex"


async def test_dashboard_snapshot_lists_projects_and_current_state() -> None:
    service = BridgeService()
    await service.store.upsert(make_state("one", "C:/work/alpha"))
    current = await service.store.upsert(make_state("two", "C:/work/bravo"))

    dashboard = await service._dashboard_snapshot()

    assert dashboard["version"] == "1.0"
    assert dashboard["current"]["id"] == current.id
    assert [item["payload"]["project"] for item in dashboard["projects"]] == [
        "alpha",
        "bravo",
    ]


async def test_mobile_action_changes_project_without_usb_result() -> None:
    service = BridgeService()
    first = await service.store.upsert(make_state("one", "C:/work/alpha"))
    await service.store.upsert(make_state("two", "C:/work/bravo"))

    accepted = await service._apply_action(DeviceAction.NEXT_PROJECT, None)

    assert accepted is True
    assert await service.store.current() is first


async def test_usb_reconnect_refreshes_existing_idle_usage_state() -> None:
    service = BridgeService()
    service.usage = FakeUsage()  # type: ignore[assignment]
    usb = FakeUsb()
    service.usb = usb  # type: ignore[assignment]
    state = make_state("one", "C:/work/alpha")
    state.status = AgentStatus.IDLE
    await service.store.upsert(state)

    await service._usb_connected()

    assert usb.messages[0]["type"] == "ping"
    assert usb.messages[-1]["type"] == "state"
    assert usb.messages[-1]["payload"]["usage_remaining_percent"] == 74


async def test_usage_refresh_loop_refreshes_idle_provider(monkeypatch) -> None:
    service = BridgeService(BridgeSettings(usb_enabled=True))
    usage = CountingUsage()
    service.usage = usage  # type: ignore[assignment]
    service.antigravity_usage = FakeAntigravityUsage()  # type: ignore[assignment]
    usb = FakeUsb()
    service.usb = usb  # type: ignore[assignment]
    state = make_state("one", "C:/work/alpha")
    state.status = AgentStatus.IDLE
    await service.store.upsert(state)

    monkeypatch.setattr(server_module, "USAGE_REFRESH_SECONDS", 0.01)
    task = asyncio.create_task(service._usage_refresh_loop())
    try:
        await asyncio.sleep(0.08)
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    assert usage.calls >= 1
    assert usb.messages[-1]["type"] == "state"


async def test_usb_usage_next_cycles_provider_and_attaches_antigravity_usage() -> None:
    service = BridgeService()
    service.usage = FakeUsage()  # type: ignore[assignment]
    service.antigravity_usage = FakeAntigravityUsage()  # type: ignore[assignment]
    usb = FakeUsb()
    service.usb = usb  # type: ignore[assignment]
    state = await service.store.upsert(make_state("one", "C:/work/alpha"))

    await service._handle_usb_message(
        {
            "version": "1.0",
            "type": "action",
            "id": "action-1",
            "timestamp": None,
            "payload": {"action": "usage_next", "target_id": None},
        }
    )

    payload = state.payload()
    assert service.usage_provider == "antigravity"
    assert payload["usage_provider"] == "antigravity"
    assert payload["usage_weekly_remaining_percent"] == 96
    assert payload["usage_five_hour_remaining_percent"] == 78
    assert usb.messages[0]["payload"]["action"] == "usage_next"


async def test_usb_usage_next_keeps_antigravity_provider_when_quota_is_unavailable() -> None:
    service = BridgeService()
    service.antigravity_usage = UnavailableAntigravityUsage()  # type: ignore[assignment]
    usb = FakeUsb()
    service.usb = usb  # type: ignore[assignment]
    state = await service.store.upsert(make_state("one", "C:/work/alpha"))

    await service._handle_usb_message(
        {
            "version": "1.0",
            "type": "action",
            "id": "action-2",
            "timestamp": None,
            "payload": {"action": "usage_next", "target_id": None},
        }
    )

    assert service.usage_provider == "antigravity"
    assert state.payload()["usage_provider"] == "antigravity"
    assert "usage_remaining_percent" not in state.payload()
    assert usb.messages[-1]["payload"]["usage_provider"] == "antigravity"
