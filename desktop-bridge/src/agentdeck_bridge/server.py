"""HTTP hook receiver and WebSocket server for AgentDeck devices."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from aiohttp import WSMsgType, web

from .adapters import AgentAdapter, CodexAdapter
from .models import AgentStatus, DeviceAction
from .protocol import ProtocolError, envelope, error_message, parse_action, state_message
from .state import ApprovalBroker, StateStore

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class BridgeSettings:
    host: str = "0.0.0.0"
    port: int = 8765
    approval_timeout: float = 300.0


class BridgeService:
    def __init__(self, settings: BridgeSettings | None = None) -> None:
        self.settings = settings or BridgeSettings()
        self.store = StateStore()
        self.approvals = ApprovalBroker()
        self.adapters: dict[str, AgentAdapter] = {"codex": CodexAdapter()}
        self.sockets: set[web.WebSocketResponse] = set()

    def create_app(self) -> web.Application:
        app = web.Application(client_max_size=64 * 1024)
        app["service"] = self
        app.add_routes(
            [
                web.get("/health", self.health),
                web.post("/api/v1/hooks/{agent}", self.receive_hook),
                web.get("/ws/device", self.device_socket),
            ]
        )
        return app

    async def health(self, request: web.Request) -> web.Response:
        return web.json_response({"status": "ok", "devices": len(self.sockets)})

    async def receive_hook(self, request: web.Request) -> web.Response:
        adapter = self.adapters.get(request.match_info["agent"])
        if adapter is None:
            raise web.HTTPNotFound(text="unknown agent adapter")
        try:
            payload = await request.json()
        except (ValueError, TypeError) as exc:
            raise web.HTTPBadRequest(text="invalid JSON") from exc
        if not isinstance(payload, dict):
            raise web.HTTPBadRequest(text="hook payload must be an object")

        update = adapter.translate(payload)
        wait_future: asyncio.Future[DeviceAction] | None = None
        if update.waits_for_action and update.state.target_id:
            wait_future = self.approvals.register(update.state.target_id)
        await self.store.upsert(update.state)
        await self.broadcast_current()

        if wait_future is None or update.state.target_id is None:
            return web.json_response({})

        try:
            action = await asyncio.wait_for(wait_future, timeout=self.settings.approval_timeout)
        except (TimeoutError, asyncio.CancelledError):
            self.approvals.discard(update.state.target_id)
            update.state.message = "Approval timed out; use Codex"
            await self.broadcast_current()
            return web.json_response({})

        update.state.requires_action = False
        update.state.actions = ()
        update.state.target_id = None
        update.state.status = (
            AgentStatus.WORKING if action is DeviceAction.APPROVE else AgentStatus.ERROR
        )
        update.state.message = (
            "Approved from AgentDeck"
            if action is DeviceAction.APPROVE
            else "Rejected from AgentDeck"
        )
        await self.broadcast_current()
        return web.json_response(adapter.action_response(action))

    async def device_socket(self, request: web.Request) -> web.WebSocketResponse:
        socket = web.WebSocketResponse(heartbeat=20, receive_timeout=70, max_msg_size=16 * 1024)
        await socket.prepare(request)
        self.sockets.add(socket)
        try:
            current = await self.store.current()
            if current is not None:
                await socket.send_json(state_message(current))
            async for message in socket:
                if message.type is WSMsgType.TEXT:
                    await self._handle_device_message(socket, message.json())
                elif message.type is WSMsgType.ERROR:
                    LOGGER.warning("Device socket error: %s", socket.exception())
        except (ValueError, TypeError) as exc:
            await socket.send_json(error_message("invalid_json", str(exc)))
        finally:
            self.sockets.discard(socket)
        return socket

    async def _handle_device_message(self, socket: web.WebSocketResponse, data: Any) -> None:
        try:
            action, target_id = parse_action(data)
        except ProtocolError as exc:
            await socket.send_json(error_message("invalid_action", str(exc)))
            return

        accepted = True
        if action is DeviceAction.NEXT:
            await self.store.next()
        elif action is DeviceAction.CLEAR:
            await self.store.clear_current()
        else:
            accepted = self.approvals.resolve(target_id, action)
        await socket.send_json(
            envelope("action_result", {"accepted": accepted, "action": action.value})
        )
        await self.broadcast_current()

    async def broadcast_current(self) -> None:
        state = await self.store.current()
        if state is None:
            return
        message = state_message(state)
        closed: list[web.WebSocketResponse] = []
        for socket in self.sockets:
            try:
                await socket.send_json(message)
            except ConnectionError:
                closed.append(socket)
        self.sockets.difference_update(closed)


def create_app(settings: BridgeSettings | None = None) -> web.Application:
    return BridgeService(settings).create_app()
