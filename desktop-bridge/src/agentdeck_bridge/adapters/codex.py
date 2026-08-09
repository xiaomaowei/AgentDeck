"""Codex lifecycle hook adapter based on the published hook schema."""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..models import (
    MAX_TURN_TOOL_ITEMS,
    AgentState,
    AgentStatus,
    CurrentTurn,
    DeviceAction,
    RecentEvent,
    TurnItem,
    TurnItemKind,
    TurnItemPhase,
    extract_agy_model,
    get_model_base_name,
    has_effort_suffix,
    normalize_model_slug,
    resolve_project,
)
from ..redaction import redact_command
from ..tokens import CodexTokenReader
from .base import AgentAdapter, HookUpdate

MAX_MESSAGE_LENGTH = 180
MAX_CONVERSATION_NAME_LENGTH = 96
MAX_STEP_COUNT = 10
MAX_STEP_TITLE_LENGTH = 64
MAX_SESSIONS_CACHE = 100
MAX_MODEL_HISTORY = 8
MAX_TRANSCRIPT_TAIL_BYTES = 256 * 1024
PROMPT_SECTION_MARKER = "## My request for Codex:"
SESSION_INDEX_PATH = Path.home() / ".codex" / "session_index.jsonl"


class CodexAdapter(AgentAdapter):
    name = "codex"

    def __init__(self, token_reader: CodexTokenReader | None = None) -> None:
        self.token_reader = token_reader or CodexTokenReader()
        self._session_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._last_commentary_ids: OrderedDict[str, str] = OrderedDict()
        # Per-session model history: {session_id: [label, ...]} (insertion-ordered, de-duped)
        self._model_history: dict[str, list[str]] = {}
        # Per-session current turn: {session_id: CurrentTurn}
        self._current_turns: OrderedDict[str, CurrentTurn] = OrderedDict()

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
        steps, current_step = self._resolve_steps(session_id, event_name, event)
        recent_event = self._extract_recent_event(event_name, event, message)
        commentary_event = self._extract_commentary_event(session_id, event_name, event)
        recent_events_list: list[RecentEvent] = []
        if commentary_event is not None:
            recent_events_list.append(commentary_event)
        if recent_event is not None:
            recent_events_list.append(recent_event)
        recent_events = tuple(recent_events_list)

        # Accumulate model labels for this session
        self._accumulate_models(session_id, event)

        # Update current turn model
        self._update_current_turn(session_id, event_name, event, commentary_event)

        if event_name == "SessionEnd":
            self._clear_session(session_id)

        models = tuple(self._model_history.get(session_id, []))
        current_turn = self._current_turns.get(session_id)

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
            steps=steps,
            current_step=current_step,
            recent_events=recent_events,
            requires_action=waiting,
            actions=(DeviceAction.APPROVE, DeviceAction.REJECT) if waiting else (),
            target_id=None,
            models=models,
            current_turn=current_turn,
        )
        if waiting:
            state.target_id = f"approval_{state.id}"
        return HookUpdate(
            state=state,
            waits_for_action=waiting,
            remove_session=event_name == "SessionEnd",
        )

    def _clear_session(self, session_id: str) -> None:
        self._session_cache.pop(session_id, None)
        self._model_history.pop(session_id, None)
        self._last_commentary_ids.pop(session_id, None)
        self._current_turns.pop(session_id, None)

    @staticmethod
    def _now_iso() -> str:
        """Return current UTC time as ISO-8601 string."""
        return datetime.now(UTC).isoformat().replace("+00:00", "Z")

    @staticmethod
    def _extract_tool_invocation_id(event: dict[str, Any]) -> str | None:
        """Extract tool invocation / call ID from hook event if present."""
        for key in ("tool_use_id", "tool_call_id", "call_id", "tool_id"):
            val = event.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        tool_input = event.get("tool_input")
        if isinstance(tool_input, dict):
            for key in ("tool_use_id", "tool_call_id", "call_id", "id"):
                val = tool_input.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
        return None

    @staticmethod
    def _tool_invocation_signature(tool_name: str, tool_input: Any) -> str:
        """Derive a normalized signature for matching tool invocations."""
        t_name = str(tool_name or "").strip().lower()
        input_part = ""
        if isinstance(tool_input, dict):
            raw = (
                tool_input.get("command")
                or tool_input.get("path")
                or tool_input.get("file_path")
                or tool_input.get("description")
                or ""
            )
            if isinstance(raw, str):
                input_part = raw.strip()
        elif isinstance(tool_input, str):
            input_part = tool_input.strip()
        return f"{t_name}::{input_part}"

    def _touch_current_turn(self, session_id: str, turn: CurrentTurn) -> None:
        if session_id in self._current_turns:
            self._current_turns.move_to_end(session_id)
        self._current_turns[session_id] = turn
        while len(self._current_turns) > MAX_SESSIONS_CACHE:
            self._current_turns.popitem(last=False)

    def _update_current_turn(
        self,
        session_id: str,
        event_name: str,
        event: dict[str, Any],
        commentary_event: RecentEvent | None,
    ) -> None:
        """Update the per-session CurrentTurn based on the lifecycle hook event."""
        if event_name == "UserPromptSubmit":
            # Create a new turn; reset any previous turn for this session
            prompt = event.get("prompt", "")
            if not isinstance(prompt, str):
                prompt = ""
            turn_id = f"turn_{uuid4().hex[:16]}"
            turn = CurrentTurn(
                id=turn_id,
                started_at=self._now_iso(),
                prompt=prompt,
                items=[],
            )
            self._touch_current_turn(session_id, turn)
            return

        turn = self._current_turns.get(session_id)
        if turn is None:
            return

        self._current_turns.move_to_end(session_id)
        now = self._now_iso()

        # -- Commentary items: append chronologically when captured --
        if commentary_event is not None:
            commentary_id = f"comm_{self._last_commentary_ids.get(session_id, uuid4().hex[:16])}"
            existing_comm = next((i for i in turn.items if i.id == commentary_id), None)
            if existing_comm is None:
                comm_item = TurnItem(
                    id=commentary_id,
                    timestamp=now,
                    kind=TurnItemKind.COMMENTARY,
                    phase=TurnItemPhase.DELIVERED,
                    label="Commentary",
                    content=commentary_event.content,
                )
                # Appending chronologically preserves exact event ordering
                turn.items.append(comm_item)

        # -- Tool / Approval items --
        if event_name in ("PreToolUse", "PostToolUse", "PermissionRequest"):
            tool_name = str(event.get("tool_name", "tool"))
            tool_input = event.get("tool_input")
            _, label = self._format_tool_event_label(event_name, tool_name, tool_input)
            inv_id = self._extract_tool_invocation_id(event)
            sig = self._tool_invocation_signature(tool_name, tool_input)

            if event_name == "PermissionRequest":
                kind = TurnItemKind.APPROVAL
                phase = TurnItemPhase.WAITING

                existing: TurnItem | None = None
                if inv_id:
                    target_id = f"approval_{turn.id}_{inv_id}"
                    existing = next(
                        (
                            i
                            for i in turn.items
                            if i.id == target_id and i.kind == TurnItemKind.APPROVAL
                        ),
                        None,
                    )

                if existing is None:
                    item_id = (
                        f"approval_{turn.id}_{inv_id}"
                        if inv_id
                        else f"approval_{turn.id}_{uuid4().hex[:12]}"
                    )
                    new_item = TurnItem(
                        id=item_id,
                        timestamp=now,
                        kind=kind,
                        phase=phase,
                        label=label,
                        _sig=sig,
                    )
                    turn.items.append(new_item)
                else:
                    existing.phase = phase
                    existing.label = label
                    existing.timestamp = now

            elif event_name == "PreToolUse":
                kind = TurnItemKind.TOOL
                phase = TurnItemPhase.RUNNING

                # Mark any matching WAITING approval item as DELIVERED so it doesn't
                # steal PostToolUse
                matching_approval: TurnItem | None = None
                if inv_id:
                    target_id = f"approval_{turn.id}_{inv_id}"
                    matching_approval = next(
                        (
                            i
                            for i in turn.items
                            if i.id == target_id and i.kind == TurnItemKind.APPROVAL
                        ),
                        None,
                    )
                if matching_approval is None:
                    matching_approval = next(
                        (
                            i
                            for i in turn.items
                            if i.kind == TurnItemKind.APPROVAL
                            and i.phase == TurnItemPhase.WAITING
                            and (i._sig == sig or not i._sig)
                        ),
                        None,
                    )
                if matching_approval is not None:
                    matching_approval.phase = TurnItemPhase.DELIVERED

                item_id = (
                    f"tool_{turn.id}_{inv_id}" if inv_id else f"tool_{turn.id}_{uuid4().hex[:12]}"
                )
                new_item = TurnItem(
                    id=item_id,
                    timestamp=now,
                    kind=kind,
                    phase=phase,
                    label=label,
                    _sig=sig,
                )
                turn.items.append(new_item)

            else:  # PostToolUse
                kind = TurnItemKind.TOOL
                phase = TurnItemPhase.COMPLETED

                existing: TurnItem | None = None
                if inv_id:
                    target_id = f"tool_{turn.id}_{inv_id}"
                    existing = next(
                        (
                            i
                            for i in turn.items
                            if i.id == target_id
                            and i.kind == TurnItemKind.TOOL
                            and i.phase != TurnItemPhase.COMPLETED
                        ),
                        None,
                    )

                if existing is None:
                    # 1. Match running TOOL items with exact signature
                    existing = next(
                        (
                            i
                            for i in turn.items
                            if i.kind == TurnItemKind.TOOL
                            and i.phase == TurnItemPhase.RUNNING
                            and i._sig == sig
                        ),
                        None,
                    )
                if existing is None:
                    # 2. Match running TOOL items by tool_name prefix of signature
                    tool_prefix = f"{tool_name.strip().lower()}::"
                    existing = next(
                        (
                            i
                            for i in turn.items
                            if i.kind == TurnItemKind.TOOL
                            and i.phase == TurnItemPhase.RUNNING
                            and (i._sig.startswith(tool_prefix) or not i._sig)
                        ),
                        None,
                    )
                if existing is None:
                    # 3. Match any running TOOL item FIFO
                    existing = next(
                        (
                            i
                            for i in turn.items
                            if i.kind == TurnItemKind.TOOL and i.phase == TurnItemPhase.RUNNING
                        ),
                        None,
                    )
                if existing is None:
                    # 4. Fall back to waiting APPROVAL items if no running TOOL item exists
                    existing = next(
                        (
                            i
                            for i in turn.items
                            if i.kind == TurnItemKind.APPROVAL and i.phase == TurnItemPhase.WAITING
                        ),
                        None,
                    )

                if existing is not None:
                    existing.phase = phase
                    existing.label = label
                    existing.timestamp = now
                else:
                    item_id = (
                        f"tool_{turn.id}_{inv_id}"
                        if inv_id
                        else f"tool_{turn.id}_{uuid4().hex[:12]}"
                    )
                    new_item = TurnItem(
                        id=item_id,
                        timestamp=now,
                        kind=kind,
                        phase=phase,
                        label=label,
                        _sig=sig,
                    )
                    turn.items.append(new_item)

            # Enforce retention: keep at most MAX_TURN_TOOL_ITEMS tool/approval items
            tool_items = [
                i for i in turn.items if i.kind in (TurnItemKind.TOOL, TurnItemKind.APPROVAL)
            ]
            if len(tool_items) > MAX_TURN_TOOL_ITEMS:
                oldest_tool = tool_items[0]
                turn.items.remove(oldest_tool)

        elif event_name == "Stop":
            last_reply = event.get("last_assistant_message")
            final_content = None
            if isinstance(last_reply, str):
                normalized = last_reply.replace("\r\n", "\n").strip()
                if normalized:
                    final_content = normalized
            final_item = TurnItem(
                id=f"final_{turn.id}",
                timestamp=now,
                kind=TurnItemKind.FINAL,
                phase=TurnItemPhase.DELIVERED,
                label="最終答案",
                content=final_content,
            )
            # Replace existing final item if present, else append
            existing_final = next((i for i in turn.items if i.kind == TurnItemKind.FINAL), None)
            if existing_final is not None:
                existing_final.phase = TurnItemPhase.DELIVERED
                existing_final.label = final_item.label
                existing_final.content = final_item.content
                existing_final.timestamp = now
            else:
                turn.items.append(final_item)

    def _extract_commentary_event(
        self, session_id: str, event_name: str, event: dict[str, Any]
    ) -> RecentEvent | None:
        if event_name not in ("PreToolUse", "PostToolUse", "PermissionRequest"):
            return None

        transcript_path = event.get("transcript_path")
        commentary = self._read_transcript_commentary(transcript_path)
        if commentary is None:
            return None

        msg_id, content = commentary

        if self._last_commentary_ids.get(session_id) == msg_id:
            self._last_commentary_ids.move_to_end(session_id)
            return None

        if session_id in self._last_commentary_ids:
            self._last_commentary_ids.move_to_end(session_id)
        self._last_commentary_ids[session_id] = msg_id
        while len(self._last_commentary_ids) > MAX_SESSIONS_CACHE:
            self._last_commentary_ids.popitem(last=False)

        return RecentEvent(
            kind="reply",
            label="已回覆",
            content=content,
        )

    @staticmethod
    def _read_transcript_commentary(transcript_path: object) -> tuple[str, str] | None:
        """Fail-open tail read of a transcript file to find latest assistant commentary message."""
        if not isinstance(transcript_path, str) or not transcript_path.strip():
            return None
        try:
            path = Path(transcript_path)
            if not path.is_file():
                return None
            with path.open("rb") as f:
                f.seek(0, 2)
                size = f.tell()
                tail_start = max(0, size - MAX_TRANSCRIPT_TAIL_BYTES)
                f.seek(tail_start)
                tail = f.read().decode("utf-8", errors="replace")
            lines = tail.splitlines()
            if tail_start > 0 and lines:
                lines = lines[1:]
            for line in reversed(lines):
                try:
                    record = json.loads(line)
                except (TypeError, ValueError, json.JSONDecodeError):
                    continue
                if not isinstance(record, dict) or record.get("type") != "response_item":
                    continue
                payload = record.get("payload")
                if not isinstance(payload, dict):
                    continue
                if (
                    payload.get("type") == "message"
                    and payload.get("role") == "assistant"
                    and payload.get("phase") == "commentary"
                ):
                    msg_id = payload.get("id")
                    if not isinstance(msg_id, str) or not msg_id.strip():
                        continue
                    text = CodexAdapter._extract_text_from_content(payload.get("content"))
                    if not text:
                        continue
                    normalized = text.replace("\r\n", "\n").strip()
                    if not normalized:
                        continue
                    return msg_id.strip(), normalized[:1600]
        except (OSError, ValueError, UnicodeError):
            pass
        return None

    @staticmethod
    def _extract_text_from_content(content: Any) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            snippets: list[str] = []
            for item in content:
                if isinstance(item, str):
                    snippets.append(item)
                elif isinstance(item, dict):
                    t = item.get("text") or item.get("output_text")
                    if isinstance(t, str):
                        snippets.append(t)
            return "".join(snippets)
        if isinstance(content, dict):
            t = content.get("text") or content.get("output_text")
            if isinstance(t, str):
                return t
        return ""

    def _accumulate_models(self, session_id: str, event: dict[str, Any]) -> None:
        """Extract and accumulate model label(s) from event into per-session history."""
        labels: list[str] = []

        # 1. Direct model slug from event (Codex native events)
        event_slug = event.get("model")
        if isinstance(event_slug, str) and event_slug.strip():
            # Try to also get effort from event or transcript
            effort = event.get("effort") or self._read_transcript_effort(
                event.get("transcript_path")
            )
            label = normalize_model_slug(event_slug, effort)
            if label:
                labels.append(label)

        # 2. agy --model <slug> in tool_input.command (Gemini/Claude via PreToolUse/PostToolUse)
        if event.get("hook_event_name") in ("PreToolUse", "PostToolUse"):
            tool_input = event.get("tool_input")
            if isinstance(tool_input, dict):
                command = tool_input.get("command")
                agy_slug = extract_agy_model(command)
                if agy_slug:
                    label = normalize_model_slug(agy_slug)
                    if label:
                        labels.append(label)

        # Accumulate de-duped, ordered
        if not labels:
            return
        history = self._model_history.setdefault(session_id, [])
        for label in labels:
            self._accumulate_model_label(history, label)

    @staticmethod
    def _accumulate_model_label(history: list[str], label: str) -> None:
        """Accumulate a model label into history, deduplicating by base model name.

        If the same model base name is already in history:
          - If new label has effort or existing entry lacks effort, update entry in place.
          - If existing entry has effort and new label lacks effort, retain existing entry.
        If base model name is not in history:
          - Append new label if limit MAX_MODEL_HISTORY is not reached.
        """
        base_name = get_model_base_name(label)
        new_has_effort = has_effort_suffix(label)

        for i, existing in enumerate(history):
            if get_model_base_name(existing) == base_name:
                existing_has_effort = has_effort_suffix(existing)
                if new_has_effort or not existing_has_effort:
                    history[i] = label
                return

        if len(history) < MAX_MODEL_HISTORY:
            history.append(label)

    @staticmethod
    def _read_transcript_effort(transcript_path: object) -> str | None:
        """Fail-open tail read of a transcript file to find latest effort value."""
        if not isinstance(transcript_path, str) or not transcript_path.strip():
            return None
        try:
            path = Path(transcript_path)
            if not path.is_file():
                return None
            # Read a bounded tail; a partial first line is intentionally ignored.
            with path.open("rb") as f:
                f.seek(0, 2)  # seek to end
                size = f.tell()
                tail_start = max(0, size - MAX_TRANSCRIPT_TAIL_BYTES)
                f.seek(tail_start)
                tail = f.read().decode("utf-8", errors="replace")
            lines = tail.splitlines()
            if tail_start > 0 and lines:
                lines = lines[1:]
            for line in reversed(lines):
                try:
                    record = json.loads(line)
                except (TypeError, ValueError, json.JSONDecodeError):
                    continue
                if not isinstance(record, dict) or record.get("type") != "turn_context":
                    continue
                payload = record.get("payload")
                if not isinstance(payload, dict):
                    continue
                effort = payload.get("effort")
                if isinstance(effort, str) and effort.strip():
                    return effort.strip()
        except (OSError, ValueError, UnicodeError):
            pass
        return None

    def _remember_session(
        self, session_id: str, steps: tuple[str, ...] | None, current_step: int | None
    ) -> None:
        if session_id in self._session_cache:
            self._session_cache.move_to_end(session_id)
        self._session_cache[session_id] = {"steps": steps, "current_step": current_step}
        while len(self._session_cache) > MAX_SESSIONS_CACHE:
            self._session_cache.popitem(last=False)

    def _resolve_steps(
        self, session_id: str, event_name: str, event: dict[str, Any]
    ) -> tuple[tuple[str, ...] | None, int | None]:
        nested_steps, nested_curr = self._extract_nested_update_plan(event)
        if nested_steps is not None:
            self._remember_session(session_id, nested_steps, nested_curr)
            return nested_steps, nested_curr

        event_steps, event_curr = self._extract_steps_from_event(event)
        if event_steps is not None:
            steps = event_steps
            if event_curr is not None:
                current_step = max(1, min(event_curr, len(steps)))
            else:
                cached = self._session_cache.get(session_id)
                cached_curr = cached.get("current_step") if cached else None
                current_step = (
                    max(1, min(cached_curr, len(steps))) if cached_curr is not None else 1
                )
            self._remember_session(session_id, steps, current_step)
            return steps, current_step

        prompt_steps = None
        if event_name == "UserPromptSubmit" or "prompt" in event:
            prompt_steps = self._extract_steps_from_prompt(event.get("prompt"))

        if prompt_steps is not None:
            steps = prompt_steps
            if event_curr is not None:
                current_step = max(1, min(event_curr, len(steps)))
            else:
                cached = self._session_cache.get(session_id)
                cached_curr = cached.get("current_step") if cached else None
                current_step = (
                    max(1, min(cached_curr, len(steps))) if cached_curr is not None else 1
                )
            self._remember_session(session_id, steps, current_step)
            return steps, current_step

        cached = self._session_cache.get(session_id)
        if cached and cached.get("steps") is not None:
            steps = cached["steps"]
            raw_curr = event.get("current_step")
            if raw_curr is None:
                raw_curr = event.get("progress_step")

            if raw_curr is not None:
                try:
                    val = int(raw_curr)
                    current_step = max(1, min(val, len(steps)))
                except (ValueError, TypeError):
                    current_step = cached.get("current_step") or 1
            else:
                current_step = cached.get("current_step") or 1

            self._remember_session(session_id, steps, current_step)
            return steps, current_step

        return None, None

    @staticmethod
    def _extract_nested_update_plan(
        event: dict[str, Any],
    ) -> tuple[tuple[str, ...] | None, int | None]:
        tool_name = str(event.get("tool_name", "")).strip().lower()
        if tool_name and tool_name != "update_plan":
            return None, None
        tool_input = event.get("tool_input")
        if not isinstance(tool_input, dict):
            return None, None
        raw_plan = tool_input.get("plan")
        if not isinstance(raw_plan, list):
            return None, None

        steps_list: list[str] = []
        in_progress_idx: int | None = None
        pending_idx: int | None = None

        for item in raw_plan:
            if len(steps_list) >= MAX_STEP_COUNT:
                break
            if not isinstance(item, dict):
                continue
            step_title = item.get("step") or item.get("title")
            if not isinstance(step_title, str) or not step_title.strip():
                continue

            steps_list.append(step_title.strip()[:MAX_STEP_TITLE_LENGTH])
            item_idx = len(steps_list)

            status = str(item.get("status", "")).lower()
            if status == "in_progress" and in_progress_idx is None:
                in_progress_idx = item_idx
            elif status == "pending" and pending_idx is None:
                pending_idx = item_idx

        if not steps_list:
            return None, None

        steps = tuple(steps_list)
        if in_progress_idx is not None:
            current_step = in_progress_idx
        elif pending_idx is not None:
            current_step = pending_idx
        else:
            current_step = len(steps)

        return steps, current_step

    @staticmethod
    def _extract_steps(event: dict[str, Any]) -> tuple[tuple[str, ...] | None, int | None]:
        steps, current_step = CodexAdapter._extract_steps_from_event(event)
        if steps is not None and current_step is None:
            current_step = 1
        return steps, current_step

    @staticmethod
    def _extract_steps_from_event(
        event: dict[str, Any],
    ) -> tuple[tuple[str, ...] | None, int | None]:
        raw_steps = None
        for key in ("steps", "progress_steps", "plan"):
            val = event.get(key)
            if val is not None:
                raw_steps = val
                break

        if not isinstance(raw_steps, list):
            return None, None

        steps_list: list[str] = []
        for item in raw_steps:
            title: str | None = None
            if isinstance(item, str):
                title = item.strip()
            elif isinstance(item, dict):
                t = item.get("title") or item.get("name") or item.get("label")
                if isinstance(t, str):
                    title = t.strip()
            if title:
                steps_list.append(title[:MAX_STEP_TITLE_LENGTH])
            if len(steps_list) >= MAX_STEP_COUNT:
                break

        if not steps_list:
            return None, None

        steps = tuple(steps_list)

        raw_curr = event.get("current_step")
        if raw_curr is None:
            raw_curr = event.get("progress_step")

        current_step = None
        if raw_curr is not None:
            try:
                if isinstance(raw_curr, (int, float, str)):
                    val = int(raw_curr)
                    if val < 1:
                        current_step = 1
                    elif val > len(steps):
                        current_step = len(steps)
                    else:
                        current_step = val
            except (ValueError, TypeError):
                current_step = None

        return steps, current_step

    @staticmethod
    def _is_valid_step_title(title: str, code_keywords: set[str]) -> bool:
        if not title:
            return False
        if title.startswith(("<", "#", "http://", "https://")):
            return False
        if title.casefold().startswith("# files mentioned"):
            return False
        first_token = title.split()[0].lower().rstrip("():;")
        if first_token in code_keywords:
            return False
        return not any(sym in title for sym in ("=>", "};", "==", "!=", "print(", "console.log"))

    @staticmethod
    def _extract_steps_from_prompt(prompt: object) -> tuple[str, ...] | None:
        if not isinstance(prompt, str) or not prompt.strip():
            return None

        marker_index = prompt.casefold().find(PROMPT_SECTION_MARKER.casefold())
        content = (
            prompt[marker_index + len(PROMPT_SECTION_MARKER) :] if marker_index >= 0 else prompt
        )

        code_keywords = {
            "import",
            "from",
            "def",
            "class",
            "return",
            "const",
            "let",
            "var",
            "function",
            "public",
            "private",
            "protected",
            "package",
            "#include",
            "using",
            "git",
            "cd",
            "npm",
            "pip",
            "python",
            "node",
            "curl",
            "wget",
            "sudo",
            "chmod",
            "echo",
            "cat",
            "if",
            "else",
            "for",
            "while",
            "switch",
            "try",
            "catch",
        }

        lines = content.splitlines()

        # Try Numbered List
        numbered_steps: list[str] = []
        expected_num = 1
        in_code_block = False
        num_pattern = re.compile(r"^\s*(\d+)[\.\)]\s+(.+)$")

        for raw_line in lines:
            line_str = raw_line.strip()
            if line_str.startswith("```") or line_str.startswith("~~~"):
                in_code_block = not in_code_block
                continue
            if in_code_block or not line_str:
                continue

            match = num_pattern.match(raw_line)
            if match:
                num_val = int(match.group(1))
                title = match.group(2).strip()

                if CodexAdapter._is_valid_step_title(title, code_keywords):
                    if expected_num == 1 and num_val != 1:
                        continue
                    if num_val == expected_num:
                        numbered_steps.append(title[:MAX_STEP_TITLE_LENGTH])
                        expected_num += 1
                        if len(numbered_steps) >= MAX_STEP_COUNT:
                            break
                    else:
                        break
                else:
                    if numbered_steps:
                        break
            else:
                if numbered_steps:
                    break

        if numbered_steps:
            return tuple(numbered_steps)

        # Try Checkbox List
        checkbox_steps: list[str] = []
        in_code_block = False
        cb_pattern = re.compile(r"^\s*[\-\*\+]\s*\[[ xX]?\]\s+(.+)$")

        for raw_line in lines:
            line_str = raw_line.strip()
            if line_str.startswith("```") or line_str.startswith("~~~"):
                in_code_block = not in_code_block
                continue
            if in_code_block or not line_str:
                continue

            match = cb_pattern.match(raw_line)
            if match:
                title = match.group(1).strip()
                if CodexAdapter._is_valid_step_title(title, code_keywords):
                    checkbox_steps.append(title[:MAX_STEP_TITLE_LENGTH])
                    if len(checkbox_steps) >= MAX_STEP_COUNT:
                        break
                else:
                    if checkbox_steps:
                        break
            else:
                if checkbox_steps:
                    break

        if checkbox_steps:
            return tuple(checkbox_steps)

        return None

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
        if tool_summary == "指令":
            tool_messages = {
                "PreToolUse": "執行了指令",
                "PostToolUse": "完成了指令",
                "PermissionRequest": "需要確認指令",
            }
        else:
            tool_messages = {
                "PreToolUse": f"正在執行 {tool_summary}",
                "PostToolUse": f"已完成 {tool_summary}",
                "PermissionRequest": f"需要確認 {tool_summary}",
            }

        if event_name in tool_messages:
            status = (
                AgentStatus.WAITING if event_name == "PermissionRequest" else AgentStatus.WORKING
            )
            return status, tool_messages[event_name]

        mappings: dict[str, tuple[AgentStatus, str]] = {
            "SessionStart": (AgentStatus.IDLE, "Codex session ready"),
            "SessionEnd": (AgentStatus.IDLE, "Codex session ended"),
            "UserPromptSubmit": (AgentStatus.WORKING, "Task started"),
            "Stop": (AgentStatus.COMPLETED, "Task completed"),
        }
        return mappings.get(event_name, (AgentStatus.WORKING, f"Codex: {event_name}"))

    @staticmethod
    def _tool_summary(tool_name: str, tool_input: Any) -> str:
        """Return a clean event summary without leaking detailed command line or path parameters."""
        lower_name = (tool_name or "").lower()
        command_tools = {
            "bash",
            "shell",
            "powershell",
            "cmd",
            "exec",
            "terminal",
            "shell_command",
            "powershell_command",
            "run_command",
        }
        is_command_tool = (
            lower_name in command_tools
            or any(kw in lower_name for kw in ("shell", "command", "exec"))
            or (isinstance(tool_input, dict) and "command" in tool_input)
        )
        if is_command_tool:
            return "指令"

        if isinstance(tool_input, dict):
            description = tool_input.get("description")
            if isinstance(description, str) and description.strip():
                compact = " ".join(description.split())
                return compact[: MAX_MESSAGE_LENGTH - 5].rstrip()
            if "file_path" in tool_input or "path" in tool_input:
                return "檔案"

        if lower_name in (
            "fileedit",
            "fileread",
            "view_file",
            "write_to_file",
            "replace_file_content",
        ):
            return "檔案"

        return tool_name or "指令"

    @staticmethod
    def _format_tool_event_label(
        event_name: str, tool_name: str, tool_input: Any
    ) -> tuple[str, str]:
        """Format event label and kind consistently for current_turn and recent_events."""
        tool_summary = CodexAdapter._tool_summary(tool_name, tool_input)
        if tool_summary == "指令":
            kind_str = "command"
            raw_command = tool_input.get("command") if isinstance(tool_input, dict) else None
            preview = redact_command(raw_command)
            if preview:
                if event_name == "PreToolUse":
                    label = f"正在執行 {preview}"
                elif event_name == "PostToolUse":
                    label = f"已執行 {preview}"
                else:  # PermissionRequest
                    label = f"需要確認 {preview}"
            else:
                if event_name == "PreToolUse":
                    label = "執行了指令"
                elif event_name == "PostToolUse":
                    label = "完成了指令"
                else:  # PermissionRequest
                    label = "需要確認指令"
        else:
            kind_str = "tool"
            if event_name == "PreToolUse":
                label = f"正在執行 {tool_summary}"
            elif event_name == "PostToolUse":
                label = f"已完成 {tool_summary}"
            else:  # PermissionRequest
                label = f"需要確認 {tool_summary}"
        return kind_str, label[:MAX_MESSAGE_LENGTH]

    @staticmethod
    def _extract_recent_event(
        event_name: str, event: dict[str, Any], message: str
    ) -> RecentEvent | None:
        if event_name in ("PreToolUse", "PostToolUse", "PermissionRequest"):
            tool_name = str(event.get("tool_name", "tool"))
            tool_input = event.get("tool_input")
            kind, label = CodexAdapter._format_tool_event_label(event_name, tool_name, tool_input)
            return RecentEvent(kind=kind, label=label, content=None)

        if event_name == "Stop":
            last_reply = event.get("last_assistant_message")
            if isinstance(last_reply, str):
                normalized = last_reply.replace("\r\n", "\n").strip()
                if normalized:
                    return RecentEvent(
                        kind="reply",
                        label="已回覆",
                        content=normalized[:1600],
                    )

        return None
