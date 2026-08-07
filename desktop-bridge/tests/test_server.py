from datetime import UTC, datetime

from aiohttp.test_utils import TestClient, TestServer

from agentdeck_bridge.models import AgentState, AgentStatus
from agentdeck_bridge.server import BridgeService, BridgeSettings


async def test_non_formal_project_permission_request_returns_immediately() -> None:
    service = BridgeService(BridgeSettings(usb_enabled=False))
    formal_state = AgentState(
        agent="codex",
        session_id="sess-formal",
        project="FormalProject",
        conversation_name=None,
        status=AgentStatus.WORKING,
        message="Running",
        started_at=datetime.now(UTC),
        project_id="C:/work/FormalProject",
    )
    await service.store.upsert(formal_state)

    app = service.create_app()
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        payload = {
            "hook_event_name": "PermissionRequest",
            "session_id": "sess-temp",
            "turn_id": "turn-1",
            "cwd": None,
            "tool_name": "Bash",
            "tool_input": {"description": "Temp command"},
        }

        resp = await client.post("/api/v1/hooks/codex", json=payload)
        assert resp.status == 200
        data = await resp.json()
        assert data == {}

        assert len(service.approvals._pending) == 0

        current = await service.store.current()
        assert current is formal_state
    finally:
        await client.close()
