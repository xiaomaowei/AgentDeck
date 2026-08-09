"""In-memory state and approval coordination for the MVP."""

from __future__ import annotations

import asyncio
from collections import OrderedDict

from .models import (
    AgentState,
    AgentStatus,
    DeviceAction,
    RecentEvent,
    get_model_base_name,
    has_effort_suffix,
)


def _is_attachment_placeholder(name: str) -> bool:
    return name.casefold().startswith("# files mentioned by the user:")


class StateStore:
    def __init__(self) -> None:
        self._states: OrderedDict[str, AgentState] = OrderedDict()
        self._project_keys: OrderedDict[str, str] = OrderedDict()
        self._active_key: str | None = None
        self._lock = asyncio.Lock()

    async def upsert(self, state: AgentState) -> AgentState:
        async with self._lock:
            if state.project_id is None:
                return state
            previous = self._states.get(state.key)
            if previous is not None and state.status not in {AgentStatus.IDLE}:
                state.started_at = previous.started_at
            if previous is not None and previous.conversation_name:
                preserve_name = not state.conversation_name or (
                    state.conversation_name != previous.conversation_name
                    and state.conversation_name_source != "session_index"
                    and not _is_attachment_placeholder(previous.conversation_name)
                )
                if preserve_name:
                    state.conversation_name = previous.conversation_name
                    state.conversation_name_source = previous.conversation_name_source
            prev_events = previous.recent_events if previous is not None else ()
            combined = prev_events + state.recent_events
            deduped_events: list[RecentEvent] = []
            for ev in combined:
                if not deduped_events or ev != deduped_events[-1]:
                    deduped_events.append(ev)
            state.recent_events = tuple(deduped_events[-6:])

            # Merge model history: preserve previous accumulated models, add new ones.
            # Deduplicate by base model name (strips effort suffix), upgrading bare label
            # to effort-qualified label in-place when the same base name appears again.
            if previous is not None and previous.models:
                merged_models: list[str] = list(previous.models)
                for m in state.models:
                    base = get_model_base_name(m)
                    new_has_effort = has_effort_suffix(m)
                    matched = False
                    for i, existing in enumerate(merged_models):
                        if get_model_base_name(existing) == base:
                            # Upgrade bare → effort in-place; never downgrade effort → bare
                            if new_has_effort or not has_effort_suffix(existing):
                                merged_models[i] = m
                            matched = True
                            break
                    if not matched and len(merged_models) < 8:
                        merged_models.append(m)
                state.models = tuple(merged_models[:8])

            self._states[state.key] = state
            self._states.move_to_end(state.key)
            self._project_keys[state.project_key] = state.key
            self._project_keys.move_to_end(state.project_key)
            self._active_key = state.key
            return state

    async def remove(self, state: AgentState) -> None:
        async with self._lock:
            self._states.pop(state.key, None)
            if self._project_keys.get(state.project_key) == state.key:
                replacement = next(
                    (
                        candidate
                        for candidate in reversed(self._states.values())
                        if candidate.project_key == state.project_key
                    ),
                    None,
                )
                if replacement is None:
                    self._project_keys.pop(state.project_key, None)
                else:
                    self._project_keys[state.project_key] = replacement.key

            if self._active_key == state.key:
                self._active_key = next(reversed(self._states), None)

    async def current(self) -> AgentState | None:
        async with self._lock:
            return self._states.get(self._active_key) if self._active_key else None

    async def project_states(self) -> list[AgentState]:
        """Return the latest session for every project in display order."""
        async with self._lock:
            return [self._states[key] for key in self._project_keys.values()]

    async def next_project(self) -> AgentState | None:
        async with self._lock:
            if not self._project_keys:
                return None
            projects = list(self._project_keys)
            current = self._states.get(self._active_key) if self._active_key else None
            if current is None or current.project_key not in projects:
                next_project = projects[0]
            else:
                next_project = projects[(projects.index(current.project_key) + 1) % len(projects)]
            self._active_key = self._project_keys[next_project]
            return self._states[self._active_key]

    async def previous_project(self) -> AgentState | None:
        async with self._lock:
            if not self._project_keys:
                return None
            projects = list(self._project_keys)
            current = self._states.get(self._active_key) if self._active_key else None
            if current is None or current.project_key not in projects:
                prev_project = projects[-1]
            else:
                curr_idx = projects.index(current.project_key)
                prev_project = projects[(curr_idx - 1) % len(projects)]
            self._active_key = self._project_keys[prev_project]
            return self._states[self._active_key]

    async def select_project(self, target_id: str) -> AgentState | None:
        async with self._lock:
            if not target_id:
                return None
            target_state = None
            for state in self._states.values():
                if state.id == target_id:
                    target_state = state
                    break
            if target_state is None:
                return None
            active_key = self._project_keys.get(target_state.project_key)
            if active_key is None:
                return None
            self._active_key = active_key
            return self._states.get(self._active_key)

    async def next_session(self) -> AgentState | None:
        async with self._lock:
            current = self._states.get(self._active_key) if self._active_key else None
            if current is None:
                return None
            sessions = [
                key
                for key, state in self._states.items()
                if state.project_key == current.project_key
            ]
            if not sessions:
                return current
            self._active_key = sessions[(sessions.index(current.key) + 1) % len(sessions)]
            return self._states[self._active_key]

    async def clear_current(self) -> AgentState | None:
        async with self._lock:
            state = self._states.get(self._active_key) if self._active_key else None
            if state is None or state.requires_action:
                return state
            state.status = AgentStatus.IDLE
            state.message = "Notification cleared"
            return state


class ApprovalBroker:
    def __init__(self) -> None:
        self._pending: dict[str, asyncio.Future[DeviceAction]] = {}

    def register(self, target_id: str) -> asyncio.Future[DeviceAction]:
        future = asyncio.get_running_loop().create_future()
        previous = self._pending.pop(target_id, None)
        if previous is not None and not previous.done():
            previous.cancel()
        self._pending[target_id] = future
        return future

    def resolve(self, target_id: str | None, action: DeviceAction) -> bool:
        if target_id is None:
            return False
        future = self._pending.pop(target_id, None)
        if future is None or future.done():
            return False
        future.set_result(action)
        return True

    def discard(self, target_id: str) -> None:
        future = self._pending.pop(target_id, None)
        if future is not None and not future.done():
            future.cancel()
