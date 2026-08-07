package com.agentdeck.mobile;

public final class LayoutPolicyHelper {
    private LayoutPolicyHelper() {}

    public static String formatButtonText(String action, float fontScale, boolean isPending) {
        if (isPending) {
            if ("approve".equals(action) || "reject".equals(action)) return "提交中...";
            return "";
        }
        if ("approve".equals(action)) return "核准";
        if ("reject".equals(action)) return "拒絕";
        return "";
    }

    public static float calculateFontSize(float baseSp, float fontScale) {
        float scaled = baseSp * fontScale;
        return Math.min(scaled, baseSp * 2.2f);
    }

    public static String formatCodexHeader(DashboardState.CodexUsage usage, boolean compact) {
        if (usage == null || usage.weeklyRemainingPercent == null) {
            return "--";
        }
        String resetStr = (usage.resetText != null && !usage.resetText.isBlank()) ? " (" + usage.resetText + ")" : "";
        return usage.weeklyRemainingPercent + "%" + resetStr;
    }

    public static String formatAntigravityHeader(DashboardState.AntigravityUsage usage, boolean compact) {
        if (usage == null || usage.weeklyRemainingPercent == null) {
            return "--";
        }
        StringBuilder sb = new StringBuilder();
        if (usage.fiveHourRemainingPercent != null) {
            sb.append("5H ").append(usage.fiveHourRemainingPercent).append("% · ");
        }
        sb.append("週 ").append(usage.weeklyRemainingPercent).append("%");

        if (!compact) {
            String refresh = (usage.fiveHourRefreshText != null && !usage.fiveHourRefreshText.isBlank())
                    ? usage.fiveHourRefreshText
                    : (usage.weeklyRefreshText != null && !usage.weeklyRefreshText.isBlank() ? usage.weeklyRefreshText : "");
            if (!refresh.isBlank()) {
                sb.append(" (").append(refresh).append(")");
            }
        }
        return sb.toString();
    }
}
