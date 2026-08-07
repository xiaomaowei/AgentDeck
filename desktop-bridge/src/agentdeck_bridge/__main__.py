"""Command-line entry point for the AgentDeck bridge."""

from __future__ import annotations

import logging
import os

from aiohttp import web

from .server import BridgeSettings, create_app


def _env_enabled(name: str, default: bool = True) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().casefold() not in {"0", "false", "no", "off"}


def main() -> None:
    logging.basicConfig(level=os.environ.get("AGENTDECK_LOG_LEVEL", "INFO"))
    settings = BridgeSettings(
        host=os.environ.get("AGENTDECK_HOST", "127.0.0.1"),
        port=int(os.environ.get("AGENTDECK_PORT", "8765")),
        approval_timeout=float(os.environ.get("AGENTDECK_APPROVAL_TIMEOUT", "300")),
        serial_port=os.environ.get("AGENTDECK_SERIAL_PORT") or None,
        serial_baud=int(os.environ.get("AGENTDECK_SERIAL_BAUD", "115200")),
        usb_enabled=_env_enabled("AGENTDECK_USB_ENABLED"),
    )
    web.run_app(create_app(settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
