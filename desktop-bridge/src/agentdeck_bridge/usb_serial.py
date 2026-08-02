"""USB CDC serial transport for AgentDeck devices."""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections.abc import Awaitable, Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass
from typing import Any, Protocol

import serial
from serial.tools import list_ports

LOGGER = logging.getLogger(__name__)
ESPRESSIF_USB_VID = 0x303A
AGENTDECK_USB_PID = 0x1001
MAX_SERIAL_MESSAGE_SIZE = 16 * 1024


class PortInfo(Protocol):
    device: str
    vid: int | None
    pid: int | None


def choose_serial_port(ports: Iterable[PortInfo], preferred: str | None = None) -> str | None:
    if preferred:
        return preferred
    for port in ports:
        if port.vid == ESPRESSIF_USB_VID and port.pid == AGENTDECK_USB_PID:
            return port.device
    return None


@dataclass(frozen=True, slots=True)
class UsbSerialSettings:
    port: str | None = None
    baud: int = 115200
    reconnect_delay: float = 1.0


class UsbSerialTransport:
    def __init__(
        self,
        on_message: Callable[[dict[str, Any]], Awaitable[None]],
        on_connect: Callable[[], Awaitable[None]],
        settings: UsbSerialSettings | None = None,
    ) -> None:
        self.settings = settings or UsbSerialSettings()
        self.on_message = on_message
        self.on_connect = on_connect
        self._serial: serial.Serial | None = None
        self._task: asyncio.Task[None] | None = None
        self._write_lock = threading.Lock()
        self._stopping = False
        self.port: str | None = None

    @property
    def connected(self) -> bool:
        return self._serial is not None and self._serial.is_open

    async def start(self) -> None:
        if self._task is None:
            self._stopping = False
            self._task = asyncio.create_task(self._run(), name="agentdeck-usb")

    async def stop(self) -> None:
        self._stopping = True
        connection = self._serial
        if connection is not None:
            await asyncio.to_thread(connection.close)
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def send_json(self, data: dict[str, Any]) -> bool:
        connection = self._serial
        if connection is None or not connection.is_open:
            return False
        payload = (json.dumps(data, separators=(",", ":")) + "\n").encode()
        try:
            await asyncio.to_thread(self._write, connection, payload)
        except (OSError, serial.SerialException):
            LOGGER.warning("USB serial write failed on %s", self.port, exc_info=True)
            return False
        return True

    def _write(self, connection: serial.Serial, payload: bytes) -> None:
        with self._write_lock:
            connection.write(payload)
            connection.flush()

    async def _run(self) -> None:
        while not self._stopping:
            port = choose_serial_port(list_ports.comports(), self.settings.port)
            if port is None:
                await asyncio.sleep(self.settings.reconnect_delay)
                continue
            try:
                await self._read_port(port)
            except (OSError, serial.SerialException):
                LOGGER.warning("USB serial connection lost on %s", port)
            finally:
                connection = self._serial
                self._serial = None
                self.port = None
                if connection is not None and connection.is_open:
                    connection.close()
            if not self._stopping:
                await asyncio.sleep(self.settings.reconnect_delay)

    async def _read_port(self, port: str) -> None:
        connection = serial.Serial(
            port,
            self.settings.baud,
            timeout=0.25,
            write_timeout=1,
        )
        # ESP32-S3 USB Serial/JTAG treats asserted control lines as a reset request.
        connection.dtr = False
        connection.rts = False
        # Changing the control lines restarts the board; do not write during boot.
        await asyncio.sleep(4.0)
        self._serial = connection
        self.port = port
        LOGGER.info("AgentDeck USB connected on %s", port)
        await self.on_connect()

        while not self._stopping and connection.is_open:
            raw = await asyncio.to_thread(connection.readline, MAX_SERIAL_MESSAGE_SIZE)
            if not raw:
                continue
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                LOGGER.warning("Ignoring invalid USB serial JSON")
                continue
            if isinstance(data, dict):
                await self.on_message(data)
