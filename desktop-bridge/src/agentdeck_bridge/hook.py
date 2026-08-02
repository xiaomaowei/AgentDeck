"""Fail-open Codex command hook client.

Codex writes one JSON event to stdin. This client forwards it to the local
bridge and prints only the provider response expected by Codex.
"""

from __future__ import annotations

import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_BRIDGE_URL = "http://127.0.0.1:8765"
DEFAULT_TIMEOUT_SECONDS = 310.0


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
        response = forward(raw)
        if response and response.strip() not in {b"{}", b"null"}:
            sys.stdout.buffer.write(response)
    except (ValueError, json.JSONDecodeError, HTTPError, URLError, TimeoutError, OSError) as exc:
        print(f"AgentDeck hook unavailable: {exc}", file=sys.stderr)
        # Fail open so a disconnected dashboard never blocks Codex.


if __name__ == "__main__":
    main()
