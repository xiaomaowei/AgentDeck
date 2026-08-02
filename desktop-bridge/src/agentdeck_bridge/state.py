"""In-memory state and approval coordination for the MVP."""

from __future__ import annotations

import asyncio
from collections import OrderedDict

from .models import AgentState, AgentStatus, DeviceAction


class StateStore:
    def __init__(self) -> None:
        self._states: OrderedDict[str, AgentState] = OrderedDict()
        self._active_key: str | None = None
        self._lock = asyncio.Lock()

    async def upsert(self, state: AgentState) -> AgentState:
        async with self._lock:
            previous = self._states.get(state.key)
            if previous is not None and state.status not in {AgentStatus.IDLE}:
                state.started_at = previous.started_at
            self._states[state.key] = state
            self._active_key = state.key
            return state

    async def current(self) -> AgentState | None:
        async with self._lock:
            return self._states.get(self._active_key) if self._active_key else None

    async def next(self) -> AgentState | None:
        async with self._lock:
            if not self._states:
                return None
            keys = list(self._states)
            if self._active_key not in keys:
                self._active_key = keys[0]
            else:
                self._active_key = keys[(keys.index(self._active_key) + 1) % len(keys)]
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
