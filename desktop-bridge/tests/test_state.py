from datetime import UTC, datetime

from agentdeck_bridge.models import AgentState, AgentStatus
from agentdeck_bridge.state import StateStore


def make_state(
    agent: str,
    session_id: str,
    project_id: str,
    conversation_name: str | None = None,
) -> AgentState:
    return AgentState(
        agent=agent,
        session_id=session_id,
        project=project_id.rsplit("/", maxsplit=1)[-1],
        conversation_name=conversation_name,
        status=AgentStatus.WORKING,
        message="Working",
        started_at=datetime.now(UTC),
        project_id=project_id,
    )


async def test_store_cycles_between_projects_not_sessions() -> None:
    store = StateStore()
    await store.upsert(make_state("codex", "one", "C:/work/alpha"))
    latest_alpha = await store.upsert(make_state("codex", "two", "C:/work/alpha"))
    await store.upsert(make_state("claude", "three", "C:/work/bravo"))
    latest_bravo = await store.upsert(make_state("claude", "four", "C:/work/bravo"))

    assert await store.current() is latest_bravo
    assert await store.next_project() is latest_alpha


async def test_store_cycles_sessions_within_current_project() -> None:
    store = StateStore()
    await store.upsert(make_state("codex", "one", "C:/work/alpha"))
    first_bravo = await store.upsert(make_state("codex", "two", "C:/work/bravo"))
    await store.upsert(make_state("codex", "three", "C:/work/bravo"))

    assert await store.next_session() is first_bravo


async def test_store_preserves_conversation_name_across_lifecycle_events() -> None:
    store = StateStore()
    first = await store.upsert(make_state("codex", "one", "C:/work/alpha", "優化終端顯示界面"))
    later = await store.upsert(make_state("codex", "one", "C:/work/alpha"))

    assert later is not first
    assert later.conversation_name == "優化終端顯示界面"


async def test_store_replaces_legacy_attachment_placeholder() -> None:
    store = StateStore()
    await store.upsert(
        make_state("codex", "one", "C:/work/alpha", "# Files mentioned by the user:")
    )
    corrected = await store.upsert(
        make_state("codex", "one", "C:/work/alpha", "這專案對話的名稱不對")
    )

    assert corrected.conversation_name == "這專案對話的名稱不對"
