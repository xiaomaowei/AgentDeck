"""Codex lifecycle hook adapter based on the published hook schema."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..models import AgentState, AgentStatus, DeviceAction, project_name
from .base import AgentAdapter, HookUpdate

MAX_MESSAGE_LENGTH = 180


class CodexAdapter(AgentAdapter):
    name = "codex"

    def translate(self, event: dict[str, Any]) -> HookUpdate:
        event_name = str(event.get("hook_event_name", "Unknown"))
        session_id = str(event.get("session_id", "unknown"))
        turn_id = str(event.get("turn_id", "turn"))
        status, message = self._status_and_message(event_name, event)
        waiting = event_name == "PermissionRequest"
        target_id = f"codex:{session_id}:{turn_id}:permission" if waiting else None

        state = AgentState(
            agent=self.name,
            session_id=session_id,
            project=project_name(event.get("cwd")),
            status=status,
            message=message[:MAX_MESSAGE_LENGTH],
            started_at=datetime.now(UTC),
            requires_action=waiting,
            actions=(DeviceAction.APPROVE, DeviceAction.REJECT) if waiting else (),
            target_id=target_id,
        )
        return HookUpdate(state=state, waits_for_action=waiting)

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
        tool_input = event.get("tool_input")
        description = tool_input.get("description") if isinstance(tool_input, dict) else None
        prompt = event.get("prompt")
        last_message = event.get("last_assistant_message")

        mappings: dict[str, tuple[AgentStatus, str]] = {
            "SessionStart": (AgentStatus.IDLE, "Codex session ready"),
            "SessionEnd": (AgentStatus.IDLE, "Codex session ended"),
            "UserPromptSubmit": (AgentStatus.WORKING, str(prompt or "Processing prompt")),
            "PreToolUse": (AgentStatus.WORKING, f"Running {tool_name}"),
            "PostToolUse": (AgentStatus.WORKING, f"Finished {tool_name}"),
            "PermissionRequest": (
                AgentStatus.WAITING,
                str(description or f"Approval required for {tool_name}"),
            ),
            "Stop": (AgentStatus.COMPLETED, str(last_message or "Task completed")),
        }
        return mappings.get(event_name, (AgentStatus.WORKING, f"Codex: {event_name}"))
