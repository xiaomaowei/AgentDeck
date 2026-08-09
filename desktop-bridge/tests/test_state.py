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


async def test_store_upsert_merges_recent_events_deduplicates_adjacent_and_limits_max_6() -> None:
    from agentdeck_bridge.models import RecentEvent, RecentEventKind

    store = StateStore()
    s1 = make_state("codex", "session-events", "C:/work/alpha")
    e1 = RecentEvent(RecentEventKind.COMMAND, "執行了指令")
    e2 = RecentEvent(RecentEventKind.COMMAND, "完成了指令")
    s1.recent_events = (e1, e2)
    res1 = await store.upsert(s1)
    assert res1.recent_events == (e1, e2)

    # Upsert with duplicate adjacent e2, and new e3
    s2 = make_state("codex", "session-events", "C:/work/alpha")
    e3 = RecentEvent(RecentEventKind.REPLY, "已回覆", "Here is content")
    s2.recent_events = (e2, e3)
    res2 = await store.upsert(s2)
    # Merged: (e1, e2, e2, e3) -> deduped adjacent: (e1, e2, e3)
    assert res2.recent_events == (e1, e2, e3)

    # Upsert with 5 more events to push count over 6
    s3 = make_state("codex", "session-events", "C:/work/alpha")
    e4 = RecentEvent(RecentEventKind.TOOL, "正在執行 檔案")
    e5 = RecentEvent(RecentEventKind.TOOL, "已完成 檔案")
    e6 = RecentEvent(RecentEventKind.COMMAND, "執行了指令")
    e7 = RecentEvent(RecentEventKind.COMMAND, "完成了指令")
    e8 = RecentEvent(RecentEventKind.REPLY, "已回覆", "Final reply")
    s3.recent_events = (e4, e5, e6, e7, e8)
    res3 = await store.upsert(s3)
    # Candidates: e1, e2, e3, e4, e5, e6, e7, e8 (total 8) -> last 6: (e3, e4, e5, e6, e7, e8)
    assert res3.recent_events == (e3, e4, e5, e6, e7, e8)


async def test_store_upsert_merges_model_history_and_limits_max_8() -> None:
    store = StateStore()
    first = make_state("codex", "session-models", "C:/work/alpha")
    first.models = tuple(f"Model {index}" for index in range(7))
    await store.upsert(first)

    second = make_state("codex", "session-models", "C:/work/alpha")
    second.models = ("Model 7", "Model 8")
    result = await store.upsert(second)

    assert result.models == tuple(f"Model {index}" for index in range(8))


async def test_store_upsert_deduplicates_models_by_base_name_and_upgrades_effort() -> None:
    """Integration test: bare model label upgraded to effort-qualified label without duplication.

    Scenario:
      1st event: session has models ("Terra", "Luna", "Sol")  – Luna is bare (no effort suffix)
      2nd event: session reports ("Luna High",)               – same base, with effort
    Expected result: ("Terra", "Luna High", "Sol")
      - "Luna" is upgraded to "Luna High" in-place (position preserved)
      - total count stays at 3, not 4
      - other models ("Terra", "Sol") are unaffected
    """
    store = StateStore()

    first = make_state("codex", "session-effort-dedup", "C:/work/alpha")
    first.models = ("Terra", "Luna", "Sol")
    await store.upsert(first)

    second = make_state("codex", "session-effort-dedup", "C:/work/alpha")
    second.models = ("Luna High",)
    result = await store.upsert(second)

    assert result.models == ("Terra", "Luna High", "Sol"), (
        f"Expected ('Terra', 'Luna High', 'Sol'), got {result.models}"
    )
