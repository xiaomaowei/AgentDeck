"""Provider-neutral domain models used by the bridge and device protocol."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any
from uuid import uuid4

from .usage import UsageBucket

MAX_TURN_PROMPT_LENGTH = 8000
MAX_TURN_CONTENT_LENGTH = 4000
MAX_TURN_LABEL_LENGTH = 180
MAX_TURN_TOOL_ITEMS = 20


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


class TurnItemKind(StrEnum):
    COMMENTARY = "commentary"
    TOOL = "tool"
    APPROVAL = "approval"
    FINAL = "final"


class TurnItemPhase(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    WAITING = "waiting"
    DELIVERED = "delivered"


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


@dataclass(slots=True)
class TurnItem:
    """A single item within a current turn (commentary, tool, approval, or final)."""

    id: str
    timestamp: str  # ISO-8601 UTC
    kind: TurnItemKind
    phase: TurnItemPhase
    label: str
    content: str | None = None
    _sig: str = ""

    def payload(self) -> dict[str, Any]:
        res: dict[str, Any] = {
            "id": self.id,
            "timestamp": self.timestamp,
            "kind": self.kind.value,
            "phase": self.phase.value,
            "label": self.label[:MAX_TURN_LABEL_LENGTH],
        }
        if self.content is not None:
            res["content"] = self.content[:MAX_TURN_CONTENT_LENGTH]
        return res


@dataclass(slots=True)
class CurrentTurn:
    """Represents the currently active Codex turn being tracked."""

    id: str
    started_at: str  # ISO-8601 UTC
    prompt: str
    items: list[TurnItem] = field(default_factory=list)

    def payload(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "started_at": self.started_at,
            "prompt": self.prompt[:MAX_TURN_PROMPT_LENGTH],
            "items": [item.payload() for item in self.items],
        }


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


# ─── Model slug normalization ────────────────────────────────────────────────
# Maps model slug patterns to display names.
_MODEL_SLUG_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"gemini-3[.-]6-flash", re.IGNORECASE), "Gemini 3.6 Flash"),
    (re.compile(r"gemini-3[.-]6-pro", re.IGNORECASE), "Gemini 3.6 Pro"),
    (re.compile(r"gemini-3[.-]6", re.IGNORECASE), "Gemini 3.6"),
    (re.compile(r"gemini-2[.-]5-flash", re.IGNORECASE), "Gemini 2.5 Flash"),
    (re.compile(r"gemini-2[.-]5-pro", re.IGNORECASE), "Gemini 2.5 Pro"),
    (re.compile(r"gemini", re.IGNORECASE), "Gemini"),
    (re.compile(r"claude-sonnet-4-6", re.IGNORECASE), "Claude Sonnet 4.6"),
    (re.compile(r"claude-sonnet-4-5", re.IGNORECASE), "Claude Sonnet 4.5"),
    (re.compile(r"claude-opus-4", re.IGNORECASE), "Claude Opus 4"),
    (re.compile(r"claude-sonnet", re.IGNORECASE), "Claude Sonnet"),
    (re.compile(r"claude-haiku", re.IGNORECASE), "Claude Haiku"),
    (re.compile(r"claude-opus", re.IGNORECASE), "Claude Opus"),
    (re.compile(r"claude", re.IGNORECASE), "Claude"),
    # Codex models – effort suffix added separately
    (re.compile(r"gpt-5[.-]6-sol", re.IGNORECASE), "Sol"),
    (re.compile(r"gpt-5[.-]6-luna", re.IGNORECASE), "Luna"),
    (re.compile(r"gpt-5[.-]6-terra", re.IGNORECASE), "Terra"),
    (re.compile(r"gpt-5[.-]\d", re.IGNORECASE), "GPT-5"),
    (re.compile(r"gpt-4[.-]o", re.IGNORECASE), "GPT-4o"),
    (re.compile(r"o3", re.IGNORECASE), "o3"),
    (re.compile(r"o4", re.IGNORECASE), "o4"),
]

# Effort levels that modify the display name for the named Codex models.
_EFFORT_DISPLAY: dict[str, str] = {
    "high": "High",
    "medium": "Medium",
    "low": "Low",
}

_EFFORT_SUFFIXES: tuple[str, ...] = (" High", " Medium", " Low")


def get_model_base_name(label: str) -> str:
    """Return the base model name of a display label by stripping effort suffixes if present."""
    if not isinstance(label, str):
        return ""
    for suffix in _EFFORT_SUFFIXES:
        if label.endswith(suffix):
            return label[: -len(suffix)]
    return label


def has_effort_suffix(label: str) -> bool:
    """Check whether a model display label includes an effort level suffix."""
    if not isinstance(label, str):
        return False
    return label.endswith(_EFFORT_SUFFIXES)


def normalize_model_slug(slug: str, effort: str | None = None) -> str:
    """Return a human-readable model label from a raw model slug.

    Args:
        slug: The raw model identifier string (e.g. "gpt-5.6-sol", "claude-sonnet-4-6").
        effort: Optional effort level string ("high", "medium", "low").

    Returns:
        A short, human-readable display name (e.g. "Sol High", "Claude Sonnet 4.6").
        Falls back to title-cased slug if no pattern matches.
    """
    if not isinstance(slug, str) or not slug.strip():
        return ""
    slug = slug.strip()
    for pattern, display in _MODEL_SLUG_PATTERNS:
        if pattern.search(slug):
            effort_str = effort.lower().strip() if isinstance(effort, str) else ""
            if display in {"Sol", "Luna", "Terra"} and effort_str:
                suffix = _EFFORT_DISPLAY.get(effort_str)
                if suffix:
                    return f"{display} {suffix}"[:32]
            return display[:32]
    # Fallback: clean up the slug
    fallback = slug.replace("-", " ").replace("_", " ").title()
    return fallback[:32]


# ─── Regex for extracting model from agy --model <slug> ─────────────────────
_AGY_HERE_STRING_RE = re.compile(r"@(['\"])\r?\n.*?\r?\n\1@", re.DOTALL)
_AGY_MODEL_RE = re.compile(
    r"""\bagy(?:\.exe)?\b.*?(?P<flag>--model)(?:\s*=\s*|\s+)(?:"([^"]+)"|'([^']+)'|([^\s"'`]+))""",
    re.IGNORECASE | re.DOTALL,
)


def _inside_shell_quote(text: str, position: int) -> bool:
    quote: str | None = None
    escaped = False
    for char in text[:position]:
        if escaped:
            escaped = False
        elif char == "`":
            escaped = True
        elif quote is not None:
            if char == quote:
                quote = None
        elif char in {"'", '"'}:
            quote = char
    return quote is not None


def extract_agy_model(command: str | None) -> str | None:
    """Extract the model slug from an `agy --model <slug>` command string."""
    if not isinstance(command, str):
        return None
    command = _AGY_HERE_STRING_RE.sub("\n", command)
    last_model: str | None = None
    for match in _AGY_MODEL_RE.finditer(command):
        if _inside_shell_quote(command, match.start()) or _inside_shell_quote(
            command, match.start("flag")
        ):
            continue
        candidate = next((group for group in match.groups()[1:] if group is not None), "").strip()
        if candidate:
            last_model = candidate
    return last_model


@dataclass(frozen=True, slots=True)
class AntigravityUsageData:
    weekly_remaining_percent: int
    weekly_refresh_text: str = ""
    five_hour_remaining_percent: int | None = None
    five_hour_refresh_text: str = ""
    gemini_five_hour_remaining_percent: float | None = None
    gemini_five_hour_refresh_text: str = ""
    claude_five_hour_remaining_percent: float | None = None
    claude_five_hour_refresh_text: str = ""

    def payload(self) -> dict[str, Any]:
        res: dict[str, Any] = {
            "weekly_remaining_percent": self.weekly_remaining_percent,
            "weekly_refresh_text": self.weekly_refresh_text,
        }
        if self.five_hour_remaining_percent is not None:
            res["five_hour_remaining_percent"] = self.five_hour_remaining_percent
        if self.five_hour_refresh_text:
            res["five_hour_refresh_text"] = self.five_hour_refresh_text
        if self.gemini_five_hour_remaining_percent is not None:
            res["gemini_five_hour_remaining_percent"] = self.gemini_five_hour_remaining_percent
        if self.gemini_five_hour_refresh_text:
            res["gemini_five_hour_refresh_text"] = self.gemini_five_hour_refresh_text
        if self.claude_five_hour_remaining_percent is not None:
            res["claude_five_hour_remaining_percent"] = self.claude_five_hour_remaining_percent
        if self.claude_five_hour_refresh_text:
            res["claude_five_hour_refresh_text"] = self.claude_five_hour_refresh_text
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
    models: tuple[str, ...] = ()  # ordered, de-duped list of model labels used in this session
    current_turn: CurrentTurn | None = None  # current turn progress (Task 1)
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
        if self.models:
            payload["models"] = list(self.models)
        if self.current_turn is not None:
            payload["current_turn"] = self.current_turn.payload()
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
