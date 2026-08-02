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
    CLEAR = "clear"
    APPROVE = "approve"
    REJECT = "reject"


@dataclass(slots=True)
class AgentState:
    agent: str
    session_id: str
    project: str
    status: AgentStatus
    message: str
    started_at: datetime
    requires_action: bool = False
    actions: tuple[DeviceAction, ...] = ()
    target_id: str | None = None
    id: str = field(default_factory=lambda: f"evt_{uuid4().hex}")
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def key(self) -> str:
        return f"{self.agent}:{self.session_id}"

    def payload(self, now: datetime | None = None) -> dict[str, Any]:
        current = now or datetime.now(UTC)
        elapsed = max(0, int((current - self.started_at).total_seconds()))
        return {
            "agent": self.agent,
            "project": self.project,
            "status": self.status.value,
            "message": self.message,
            "elapsed": elapsed,
            "requires_action": self.requires_action,
            "actions": [action.value for action in self.actions],
            "target_id": self.target_id,
        }


def project_name(cwd: object) -> str:
    if not isinstance(cwd, str) or not cwd.strip():
        return "Unknown project"
    return Path(cwd).resolve().name or "Unknown project"
