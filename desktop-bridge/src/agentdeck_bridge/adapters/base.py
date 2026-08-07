"""Interfaces implemented by AI coding agent integrations."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from ..models import AgentState, DeviceAction


@dataclass(frozen=True, slots=True)
class HookUpdate:
    state: AgentState
    waits_for_action: bool = False
    remove_session: bool = False


class AgentAdapter(ABC):
    name: str

    @abstractmethod
    def translate(self, event: dict[str, Any]) -> HookUpdate:
        """Translate a provider lifecycle event into a neutral state."""

    @abstractmethod
    def action_response(self, action: DeviceAction) -> dict[str, Any]:
        """Translate a neutral action into the provider hook response."""
