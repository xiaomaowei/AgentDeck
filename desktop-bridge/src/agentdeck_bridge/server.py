"""Local HTTP hook receiver and USB device service."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from aiohttp import web

from .adapters import AgentAdapter, CodexAdapter
from .models import AgentState, AgentStatus, DeviceAction
from .protocol import ProtocolError, envelope, error_message, parse_action, state_message
from .state import ApprovalBroker, StateStore
from .usage import (
    USAGE_REFRESH_SECONDS,
    AntigravityUsage,
    CodexUsage,
    UsageProvider,
    UsageSnapshot,
)
from .usb_serial import UsbSerialSettings, UsbSerialTransport


@dataclass(frozen=True, slots=True)
class BridgeSettings:
    host: str = "127.0.0.1"
    port: int = 8765
    approval_timeout: float = 300.0
    serial_port: str | None = None
    serial_baud: int = 115200


class BridgeService:
    def __init__(self, settings: BridgeSettings | None = None) -> None:
        self.settings = settings or BridgeSettings()
        self.store = StateStore()
        self.approvals = ApprovalBroker()
        self.usage = CodexUsage()
        self.antigravity_usage = AntigravityUsage()
        self.usage_provider = UsageProvider.CODEX
        self.adapters: dict[str, AgentAdapter] = {"codex": CodexAdapter()}
        self.usb = UsbSerialTransport(
            self._handle_usb_message,
            self._usb_connected,
            UsbSerialSettings(port=self.settings.serial_port, baud=self.settings.serial_baud),
        )

    def create_app(self) -> web.Application:
        app = web.Application(client_max_size=64 * 1024)
        app["service"] = self
        app.add_routes(
            [
                web.get("/health", self.health),
                web.post("/api/v1/hooks/{agent}", self.receive_hook),
            ]
        )
        app.cleanup_ctx.append(self._usb_context)
        return app

    async def health(self, request: web.Request) -> web.Response:
        return web.json_response(
            {
                "status": "ok",
                "devices": int(self.usb.connected),
                "serial_port": self.usb.port,
            }
        )

    async def _usb_context(self, app: web.Application):
        await self.usb.start()
        refresh_task = asyncio.create_task(self._usage_refresh_loop())
        try:
            yield
        finally:
            refresh_task.cancel()
            with suppress(asyncio.CancelledError):
                await refresh_task
            await self.usb.stop()

    async def _usage_refresh_loop(self) -> None:
        while True:
            await asyncio.sleep(USAGE_REFRESH_SECONDS)
            state = await self.store.current()
            if state is None or state.status is not AgentStatus.IDLE:
                continue
            await self._attach_usage(state)
            await self.broadcast_current()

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
        await self._attach_idle_usage(update.state)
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

    async def _handle_usb_message(self, data: dict[str, Any]) -> None:
        if data.get("version") == "1.0":
            if data.get("type") == "ping":
                await self.usb.send_json(envelope("pong", {}))
                await self.broadcast_current()
                return
            if data.get("type") == "pong":
                return
        await self._handle_device_message(data)

    async def _usb_connected(self) -> None:
        await self.usb.send_json(envelope("ping", {}))
        state = await self.store.current()
        if state is not None:
            await self._attach_idle_usage(state)
        await self.broadcast_current()

    async def _handle_device_message(self, data: Any) -> None:
        try:
            action, target_id = parse_action(data)
        except ProtocolError as exc:
            await self.usb.send_json(error_message("invalid_action", str(exc)))
            return

        accepted = True
        if action is DeviceAction.NEXT:
            await self.store.next_session()
        elif action is DeviceAction.NEXT_PROJECT:
            await self.store.next_project()
        elif action is DeviceAction.USAGE:
            state = await self.store.current()
            if state is not None:
                self._invalidate_usage_reader()
                await self._attach_usage(state)
        elif action is DeviceAction.USAGE_NEXT:
            self.usage_provider = (
                UsageProvider.ANTIGRAVITY
                if self.usage_provider == UsageProvider.CODEX
                else UsageProvider.CODEX
            )
            state = await self.store.current()
            if state is not None:
                self._invalidate_usage_reader()
                await self._attach_usage(state)
        elif action is DeviceAction.CLEAR:
            state = await self.store.clear_current()
            if state is not None:
                await self._attach_idle_usage(state)
        else:
            accepted = self.approvals.resolve(target_id, action)
        await self.usb.send_json(
            envelope("action_result", {"accepted": accepted, "action": action.value})
        )
        await self.broadcast_current()

    async def broadcast_current(self) -> None:
        state = await self.store.current()
        if state is None:
            return
        await self.usb.send_json(state_message(state))

    async def _attach_idle_usage(self, state: AgentState) -> None:
        if state.status is AgentStatus.IDLE:
            await self._attach_usage(state)

    async def _attach_usage(self, state: AgentState) -> None:
        usage_reader = (
            self.usage if self.usage_provider == UsageProvider.CODEX else self.antigravity_usage
        )
        snapshot = await usage_reader.current()
        self._apply_usage_snapshot(state, snapshot)

    def _invalidate_usage_reader(self) -> None:
        usage_reader = (
            self.usage if self.usage_provider == UsageProvider.CODEX else self.antigravity_usage
        )
        invalidate = getattr(usage_reader, "invalidate", None)
        if callable(invalidate):
            invalidate()

    def _apply_usage_snapshot(self, state: AgentState, snapshot: UsageSnapshot | None) -> None:
        state.usage_provider = self.usage_provider
        state.usage_model_label = None
        state.usage_remaining_percent = None
        state.usage_reset_date = None
        state.usage_reset_available = None
        state.usage_weekly_remaining_percent = None
        state.usage_weekly_refresh_text = None
        state.usage_five_hour_remaining_percent = None
        state.usage_five_hour_refresh_text = None
        state.usage_buckets = ()
        if snapshot is None:
            return
        state.usage_model_label = snapshot.model_label or None
        state.usage_remaining_percent = snapshot.remaining_percent
        state.usage_reset_date = snapshot.reset_date or None
        state.usage_reset_available = (
            snapshot.reset_available if self.usage_provider == UsageProvider.CODEX else None
        )
        state.usage_weekly_remaining_percent = (
            snapshot.weekly_remaining_percent
            if snapshot.weekly_remaining_percent is not None
            else snapshot.remaining_percent
        )
        state.usage_weekly_refresh_text = snapshot.weekly_refresh_text or None
        state.usage_five_hour_remaining_percent = snapshot.five_hour_remaining_percent
        state.usage_five_hour_refresh_text = snapshot.five_hour_refresh_text or None
        state.usage_buckets = snapshot.buckets


def create_app(settings: BridgeSettings | None = None) -> web.Application:
    return BridgeService(settings).create_app()
