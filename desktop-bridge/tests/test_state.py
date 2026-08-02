from datetime import UTC, datetime

from agentdeck_bridge.models import AgentState, AgentStatus
from agentdeck_bridge.state import StateStore


def make_state(agent: str, session_id: str) -> AgentState:
    return AgentState(
        agent=agent,
        session_id=session_id,
        project=session_id,
        status=AgentStatus.WORKING,
        message="Working",
        started_at=datetime.now(UTC),
    )


async def test_store_cycles_between_agent_sessions() -> None:
    store = StateStore()
    first = await store.upsert(make_state("codex", "one"))
    second = await store.upsert(make_state("claude", "two"))

    assert await store.current() is second
    assert await store.next() is first
