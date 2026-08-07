package com.agentdeck.mobile;

import android.Manifest;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowManager;

import org.json.JSONException;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity implements AgentDeckView.ActionListener {
    private AgentDeckView dashboardView;
    private final ExecutorService actionExecutor = Executors.newSingleThreadExecutor();

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (AgentDeckService.ACTION_STATE.equals(intent.getAction())) {
                showDashboard(intent.getStringExtra(AgentDeckService.EXTRA_JSON));
            } else if (AgentDeckService.ACTION_CONNECTION.equals(intent.getAction())) {
                boolean connected = intent.getBooleanExtra(AgentDeckService.EXTRA_CONNECTED, false);
                dashboardView.setConnected(connected);
                if (!connected) {
                    dashboardView.showFeedback(true, "Bridge 已斷開，正在嘗試重新連線...");
                }
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        configureFullScreenAndInsets();
        dashboardView = new AgentDeckView(this);
        dashboardView.setActionListener(this);
        setContentView(dashboardView);

        setupWindowInsets();

        registerAgentDeckReceiver();
        loadCachedDashboard();
        startForegroundService(new Intent(this, AgentDeckService.class));
        requestNotificationPermission();
    }

    @Override
    protected void onDestroy() {
        unregisterReceiver(receiver);
        actionExecutor.shutdownNow();
        super.onDestroy();
    }

    @Override
    public void onAction(String action, String targetId) {
        actionExecutor.execute(() -> {
            boolean accepted = BridgeClient.postAction(action, targetId);
            runOnUiThread(() -> {
                if (accepted) {
                    dashboardView.clearPendingAction();
                } else {
                    dashboardView.showFeedback(true, "操作處理失敗 (Bridge 拒絕或連線異常)");
                }
            });
        });
    }

    private void setupWindowInsets() {
        dashboardView.setOnApplyWindowInsetsListener((v, insets) -> {
            int left = 0, top = 0, right = 0, bottom = 0;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                android.graphics.Insets sysInsets = insets.getInsets(
                        WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                left = sysInsets.left;
                top = sysInsets.top;
                right = sysInsets.right;
                bottom = sysInsets.bottom;
            }
            dashboardView.setWindowInsets(left, top, right, bottom);
            return insets;
        });
    }

    @android.annotation.SuppressLint("UnspecifiedRegisterReceiverFlag")
    private void registerAgentDeckReceiver() {
        IntentFilter filter = new IntentFilter();
        filter.addAction(AgentDeckService.ACTION_STATE);
        filter.addAction(AgentDeckService.ACTION_CONNECTION);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(receiver, filter);
        }
    }

    private void loadCachedDashboard() {
        android.content.SharedPreferences preferences = getSharedPreferences(
                AgentDeckService.PREFS, MODE_PRIVATE);
        dashboardView.setConnected(preferences.getBoolean(
                AgentDeckService.PREF_CONNECTED, false));
        String json = preferences.getString(AgentDeckService.PREF_DASHBOARD, null);
        showDashboard(json);
    }

    private void showDashboard(String json) {
        if (json == null || json.isBlank()) return;
        try {
            dashboardView.setDashboard(DashboardState.fromJson(json));
        } catch (JSONException ignored) {
            dashboardView.setConnected(false);
        }
    }

    private void requestNotificationPermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 42);
        }
    }

    @SuppressWarnings("deprecation")
    private void configureFullScreenAndInsets() {
        Window window = getWindow();
        int darkBg = Color.rgb(15, 23, 42);
        window.setStatusBarColor(darkBg);
        window.setNavigationBarColor(darkBg);
        window.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
        window.getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                        | View.SYSTEM_UI_FLAG_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
        );
    }
}

