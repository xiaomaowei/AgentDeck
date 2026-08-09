"""Tests for command tool preview label formatting in current_turn and recent_events."""

from agentdeck_bridge.adapters.codex import MAX_MESSAGE_LENGTH, CodexAdapter
from agentdeck_bridge.models import TurnItemKind, TurnItemPhase

REPO_ROOT = "C:/work/AgentDeck"


def test_current_turn_pre_tool_use_command_preview() -> None:
    """PreToolUse with command input sets item.label to '正在執行 {preview}'."""
    adapter = CodexAdapter()
    session = "session-cmd-preview-1"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Run git status",
        }
    )

    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "git status --short"},
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    tool_items = [i for i in turn.items if i.kind == TurnItemKind.TOOL]
    assert len(tool_items) == 1
    item = tool_items[0]
    assert item.phase == TurnItemPhase.RUNNING
    assert item.label == "正在執行 git status --short"


def test_current_turn_post_tool_use_updates_to_executed_same_item() -> None:
    """PostToolUse updates existing item label to '已執行 {preview}' with same item ID."""
    adapter = CodexAdapter()
    session = "session-cmd-preview-2"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Run git status",
        }
    )

    tool_payload = {
        "session_id": session,
        "cwd": REPO_ROOT,
        "tool_name": "Bash",
        "tool_input": {"command": "git status --short"},
    }

    pre = adapter.translate({**tool_payload, "hook_event_name": "PreToolUse"})
    pre_turn = pre.state.current_turn
    assert pre_turn is not None
    pre_item = [i for i in pre_turn.items if i.kind == TurnItemKind.TOOL][0]
    assert pre_item.label == "正在執行 git status --short"
    pre_id = pre_item.id

    post = adapter.translate({**tool_payload, "hook_event_name": "PostToolUse"})
    post_turn = post.state.current_turn
    assert post_turn is not None
    post_items = [i for i in post_turn.items if i.kind == TurnItemKind.TOOL]
    assert len(post_items) == 1
    assert post_items[0].id == pre_id
    assert post_items[0].phase == TurnItemPhase.COMPLETED
    assert post_items[0].label == "已執行 git status --short"


def test_sensitive_command_in_current_turn_redacts_secrets() -> None:
    """Sensitive parameters in command tool are redacted in current_turn item label."""
    adapter = CodexAdapter()
    session = "session-sensitive-cmd"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Clone repo with token",
        }
    )

    secret = "ghp_1234567890secrettokenabcdef"
    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {
                "command": f"git clone https://x-access-token:{secret}@github.com/org/repo.git"
            },
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    item = [i for i in turn.items if i.kind == TurnItemKind.TOOL][0]
    assert secret not in item.label
    assert "<redacted>" in item.label
    assert item.label.startswith("正在執行 git clone ")


def test_long_command_label_is_bounded() -> None:
    """Very long command line label is bounded to MAX_MESSAGE_LENGTH."""
    adapter = CodexAdapter()
    session = "session-long-cmd"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Run long command",
        }
    )

    long_cmd = "echo " + ("very_long_argument_" * 20)
    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": long_cmd},
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    item = [i for i in turn.items if i.kind == TurnItemKind.TOOL][0]
    assert len(item.label) <= MAX_MESSAGE_LENGTH
    assert item.label.startswith("正在執行 echo ")


def test_recent_events_command_preview_behavior() -> None:
    """recent_events command tool labels remain consistent with redaction and previews."""
    adapter = CodexAdapter()
    session = "session-recent-cmd"

    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "git diff"},
        }
    )

    assert len(update.state.recent_events) == 1
    event = update.state.recent_events[0]
    assert event.kind == "command"
    assert event.label == "正在執行 git diff"
