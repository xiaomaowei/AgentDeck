from datetime import UTC, datetime
from typing import Any

from agentdeck_bridge.models import AgentState, AgentStatus
from agentdeck_bridge.server import BridgeService


class FakeUsb:
    connected = True
    port = "COM3"

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []

    async def send_json(self, data: dict[str, Any]) -> bool:
        self.messages.append(data)
        return True


def make_state(session_id: str) -> AgentState:
    return AgentState(
        agent="codex",
        session_id=session_id,
        project=session_id,
        status=AgentStatus.WORKING,
        message="Working",
        started_at=datetime.now(UTC),
    )


async def test_usb_action_changes_current_state_and_sends_result() -> None:
    service = BridgeService()
    usb = FakeUsb()
    service.usb = usb  # type: ignore[assignment]
    first = await service.store.upsert(make_state("one"))
    await service.store.upsert(make_state("two"))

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
