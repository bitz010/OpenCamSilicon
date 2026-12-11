package com.x17uleica.control;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.IBinder;
import android.provider.Settings;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

public final class OverlayService extends Service {
    private static final float EXPANDED_W_DP = 204f;
    private static final float HEADER_H_DP = 30f;
    private static final float BODY_H_DP = 230f;
    private static final float EXPANDED_H_DP = HEADER_H_DP + BODY_H_DP;
    private static final float COLLAPSED_W_DP = 104f;
    private static final float COLLAPSED_H_DP = 32f;
    // Apple Control Center / iOS widget card proportion (~13% of short edge)
    private static final float CORNER_EXPANDED_DP = 26f;
    private static final float CORNER_COLLAPSED_DP = 16f;

    private WindowManager manager;
    private LinearLayout panel;
    private GradientDrawable panelBg;
    private View divider;
    private ControlView view;
    private WindowManager.LayoutParams params;
    private TextView minimize;
    private boolean collapsed;

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private float dpf(float value) {
        return value * getResources().getDisplayMetrics().density;
    }

    private void clampPosition() {
        DisplayMetrics dm = getResources().getDisplayMetrics();
        int maxX = Math.max(0, dm.widthPixels - params.width);
        int maxY = Math.max(0, dm.heightPixels - params.height);
        params.x = Math.max(0, Math.min(params.x, maxX));
        params.y = Math.max(0, Math.min(params.y, maxY));
    }

    private boolean updatePosition() {
        try {
            clampPosition();
            manager.updateViewLayout(panel, params);
            return true;
        } catch (RuntimeException e) {
            fail("悬浮窗位置更新失败，请重新打开", e);
            return false;
        }
    }

    private boolean setCollapsed(boolean value) {
        try {
            collapsed = value;
            view.suspended(value);
            view.setVisibility(value ? View.GONE : View.VISIBLE);
            if (divider != null) {
                divider.setVisibility(value ? View.GONE : View.VISIBLE);
            }
            if (panelBg != null) {
                panelBg.setCornerRadius(dpf(value ? CORNER_COLLAPSED_DP : CORNER_EXPANDED_DP));
                panel.invalidateOutline();
            }
            params.width = dp(value ? COLLAPSED_W_DP : EXPANDED_W_DP);
            params.height = dp(value ? COLLAPSED_H_DP : EXPANDED_H_DP);
            minimize.setText(value ? "+" : "−");
            return updatePosition();
        } catch (RuntimeException e) {
            fail("悬浮窗显示更新失败，请重新打开", e);
            return false;
        }
    }

    private void fail(String message, RuntimeException error) {
        OverlayStatus.fail(this, message, error);
        stopSelf();
    }

    @Override
    public void onCreate() {
        super.onCreate();
        try {
            NotificationManager nm = getSystemService(NotificationManager.class);
            nm.createNotificationChannel(new NotificationChannel("controls", "X17 悬浮控制", NotificationManager.IMPORTANCE_LOW));
            Intent openIntent = new Intent(this, MainActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP)
                    .putExtra("overlay", true);
            PendingIntent pi = PendingIntent.getActivity(
                    this, 1709, openIntent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            Notification notification = new Notification.Builder(this, "controls")
                    .setSmallIcon(android.R.drawable.ic_menu_camera)
                    .setContentTitle("X17 融合控制")
                    .setContentText("点击重新打开悬浮窗；关闭不结束采集")
                    .setContentIntent(pi)
                    .setOngoing(true)
                    .build();
            startForeground(1709, notification);
            if (!Settings.canDrawOverlays(this)) {
                OverlayStatus.fail(this, "未获悬浮显示权限，请从控制器重新授权", null);
                stopSelf();
                return;
            }
            manager = getSystemService(WindowManager.class);

            panelBg = new GradientDrawable();
            panelBg.setShape(GradientDrawable.RECTANGLE);
            panelBg.setColor(0xF611141B);
            panelBg.setCornerRadius(dpf(CORNER_EXPANDED_DP));
            panelBg.setStroke(Math.max(1, dp(1f)), 0x33FFFFFF);

            panel = new LinearLayout(this);
            panel.setOrientation(LinearLayout.VERTICAL);
            panel.setBackground(panelBg);
            panel.setClipToOutline(true);
            panel.setElevation(dpf(14f));

            LinearLayout header = new LinearLayout(this);
            header.setOrientation(LinearLayout.HORIZONTAL);
            header.setPadding(dp(12f), 0, dp(6f), 0);
            header.setGravity(Gravity.CENTER_VERTICAL);
            header.setBackgroundColor(0xFA171B24);

            TextView title = new TextView(this);
            title.setText("X17");
            title.setTextSize(11f);
            title.setTypeface(Typeface.DEFAULT_BOLD);
            title.setLetterSpacing(0.06f);
            title.setTextColor(0xFFF3F6FA);
            title.setGravity(Gravity.CENTER_VERTICAL);
            header.addView(title, new LinearLayout.LayoutParams(0, dp(HEADER_H_DP), 1f));

            minimize = new TextView(this);
            minimize.setText("−");
            minimize.setTextSize(17f);
            minimize.setTextColor(0xFFB6C0CE);
            minimize.setGravity(Gravity.CENTER);
            minimize.setOnClickListener(v -> setCollapsed(!collapsed));
            header.addView(minimize, new LinearLayout.LayoutParams(dp(28f), dp(HEADER_H_DP)));

            TextView close = new TextView(this);
            close.setText("×");
            close.setTextSize(17f);
            close.setTextColor(0xFFB6C0CE);
            close.setGravity(Gravity.CENTER);
            close.setOnClickListener(v -> stopSelf());
            header.addView(close, new LinearLayout.LayoutParams(dp(28f), dp(HEADER_H_DP)));

            panel.addView(header, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, dp(HEADER_H_DP)));

            divider = new View(this);
            divider.setBackgroundColor(0x1CFFFFFF);
            panel.addView(divider, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, Math.max(1, dp(0.75f))));

            view = new ControlView(this, true);
            panel.addView(view, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, dp(BODY_H_DP)));

            params = new WindowManager.LayoutParams(
                    dp(EXPANDED_W_DP),
                    dp(EXPANDED_H_DP),
                    WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
                    PixelFormat.TRANSLUCENT);
            params.gravity = Gravity.TOP | Gravity.START;
            params.x = dp(12f);
            params.y = dp(90f);
            clampPosition();

            header.setOnTouchListener(new View.OnTouchListener() {
                private float x;
                private float y;
                private int px;
                private int py;

                @Override
                public boolean onTouch(View v, MotionEvent event) {
                    int action = event.getAction();
                    if (action == MotionEvent.ACTION_DOWN) {
                        x = event.getRawX();
                        y = event.getRawY();
                        px = params.x;
                        py = params.y;
                        return true;
                    }
                    if (action == MotionEvent.ACTION_MOVE) {
                        params.x = px + (int) (event.getRawX() - x);
                        params.y = py + (int) (event.getRawY() - y);
                        updatePosition();
                    }
                    return true;
                }
            });

            manager.addView(panel, params);
            OverlayStatus.update("shown", "悬浮窗已打开（苹果圆角 204×260，含 32-bit 抓拍）；关闭不结束相机采集。");
        } catch (RuntimeException e) {
            fail("无法显示悬浮窗，请检查系统悬浮窗及后台弹出限制后重试", e);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (panel != null && panel.isAttachedToWindow()) {
            if (!Settings.canDrawOverlays(this)) {
                OverlayStatus.fail(this, "悬浮显示权限已撤销，请重新授权", null);
                stopSelf();
            } else if (setCollapsed(false)) {
                OverlayStatus.update("shown", "悬浮窗已打开（苹果圆角 204×260，含 32-bit 抓拍）；关闭不结束相机采集。");
            }
        }
        return START_NOT_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onDestroy() {
        try {
            if (panel != null && panel.isAttachedToWindow()) {
                manager.removeView(panel);
            }
        } catch (RuntimeException e) {
            OverlayStatus.fail(this, "悬浮窗移除失败", e);
        } finally {
            if (view != null) {
                view.dispose();
            }
            stopForeground(STOP_FOREGROUND_REMOVE);
            OverlayStatus.closed();
            super.onDestroy();
        }
    }
}
