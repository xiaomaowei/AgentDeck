"""Tests for the current_turn feature (Task 1: Bridge current turn model).

Covers:
- Dashboard snapshots after UserPromptSubmit, PreToolUse, PostToolUse, PermissionRequest, Stop
- Commentary deduplication via stable msg IDs
- Stable tool merge (PreToolUse + PostToolUse share same item ID)
- Retention policy: commentary/final never evicted; at most 20 tool items
- Session reset/end behavior
- Legacy payload/schema backward compatibility
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agentdeck_bridge.adapters.codex import CodexAdapter
from agentdeck_bridge.models import (
    AgentStatus,
    CurrentTurn,
    TurnItemKind,
    TurnItemPhase,
)
from agentdeck_bridge.state import StateStore

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

REPO_ROOT = str(Path(__file__).parents[2])

BASE_EVENT = {
    "session_id": "session-turn-1",
    "cwd": REPO_ROOT,
}


def make_transcript(tmp_path: Path, msg_id: str, text: str) -> Path:
    """Write a minimal transcript JSONL file with one commentary record."""
    transcript = tmp_path / f"transcript_{msg_id}.jsonl"
    record = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "id": msg_id,
            "role": "assistant",
            "content": [{"type": "output_text", "text": text}],
            "phase": "commentary",
        },
    }
    transcript.write_text(f"{json.dumps(record)}\n", encoding="utf-8")
    return transcript


# ---------------------------------------------------------------------------
# 1. UserPromptSubmit creates a new turn
# ---------------------------------------------------------------------------


def test_user_prompt_submit_creates_turn() -> None:
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            **BASE_EVENT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Please fix the bug in models.py",
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    assert isinstance(turn, CurrentTurn)
    assert turn.id.startswith("turn_")
    assert turn.prompt == "Please fix the bug in models.py"
    assert turn.started_at.endswith("Z")
    assert turn.items == []


def test_user_prompt_submit_payload_contains_current_turn() -> None:
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            **BASE_EVENT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Snapshot test prompt",
        }
    )

    payload = update.state.payload()
    assert "current_turn" in payload
    ct = payload["current_turn"]
    assert ct["prompt"] == "Snapshot test prompt"
    assert ct["items"] == []
    assert "id" in ct
    assert "started_at" in ct


def test_user_prompt_submit_preserves_prompt_subject_to_length_limit() -> None:
    """Prompt stored verbatim up to MAX_TURN_PROMPT_LENGTH (8000 chars)."""
    adapter = CodexAdapter()
    long_prompt = "X" * 10000
    update = adapter.translate(
        {
            **BASE_EVENT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": long_prompt,
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    # The raw turn stores the full string; payload truncates to 8000
    payload = update.state.payload()
    assert len(payload["current_turn"]["prompt"]) == 8000


# ---------------------------------------------------------------------------
# 2. PreToolUse adds a tool item with phase=running
# ---------------------------------------------------------------------------


def test_pre_tool_use_adds_running_tool_item() -> None:
    adapter = CodexAdapter()
    session = "session-pre-tool"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Start task",
        }
    )

    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "CustomSearch",
            "tool_input": {"description": "Searching docs"},
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    tool_items = [i for i in turn.items if i.kind == TurnItemKind.TOOL]
    assert len(tool_items) == 1
    item = tool_items[0]
    assert item.phase == TurnItemPhase.RUNNING
    assert "Searching docs" in item.label
    assert item.id.startswith("tool_")


# ---------------------------------------------------------------------------
# 3. PostToolUse merges into the same item (stable ID)
# ---------------------------------------------------------------------------


def test_post_tool_use_merges_into_same_tool_item() -> None:
    adapter = CodexAdapter()
    session = "session-merge-tool"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Merge test",
        }
    )

    tool_input = {"description": "Building firmware"}
    pre = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "CustomBuild",
            "tool_input": tool_input,
        }
    )

    turn_after_pre = pre.state.current_turn
    assert turn_after_pre is not None
    pre_tool_items = [i for i in turn_after_pre.items if i.kind == TurnItemKind.TOOL]
    assert len(pre_tool_items) == 1
    pre_item_id = pre_tool_items[0].id
    assert pre_tool_items[0].phase == TurnItemPhase.RUNNING

    post = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PostToolUse",
            "tool_name": "CustomBuild",
            "tool_input": tool_input,
        }
    )

    turn_after_post = post.state.current_turn
    assert turn_after_post is not None
    post_tool_items = [i for i in turn_after_post.items if i.kind == TurnItemKind.TOOL]
    # Exactly 1 item — merged, not duplicated
    assert len(post_tool_items) == 1
    assert post_tool_items[0].id == pre_item_id
    assert post_tool_items[0].phase == TurnItemPhase.COMPLETED


# ---------------------------------------------------------------------------
# 4. PermissionRequest adds an approval item with phase=waiting
# ---------------------------------------------------------------------------


def test_permission_request_adds_approval_item() -> None:
    adapter = CodexAdapter()
    session = "session-approval"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Need approval",
        }
    )

    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PermissionRequest",
            "tool_name": "Bash",
            "tool_input": {"command": "rm -rf /tmp/test"},
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    approval_items = [i for i in turn.items if i.kind == TurnItemKind.APPROVAL]
    assert len(approval_items) == 1
    item = approval_items[0]
    assert item.phase == TurnItemPhase.WAITING
    assert item.id.startswith("approval_")


# ---------------------------------------------------------------------------
# 5. Stop adds final item and marks turn delivered
# ---------------------------------------------------------------------------


def test_stop_adds_final_item() -> None:
    adapter = CodexAdapter()
    session = "session-stop"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Do something",
        }
    )

    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "Stop",
            "last_assistant_message": "All done! Here is the result.",
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    final_items = [i for i in turn.items if i.kind == TurnItemKind.FINAL]
    assert len(final_items) == 1
    final = final_items[0]
    assert final.phase == TurnItemPhase.DELIVERED
    assert final.content == "All done! Here is the result."
    assert final.id == f"final_{turn.id}"


def test_stop_normalizes_crlf_in_final_content() -> None:
    adapter = CodexAdapter()
    session = "session-stop-crlf"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Test CRLF",
        }
    )

    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "Stop",
            "last_assistant_message": "Line 1\r\nLine 2\r\nDone.",
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    final = next(i for i in turn.items if i.kind == TurnItemKind.FINAL)
    assert "\r\n" not in (final.content or "")
    assert final.content == "Line 1\nLine 2\nDone."


# ---------------------------------------------------------------------------
# 6. Commentary deduplication
# ---------------------------------------------------------------------------


def test_commentary_dedupe_same_msg_id(tmp_path: Path) -> None:
    """Same msg_id in transcript should not produce a second commentary item."""
    adapter = CodexAdapter()
    session = "session-comm-dedup"
    transcript = make_transcript(tmp_path, "msg_dedup_1", "First thought")

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Dedup test",
        }
    )

    # First PreToolUse: commentary should appear
    u1 = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "transcript_path": str(transcript),
        }
    )

    turn1 = u1.state.current_turn
    assert turn1 is not None
    comm_items_1 = [i for i in turn1.items if i.kind == TurnItemKind.COMMENTARY]
    assert len(comm_items_1) == 1

    # Second PostToolUse with same transcript: commentary must NOT be re-added
    u2 = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "transcript_path": str(transcript),
        }
    )

    turn2 = u2.state.current_turn
    assert turn2 is not None
    comm_items_2 = [i for i in turn2.items if i.kind == TurnItemKind.COMMENTARY]
    assert len(comm_items_2) == 1  # still exactly 1


def test_new_commentary_msg_id_adds_item(tmp_path: Path) -> None:
    """New msg_id in transcript should add a second commentary item."""
    adapter = CodexAdapter()
    session = "session-comm-new"
    transcript = make_transcript(tmp_path, "msg_comm_1", "First")

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "New commentary test",
        }
    )

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "transcript_path": str(transcript),
        }
    )

    # Overwrite transcript with new msg_id
    transcript2 = make_transcript(tmp_path, "msg_comm_2", "Second")

    u2 = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "CustomTool",
            "transcript_path": str(transcript2),
        }
    )

    turn2 = u2.state.current_turn
    assert turn2 is not None
    comm_items = [i for i in turn2.items if i.kind == TurnItemKind.COMMENTARY]
    assert len(comm_items) == 2


# ---------------------------------------------------------------------------
# 7. Commentary items are inserted before tool items and are never evicted
# ---------------------------------------------------------------------------


def test_commentary_items_not_evicted_by_tool_items(tmp_path: Path) -> None:
    """Commentary and final items must survive the 20-tool retention limit."""
    adapter = CodexAdapter()
    session = "session-retain"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Retention test",
        }
    )

    # Add one commentary item
    transcript = make_transcript(tmp_path, "msg_retain_1", "Important commentary")
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Tool0",
            "transcript_path": str(transcript),
        }
    )

    # Add 22 more distinct tool items (each with unique tool_input so they get unique IDs)
    for i in range(1, 23):
        adapter.translate(
            {
                "session_id": session,
                "cwd": REPO_ROOT,
                "hook_event_name": "PreToolUse",
                "tool_name": f"ToolX_{i}",
                "tool_input": {"description": f"Tool step {i}"},
            }
        )

    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "Stop",
            "last_assistant_message": "Finished all tools.",
        }
    )

    turn = update.state.current_turn
    assert turn is not None

    commentary_items = [i for i in turn.items if i.kind == TurnItemKind.COMMENTARY]
    final_items = [i for i in turn.items if i.kind == TurnItemKind.FINAL]
    tool_items = [i for i in turn.items if i.kind in (TurnItemKind.TOOL, TurnItemKind.APPROVAL)]

    # Commentary and final are never evicted
    assert len(commentary_items) >= 1
    assert len(final_items) == 1
    # Tool items bounded to at most 20
    assert len(tool_items) <= 20


# ---------------------------------------------------------------------------
# 8. Session reset: new UserPromptSubmit starts fresh turn
# ---------------------------------------------------------------------------


def test_user_prompt_submit_resets_turn() -> None:
    adapter = CodexAdapter()
    session = "session-reset"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "First prompt",
        }
    )

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
        }
    )

    # New prompt → new turn
    update2 = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Second prompt",
        }
    )

    turn2 = update2.state.current_turn
    assert turn2 is not None
    assert turn2.prompt == "Second prompt"
    # Fresh turn: no items from previous turn
    assert turn2.items == []


# ---------------------------------------------------------------------------
# 9. Session end clears the current turn
# ---------------------------------------------------------------------------


def test_session_end_clears_current_turn() -> None:
    adapter = CodexAdapter()
    session = "session-end-turn"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Will be ended",
        }
    )

    end_update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "SessionEnd",
        }
    )

    # After SessionEnd, current_turn should be None (cleared from adapter cache)
    assert end_update.state.current_turn is None
    # Also verify _current_turns cache is cleaned
    assert session not in adapter._current_turns


# ---------------------------------------------------------------------------
# 10. Legacy payload compatibility: no current_turn field when None
# ---------------------------------------------------------------------------


def test_legacy_payload_no_current_turn_key_when_none() -> None:
    """When no UserPromptSubmit has been seen, payload must not include current_turn."""
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            **BASE_EVENT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
        }
    )

    payload = update.state.payload()
    # current_turn absent or None — backwards-compatible with old clients
    assert payload.get("current_turn") is None or "current_turn" not in payload


# ---------------------------------------------------------------------------
# 11. StateStore integration: current_turn preserved through upsert
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_state_store_preserves_current_turn_through_upsert() -> None:
    adapter = CodexAdapter()
    store = StateStore()

    u1 = adapter.translate(
        {
            **BASE_EVENT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Store integration test",
        }
    )
    state1 = await store.upsert(u1.state)
    assert state1.current_turn is not None
    assert state1.current_turn.prompt == "Store integration test"

    u2 = adapter.translate(
        {
            **BASE_EVENT,
            "hook_event_name": "PreToolUse",
            "tool_name": "CustomSearch",
            "tool_input": {"description": "Searching"},
        }
    )
    state2 = await store.upsert(u2.state)
    assert state2.current_turn is not None
    tool_items = [i for i in state2.current_turn.items if i.kind == TurnItemKind.TOOL]
    assert len(tool_items) == 1


# ---------------------------------------------------------------------------
# 12. Full lifecycle snapshot test
# ---------------------------------------------------------------------------


def test_full_lifecycle_snapshot(tmp_path: Path) -> None:
    """Simulate a complete turn and verify the dashboard payload snapshot."""
    adapter = CodexAdapter()
    session = "session-full-lifecycle"

    # Step 1: UserPromptSubmit
    u_submit = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Fix the authentication bug",
        }
    )
    assert u_submit.state.status == AgentStatus.WORKING
    turn = u_submit.state.current_turn
    assert turn is not None
    assert turn.prompt == "Fix the authentication bug"
    assert turn.items == []

    # Step 2: PreToolUse with commentary
    transcript = make_transcript(
        tmp_path, "msg_lifecycle_1", "I'll start by reading the auth module."
    )
    u_pre = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "FileRead",
            "tool_input": {"file_path": "/src/auth.py"},
            "transcript_path": str(transcript),
        }
    )
    turn = u_pre.state.current_turn
    assert turn is not None
    comm_items = [i for i in turn.items if i.kind == TurnItemKind.COMMENTARY]
    tool_items = [i for i in turn.items if i.kind == TurnItemKind.TOOL]
    assert len(comm_items) == 1
    assert comm_items[0].content == "I'll start by reading the auth module."
    assert len(tool_items) == 1
    assert tool_items[0].phase == TurnItemPhase.RUNNING
    pre_tool_id = tool_items[0].id

    # Step 3: PostToolUse — same tool merged
    u_post = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PostToolUse",
            "tool_name": "FileRead",
            "tool_input": {"file_path": "/src/auth.py"},
        }
    )
    turn = u_post.state.current_turn
    assert turn is not None
    tool_items_post = [i for i in turn.items if i.kind == TurnItemKind.TOOL]
    assert len(tool_items_post) == 1  # still 1, not 2
    assert tool_items_post[0].id == pre_tool_id
    assert tool_items_post[0].phase == TurnItemPhase.COMPLETED

    # Step 4: PermissionRequest
    u_perm = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PermissionRequest",
            "tool_name": "Bash",
            "tool_input": {"command": "patch auth.py"},
        }
    )
    turn = u_perm.state.current_turn
    assert turn is not None
    approval_items = [i for i in turn.items if i.kind == TurnItemKind.APPROVAL]
    assert len(approval_items) == 1
    assert approval_items[0].phase == TurnItemPhase.WAITING

    # Step 5: Stop
    u_stop = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "Stop",
            "last_assistant_message": "Bug fixed! The auth module now correctly validates tokens.",
        }
    )
    turn = u_stop.state.current_turn
    assert turn is not None
    final_items = [i for i in turn.items if i.kind == TurnItemKind.FINAL]
    assert len(final_items) == 1
    assert final_items[0].content == "Bug fixed! The auth module now correctly validates tokens."
    assert final_items[0].phase == TurnItemPhase.DELIVERED

    # Verify payload shape
    payload = u_stop.state.payload()
    ct = payload["current_turn"]
    assert ct["prompt"] == "Fix the authentication bug"
    item_kinds = {i["kind"] for i in ct["items"]}
    assert "commentary" in item_kinds
    assert "tool" in item_kinds
    assert "approval" in item_kinds
    assert "final" in item_kinds


# ---------------------------------------------------------------------------
# 13. Pre-UserPromptSubmit hooks don't crash (no turn yet)
# ---------------------------------------------------------------------------


def test_pre_tool_use_without_prior_prompt_is_noop() -> None:
    """PreToolUse before any UserPromptSubmit should not crash and produce no turn."""
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "session_id": "session-no-prompt",
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
        }
    )
    # No crash; current_turn remains None
    assert update.state.current_turn is None


# ---------------------------------------------------------------------------
# 14. Multiple sessions are independent
# ---------------------------------------------------------------------------


def test_multiple_sessions_have_independent_turns() -> None:
    adapter = CodexAdapter()

    adapter.translate(
        {
            "session_id": "session-A",
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Session A prompt",
        }
    )

    adapter.translate(
        {
            "session_id": "session-B",
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Session B prompt",
        }
    )

    # Add a tool event to session A only
    adapter.translate(
        {
            "session_id": "session-A",
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
        }
    )
    # Check session B still clean
    adapter.translate(
        {
            "session_id": "session-B",
            "cwd": REPO_ROOT,
            "hook_event_name": "Stop",
            "last_assistant_message": "Done B",
        }
    )

    turn_a = adapter._current_turns.get("session-A")
    assert turn_a is not None
    assert turn_a.prompt == "Session A prompt"
    tool_items_a = [i for i in turn_a.items if i.kind == TurnItemKind.TOOL]
    assert len(tool_items_a) >= 1

    turn_b = adapter._current_turns.get("session-B")
    assert turn_b is not None
    assert turn_b.prompt == "Session B prompt"
    final_items_b = [i for i in turn_b.items if i.kind == TurnItemKind.FINAL]
    assert len(final_items_b) == 1


# ---------------------------------------------------------------------------
# 15. Schema backward compatibility: existing fields still present
# ---------------------------------------------------------------------------


def test_existing_payload_fields_still_present() -> None:
    """current_turn must not displace or corrupt any existing payload fields."""
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            **BASE_EVENT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Schema compat test",
        }
    )

    payload = update.state.payload()
    # Core required fields from legacy schema must still be present
    for key in ("agent", "project", "status", "message", "elapsed", "requires_action", "actions"):
        assert key in payload, f"Missing expected field: {key}"


# ---------------------------------------------------------------------------
# 16. Review finding fixes tests
# ---------------------------------------------------------------------------


def test_two_sequential_identical_tool_calls_create_distinct_items() -> None:
    """Sequential identical Pre/Post pairs must become two distinct items."""
    adapter = CodexAdapter()
    session = "session-seq-identical"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Run identical commands",
        }
    )

    cmd_input = {"command": "echo test"}

    # Call 1
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": cmd_input,
        }
    )
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": cmd_input,
        }
    )

    # Call 2 (identical command)
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": cmd_input,
        }
    )
    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": cmd_input,
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    tool_items = [i for i in turn.items if i.kind == TurnItemKind.TOOL]
    assert len(tool_items) == 2
    assert tool_items[0].id != tool_items[1].id
    assert tool_items[0].phase == TurnItemPhase.COMPLETED
    assert tool_items[1].phase == TurnItemPhase.COMPLETED


def test_overlapping_identical_tool_calls_with_invocation_ids() -> None:
    """Hook-provided tool_use_id correctly pairs overlapping/out-of-order calls."""
    adapter = CodexAdapter()
    session = "session-overlap-ids"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Overlapping calls",
        }
    )

    # Pre Call 1 and Pre Call 2
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_use_id": "call_1",
            "tool_input": {"command": "echo test"},
        }
    )
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_use_id": "call_2",
            "tool_input": {"command": "echo test"},
        }
    )

    # Post Call 2 finishes first
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_use_id": "call_2",
        }
    )

    # Post Call 1 finishes second
    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_use_id": "call_1",
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    tool_items = [i for i in turn.items if i.kind == TurnItemKind.TOOL]
    assert len(tool_items) == 2
    item1 = next(i for i in tool_items if "call_1" in i.id)
    item2 = next(i for i in tool_items if "call_2" in i.id)
    assert item1.phase == TurnItemPhase.COMPLETED
    assert item2.phase == TurnItemPhase.COMPLETED


def test_commentary_and_tool_interleaving_order(tmp_path: Path) -> None:
    """Assert strict chronological order: commentary1, tool1, commentary2, tool2."""
    adapter = CodexAdapter()
    session = "session-interleave"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Interleave test",
        }
    )

    t1 = make_transcript(tmp_path, "msg_int_1", "Commentary 1")
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Tool1",
            "transcript_path": str(t1),
        }
    )
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PostToolUse",
            "tool_name": "Tool1",
        }
    )

    t2 = make_transcript(tmp_path, "msg_int_2", "Commentary 2")
    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "Tool2",
            "transcript_path": str(t2),
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    kinds = [i.kind for i in turn.items]
    assert kinds == [
        TurnItemKind.COMMENTARY,
        TurnItemKind.TOOL,
        TurnItemKind.COMMENTARY,
        TurnItemKind.TOOL,
    ]
    assert turn.items[0].content == "Commentary 1"
    assert turn.items[2].content == "Commentary 2"


def test_current_turns_cache_bounded_by_max_sessions_cache() -> None:
    """_current_turns cache is bounded by MAX_SESSIONS_CACHE (100)."""
    adapter = CodexAdapter()

    for i in range(110):
        adapter.translate(
            {
                "session_id": f"session-cache-{i}",
                "cwd": REPO_ROOT,
                "hook_event_name": "UserPromptSubmit",
                "prompt": f"Prompt {i}",
            }
        )

    assert len(adapter._current_turns) == 100
    assert "session-cache-0" not in adapter._current_turns
    assert "session-cache-109" in adapter._current_turns


def test_distinct_tool_calls_pre_a_pre_b_post_b_without_ids() -> None:
    """Post B matches Pre B by tool signature without completing Pre A."""
    adapter = CodexAdapter()
    session = "session-pre-a-b"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Run two distinct tools",
        }
    )

    # Pre A
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "ToolA",
            "tool_input": {"description": "Task A"},
        }
    )
    # Pre B
    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "ToolB",
            "tool_input": {"description": "Task B"},
        }
    )
    # Post B
    update = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PostToolUse",
            "tool_name": "ToolB",
            "tool_input": {"description": "Task B"},
        }
    )

    turn = update.state.current_turn
    assert turn is not None
    tool_items = [i for i in turn.items if i.kind == TurnItemKind.TOOL]
    assert len(tool_items) == 2

    item_a = next(
        i
        for i in tool_items
        if "Task A" in i.label or "ToolA" in i.label or i.id != tool_items[1].id
    )
    item_b = next(i for i in tool_items if "Task B" in i.label or "ToolB" in i.label)
    assert item_b.phase == TurnItemPhase.COMPLETED
    assert item_a.phase == TurnItemPhase.RUNNING


def test_permission_request_pre_post_lifecycle_leaves_tool_completed_and_none_running() -> None:
    """PermissionRequest -> PreToolUse -> PostToolUse lifecycle completes tool
    with no running/waiting tools remaining.
    """
    adapter = CodexAdapter()
    session = "session-permission-lifecycle"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Execute privileged command",
        }
    )

    cmd_input = {"command": "powershell.exe Remove-Item C:/temp/test"}

    # 1. PermissionRequest
    u_perm = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PermissionRequest",
            "tool_name": "powershell_command",
            "tool_input": cmd_input,
        }
    )
    turn_perm = u_perm.state.current_turn
    assert turn_perm is not None
    approval_items = [i for i in turn_perm.items if i.kind == TurnItemKind.APPROVAL]
    assert len(approval_items) == 1
    assert approval_items[0].phase == TurnItemPhase.WAITING

    # 2. PreToolUse
    u_pre = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PreToolUse",
            "tool_name": "powershell_command",
            "tool_input": cmd_input,
        }
    )
    turn_pre = u_pre.state.current_turn
    assert turn_pre is not None
    approval_items_pre = [i for i in turn_pre.items if i.kind == TurnItemKind.APPROVAL]
    tool_items_pre = [i for i in turn_pre.items if i.kind == TurnItemKind.TOOL]
    assert len(approval_items_pre) == 1
    assert approval_items_pre[0].phase == TurnItemPhase.DELIVERED
    assert len(tool_items_pre) == 1
    assert tool_items_pre[0].phase == TurnItemPhase.RUNNING

    # 3. PostToolUse
    u_post = adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "PostToolUse",
            "tool_name": "powershell_command",
            "tool_input": cmd_input,
        }
    )
    turn_post = u_post.state.current_turn
    assert turn_post is not None

    approval_items_post = [i for i in turn_post.items if i.kind == TurnItemKind.APPROVAL]
    tool_items_post = [i for i in turn_post.items if i.kind == TurnItemKind.TOOL]
    assert len(approval_items_post) == 1
    assert approval_items_post[0].phase == TurnItemPhase.DELIVERED
    assert len(tool_items_post) == 1
    assert tool_items_post[0].phase == TurnItemPhase.COMPLETED

    # Assert no tool/approval items remain running or waiting
    active_items = [
        i for i in turn_post.items if i.phase in (TurnItemPhase.RUNNING, TurnItemPhase.WAITING)
    ]
    assert len(active_items) == 0


def test_permission_request_pre_post_shared_tool_use_id_regression() -> None:
    """Regression test: PermissionRequest -> PreToolUse -> PostToolUse with shared tool_use_id
    asserts unique item IDs, approval delivered, tool completed, and no active items.
    """
    adapter = CodexAdapter()
    session = "session-shared-id-regression"

    adapter.translate(
        {
            "session_id": session,
            "cwd": REPO_ROOT,
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Run privileged command with shared call ID",
        }
    )

    call_id = "shared_call_123"
    tool_payload = {
        "session_id": session,
        "cwd": REPO_ROOT,
        "tool_name": "powershell_command",
        "tool_use_id": call_id,
        "tool_input": {"command": "Remove-Item -Recurse C:/Temp/TestDir"},
    }

    # 1. PermissionRequest
    adapter.translate({**tool_payload, "hook_event_name": "PermissionRequest"})

    # 2. PreToolUse
    adapter.translate({**tool_payload, "hook_event_name": "PreToolUse"})

    # 3. PostToolUse
    update = adapter.translate({**tool_payload, "hook_event_name": "PostToolUse"})

    turn = update.state.current_turn
    assert turn is not None

    # Assert all item IDs in turn are strictly unique
    item_ids = [item.id for item in turn.items]
    assert len(item_ids) == len(set(item_ids)), f"Item IDs must be unique: {item_ids}"

    approval_items = [i for i in turn.items if i.kind == TurnItemKind.APPROVAL]
    tool_items = [i for i in turn.items if i.kind == TurnItemKind.TOOL]

    assert len(approval_items) == 1
    assert len(tool_items) == 1

    assert approval_items[0].id.startswith("approval_")
    assert tool_items[0].id.startswith("tool_")
    assert approval_items[0].id != tool_items[0].id

    assert approval_items[0].phase == TurnItemPhase.DELIVERED
    assert tool_items[0].phase == TurnItemPhase.COMPLETED

    active_items = [
        i for i in turn.items if i.phase in (TurnItemPhase.RUNNING, TurnItemPhase.WAITING)
    ]
    assert len(active_items) == 0
