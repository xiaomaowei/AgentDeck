"""Agent provider adapter registry."""

from .base import AgentAdapter, HookUpdate
from .codex import CodexAdapter

__all__ = ["AgentAdapter", "CodexAdapter", "HookUpdate"]
