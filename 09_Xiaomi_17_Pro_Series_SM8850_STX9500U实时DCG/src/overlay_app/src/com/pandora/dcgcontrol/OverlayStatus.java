package com.pandora.dcgcontrol;

import android.content.Context;
import android.util.Log;
import android.widget.Toast;
import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.Iterator;
import org.json.JSONObject;

final class OverlayStatus {
    private static String state = "closed";
    private static volatile String json = "{\"state\":\"closed\",\"message\":\"悬浮窗未打开，点击右侧按钮开启。\"}";
    private static final ArrayList<WeakReference<ControlView>> views = new ArrayList<>();

    static String snapshot() {
        return json;
    }

    static void observe(ControlView view) {
        views.add(new WeakReference<>(view));
    }

    static void forget(ControlView view) {
        Iterator<WeakReference<ControlView>> it = views.iterator();
        while (it.hasNext()) {
            ControlView item = it.next().get();
            if (item == null || item == view) {
                it.remove();
            }
        }
    }

    static void update(String nextState, String message) {
        state = nextState;
        json = "{\"state\":" + JSONObject.quote(nextState)
                + ",\"message\":" + JSONObject.quote(message) + "}";
        Iterator<WeakReference<ControlView>> it = views.iterator();
        while (it.hasNext()) {
            ControlView item = it.next().get();
            if (item == null) {
                it.remove();
            } else {
                item.publishOverlayStatus();
            }
        }
    }

    static void fail(Context context, String message, RuntimeException error) {
        if (error != null) {
            Log.e("PandoraOverlay", message, error);
            message = message + "（" + error.getClass().getSimpleName() + "）";
        } else {
            Log.w("PandoraOverlay", message);
        }
        update("failed", message);
        Toast.makeText(context, message, Toast.LENGTH_LONG).show();
    }

    static void closed() {
        if (!"failed".equals(state)) {
            update("closed", "悬浮窗已关闭；当前 DCG 比率保持生效。");
        }
    }
}
