package com.agentdeck.mobile;

import org.json.JSONException;
import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

public final class DashboardStateTest {

    @Test
    public void formatsElapsedTimeCorrectly() {
        assertEquals("00:00:00", DashboardState.formatElapsed(0));
        assertEquals("00:02:31", DashboardState.formatElapsed(151));
        assertEquals("01:01:01", DashboardState.formatElapsed(3661));
        assertEquals("25:00:00", DashboardState.formatElapsed(90000));
    }

    @Test
    public void clampsNegativeElapsedTime() {
        assertEquals("00:00:00", DashboardState.formatElapsed(-5));
        assertEquals("00:00:00", DashboardState.formatElapsed(-100));
    }

    @Test
    public void parsesFullDashboardJson() throws JSONException {
        String json = "{\n" +
                "  \"current\": {\n" +
                "    \"id\": \"evt_001\",\n" +
                "    \"timestamp\": \"2026-08-07T12:00:00Z\",\n" +
                "    \"payload\": {\n" +
                "      \"agent\": \"codex\",\n" +
                "      \"project\": \"AgentDeck\",\n" +
                "      \"conversation_name\": \"UI/UX Redesign\",\n" +
                "      \"status\": \"working\",\n" +
                "      \"message\": \"Executing layout overhaul\",\n" +
                "      \"elapsed\": 120,\n" +
                "      \"requires_action\": true,\n" +
                "      \"actions\": [\"approve\", \"reject\"],\n" +
                "      \"target_id\": \"target_abc\",\n" +
                "      \"conversation_tokens\": 12400,\n" +
                "      \"usage_remaining_percent\": 85\n" +
                "    }\n" +
                "  },\n" +
                "  \"projects\": [\n" +
                "    {\n" +
                "      \"id\": \"evt_001\",\n" +
                "      \"timestamp\": \"2026-08-07T12:00:00Z\",\n" +
                "      \"payload\": {\n" +
                "        \"agent\": \"codex\",\n" +
                "        \"project\": \"AgentDeck\",\n" +
                "        \"status\": \"working\",\n" +
                "        \"message\": \"Working\",\n" +
                "        \"elapsed\": 120\n" +
                "      }\n" +
                "    },\n" +
                "    {\n" +
                "      \"id\": \"evt_002\",\n" +
                "      \"timestamp\": \"2026-08-07T11:50:00Z\",\n" +
                "      \"payload\": {\n" +
                "        \"agent\": \"claude\",\n" +
                "        \"project\": \"BridgeServer\",\n" +
                "        \"status\": \"completed\",\n" +
                "        \"message\": \"Done\",\n" +
                "        \"elapsed\": 300\n" +
                "      }\n" +
                "    }\n" +
                "  ]\n" +
                "}";

        DashboardState state = DashboardState.fromJson(json);
        assertNotNull(state.current);
        assertEquals("evt_001", state.current.eventId);
        assertEquals("codex", state.current.agent);
        assertEquals("AgentDeck", state.current.project);
        assertEquals("UI/UX Redesign", state.current.conversation);
        assertEquals("working", state.current.status);
        assertEquals("需要確認", state.current.statusLabel());
        assertEquals("Executing layout overhaul", state.current.message);
        assertEquals(120, state.current.elapsed);
        assertEquals("00:02:00", state.current.elapsedLabel());
        assertTrue(state.current.requiresAction);
        assertEquals(2, state.current.actions.size());
        assertEquals("target_abc", state.current.targetId);
        assertEquals(Integer.valueOf(12400), state.current.conversationTokens);
        assertEquals(Integer.valueOf(85), state.current.usageRemaining);

        assertEquals(2, state.projects.size());
        assertEquals("BridgeServer", state.projects.get(1).project);
        assertEquals("已完成", state.projects.get(1).statusLabel());
    }

    @Test
    public void mapsStatusLabelsToTraditionalChinese() throws JSONException {
        assertEquals("執行中", createAgentState("working", false).statusLabel());
        assertEquals("等待中", createAgentState("waiting", false).statusLabel());
        assertEquals("已完成", createAgentState("completed", false).statusLabel());
        assertEquals("錯誤", createAgentState("error", false).statusLabel());
        assertEquals("待命", createAgentState("unknown_status", false).statusLabel());
        assertEquals("需要確認", createAgentState("working", true).statusLabel());
    }

    @Test
    public void handlesNullAndMissingFieldsInJson() throws JSONException {
        String json = "{\n" +
                "  \"current\": {\n" +
                "    \"id\": \"evt_002\",\n" +
                "    \"payload\": {\n" +
                "      \"agent\": \"agent_test\",\n" +
                "      \"project\": \"MinimalProj\",\n" +
                "      \"status\": \"idle\"\n" +
                "    }\n" +
                "  }\n" +
                "}";

        DashboardState state = DashboardState.fromJson(json);
        assertNotNull(state.current);
        assertEquals("MinimalProj", state.current.project);
        assertEquals("", state.current.conversation);
        assertEquals("", state.current.message);
        assertEquals(0, state.current.elapsed);
        assertFalse(state.current.requiresAction);
        assertNull(state.current.targetId);
        assertNull(state.current.usageRemaining);
        assertTrue(state.projects.isEmpty());
    }

    private DashboardState.AgentState createAgentState(String status, boolean requiresAction) throws JSONException {
        String json = String.format("{\n" +
                "  \"current\": {\n" +
                "    \"id\": \"evt_test\",\n" +
                "    \"payload\": {\n" +
                "      \"agent\": \"test_agent\",\n" +
                "      \"project\": \"test_project\",\n" +
                "      \"status\": \"%s\",\n" +
                "      \"requires_action\": %b\n" +
                "    }\n" +
                "  }\n" +
                "}", status, requiresAction);
        return DashboardState.fromJson(json).current;
    }
}

