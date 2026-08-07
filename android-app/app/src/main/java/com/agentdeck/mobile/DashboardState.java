package com.agentdeck.mobile;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

public final class DashboardState {
    public static final DashboardState EMPTY = new DashboardState(null, Collections.emptyList());

    public final AgentState current;
    public final List<AgentState> projects;

    private DashboardState(AgentState current, List<AgentState> projects) {
        this.current = current;
        this.projects = Collections.unmodifiableList(projects);
    }

    public static DashboardState fromJson(String json) throws JSONException {
        JSONObject root = new JSONObject(json);
        AgentState current = root.isNull("current") ? null : parseEnvelope(root.getJSONObject("current"));
        JSONArray projectArray = root.optJSONArray("projects");
        List<AgentState> projects = new ArrayList<>();
        if (projectArray != null) {
            for (int i = 0; i < projectArray.length(); i++) {
                projects.add(parseEnvelope(projectArray.getJSONObject(i)));
            }
        }
        return new DashboardState(current, projects);
    }

    private static AgentState parseEnvelope(JSONObject envelope) throws JSONException {
        JSONObject payload = envelope.getJSONObject("payload");
        List<String> actions = new ArrayList<>();
        JSONArray actionArray = payload.optJSONArray("actions");
        if (actionArray != null) {
            for (int i = 0; i < actionArray.length(); i++) {
                actions.add(actionArray.getString(i));
            }
        }
        Integer usageRemaining = payload.has("usage_remaining_percent") && !payload.isNull("usage_remaining_percent")
                ? payload.getInt("usage_remaining_percent") : null;
        Integer conversationTokens = payload.has("conversation_tokens") && !payload.isNull("conversation_tokens")
                ? payload.getInt("conversation_tokens") : null;
        return new AgentState(
                envelope.optString("id", ""),
                envelope.optString("timestamp", ""),
                payload.getString("agent"),
                payload.getString("project"),
                payload.optString("conversation_name", ""),
                payload.getString("status"),
                payload.optString("message", ""),
                payload.optInt("elapsed", 0),
                payload.optBoolean("requires_action", false),
                actions,
                payload.isNull("target_id") ? null : payload.optString("target_id", null),
                conversationTokens,
                usageRemaining
        );
    }

    public static final class AgentState {
        public final String eventId;
        public final String timestamp;
        public final String agent;
        public final String project;
        public final String conversation;
        public final String status;
        public final String message;
        public final int elapsed;
        public final boolean requiresAction;
        public final List<String> actions;
        public final String targetId;
        public final Integer conversationTokens;
        public final Integer usageRemaining;

        AgentState(
                String eventId,
                String timestamp,
                String agent,
                String project,
                String conversation,
                String status,
                String message,
                int elapsed,
                boolean requiresAction,
                List<String> actions,
                String targetId,
                Integer conversationTokens,
                Integer usageRemaining
        ) {
            this.eventId = eventId;
            this.timestamp = timestamp;
            this.agent = agent;
            this.project = project;
            this.conversation = conversation;
            this.status = status;
            this.message = message;
            this.elapsed = elapsed;
            this.requiresAction = requiresAction;
            this.actions = Collections.unmodifiableList(actions);
            this.targetId = targetId;
            this.conversationTokens = conversationTokens;
            this.usageRemaining = usageRemaining;
        }

        public String statusLabel() {
            if (requiresAction) return "需要確認";
            switch (status) {
                case "working": return "執行中";
                case "waiting": return "等待中";
                case "completed": return "已完成";
                case "error": return "錯誤";
                default: return "待命";
            }
        }

        public String elapsedLabel() {
            return formatElapsed(elapsed);
        }
    }

    static String formatElapsed(int totalSeconds) {
        int safe = Math.max(0, totalSeconds);
        int hours = safe / 3600;
        int minutes = (safe % 3600) / 60;
        int seconds = safe % 60;
        return String.format(Locale.US, "%02d:%02d:%02d", hours, minutes, seconds);
    }
}
