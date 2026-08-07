"""Provider-neutral domain models used by the bridge and device protocol."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any
from uuid import uuid4

from .usage import UsageBucket


class AgentStatus(StrEnum):
    IDLE = "idle"
    WORKING = "working"
    WAITING = "waiting"
    COMPLETED = "completed"
    ERROR = "error"


class DeviceAction(StrEnum):
    NEXT = "next"
    NEXT_PROJECT = "next_project"
    PREVIOUS_PROJECT = "previous_project"
    SELECT_PROJECT = "select_project"
    USAGE = "usage"
    USAGE_NEXT = "usage_next"
    CLEAR = "clear"
    APPROVE = "approve"
    REJECT = "reject"


class RecentEventKind(StrEnum):
    COMMAND = "command"
    TOOL = "tool"
    REPLY = "reply"
    STATUS = "status"


@dataclass(frozen=True, slots=True)
class RecentEvent:
    kind: str
    label: str
    content: str | None = None

    def payload(self) -> dict[str, Any]:
        res: dict[str, Any] = {
            "kind": self.kind if isinstance(self.kind, str) else self.kind.value,
            "label": self.label[:180],
        }
        if self.content:
            res["content"] = self.content[:1600]
        return res


@dataclass(frozen=True, slots=True)
class CodexUsageData:
    weekly_remaining_percent: int
    reset_text: str
    reset_date: str = ""
    reset_available: int = 0

    def payload(self) -> dict[str, Any]:
        return {
            "weekly_remaining_percent": self.weekly_remaining_percent,
            "reset_text": self.reset_text,
            "reset_date": self.reset_date,
            "reset_available": self.reset_available,
        }


@dataclass(frozen=True, slots=True)
class AntigravityUsageData:
    weekly_remaining_percent: int
    weekly_refresh_text: str = ""
    five_hour_remaining_percent: int | None = None
    five_hour_refresh_text: str = ""

    def payload(self) -> dict[str, Any]:
        res: dict[str, Any] = {
            "weekly_remaining_percent": self.weekly_remaining_percent,
            "weekly_refresh_text": self.weekly_refresh_text,
        }
        if self.five_hour_remaining_percent is not None:
            res["five_hour_remaining_percent"] = self.five_hour_remaining_percent
        if self.five_hour_refresh_text:
            res["five_hour_refresh_text"] = self.five_hour_refresh_text
        return res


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
    conversation_tokens: int | None = None
    usage_remaining_percent: int | None = None
    usage_reset_date: str | None = None
    usage_reset_available: int | None = None
    usage_provider: str | None = None
    usage_model_label: str | None = None
    usage_weekly_remaining_percent: int | None = None
    usage_weekly_refresh_text: str | None = None
    usage_five_hour_remaining_percent: int | None = None
    usage_five_hour_refresh_text: str | None = None
    usage_buckets: tuple[UsageBucket, ...] = ()
    codex_usage: CodexUsageData | None = None
    antigravity_usage: AntigravityUsageData | None = None
    steps: tuple[str, ...] | None = None
    current_step: int | None = None
    recent_events: tuple[RecentEvent, ...] = ()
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
        if self.conversation_tokens is not None:
            payload["conversation_tokens"] = self.conversation_tokens
        if self.usage_remaining_percent is not None:
            payload["usage_remaining_percent"] = self.usage_remaining_percent
        if self.usage_reset_date is not None:
            payload["usage_reset_date"] = self.usage_reset_date
        if self.usage_reset_available is not None:
            payload["usage_reset_available"] = self.usage_reset_available
        if self.usage_provider is not None:
            payload["usage_provider"] = self.usage_provider
        if self.usage_model_label is not None:
            payload["usage_model_label"] = self.usage_model_label
        if self.usage_weekly_remaining_percent is not None:
            payload["usage_weekly_remaining_percent"] = self.usage_weekly_remaining_percent
        if self.usage_weekly_refresh_text is not None:
            payload["usage_weekly_refresh_text"] = self.usage_weekly_refresh_text
        if self.usage_five_hour_remaining_percent is not None:
            payload["usage_five_hour_remaining_percent"] = self.usage_five_hour_remaining_percent
        if self.usage_five_hour_refresh_text is not None:
            payload["usage_five_hour_refresh_text"] = self.usage_five_hour_refresh_text
        if self.usage_buckets:
            payload["usage_buckets"] = [bucket.payload() for bucket in self.usage_buckets]
        if self.codex_usage is not None:
            payload["codex_usage"] = self.codex_usage.payload()
        if self.antigravity_usage is not None:
            payload["antigravity_usage"] = self.antigravity_usage.payload()
        if self.steps:
            payload["steps"] = list(self.steps)
        if self.current_step is not None:
            payload["current_step"] = self.current_step
        if self.recent_events:
            payload["recent_events"] = [e.payload() for e in self.recent_events[:6]]
        return payload


PROJECT_MARKERS: tuple[str, ...] = (
    "pyproject.toml",
    "package.json",
    "settings.gradle",
    "settings.gradle.kts",
    "build.gradle",
    "build.gradle.kts",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
)
CODEX_INTERNAL_ROOT = Path.home() / ".codex"


def resolve_project(cwd: object) -> tuple[str | None, str]:
    """Resolve project directory root and display name from working directory.

    Returns (project_id, project_name). Returns (None, name) if not a valid formal project.
    """
    if not isinstance(cwd, str) or not cwd.strip():
        return None, "Unknown project"

    try:
        path = Path(cwd).resolve()
    except Exception:
        return None, "Unknown project"

    try:
        path.relative_to(CODEX_INTERNAL_ROOT.resolve())
    except ValueError:
        pass
    else:
        return None, path.name or "Unknown project"

    if not path.is_dir():
        name = path.name or "Unknown project"
        return None, name

    # 1. Search upwards for Git root (.git dir or file)
    current: Path | None = path
    while current is not None:
        git_entry = current / ".git"
        if git_entry.exists():
            resolved_root = current.resolve()
            return str(resolved_root), resolved_root.name or "Unknown project"
        if current.parent == current:
            break
        current = current.parent

    # 2. Search upwards for formal project markers
    current = path
    topmost_marked: Path | None = None
    while current is not None:
        has_marker = False
        for marker in PROJECT_MARKERS:
            if (current / marker).exists():
                has_marker = True
                break
        if not has_marker:
            try:
                if any(p.name.endswith(".sln") for p in current.iterdir() if p.is_file()):
                    has_marker = True
            except OSError:
                pass

        if has_marker:
            topmost_marked = current

        if current.parent == current:
            break
        current = current.parent

    if topmost_marked is not None:
        resolved_root = topmost_marked.resolve()
        return str(resolved_root), resolved_root.name or "Unknown project"

    # 3. Not a formal project directory (e.g. temporary folders like 'an')
    return None, path.name or "Unknown project"


def project_name(cwd: object) -> str:
    return resolve_project(cwd)[1]
