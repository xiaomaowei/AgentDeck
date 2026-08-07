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


async def test_project_states_returns_latest_session_per_project() -> None:
    store = StateStore()
    await store.upsert(make_state("codex", "one", "C:/work/alpha"))
    latest_alpha = await store.upsert(make_state("codex", "two", "C:/work/alpha"))
    latest_bravo = await store.upsert(make_state("codex", "three", "C:/work/bravo"))

    assert await store.project_states() == [latest_alpha, latest_bravo]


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


async def test_previous_project_and_select_project() -> None:
    store = StateStore()
    s1 = await store.upsert(make_state("codex", "one", "C:/work/alpha"))
    s2 = await store.upsert(make_state("codex", "two", "C:/work/bravo"))

    assert await store.current() is s2
    # previous_project should switch back to alpha
    assert await store.previous_project() is s1
    # select_project with s2.id should select s2 (bravo)
    assert await store.select_project(s2.id) is s2
    # select_project with nonexistent id should return None
    assert await store.select_project("nonexistent_evt") is None


async def test_non_formal_project_skipped() -> None:
    store = StateStore()
    s_formal = await store.upsert(make_state("codex", "one", "C:/work/alpha"))

    temp_state = AgentState(
        agent="codex",
        session_id="temp",
        project="an",
        conversation_name=None,
        status=AgentStatus.WORKING,
        message="Temp task",
        started_at=datetime.now(UTC),
        project_id=None,
    )
    await store.upsert(temp_state)

    # StateStore still holds s_formal as current and only project
    assert await store.current() is s_formal
    assert await store.project_states() == [s_formal]


async def test_session_end_removes_session_and_project() -> None:
    store = StateStore()
    state = await store.upsert(make_state("codex", "ended", "C:/work/alpha"))

    await store.remove(state)

    assert await store.project_states() == []
    assert await store.current() is None


async def test_session_end_keeps_latest_other_session_for_project() -> None:
    store = StateStore()
    ended = await store.upsert(make_state("codex", "ended", "C:/work/alpha"))
    remaining = await store.upsert(make_state("codex", "remaining", "C:/work/alpha"))

    await store.remove(ended)

    assert await store.project_states() == [remaining]


async def test_session_start_idle_is_not_removed() -> None:
    store = StateStore()
    state = make_state("codex", "started", "C:/work/alpha")
    state.status = AgentStatus.IDLE
    await store.upsert(state)

    assert await store.project_states() == [state]
