import json
from pathlib import Path

import pytest

import agentdeck_bridge.adapters.codex as codex_module
from agentdeck_bridge.adapters.codex import CodexAdapter
from agentdeck_bridge.models import AgentStatus, DeviceAction
from agentdeck_bridge.state import StateStore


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


def test_session_end_requests_removal_but_session_start_does_not() -> None:
    adapter = CodexAdapter()
    common = {
        "session_id": "session-1",
        "cwd": "C:/work/AgentDeck",
    }

    assert adapter.translate({**common, "hook_event_name": "SessionEnd"}).remove_session is True
    assert adapter.translate({**common, "hook_event_name": "SessionStart"}).remove_session is False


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


def test_tool_events_summary_does_not_leak_full_command() -> None:
    adapter = CodexAdapter()
    common = {
        "session_id": "session-1",
        "cwd": "C:/work/AgentDeck",
        "tool_name": "Bash",
        "tool_input": {"command": "curl.exe -sS --max-time 5 http://127.0.0.1:8000/health"},
    }

    before = adapter.translate({**common, "hook_event_name": "PreToolUse"})
    after = adapter.translate({**common, "hook_event_name": "PostToolUse"})

    assert before.state.message == "執行了指令"
    assert after.state.message == "完成了指令"
    assert "curl.exe" not in before.state.message
    assert "127.0.0.1:8000/health" not in before.state.message


def test_permission_request_does_not_leak_command_details() -> None:
    update = CodexAdapter().translate(
        {
            "hook_event_name": "PermissionRequest",
            "session_id": "session-1",
            "turn_id": "turn-1",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "tool_input": {"command": "powershell.exe -Command Remove-Item -Recurse C:/secret"},
        }
    )

    assert update.state.status is AgentStatus.WAITING
    assert update.state.message == "需要確認指令"
    assert "Remove-Item" not in update.state.message


def test_tool_events_fall_back_to_tool_summary_without_input() -> None:
    update = CodexAdapter().translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "session-1",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
        }
    )

    assert update.state.message == "執行了指令"


def test_tool_events_description_only_command_does_not_leak_details() -> None:
    adapter = CodexAdapter()
    event = {
        "hook_event_name": "PreToolUse",
        "session_id": "session-1",
        "cwd": "C:/work/AgentDeck",
        "tool_name": "powershell_command",
        "tool_input": {
            "description": (
                "powershell.exe -ExecutionPolicy Bypass -File C:/Scripts/deploy.ps1 "
                "-Target S23; adb shell am start -n com.agentdeck.mobile/.MainActivity"
            )
        },
    }

    update = adapter.translate(event)

    assert update.state.message == "執行了指令"
    assert "powershell" not in update.state.message
    assert "adb" not in update.state.message
    assert "deploy.ps1" not in update.state.message
    assert "C:/Scripts" not in update.state.message
    assert "-ExecutionPolicy" not in update.state.message


def test_permission_request_description_only_command_hides_cmd() -> None:
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "hook_event_name": "PermissionRequest",
            "session_id": "session-1",
            "turn_id": "turn-1",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "shell_command",
            "tool_input": {
                "description": (
                    "adb -s 12345 shell pm grant com.agentdeck.mobile "
                    "android.permission.WRITE_SECURE_SETTINGS"
                )
            },
        }
    )

    assert update.state.status is AgentStatus.WAITING
    assert update.state.message == "需要確認指令"
    assert "adb" not in update.state.message
    assert "WRITE_SECURE_SETTINGS" not in update.state.message


def test_non_command_tool_preserves_description() -> None:
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "session-1",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "CustomSearch",
            "tool_input": {"description": "Searching documentation for API"},
        }
    )

    assert update.state.message == "正在執行 Searching documentation for API"


def test_payload_includes_steps_and_current_step_when_present() -> None:
    adapter = CodexAdapter()
    common = {"session_id": "s1", "cwd": "C:/work/AgentDeck", "hook_event_name": "UserPromptSubmit"}
    no_steps = adapter.translate(common).state.payload()
    assert "steps" not in no_steps
    assert "current_step" not in no_steps

    with_steps = adapter.translate(
        {**common, "steps": ["Step 1", "Step 2"], "current_step": 2}
    ).state.payload()
    assert with_steps["steps"] == ["Step 1", "Step 2"]
    assert with_steps["current_step"] == 2


def test_translate_extracts_steps_and_current_step_2_4_arbitrary() -> None:
    adapter = CodexAdapter()
    common = {"session_id": "s1", "cwd": "C:/work/AgentDeck", "hook_event_name": "PreToolUse"}

    # 2 steps
    u2 = adapter.translate({**common, "steps": ["Init", "Finish"], "current_step": 2})
    assert u2.state.steps == ("Init", "Finish")
    assert u2.state.current_step == 2

    # 4 steps
    u4 = adapter.translate(
        {**common, "steps": ["Read", "Build", "Test", "Deploy"], "current_step": 3}
    )
    assert u4.state.steps == ("Read", "Build", "Test", "Deploy")
    assert u4.state.current_step == 3

    # Arbitrary (5 steps)
    u5 = adapter.translate({**common, "steps": ["A", "B", "C", "D", "E"], "current_step": 5})
    assert u5.state.steps == ("A", "B", "C", "D", "E")
    assert u5.state.current_step == 5


def test_translate_extracts_plan_dicts() -> None:
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "session_id": "s1",
            "cwd": "C:/work/AgentDeck",
            "hook_event_name": "PreToolUse",
            "plan": [
                {"title": "Title Step"},
                {"name": "Name Step"},
                {"label": "Label Step"},
            ],
            "progress_step": 2,
        }
    )
    assert update.state.steps == ("Title Step", "Name Step", "Label Step")
    assert update.state.current_step == 2


def test_translate_progress_steps_and_progress_step() -> None:
    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "session_id": "s1",
            "cwd": "C:/work/AgentDeck",
            "hook_event_name": "PreToolUse",
            "progress_steps": ["P1", "P2"],
            "progress_step": 1,
        }
    )
    assert update.state.steps == ("P1", "P2")
    assert update.state.current_step == 1


def test_translate_steps_bad_data_safe_degradation() -> None:
    adapter = CodexAdapter()
    common = {"session_id": "s1", "cwd": "C:/work/AgentDeck", "hook_event_name": "PreToolUse"}

    # Non-list steps
    u_non_list = adapter.translate({**common, "steps": "not a list"})
    assert u_non_list.state.steps is None
    assert u_non_list.state.current_step is None

    # Invalid list items (numbers, empty strings, invalid dicts)
    u_bad_items = adapter.translate(
        {**common, "steps": [123, None, "", {"other": "val"}, "  Valid Step  "]}
    )
    assert u_bad_items.state.steps == ("Valid Step",)
    assert u_bad_items.state.current_step == 1

    # Out of bounds current_step clamped
    u_oob_high = adapter.translate({**common, "steps": ["A", "B"], "current_step": 999})
    assert u_oob_high.state.current_step == 2

    u_oob_low = adapter.translate({**common, "steps": ["A", "B"], "current_step": -10})
    assert u_oob_low.state.current_step == 1

    # Non-numeric current_step defaults to 1
    u_invalid_curr = adapter.translate({**common, "steps": ["A", "B"], "current_step": "invalid"})
    assert u_invalid_curr.state.current_step == 1


def test_multiple_lifecycle_events_preserve_steps_and_current_step() -> None:
    adapter = CodexAdapter()
    session_id = "session-lifecycle-1"

    # Step 1: UserPromptSubmit sets steps
    u1 = adapter.translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "steps": ["Step 1", "Step 2", "Step 3"],
            "current_step": 1,
        }
    )
    assert u1.state.steps == ("Step 1", "Step 2", "Step 3")
    assert u1.state.current_step == 1

    # Step 2: PreToolUse without steps retains steps & current_step
    u2 = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
        }
    )
    assert u2.state.steps == ("Step 1", "Step 2", "Step 3")
    assert u2.state.current_step == 1

    # Step 3: PreToolUse with progress_step updates current_step
    u3 = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "progress_step": 2,
        }
    )
    assert u3.state.steps == ("Step 1", "Step 2", "Step 3")
    assert u3.state.current_step == 2

    # Step 4: PostToolUse retains updated current_step
    u4 = adapter.translate(
        {
            "hook_event_name": "PostToolUse",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
        }
    )
    assert u4.state.steps == ("Step 1", "Step 2", "Step 3")
    assert u4.state.current_step == 2


def test_user_prompt_submit_parses_numbered_and_checkbox_lists() -> None:
    adapter = CodexAdapter()

    # Numbered list parsing
    u_numbered = adapter.translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "session-num",
            "cwd": "C:/work/AgentDeck",
            "prompt": "請協助完成：\n1. 解析需求\n2. 實作功能\n3. 執行測試",
        }
    )
    assert u_numbered.state.steps == ("解析需求", "實作功能", "執行測試")
    assert u_numbered.state.current_step == 1

    # Checkbox list parsing
    u_checkbox = adapter.translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "session-cb",
            "cwd": "C:/work/AgentDeck",
            "prompt": "任務清單：\n- [ ] 第一項任務\n- [x] 第二項任務",
        }
    )
    assert u_checkbox.state.steps == ("第一項任務", "第二項任務")
    assert u_checkbox.state.current_step == 1

    # Prompt with marker and attachment headers
    u_attachment = adapter.translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "session-attach",
            "cwd": "C:/work/AgentDeck",
            "prompt": (
                "# Files mentioned by the user:\n"
                "## test.py: C:/work/test.py\n\n"
                "## My request for Codex:\n"
                "1. 第一步驟\n"
                "2. 第二步驟"
            ),
        }
    )
    assert u_attachment.state.steps == ("第一步驟", "第二步驟")

    # Code block inside prompt should be ignored
    u_code = adapter.translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "session-code",
            "cwd": "C:/work/AgentDeck",
            "prompt": ("1. 步驟一\n```python\n1. import os\n2. import sys\n```\n2. 步驟二"),
        }
    )
    assert u_code.state.steps == ("步驟一", "步驟二")


def test_subsequent_pre_tool_use_without_steps_does_not_revert_to_1() -> None:
    adapter = CodexAdapter()
    session_id = "session-revert-test"

    # Set steps via prompt in UserPromptSubmit
    adapter.translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "prompt": "1. Build project\n2. Run tests",
        }
    )

    # PreToolUse has no steps field
    u_pre = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
        }
    )

    # Steps should be preserved, current_step preserved (not reverted to 1 or None)
    assert u_pre.state.steps == ("Build project", "Run tests")
    assert u_pre.state.current_step == 1


def test_session_end_clears_session_cache() -> None:
    adapter = CodexAdapter()
    session_id = "session-end-clear"

    # Set steps
    adapter.translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "steps": ["Task A", "Task B"],
        }
    )

    # End session
    adapter.translate(
        {
            "hook_event_name": "SessionEnd",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
        }
    )

    # Subsequent event for same session_id should have no steps (cleared)
    u_after = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
        }
    )

    assert u_after.state.steps is None
    assert u_after.state.current_step is None


def test_no_reliable_list_safe_fallback() -> None:
    adapter = CodexAdapter()

    # Session with standard text prompt (no numbered/checkbox list)
    u_plain = adapter.translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "session-plain",
            "cwd": "C:/work/AgentDeck",
            "prompt": "請幫我檢查目前的系統資源狀態並顯示回報。",
        }
    )

    assert u_plain.state.steps is None
    assert u_plain.state.current_step is None


def test_stop_hook_extracts_last_assistant_message_into_reply_content() -> None:
    update = CodexAdapter().translate(
        {
            "hook_event_name": "Stop",
            "session_id": "session-stop-1",
            "cwd": "C:/work/AgentDeck",
            "last_assistant_message": "實機測試已通過，畫面正確顯示兩行標籤與按鈕。",
        }
    )

    assert update.state.status is AgentStatus.COMPLETED
    assert update.state.message == "Task completed"
    assert len(update.state.recent_events) == 1
    ev = update.state.recent_events[0]
    assert ev.kind == "reply"
    assert ev.label == "已回覆"
    assert ev.content == "實機測試已通過，畫面正確顯示兩行標籤與按鈕。"


def test_command_event_label_shows_command_preview_in_recent_event() -> None:
    update = CodexAdapter().translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "session-cmd-1",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "tool_input": {"command": "powershell.exe -Command Remove-Item -Recurse C:/secret"},
        }
    )

    assert len(update.state.recent_events) == 1
    ev = update.state.recent_events[0]
    assert ev.kind == "command"
    # label may now contain the command for safe preview; content stays None
    assert ev.content is None
    # path must not be duplicated in label
    assert ev.label.count("C:/secret") <= 1


@pytest.mark.asyncio
async def test_state_store_upsert_merges_and_retains_max_6_recent_events() -> None:
    repo_root = str(Path(__file__).parents[2])
    adapter = CodexAdapter()
    store = StateStore()

    for i in range(10):
        update = adapter.translate(
            {
                "hook_event_name": "PreToolUse",
                "session_id": "session-merge-1",
                "cwd": repo_root,
                "tool_name": f"CustomTool_{i}",
                "tool_input": {"description": f"Executing tool step {i}"},
            }
        )
        await store.upsert(update.state)

    curr = await store.current()
    assert curr is not None
    assert len(curr.recent_events) == 6
    labels = [e.label for e in curr.recent_events]
    assert labels == [
        "正在執行 Executing tool step 4",
        "正在執行 Executing tool step 5",
        "正在執行 Executing tool step 6",
        "正在執行 Executing tool step 7",
        "正在執行 Executing tool step 8",
        "正在執行 Executing tool step 9",
    ]


@pytest.mark.asyncio
async def test_state_store_upsert_deduplicates_consecutive_identical_events() -> None:
    repo_root = str(Path(__file__).parents[2])
    adapter = CodexAdapter()
    store = StateStore()

    common = {
        "session_id": "session-dedup-1",
        "cwd": repo_root,
        "tool_name": "Bash",
    }

    u1 = adapter.translate({**common, "hook_event_name": "PreToolUse"})
    u2 = adapter.translate({**common, "hook_event_name": "PreToolUse"})

    await store.upsert(u1.state)
    await store.upsert(u2.state)

    curr = await store.current()
    assert curr is not None
    assert len(curr.recent_events) == 1
    assert curr.recent_events[0].label == "執行了指令"


def test_stop_reply_event_preserves_newlines_normalizes_crlf_and_truncates() -> None:
    multiline_text = "Step 1 done.\r\nStep 2 done.\r\n\r\nSummary: All green." + ("!" * 2000)
    update = CodexAdapter().translate(
        {
            "hook_event_name": "Stop",
            "session_id": "session-stop-crlf",
            "cwd": "C:/work/AgentDeck",
            "last_assistant_message": multiline_text,
        }
    )

    assert update.state.status is AgentStatus.COMPLETED
    assert update.state.message == "Task completed"
    assert len(update.state.recent_events) == 1
    ev = update.state.recent_events[0]
    assert ev.kind == "reply"
    assert ev.label == "已回覆"
    assert ev.content is not None
    assert "\r\n" not in ev.content
    assert "\n" in ev.content
    assert ev.content.startswith("Step 1 done.\nStep 2 done.\n\nSummary: All green.")
    assert len(ev.content) == 1600


def test_command_privacy_across_pre_post_permission_hooks() -> None:
    adapter = CodexAdapter()
    common = {
        "session_id": "session-privacy",
        "cwd": "C:/work/AgentDeck",
        "tool_name": "powershell_command",
        "tool_input": {
            "command": "Get-ChildItem -Recurse C:/SecretFolder",
            "path": "C:/SecretFolder",
        },
    }

    pre = adapter.translate({**common, "hook_event_name": "PreToolUse"})
    post = adapter.translate({**common, "hook_event_name": "PostToolUse"})
    perm = adapter.translate({**common, "hook_event_name": "PermissionRequest"})

    for up in (pre, post, perm):
        assert len(up.state.recent_events) == 1
        ev = up.state.recent_events[0]
        assert ev.kind == "command"
        assert ev.content is None
        # label may contain command text but path must not be duplicated
        assert ev.label.count("C:/SecretFolder") <= 1

    # Pre: label shows command being executed
    assert pre.state.recent_events[0].label == "正在執行 Get-ChildItem -Recurse C:/SecretFolder"
    # Post: label shows command was executed
    assert post.state.recent_events[0].label == "已執行 Get-ChildItem -Recurse C:/SecretFolder"
    # Permission: label shows command awaiting confirmation
    assert perm.state.recent_events[0].label == "需要確認 Get-ChildItem -Recurse C:/SecretFolder"

    # state.message must be a short generic string without the full command
    for up in (pre, post, perm):
        msg = up.state.message or ""
        assert "Get-ChildItem" not in msg
        assert "SecretFolder" not in msg
        assert len(msg) < 50 or msg == ""


def test_update_plan_nested_3_steps_current_step_and_overwriting() -> None:
    adapter = CodexAdapter()
    session_id = "session-plan-sync"

    # 1. UserPromptSubmit produces 2 steps from prompt
    u_prompt = adapter.translate(
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "prompt": "1. 初始步驟一\n2. 初始步驟二",
        }
    )
    assert u_prompt.state.steps == ("初始步驟一", "初始步驟二")
    assert u_prompt.state.current_step == 1

    # 2. PreToolUse tool_name=update_plan with 3 steps
    # (step 1 completed, step 2 in_progress, step 3 pending)
    u_plan = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "tool_name": "update_plan",
            "tool_input": {
                "plan": [
                    {"step": "正式步驟 1", "status": "completed"},
                    {"step": "正式步驟 2", "status": "in_progress"},
                    {"step": "正式步驟 3", "status": "pending"},
                ]
            },
        }
    )

    # Must overwrite prompt 2 steps with 3 formal steps,
    # and set current_step to 2 (first in_progress)
    assert u_plan.state.steps == ("正式步驟 1", "正式步驟 2", "正式步驟 3")
    assert u_plan.state.current_step == 2

    # 3. Subsequent hook without plan retains formal 3 steps and current_step 2
    u_next = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": session_id,
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "tool_input": {"command": "echo test"},
        }
    )
    assert u_next.state.steps == ("正式步驟 1", "正式步驟 2", "正式步驟 3")
    assert u_next.state.current_step == 2

    # 4. Test current_step when no in_progress but first pending exists
    u_pending = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "session-pending",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "update_plan",
            "tool_input": {
                "plan": [
                    {"step": "P1", "status": "completed"},
                    {"step": "P2", "status": "pending"},
                    {"step": "P3", "status": "pending"},
                ]
            },
        }
    )
    assert u_pending.state.current_step == 2

    # 5. Test current_step when all steps are completed -> last step (3)
    u_all_completed = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "session-completed",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "update_plan",
            "tool_input": {
                "plan": [
                    {"step": "C1", "status": "completed"},
                    {"step": "C2", "status": "completed"},
                    {"step": "C3", "status": "completed"},
                ]
            },
        }
    )
    assert u_all_completed.state.current_step == 3


def test_pre_tool_use_extracts_commentary_before_tool_event(tmp_path: Path) -> None:
    transcript = tmp_path / "transcript.jsonl"
    record = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "id": "msg_101",
            "role": "assistant",
            "content": [{"type": "output_text", "text": "Line 1\r\nLine 2"}],
            "phase": "commentary",
        },
    }
    transcript.write_text(f"{json.dumps(record)}\n", encoding="utf-8")

    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "session-commentary-1",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "tool_input": {"command": "echo test"},
            "transcript_path": str(transcript),
        }
    )

    assert len(update.state.recent_events) == 2
    comm_ev, tool_ev = update.state.recent_events
    assert comm_ev.kind == "reply"
    assert comm_ev.label == "已回覆"
    assert comm_ev.content == "Line 1\nLine 2"
    assert tool_ev.kind == "command"
    assert "echo test" in tool_ev.label


def test_post_tool_use_deduplicates_same_commentary_id(tmp_path: Path) -> None:
    transcript = tmp_path / "transcript.jsonl"
    record = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "id": "msg_101",
            "role": "assistant",
            "content": [{"type": "output_text", "text": "Line 1\nLine 2"}],
            "phase": "commentary",
        },
    }
    transcript.write_text(f"{json.dumps(record)}\n", encoding="utf-8")

    adapter = CodexAdapter()
    common = {
        "session_id": "session-commentary-1",
        "cwd": "C:/work/AgentDeck",
        "tool_name": "Bash",
        "tool_input": {"command": "echo test"},
        "transcript_path": str(transcript),
    }

    pre_update = adapter.translate({**common, "hook_event_name": "PreToolUse"})
    assert len(pre_update.state.recent_events) == 2

    post_update = adapter.translate({**common, "hook_event_name": "PostToolUse"})
    assert len(post_update.state.recent_events) == 1
    tool_ev = post_update.state.recent_events[0]
    assert tool_ev.kind == "command"


def test_subsequent_pre_tool_use_emits_new_commentary_once(tmp_path: Path) -> None:
    transcript = tmp_path / "transcript.jsonl"
    record1 = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "id": "msg_101",
            "role": "assistant",
            "content": [{"type": "output_text", "text": "First commentary"}],
            "phase": "commentary",
        },
    }
    transcript.write_text(f"{json.dumps(record1)}\n", encoding="utf-8")

    adapter = CodexAdapter()
    common = {
        "session_id": "session-commentary-seq",
        "cwd": "C:/work/AgentDeck",
        "tool_name": "Bash",
        "transcript_path": str(transcript),
    }

    u1 = adapter.translate({**common, "hook_event_name": "PreToolUse"})
    assert len(u1.state.recent_events) == 2
    assert u1.state.recent_events[0].content == "First commentary"

    # Append second commentary
    record2 = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "id": "msg_102",
            "role": "assistant",
            "content": [{"type": "output_text", "text": "Second commentary"}],
            "phase": "commentary",
        },
    }
    with transcript.open("a", encoding="utf-8") as f:
        f.write(f"{json.dumps(record2)}\n")

    u2 = adapter.translate({**common, "hook_event_name": "PreToolUse"})
    assert len(u2.state.recent_events) == 2
    assert u2.state.recent_events[0].content == "Second commentary"

    # Subsequent PostToolUse does not duplicate second commentary
    u3 = adapter.translate({**common, "hook_event_name": "PostToolUse"})
    assert len(u3.state.recent_events) == 1


def test_permission_request_extracts_commentary_if_present(tmp_path: Path) -> None:
    transcript = tmp_path / "transcript.jsonl"
    record = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "id": "msg_perm_1",
            "role": "assistant",
            "content": [{"type": "output_text", "text": "Asking permission"}],
            "phase": "commentary",
        },
    }
    transcript.write_text(f"{json.dumps(record)}\n", encoding="utf-8")

    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "hook_event_name": "PermissionRequest",
            "session_id": "session-perm",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "transcript_path": str(transcript),
        }
    )

    assert len(update.state.recent_events) == 2
    assert update.state.recent_events[0].content == "Asking permission"
    assert update.state.recent_events[1].kind == "command"


def test_commentary_content_normalization_and_truncation(tmp_path: Path) -> None:
    transcript = tmp_path / "transcript.jsonl"
    long_text = "Header\r\n" + ("A" * 2000) + "  \r\n  "
    record = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "id": "msg_long",
            "role": "assistant",
            "content": long_text,
            "phase": "commentary",
        },
    }
    transcript.write_text(f"{json.dumps(record)}\n", encoding="utf-8")

    adapter = CodexAdapter()
    update = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "session-long",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "transcript_path": str(transcript),
        }
    )

    assert len(update.state.recent_events) == 2
    content = update.state.recent_events[0].content
    assert content is not None
    assert "\r\n" not in content
    assert content.startswith("Header\nA")
    assert len(content) == 1600


def test_malformed_and_missing_transcript_fails_open(tmp_path: Path) -> None:
    adapter = CodexAdapter()

    # Non-existent transcript
    u_missing = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "s-fail",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "transcript_path": str(tmp_path / "nonexistent.jsonl"),
        }
    )
    assert len(u_missing.state.recent_events) == 1

    # Malformed JSON
    bad_json = tmp_path / "bad.jsonl"
    bad_json.write_text("NOT JSON\n{bad json}\n", encoding="utf-8")
    u_bad = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "s-fail",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "transcript_path": str(bad_json),
        }
    )
    assert len(u_bad.state.recent_events) == 1

    # Unrelated response item (phase != commentary)
    unrelated = tmp_path / "unrelated.jsonl"
    rec = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "id": "msg_user",
            "role": "user",
            "content": "user prompt",
            "phase": "user_input",
        },
    }
    unrelated.write_text(f"{json.dumps(rec)}\n", encoding="utf-8")
    u_unrelated = adapter.translate(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "s-fail",
            "cwd": "C:/work/AgentDeck",
            "tool_name": "Bash",
            "transcript_path": str(unrelated),
        }
    )
    assert len(u_unrelated.state.recent_events) == 1


def test_session_end_clears_last_commentary_id_cache(tmp_path: Path) -> None:
    transcript = tmp_path / "transcript.jsonl"
    record = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "id": "msg_end_1",
            "role": "assistant",
            "content": "Before session end",
            "phase": "commentary",
        },
    }
    transcript.write_text(f"{json.dumps(record)}\n", encoding="utf-8")

    adapter = CodexAdapter()
    common = {
        "session_id": "session-end-test",
        "cwd": "C:/work/AgentDeck",
        "tool_name": "Bash",
        "transcript_path": str(transcript),
    }

    u1 = adapter.translate({**common, "hook_event_name": "PreToolUse"})
    assert len(u1.state.recent_events) == 2

    # End session
    adapter.translate({**common, "hook_event_name": "SessionEnd"})
    assert "session-end-test" not in adapter._last_commentary_ids

    # Subsequent PreToolUse re-emits msg_end_1 as cache was cleared
    u2 = adapter.translate({**common, "hook_event_name": "PreToolUse"})
    assert len(u2.state.recent_events) == 2


def test_last_commentary_id_cache_bounded_by_max_sessions_cache(tmp_path: Path) -> None:
    adapter = CodexAdapter()

    for i in range(110):
        transcript = tmp_path / f"t_{i}.jsonl"
        record = {
            "type": "response_item",
            "payload": {
                "type": "message",
                "id": f"msg_b_{i}",
                "role": "assistant",
                "content": f"Commentary {i}",
                "phase": "commentary",
            },
        }
        transcript.write_text(f"{json.dumps(record)}\n", encoding="utf-8")
        adapter.translate(
            {
                "hook_event_name": "PreToolUse",
                "session_id": f"session-{i}",
                "cwd": "C:/work/AgentDeck",
                "tool_name": "Bash",
                "transcript_path": str(transcript),
            }
        )

    assert len(adapter._last_commentary_ids) == codex_module.MAX_SESSIONS_CACHE
