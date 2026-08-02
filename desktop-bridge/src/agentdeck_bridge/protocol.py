"""AgentDeck Protocol v1 serialization and input validation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from .models import AgentState, DeviceAction

PROTOCOL_VERSION = "1.0"


class ProtocolError(ValueError):
    """Raised when a device message violates the supported protocol shape."""


def envelope(
    message_type: str, payload: dict[str, Any], message_id: str | None = None
) -> dict[str, Any]:
    return {
        "version": PROTOCOL_VERSION,
        "type": message_type,
        "id": message_id or f"msg_{uuid4().hex}",
        "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "payload": payload,
    }


def state_message(state: AgentState) -> dict[str, Any]:
    return envelope("state", state.payload(), state.id)


def error_message(code: str, message: str) -> dict[str, Any]:
    return envelope("error", {"code": code, "message": message})


def parse_action(data: object) -> tuple[DeviceAction, str | None]:
    if not isinstance(data, dict):
        raise ProtocolError("message must be a JSON object")
    if data.get("version") != PROTOCOL_VERSION or data.get("type") != "action":
        raise ProtocolError("unsupported message version or type")
    payload = data.get("payload")
    if not isinstance(payload, dict):
        raise ProtocolError("payload must be an object")
    try:
        action = DeviceAction(payload.get("action"))
    except (TypeError, ValueError) as exc:
        raise ProtocolError("unsupported action") from exc
    target_id = payload.get("target_id")
    if target_id is not None and not isinstance(target_id, str):
        raise ProtocolError("target_id must be a string or null")
    return action, target_id
