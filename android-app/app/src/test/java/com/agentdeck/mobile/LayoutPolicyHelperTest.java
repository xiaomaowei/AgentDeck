package com.agentdeck.mobile;

import org.junit.Test;

import static org.junit.Assert.assertEquals;

public final class LayoutPolicyHelperTest {

    @Test
    public void testButtonTextFormattingAtDifferentFontScales() {
        // FontScale 1.0 (Normal)
        assertEquals("核准", LayoutPolicyHelper.formatButtonText("approve", 1.0f, false));
        assertEquals("拒絕", LayoutPolicyHelper.formatButtonText("reject", 1.0f, false));

        // Pending states
        assertEquals("提交中...", LayoutPolicyHelper.formatButtonText("approve", 1.0f, true));
        assertEquals("提交中...", LayoutPolicyHelper.formatButtonText("reject", 1.0f, true));
        assertEquals("", LayoutPolicyHelper.formatButtonText("unknown", 1.0f, false));
    }

    @Test
    public void testFontSizeCalculation() {
        assertEquals(14.0f, LayoutPolicyHelper.calculateFontSize(14.0f, 1.0f), 0.001f);
        assertEquals(18.2f, LayoutPolicyHelper.calculateFontSize(14.0f, 1.3f), 0.001f);
        assertEquals(28.0f, LayoutPolicyHelper.calculateFontSize(14.0f, 2.0f), 0.001f);
    }

    @Test
    public void testCodexHeaderFormatting() {
        assertEquals("--", LayoutPolicyHelper.formatCodexHeader(null, false));
        assertEquals("--", LayoutPolicyHelper.formatCodexHeader(null, true));

        DashboardState.CodexUsage cu = new DashboardState.CodexUsage(85, "8/12 18:00", "8/12", 0);
        assertEquals("85% (8/12 18:00)", LayoutPolicyHelper.formatCodexHeader(cu, false));
        assertEquals("85% (8/12 18:00)", LayoutPolicyHelper.formatCodexHeader(cu, true));
    }

    @Test
    public void testAntigravityHeaderFormatting() {
        assertEquals("--", LayoutPolicyHelper.formatAntigravityHeader(null, false));
        assertEquals("--", LayoutPolicyHelper.formatAntigravityHeader(null, true));

        DashboardState.AntigravityUsage au = new DashboardState.AntigravityUsage(90, "Refreshes in 5d", 100, "Refreshes in 4m");

        // Landscape mode: omit provider name, include refresh info
        assertEquals("5H 100% · 週 90% (Refreshes in 4m)", LayoutPolicyHelper.formatAntigravityHeader(au, false));

        // Portrait mode: omit provider name, omit refresh text to fit on one line safely
        assertEquals("5H 100% · 週 90%", LayoutPolicyHelper.formatAntigravityHeader(au, true));

        // Test with only weekly remaining (fiveHour is null)
        DashboardState.AntigravityUsage auWeeklyOnly = new DashboardState.AntigravityUsage(75, "Refreshes in 2d", null, null);
        assertEquals("週 75% (Refreshes in 2d)", LayoutPolicyHelper.formatAntigravityHeader(auWeeklyOnly, false));
        assertEquals("週 75%", LayoutPolicyHelper.formatAntigravityHeader(auWeeklyOnly, true));
    }
}
