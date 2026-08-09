"""Local HTTP hook receiver and USB device service."""

from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from aiohttp import web

from .adapters import AgentAdapter, CodexAdapter
from .models import AgentState, AgentStatus, AntigravityUsageData, CodexUsageData, DeviceAction
from .protocol import ProtocolError, envelope, error_message, parse_action, state_message
from .state import ApprovalBroker, StateStore
from .usage import (
    CACHE_SECONDS,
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
    usb_enabled: bool = True


class BridgeService:
    def __init__(self, settings: BridgeSettings | None = None) -> None:
        self.settings = settings or BridgeSettings()
        self.store = StateStore()
        self.approvals = ApprovalBroker()
        self.usage = CodexUsage()
        self.antigravity_usage = AntigravityUsage()
        self.usage_provider = UsageProvider.CODEX
        self.adapters: dict[str, AgentAdapter] = {"codex": CodexAdapter()}
        self._dashboard_subscribers: set[asyncio.Queue[str]] = set()
        self._refreshing_usage = False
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
                web.get("/api/v1/dashboard", self.dashboard),
                web.get("/api/v1/events", self.dashboard_events),
                web.post("/api/v1/actions", self.receive_action),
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
                "usb_enabled": self.settings.usb_enabled,
            }
        )

    async def dashboard(self, request: web.Request) -> web.Response:
        return web.json_response(await self._dashboard_snapshot())

    async def dashboard_events(self, request: web.Request) -> web.StreamResponse:
        response = web.StreamResponse(
            status=200,
            headers={
                "Content-Type": "text/event-stream",
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )
        await response.prepare(request)
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=1)
        self._dashboard_subscribers.add(queue)
        try:
            await response.write(self._sse_data(await self._dashboard_snapshot()))
            while True:
                try:
                    data = await asyncio.wait_for(queue.get(), timeout=15.0)
                    await response.write(f"data: {data}\n\n".encode())
                except TimeoutError:
                    await response.write(b": keepalive\n\n")
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            self._dashboard_subscribers.discard(queue)
        return response

    async def receive_action(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
            action, target_id = parse_action(data)
        except (ValueError, TypeError, ProtocolError) as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc
        accepted = await self._apply_action(action, target_id)
        result = envelope("action_result", {"accepted": accepted, "action": action.value})
        await self.broadcast_current()
        return web.json_response(result)

    async def _usb_context(self, app: web.Application):
        if self.settings.usb_enabled:
            await self.usb.start()
        refresh_task = asyncio.create_task(self._usage_refresh_loop())
        try:
            yield
        finally:
            refresh_task.cancel()
            with suppress(asyncio.CancelledError):
                await refresh_task
            if self.settings.usb_enabled:
                await self.usb.stop()

    async def _usage_refresh_loop(self) -> None:
        while True:
            await asyncio.sleep(USAGE_REFRESH_SECONDS)
            state = await self.store.current()
            if state is None:
                continue
            await self._background_refresh_usage()

    async def _background_refresh_usage(self) -> None:
        if self._refreshing_usage:
            return
        self._refreshing_usage = True
        try:
            self._invalidate_usage_reader()
            codex_snap = await self.usage.current()
            ag_snap = await self.antigravity_usage.current()
            state = await self.store.current()
            if state is not None:
                self._apply_both_usage_snapshots(state, codex_snap, ag_snap)
                await self.broadcast_current()
        finally:
            self._refreshing_usage = False

    # ------------------------------------------------------------------
    # Event-driven refresh helpers (pure predicates for easy unit tests)
    # ------------------------------------------------------------------

    @staticmethod
    def _is_completed_state(state: AgentState) -> bool:
        """Return True when the state represents a just-completed Codex task."""
        return state.status == AgentStatus.COMPLETED

    @staticmethod
    def _has_any_zero_percent(
        codex_snap: UsageSnapshot | None,
        ag_snap: UsageSnapshot | None,
    ) -> bool:
        """Return True when any key usage metric is 0% (stale/exhausted data)."""
        if codex_snap is not None:
            weekly = (
                codex_snap.weekly_remaining_percent
                if codex_snap.weekly_remaining_percent is not None
                else codex_snap.remaining_percent
            )
            if weekly == 0:
                return True
        if ag_snap is not None:
            if ag_snap.weekly_remaining_percent == 0:
                return True
            if ag_snap.gemini_five_hour_remaining_percent == 0:
                return True
            if ag_snap.claude_five_hour_remaining_percent == 0:
                return True
            # Legacy compat: five_hour_remaining_percent
            if ag_snap.five_hour_remaining_percent == 0:
                return True
        return False

    def _maybe_schedule_event_refresh(self) -> None:
        """Schedule a background usage refresh if no refresh is currently in flight."""
        if not self._refreshing_usage:
            asyncio.create_task(self._background_refresh_usage())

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

        update = await asyncio.to_thread(adapter.translate, payload)
        if update.state.project_id is None:
            return web.json_response({})

        wait_future: asyncio.Future[DeviceAction] | None = None
        if update.waits_for_action and update.state.target_id:
            wait_future = self.approvals.register(update.state.target_id)
        await self._attach_idle_usage(update.state)
        if update.remove_session:
            await self.store.remove(update.state)
        else:
            await self.store.upsert(update.state)
        await self.broadcast_current()

        # Event-driven refresh: schedule immediately after a Codex Stop (COMPLETED)
        # so the hook response is never blocked by the 45-second agy CLI.
        if self._is_completed_state(update.state):
            self._maybe_schedule_event_refresh()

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

        accepted = await self._apply_action(action, target_id)
        await self.usb.send_json(
            envelope("action_result", {"accepted": accepted, "action": action.value})
        )
        await self.broadcast_current()

    async def _apply_action(self, action: DeviceAction, target_id: str | None) -> bool:
        if action is DeviceAction.NEXT:
            return (await self.store.next_session()) is not None
        elif action is DeviceAction.NEXT_PROJECT:
            states = await self.store.project_states()
            if not states:
                return False
            return (await self.store.next_project()) is not None
        elif action is DeviceAction.PREVIOUS_PROJECT:
            states = await self.store.project_states()
            if not states:
                return False
            return (await self.store.previous_project()) is not None
        elif action is DeviceAction.SELECT_PROJECT:
            if not target_id:
                return False
            return (await self.store.select_project(target_id)) is not None
        elif action is DeviceAction.USAGE:
            state = await self.store.current()
            if state is not None:
                self._invalidate_usage_reader()
                await self._attach_usage(state)
                return True
            return False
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
                return True
            return False
        elif action is DeviceAction.CLEAR:
            state = await self.store.clear_current()
            if state is not None:
                await self._attach_idle_usage(state)
                return True
            return False
        else:
            return self.approvals.resolve(target_id, action)

    async def broadcast_current(self) -> None:
        state = await self.store.current()
        if state is None:
            return
        if self.settings.usb_enabled:
            await self.usb.send_json(state_message(state))
        await self._publish_dashboard()

    async def _dashboard_snapshot(self) -> dict[str, Any]:
        current = await self.store.current()
        projects = await self.store.project_states()
        return {
            "version": "1.0",
            "current": state_message(current) if current is not None else None,
            "projects": [state_message(state) for state in projects],
        }

    async def _publish_dashboard(self) -> None:
        if not self._dashboard_subscribers:
            return
        data = json.dumps(await self._dashboard_snapshot(), separators=(",", ":"))
        for queue in tuple(self._dashboard_subscribers):
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(data)

    @staticmethod
    def _sse_data(data: dict[str, Any]) -> bytes:
        compact = json.dumps(data, separators=(",", ":"))
        return f"data: {compact}\n\n".encode()

    async def _attach_idle_usage(self, state: AgentState) -> None:
        codex_snap = getattr(self.usage, "_snapshot", None)
        ag_snap = getattr(self.antigravity_usage, "_snapshot", None)
        if codex_snap is None and hasattr(self.usage, "current"):
            codex_snap = await self.usage.current()
        if ag_snap is None and hasattr(self.antigravity_usage, "current"):
            ag_snap = await self.antigravity_usage.current()
        self._apply_both_usage_snapshots(state, codex_snap, ag_snap)

        from time import monotonic

        now = monotonic()
        fetched_at_codex = getattr(self.usage, "_fetched_at", None)
        fetched_at_ag = getattr(self.antigravity_usage, "_fetched_at", None)
        codex_stale = (fetched_at_codex is None) or (now - fetched_at_codex >= CACHE_SECONDS)
        ag_stale = (fetched_at_ag is None) or (now - fetched_at_ag >= CACHE_SECONDS)
        if (codex_stale or ag_stale) and not self._refreshing_usage:
            asyncio.create_task(self._background_refresh_usage())
        elif self._has_any_zero_percent(codex_snap, ag_snap):
            # Any 0% value likely means stale/exhausted data; trigger a fresh fetch.
            self._maybe_schedule_event_refresh()

    async def _attach_usage(self, state: AgentState) -> None:
        codex_snap = await self.usage.current()
        ag_snap = await self.antigravity_usage.current()
        self._apply_both_usage_snapshots(state, codex_snap, ag_snap)

    def _invalidate_usage_reader(self) -> None:
        for reader in (self.usage, self.antigravity_usage):
            invalidate = getattr(reader, "invalidate", None)
            if callable(invalidate):
                invalidate()

    def _apply_both_usage_snapshots(
        self,
        state: AgentState,
        codex_snap: UsageSnapshot | None,
        ag_snap: UsageSnapshot | None,
    ) -> None:
        if codex_snap is not None:
            weekly_pct = (
                codex_snap.weekly_remaining_percent
                if codex_snap.weekly_remaining_percent is not None
                else codex_snap.remaining_percent
            )
            state.codex_usage = CodexUsageData(
                weekly_remaining_percent=weekly_pct,
                reset_text=codex_snap.reset_text,
                reset_date=codex_snap.reset_date,
                reset_available=codex_snap.reset_available,
            )
        else:
            state.codex_usage = None

        if ag_snap is not None:
            weekly_pct = (
                ag_snap.weekly_remaining_percent
                if ag_snap.weekly_remaining_percent is not None
                else ag_snap.remaining_percent
            )
            state.antigravity_usage = AntigravityUsageData(
                weekly_remaining_percent=weekly_pct,
                weekly_refresh_text=ag_snap.weekly_refresh_text,
                five_hour_remaining_percent=ag_snap.five_hour_remaining_percent,
                five_hour_refresh_text=ag_snap.five_hour_refresh_text,
                gemini_five_hour_remaining_percent=ag_snap.gemini_five_hour_remaining_percent,
                gemini_five_hour_refresh_text=ag_snap.gemini_five_hour_refresh_text,
                claude_five_hour_remaining_percent=ag_snap.claude_five_hour_remaining_percent,
                claude_five_hour_refresh_text=ag_snap.claude_five_hour_refresh_text,
            )
        else:
            state.antigravity_usage = None

        active_snap = codex_snap if self.usage_provider == UsageProvider.CODEX else ag_snap
        self._apply_usage_snapshot(state, active_snap)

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
