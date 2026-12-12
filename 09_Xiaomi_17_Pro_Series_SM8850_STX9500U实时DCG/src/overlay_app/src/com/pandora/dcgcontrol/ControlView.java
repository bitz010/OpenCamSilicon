package com.pandora.dcgcontrol;

import android.content.Context;
import android.content.Intent;
import android.view.View;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;

final class ControlView extends WebView {
    private static final String MOD_DIR = "/data/adb/modules/pandora_stx9500u_dcg16_lock";
    private static final String CTL_BIN = MOD_DIR + "/bin/pandora_dcgctl";
    private static final String SH_BIN = MOD_DIR + "/dcg16.sh";
    private final Bridge bridge;
    private boolean disposed;

    ControlView(Context context, boolean floating) {
        super(context);
        setBackgroundColor(floating ? 0x00000000 : 0xFF080A0D);
        if (floating) {
            setVerticalScrollBarEnabled(false);
            setHorizontalScrollBarEnabled(false);
            setOverScrollMode(View.OVER_SCROLL_NEVER);
        }
        getSettings().setJavaScriptEnabled(true);
        getSettings().setAllowFileAccess(false);
        getSettings().setAllowContentAccess(false);
        bridge = new Bridge(this, context);
        addJavascriptInterface(bridge, "AndroidControl");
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
                evaluateJavascript("window.p17OverlayStatus && window.p17OverlayStatus("
                        + OverlayStatus.snapshot() + ")", null);
            }
        });
    }

    void dispose() {
        disposed = true;
        OverlayStatus.forget(this);
        removeJavascriptInterface("AndroidControl");
        bridge.close();
        destroy();
    }

    void suspended(boolean paused) {
        evaluateJavascript("window.p17SetSuspended && window.p17SetSuspended(" + paused + ")", null);
        if (paused) {
            onPause();
        } else {
            onResume();
        }
    }

    private static final class Bridge {
        private final ControlView owner;
        private final Context context;
        private final ExecutorService ioPool = Executors.newSingleThreadExecutor();
        private Process replProc;
        private BufferedWriter replIn;
        private BufferedReader replOut;

        Bridge(ControlView owner, Context context) {
            this.owner = owner;
            this.context = context;
        }

        private synchronized void closeRepl() {
            if (replProc != null) {
                try {
                    replProc.destroyForcibly();
                } catch (Exception ignored) {
                }
                replProc = null;
                replIn = null;
                replOut = null;
            }
        }

        private synchronized void close() {
            closeRepl();
            ioPool.shutdownNow();
        }

        private synchronized void ensureRepl() throws Exception {
            if (replProc != null && replProc.isAlive() && replIn != null && replOut != null) {
                return;
            }
            closeRepl();
            ProcessBuilder pb = new ProcessBuilder("su", "-c", CTL_BIN + " repl");
            pb.redirectErrorStream(true);
            replProc = pb.start();
            replIn = new BufferedWriter(new OutputStreamWriter(replProc.getOutputStream(), StandardCharsets.UTF_8));
            replOut = new BufferedReader(new InputStreamReader(replProc.getInputStream(), StandardCharsets.UTF_8));
        }

        private String runOneShotShell(String subcmd, long timeoutMs) {
            Process proc = null;
            try {
                ProcessBuilder pb = new ProcessBuilder("su", "-c", "/system/bin/sh " + SH_BIN + " " + subcmd);
                pb.redirectErrorStream(true);
                proc = pb.start();
                final Process p = proc;
                Future<String> fut = ioPool.submit(() -> {
                    StringBuilder sb = new StringBuilder();
                    try (BufferedReader br = new BufferedReader(new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8))) {
                        String line;
                        while ((line = br.readLine()) != null) {
                            if (sb.length() < 12000) {
                                sb.append(line).append('\n');
                            }
                        }
                    }
                    return sb.toString();
                });
                boolean done = proc.waitFor(timeoutMs, TimeUnit.MILLISECONDS);
                if (!done) {
                    proc.destroyForcibly();
                    return "{\"ok\":false,\"error\":\"Root 命令超时（请检查 KernelSU 是否已给本应用授权 Root）\"}";
                }
                String out = fut.get(2000, TimeUnit.MILLISECONDS).trim();
                int rc = proc.exitValue();
                JSONObject obj = new JSONObject();
                obj.put("ok", rc == 0);
                obj.put("code", rc);
                obj.put("output", out);
                if (rc != 0) {
                    obj.put("error", out.isEmpty() ? ("执行失败 (exit=" + rc + ")") : out);
                }
                return obj.toString();
            } catch (Exception e) {
                if (proc != null) {
                    try { proc.destroyForcibly(); } catch (Exception ignored) {}
                }
                String msg = e.getMessage();
                if (msg == null || msg.isEmpty()) msg = e.getClass().getSimpleName();
                return "{\"ok\":false,\"error\":" + JSONObject.quote("Root 桥接失败（请给本应用授予 Root 权限）: " + msg) + "}";
            }
        }

        @JavascriptInterface
        public synchronized String call(String cmd) {
            if (cmd == null || cmd.length() > 96) {
                return "{\"ok\":false,\"error\":\"请求格式错误\"}";
            }
            if ("MOUNT_ON".equals(cmd)) return runOneShotShell("on", 18000);
            if ("MOUNT_OFF".equals(cmd)) return runOneShotShell("off", 18000);
            if ("DIAG".equals(cmd)) return runOneShotShell("status", 8000);

            if (!cmd.matches("GET|SET (auto|fixed) [0-9]+(\\.[0-9]+)? (stock|custom) [0-9]+(\\.[0-9]+)?")) {
                return "{\"ok\":false,\"error\":\"不支持的控制指令\"}";
            }
            String lastErr = "无返回";
            for (int attempt = 0; attempt < 2; attempt++) {
                try {
                    ensureRepl();
                    replIn.write(cmd);
                    replIn.newLine();
                    replIn.flush();
                    Future<String> fut = ioPool.submit(() -> {
                        StringBuilder nonJson = new StringBuilder();
                        for (int i = 0; i < 8; i++) {
                            String line = replOut.readLine();
                            if (line == null) break;
                            String trimmed = line.trim();
                            if (trimmed.startsWith("{") && trimmed.endsWith("}")) {
                                return trimmed;
                            }
                            if (!trimmed.isEmpty()) {
                                if (nonJson.length() > 0) nonJson.append(" | ");
                                nonJson.append(trimmed);
                            }
                        }
                        if (nonJson.length() > 0) {
                            return "{\"ok\":false,\"error\":" + JSONObject.quote(nonJson.toString()) + "}";
                        }
                        return null;
                    });
                    String line = fut.get(4000, TimeUnit.MILLISECONDS);
                    if (line != null && line.startsWith("{")) {
                        return line;
                    }
                    lastErr = "控制进程退出（请确认 KernelSU 已授予本应用 Root 权限且模块已安装）";
                    closeRepl();
                } catch (Exception e) {
                    closeRepl();
                    String msg = e.getMessage();
                    lastErr = (msg == null || msg.isEmpty()) ? e.getClass().getSimpleName() : msg;
                }
            }
            return "{\"ok\":false,\"error\":" + JSONObject.quote("Root 桥接失败: " + lastErr) + "}";
        }

        @JavascriptInterface
        public String overlayStatus() {
            return OverlayStatus.snapshot();
        }

        @JavascriptInterface
        public void overlay() {
            owner.post(() -> {
                if (owner.disposed) return;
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
                    OverlayStatus.fail(context, "无法拉起悬浮窗", e);
                }
            });
        }
    }
}
