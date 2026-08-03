"""Provider-neutral domain models used by the bridge and device protocol."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any
from uuid import uuid4


class AgentStatus(StrEnum):
    IDLE = "idle"
    WORKING = "working"
    WAITING = "waiting"
    COMPLETED = "completed"
    ERROR = "error"


class DeviceAction(StrEnum):
    NEXT = "next"
    NEXT_PROJECT = "next_project"
    USAGE = "usage"
    CLEAR = "clear"
    APPROVE = "approve"
    REJECT = "reject"


@dataclass(slots=True)
class AgentState:
    agent: str
    session_id: str
    project: str
    conversation_name: str | None
    status: AgentStatus
    message: str
    started_at: datetime
    conversation_name_source: str = ""
    project_id: str | None = None
    usage_remaining_percent: int | None = None
    usage_reset_date: str | None = None
    usage_reset_available: int | None = None
    requires_action: bool = False
    actions: tuple[DeviceAction, ...] = ()
    target_id: str | None = None
    id: str = field(default_factory=lambda: f"evt_{uuid4().hex}")
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def key(self) -> str:
        return f"{self.agent}:{self.session_id}"

    @property
    def project_key(self) -> str:
        return self.project_id or self.project

    def payload(self, now: datetime | None = None) -> dict[str, Any]:
        current = now or datetime.now(UTC)
        elapsed = max(0, int((current - self.started_at).total_seconds()))
        payload: dict[str, Any] = {
            "agent": self.agent,
            "project": self.project,
            "status": self.status.value,
            "message": self.message,
            "elapsed": elapsed,
            "requires_action": self.requires_action,
            "actions": [action.value for action in self.actions],
            "target_id": self.target_id,
        }
        if self.conversation_name is not None:
            payload["conversation_name"] = self.conversation_name
        if self.usage_remaining_percent is not None:
            payload["usage_remaining_percent"] = self.usage_remaining_percent
        if self.usage_reset_date is not None:
            payload["usage_reset_date"] = self.usage_reset_date
        if self.usage_reset_available is not None:
            payload["usage_reset_available"] = self.usage_reset_available
        return payload


def project_name(cwd: object) -> str:
    if not isinstance(cwd, str) or not cwd.strip():
        return "Unknown project"
    return Path(cwd).resolve().name or "Unknown project"
