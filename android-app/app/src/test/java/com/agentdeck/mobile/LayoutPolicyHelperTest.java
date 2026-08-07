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
}
