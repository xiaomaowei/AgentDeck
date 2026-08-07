import pytest

from agentdeck_bridge.models import DeviceAction
from agentdeck_bridge.protocol import ProtocolError, parse_action


def test_parse_action() -> None:
    action, target_id = parse_action(
        {
            "version": "1.0",
            "type": "action",
            "id": "a1",
            "timestamp": "2026-08-02T12:00:00Z",
            "payload": {"action": "reject", "target_id": "approval-1"},
        }
    )

    assert action is DeviceAction.REJECT
    assert target_id == "approval-1"


def test_parse_action_rejects_unknown_version() -> None:
    with pytest.raises(ProtocolError):
        parse_action({"version": "2.0", "type": "action", "payload": {"action": "clear"}})


def test_parse_action_accepts_usage_provider_cycle() -> None:
    action, target_id = parse_action(
        {
            "version": "1.0",
            "type": "action",
            "id": "a2",
            "timestamp": None,
            "payload": {"action": "usage_next", "target_id": None},
        }
    )

    assert action is DeviceAction.USAGE_NEXT
    assert target_id is None
