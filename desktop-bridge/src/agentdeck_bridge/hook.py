"""Fail-open Codex command hook client.

Codex writes one JSON event to stdin. This client forwards a compact JSON payload
to the local bridge and prints only the provider response expected by Codex.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_BRIDGE_URL = "http://127.0.0.1:8765"
DEFAULT_TIMEOUT_SECONDS = 310.0
MAX_PAYLOAD_BYTES = 60 * 1024  # 60 KiB target limit

ALLOWED_TOOL_INPUT_KEYS = {"command", "description", "path", "file_path", "plan"}


def _truncate_str(val: str, max_chars: int) -> str:
    if len(val) <= max_chars:
        return val
    return val[:max_chars]


def _compact_list_item(item: Any, max_str: int = 200) -> Any:
    if isinstance(item, str):
        return _truncate_str(item, max_str)
    if isinstance(item, dict):
        c_item: dict[str, Any] = {}
        for k in ("step", "title", "name", "status"):
            if k in item:
                v = item[k]
                c_item[k] = _truncate_str(v, max_str) if isinstance(v, str) else v
        return c_item
    return item


def _compact_list(lst: list[Any], max_items: int = 20, max_str: int = 200) -> list[Any]:
    return [_compact_list_item(item, max_str) for item in lst[:max_items]]


def _compact_tool_input(tool_input: dict[str, Any], max_str_len: int = 4000) -> dict[str, Any]:
    compact: dict[str, Any] = {}
    for key in ALLOWED_TOOL_INPUT_KEYS:
        if key not in tool_input:
            continue
        val = tool_input[key]
        if key == "plan" and isinstance(val, list):
            compact["plan"] = _compact_list(val, max_items=20, max_str=200)
        elif isinstance(val, str):
            compact[key] = _truncate_str(val, max_str_len)
        else:
            compact[key] = val
    return compact


def compact_payload(parsed: dict[str, Any], raw_bytes: bytes | None = None) -> bytes:
    """Create a compact, valid UTF-8 JSON payload guaranteed to be <= MAX_PAYLOAD_BYTES.

    PostToolUse removes the large tool_response field while retaining metadata and
    fields used by CodexAdapter. Small events are preserved intact without key projection.
    """
    is_post_tool_use = parsed.get("hook_event_name") == "PostToolUse"

    # 1. If small non-PostToolUse event with raw_bytes <= MAX_PAYLOAD_BYTES, return raw_bytes intact
    if raw_bytes is not None and len(raw_bytes) <= MAX_PAYLOAD_BYTES and not is_post_tool_use:
        return raw_bytes

    event = dict(parsed)

    # 2. For PostToolUse, remove tool_response field (only tool_response, not tool_output)
    if is_post_tool_use and "tool_response" in event:
        resp = event.pop("tool_response")
        try:
            resp_bytes = len(json.dumps(resp, ensure_ascii=False).encode("utf-8"))
        except (TypeError, ValueError, OverflowError):
            resp_bytes = 0
        event["_tool_response_omitted"] = True
        event["_tool_response_bytes"] = resp_bytes

    # Check if payload without tool_response is already <= MAX_PAYLOAD_BYTES
    try:
        encoded = json.dumps(event, ensure_ascii=False).encode("utf-8")
        if len(encoded) <= MAX_PAYLOAD_BYTES:
            return encoded
    except (TypeError, ValueError, OverflowError):
        pass

    # 3. First compaction pass: project tool_input & truncate prompt/last_assistant_message
    if "tool_input" in event:
        t_in = event["tool_input"]
        if isinstance(t_in, dict):
            event["tool_input"] = _compact_tool_input(t_in, max_str_len=4000)
        elif isinstance(t_in, str):
            event["tool_input"] = _truncate_str(t_in, 4000)

    for field, limit in (("prompt", 8000), ("last_assistant_message", 4000)):
        if field in event and isinstance(event[field], str):
            event[field] = _truncate_str(event[field], limit)

    try:
        encoded = json.dumps(event, ensure_ascii=False).encode("utf-8")
        if len(encoded) <= MAX_PAYLOAD_BYTES:
            return encoded
    except (TypeError, ValueError, OverflowError):
        pass

    # 4. Secondary compaction pass (stricter Limits)
    if "tool_input" in event and isinstance(event["tool_input"], dict):
        event["tool_input"] = _compact_tool_input(event["tool_input"], max_str_len=1000)
    for field, limit in (("prompt", 1000), ("last_assistant_message", 1000)):
        if field in event and isinstance(event[field], str):
            event[field] = _truncate_str(event[field], limit)

    try:
        encoded = json.dumps(event, ensure_ascii=False).encode("utf-8")
        if len(encoded) <= MAX_PAYLOAD_BYTES:
            return encoded
    except (TypeError, ValueError, OverflowError):
        pass

    # 5. Fallback dictionary with bounded lists and scalar strings
    fallback: dict[str, Any] = {}
    scalar_string_keys = (
        "hook_event_name",
        "session_id",
        "cwd",
        "model",
        "effort",
        "transcript_path",
        "tool_name",
        "conversation_title",
        "thread_name",
        "conversation_name",
    )
    for key in scalar_string_keys:
        if key in event and isinstance(event[key], str):
            fallback[key] = _truncate_str(event[key], 200)

    for key in ("current_step", "progress_step", "_tool_response_omitted", "_tool_response_bytes"):
        if key in event:
            fallback[key] = event[key]

    for key in ("steps", "progress_steps", "plan"):
        if key in event and isinstance(event[key], list):
            fallback[key] = _compact_list(event[key], max_items=20, max_str=200)

    if "tool_input" in event and isinstance(event["tool_input"], dict):
        fallback["tool_input"] = _compact_tool_input(event["tool_input"], max_str_len=500)
    if "prompt" in event and isinstance(event["prompt"], str):
        fallback["prompt"] = _truncate_str(event["prompt"], 500)
    if "last_assistant_message" in event and isinstance(event["last_assistant_message"], str):
        fallback["last_assistant_message"] = _truncate_str(event["last_assistant_message"], 500)

    try:
        encoded = json.dumps(fallback, ensure_ascii=False).encode("utf-8")
        if len(encoded) <= MAX_PAYLOAD_BYTES:
            return encoded
    except (TypeError, ValueError, OverflowError):
        pass

    # 6. Minimal guaranteed payload (hard safety net <= MAX_PAYLOAD_BYTES)
    minimal: dict[str, Any] = {}
    for key in ("hook_event_name", "session_id", "cwd", "model", "tool_name"):
        if key in event and isinstance(event[key], str):
            minimal[key] = _truncate_str(event[key], 100)
    if "_tool_response_omitted" in event:
        minimal["_tool_response_omitted"] = event["_tool_response_omitted"]
    if "_tool_response_bytes" in event:
        minimal["_tool_response_bytes"] = event["_tool_response_bytes"]

    return json.dumps(minimal, ensure_ascii=False).encode("utf-8")


def forward(payload: bytes) -> bytes:
    base_url = os.environ.get("AGENTDECK_BRIDGE_URL", DEFAULT_BRIDGE_URL).rstrip("/")
    timeout = float(os.environ.get("AGENTDECK_HOOK_TIMEOUT", DEFAULT_TIMEOUT_SECONDS))
    request = Request(
        f"{base_url}/api/v1/hooks/codex",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:  # noqa: S310 - localhost is configurable by design
        return response.read()


def main() -> None:
    try:
        raw = sys.stdin.buffer.read()
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("hook input must be an object")
        payload = compact_payload(parsed, raw_bytes=raw)
        response = forward(payload)
        if response and response.strip() != b"null":
            sys.stdout.buffer.write(response)
    except (ValueError, json.JSONDecodeError, HTTPError, URLError, TimeoutError, OSError) as exc:
        print(f"AgentDeck hook unavailable: {exc}", file=sys.stderr)
        # Fail open so a disconnected dashboard never blocks Codex.


if __name__ == "__main__":
    main()
