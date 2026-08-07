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
}
