import agentdeck_bridge.adapters.codex as codex_module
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


def test_stop_uses_compact_activity_summary() -> None:
    update = CodexAdapter().translate(
        {
            "hook_event_name": "Stop",
            "session_id": "session-1",
            "cwd": "C:/work/AgentDeck",
            "last_assistant_message": (
                "A long implementation report that does not fit on the device."
            ),
        }
    )

    assert update.state.status is AgentStatus.COMPLETED
    assert update.state.message == "Task completed"


def test_first_user_prompt_becomes_conversation_name() -> None:
    update = CodexAdapter().translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "session-1",
            "cwd": "C:/work/AgentDeck",
            "prompt": "  優化終端顯示界面  \n請調整狀態列",
        }
    )

    assert update.state.conversation_name == "優化終端顯示界面"


def test_attachment_metadata_is_not_conversation_name() -> None:
    update = CodexAdapter().translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "session-1",
            "cwd": "C:/work/AgentDeck",
            "prompt": (
                "# Files mentioned by the user:\n\n"
                "## photo.jpg: C:/Temp/photo.jpg\n\n"
                "## My request for Codex:\n\n"
                "這專案對話的名稱不對\n"
                '<image name=[Image #1] path="C:/Temp/photo.jpg">'
            ),
        }
    )

    assert update.state.conversation_name == "這專案對話的名稱不對"


def test_session_index_title_is_preferred(monkeypatch, tmp_path) -> None:
    index_path = tmp_path / "session_index.jsonl"
    index_path.write_text(
        '{"id":"session-index-1","thread_name":"優化終端顯示界面"}\n', encoding="utf-8"
    )
    monkeypatch.setattr(codex_module, "SESSION_INDEX_PATH", index_path)

    update = CodexAdapter().translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "session-index-1",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
        }
    )

    assert update.state.conversation_name == "優化終端顯示界面"
    assert update.state.conversation_name_source == "session_index"
