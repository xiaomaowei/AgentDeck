"""Codex lifecycle hook adapter based on the published hook schema."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..models import AgentState, AgentStatus, DeviceAction, resolve_project
from ..tokens import CodexTokenReader
from .base import AgentAdapter, HookUpdate

MAX_MESSAGE_LENGTH = 180
MAX_CONVERSATION_NAME_LENGTH = 96
PROMPT_SECTION_MARKER = "## My request for Codex:"
SESSION_INDEX_PATH = Path.home() / ".codex" / "session_index.jsonl"


class CodexAdapter(AgentAdapter):
    name = "codex"

    def __init__(self, token_reader: CodexTokenReader | None = None) -> None:
        self.token_reader = token_reader or CodexTokenReader()

    def translate(self, event: dict[str, Any]) -> HookUpdate:
        event_name = str(event.get("hook_event_name", "Unknown"))
        session_id = str(event.get("session_id", "unknown"))
        status, message = self._status_and_message(event_name, event)
        waiting = event_name == "PermissionRequest"
        conversation_name, conversation_name_source = self._conversation_name(
            session_id, event_name, event
        )
        project_id, project = resolve_project(event.get("cwd"))
        conversation_tokens = self.token_reader.get_conversation_tokens(session_id)

        state = AgentState(
            agent=self.name,
            session_id=session_id,
            project=project,
            conversation_name=conversation_name,
            status=status,
            message=message[:MAX_MESSAGE_LENGTH],
            started_at=datetime.now(UTC),
            conversation_name_source=conversation_name_source,
            project_id=project_id,
            conversation_tokens=conversation_tokens,
            requires_action=waiting,
            actions=(DeviceAction.APPROVE, DeviceAction.REJECT) if waiting else (),
            target_id=None,
        )
        if waiting:
            state.target_id = f"approval_{state.id}"
        return HookUpdate(
            state=state,
            waits_for_action=waiting,
            remove_session=event_name == "SessionEnd",
        )

    @staticmethod
    def _conversation_name(
        session_id: str, event_name: str, event: dict[str, Any]
    ) -> tuple[str | None, str]:
        for key in ("conversation_title", "thread_name", "conversation_name"):
            provided_name = event.get(key)
            if isinstance(provided_name, str) and provided_name.strip():
                return provided_name.strip()[:MAX_CONVERSATION_NAME_LENGTH], "event"

        indexed_name = CodexAdapter._session_index_name(session_id)
        if indexed_name is not None:
            return indexed_name, "session_index"

        if event_name != "UserPromptSubmit":
            return None, ""
        prompt = event.get("prompt")
        if not isinstance(prompt, str):
            return None, ""
        marker_index = prompt.casefold().find(PROMPT_SECTION_MARKER.casefold())
        content = (
            prompt[marker_index + len(PROMPT_SECTION_MARKER) :] if marker_index >= 0 else prompt
        )
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("<image"):
                continue
            line = line.split("<image", maxsplit=1)[0].strip()
            if line and not line.casefold().startswith("# files mentioned by the user:"):
                return line[:MAX_CONVERSATION_NAME_LENGTH], "prompt"
        return None, ""

    @staticmethod
    def _session_index_name(session_id: str) -> str | None:
        try:
            lines = SESSION_INDEX_PATH.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError):
            return None
        for raw_line in reversed(lines):
            try:
                record = json.loads(raw_line)
            except json.JSONDecodeError:
                continue
            if not isinstance(record, dict):
                continue
            record_id = record.get("id") or record.get("session_id")
            if record_id != session_id:
                continue
            title = record.get("thread_name") or record.get("title")
            if isinstance(title, str) and title.strip():
                return title.strip()[:MAX_CONVERSATION_NAME_LENGTH]
        return None

    def action_response(self, action: DeviceAction) -> dict[str, Any]:
        if action not in {DeviceAction.APPROVE, DeviceAction.REJECT}:
            return {}
        behavior = "allow" if action is DeviceAction.APPROVE else "deny"
        decision: dict[str, str] = {"behavior": behavior}
        if behavior == "deny":
            decision["message"] = "Rejected from AgentDeck"
        return {
            "hookSpecificOutput": {
                "hookEventName": "PermissionRequest",
                "decision": decision,
            }
        }

    @staticmethod
    def _status_and_message(event_name: str, event: dict[str, Any]) -> tuple[AgentStatus, str]:
        tool_name = str(event.get("tool_name", "tool"))
        tool_summary = CodexAdapter._tool_summary(tool_name, event.get("tool_input"))
        mappings: dict[str, tuple[AgentStatus, str]] = {
            "SessionStart": (AgentStatus.IDLE, "Codex session ready"),
            "SessionEnd": (AgentStatus.IDLE, "Codex session ended"),
            "UserPromptSubmit": (AgentStatus.WORKING, "Task started"),
            "PreToolUse": (AgentStatus.WORKING, f"正在執行 {tool_summary}"),
            "PostToolUse": (AgentStatus.WORKING, f"已完成 {tool_summary}"),
            "PermissionRequest": (
                AgentStatus.WAITING,
                f"需要確認 {tool_summary}",
            ),
            "Stop": (AgentStatus.COMPLETED, "Task completed"),
        }
        return mappings.get(event_name, (AgentStatus.WORKING, f"Codex: {event_name}"))

    @staticmethod
    def _tool_summary(tool_name: str, tool_input: Any) -> str:
        """Prefer useful hook input over a generic tool name for the device event line."""
        if isinstance(tool_input, dict):
            for key in ("command", "description", "query", "file_path", "path"):
                value = tool_input.get(key)
                if isinstance(value, str) and value.strip():
                    compact = " ".join(value.split())
                    return compact[: MAX_MESSAGE_LENGTH - 5].rstrip()
        return tool_name or "tool"
