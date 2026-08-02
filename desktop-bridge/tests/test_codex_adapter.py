from agentdeck_bridge.adapters.codex import CodexAdapter
from agentdeck_bridge.models import AgentStatus, DeviceAction


def test_permission_request_becomes_provider_neutral_waiting_state() -> None:
    update = CodexAdapter().translate(
        {
            "hook_event_name": "PermissionRequest",
            "session_id": "session-1",
            "turn_id": "turn-1",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "tool_input": {"description": "Run firmware build"},
        }
    )

    assert update.waits_for_action is True
    assert update.state.status is AgentStatus.WAITING
    assert update.state.project == "AgentDeck"
    assert update.state.actions == (DeviceAction.APPROVE, DeviceAction.REJECT)


def test_codex_action_response_uses_official_permission_shape() -> None:
    response = CodexAdapter().action_response(DeviceAction.APPROVE)

    assert response["hookSpecificOutput"]["hookEventName"] == "PermissionRequest"
    assert response["hookSpecificOutput"]["decision"]["behavior"] == "allow"
