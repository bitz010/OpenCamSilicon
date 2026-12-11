package com.x17uleica.control;

import android.content.Context;
import android.content.Intent;
import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.view.View;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

final class ControlView extends WebView {
    private boolean disposed;

    ControlView(Context context, boolean floating) {
        super(context);
        setBackgroundColor(floating ? 0x00000000 : 0xFF0A0C0F);
        if (floating) {
            setVerticalScrollBarEnabled(false);
            setHorizontalScrollBarEnabled(false);
            setOverScrollMode(View.OVER_SCROLL_NEVER);
        }
        getSettings().setJavaScriptEnabled(true);
        getSettings().setAllowFileAccess(false);
        getSettings().setAllowContentAccess(false);
        addJavascriptInterface(new Bridge(this, context), "AndroidControl");
        OverlayStatus.observe(this);
        setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                publishOverlayStatus();
            }
        });
        loadUrl("file:///android_asset/index.html" + (floating ? "?floating=1" : ""));
    }

    void publishOverlayStatus() {
        post(() -> {
            if (!disposed) {
                evaluateJavascript("window.x17OverlayStatus && window.x17OverlayStatus("
                        + OverlayStatus.snapshot() + ")", null);
            }
        });
    }

    void dispose() {
        disposed = true;
        OverlayStatus.forget(this);
        removeJavascriptInterface("AndroidControl");
        destroy();
    }

    void suspended(boolean paused) {
        evaluateJavascript("window.x17SetSuspended && window.x17SetSuspended(" + paused + ")", null);
        if (paused) {
            onPause();
        } else {
            onResume();
        }
    }

    private static final class Bridge {
        private final ControlView owner;
        private final Context context;

        Bridge(ControlView owner, Context context) {
            this.owner = owner;
            this.context = context;
        }

        @JavascriptInterface
        public String call(String cmd) {
            if (cmd == null || cmd.length() > 128) {
                return "{\"ok\":false,\"error\":\"请求格式错误\"}";
            }
            String socketName = "x17-camera9-control";
            String wireCmd = cmd;
            int timeoutMs = 2000;
            if (cmd.matches("FLOATDNG (SNAP|STATUS)")) {
                socketName = "x17-camera9-floatdng";
                wireCmd = cmd.substring(9);
                timeoutMs = 12000;
            } else if (!cmd.matches(
                    "GET|SET [0-9.]+ [0-9.]+|CURVE (GET|HDR|LINEAR)|ENGINE (GET|OPENCL|VULKAN)|EXPOSURE (GET|APP|MANUAL|SHUTTER|ISO)")) {
                return "{\"ok\":false,\"error\":\"请求格式错误\"}";
            }
            try (LocalSocket socket = new LocalSocket()) {
                socket.connect(new LocalSocketAddress(socketName, LocalSocketAddress.Namespace.ABSTRACT));
                socket.setSoTimeout(timeoutMs);
                socket.getOutputStream().write((wireCmd + "\n").getBytes(StandardCharsets.UTF_8));
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                InputStream in = socket.getInputStream();
                while (out.size() < 4096) {
                    int b = in.read();
                    if (b == -1 || b == 10) {
                        break;
                    }
                    out.write(b);
                }
                return out.toString("UTF-8");
            } catch (Exception e) {
                String msg = e.getMessage();
                if (msg == null || msg.isEmpty()) {
                    msg = "无错误详情";
                }
                if (msg.length() > 240) {
                    msg = msg.substring(0, 240) + "…";
                }
                msg = msg.replaceAll("[\\p{Cntrl}]", " ")
                        .replaceAll("(?i)(?:[a-z]:[\\\\/]|/)[^\\s,;\\)\\]\\\"']+", "[path]");
                return "{\"ok\":false,\"error\":" + JSONObject.quote(
                        "控制服务未就绪: " + e.getClass().getSimpleName() + ": " + msg) + "}";
            }
        }

        @JavascriptInterface
        public String overlayStatus() {
            return OverlayStatus.snapshot();
        }

        @JavascriptInterface
        public void overlay() {
            owner.post(() -> {
                if (owner.disposed) {
                    return;
                }
                if (context instanceof MainActivity) {
                    ((MainActivity) context).requestOverlay();
                    return;
                }
                try {
                    Intent intent = new Intent(context, MainActivity.class);
                    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                    intent.putExtra("overlay", true);
                    context.startActivity(intent);
                } catch (RuntimeException e) {
                    OverlayStatus.fail(context, "无法打开悬浮窗控制器，请从桌面打开后重试", e);
                }
            });
        }
    }
}
