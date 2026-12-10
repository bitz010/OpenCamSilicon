package com.x17uleica.control;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;

public final class MainActivity extends Activity {
    private ControlView view;
    private boolean pending;
    private boolean awaitingPermission;
    private boolean resumed;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        view = new ControlView(this, false);
        setContentView(view);
        if (savedInstanceState != null) {
            pending = savedInstanceState.getBoolean("overlayPending", false);
            awaitingPermission = savedInstanceState.getBoolean("overlayPermission", false);
        }
        consumeOverlayIntent(getIntent());
    }

    private void consumeOverlayIntent(Intent intent) {
        if (intent != null && intent.getBooleanExtra("overlay", false)) {
            intent.removeExtra("overlay");
            pending = true;
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        consumeOverlayIntent(intent);
        if (resumed && pending) {
            openOverlay();
        }
    }

    void requestOverlay() {
        pending = true;
        if (resumed) {
            openOverlay();
        }
    }

    private void openOverlay() {
        pending = false;
        try {
            if (!Settings.canDrawOverlays(this)) {
                awaitingPermission = true;
                OverlayStatus.update("permission", "请在系统设置允许悬浮显示，然后返回控制器。");
                startActivity(new Intent(
                        Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        Uri.parse("package:" + getPackageName())));
                return;
            }
            awaitingPermission = false;
            OverlayStatus.update("opening", "正在打开悬浮窗，等待窗口确认…");
            startForegroundService(new Intent(this, OverlayService.class));
        } catch (RuntimeException e) {
            awaitingPermission = false;
            OverlayStatus.fail(this, "悬浮窗启动失败，请检查系统悬浮窗及后台弹出限制后重试", e);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (view != null) {
            view.suspended(false);
        }
        if (awaitingPermission) {
            awaitingPermission = false;
            pending = false;
            if (Settings.canDrawOverlays(this)) {
                openOverlay();
            } else {
                OverlayStatus.fail(this, "未获悬浮显示权限；点击打开悬浮窗可重新授权", null);
            }
        } else if (pending) {
            openOverlay();
        }
    }

    @Override
    protected void onPause() {
        resumed = false;
        if (view != null) {
            view.suspended(true);
        }
        super.onPause();
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        outState.putBoolean("overlayPending", pending);
        outState.putBoolean("overlayPermission", awaitingPermission);
        super.onSaveInstanceState(outState);
    }

    @Override
    protected void onDestroy() {
        if (view != null) {
            view.dispose();
        }
        super.onDestroy();
    }
}
