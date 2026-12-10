package com.x17uleica.control;

import android.hardware.camera2.CameraManager;
import de.robv.android.xposed.IXposedHookLoadPackage;
import de.robv.android.xposed.XC_MethodHook;
import de.robv.android.xposed.XposedBridge;
import de.robv.android.xposed.XposedHelpers;
import de.robv.android.xposed.callbacks.XC_LoadPackage;

/**
 * Version-independent CameraManager ID-9 filter for Stock MiuiCamera (com.android.camera).
 *
 * Stock HyperOS MiuiCamera validates cameraIdList.length == usableCameraIdNum (9 on nezha).
 * When X17U CamUnlock exposes virtual fusion Camera 9 alongside stock IDs 0..8, privileged
 * com.android.camera receives 10 IDs ([0..9]), treats it as a mismatch, and stalls with
 * "All available camera ids: []". Filtering virtual ID "9" from the standard Android framework
 * CameraManager enumeration APIs keeps every MiuiCamera version (6.7, 6.8, future OTAs)
 * working natively without hardcoded APK SHA-256 whitelists or obfuscated class names.
 */
public final class Camera9FilterHook implements IXposedHookLoadPackage {
    private static final String TARGET_PKG = "com.android.camera";
    private static final String VIRTUAL_ID = "9";

    private static final XC_MethodHook FILTER_HOOK = new XC_MethodHook() {
        @Override
        protected void afterHookedMethod(MethodHookParam param) {
            Object raw = param.getResult();
            if (!(raw instanceof String[])) {
                return;
            }
            String[] ids = (String[]) raw;
            if (ids.length <= 9) {
                return;
            }
            int keep = 0;
            for (String id : ids) {
                if (!VIRTUAL_ID.equals(id)) {
                    keep++;
                }
            }
            if (keep == ids.length) {
                return;
            }
            String[] filtered = new String[keep];
            int idx = 0;
            for (String id : ids) {
                if (!VIRTUAL_ID.equals(id)) {
                    filtered[idx++] = id;
                }
            }
            param.setResult(filtered);
        }
    };

    @Override
    public void handleLoadPackage(XC_LoadPackage.LoadPackageParam lpparam) {
        if (lpparam == null || !TARGET_PKG.equals(lpparam.packageName)) {
            return;
        }
        if (lpparam.processName != null && !TARGET_PKG.equals(lpparam.processName)) {
            return;
        }
        int hooked = 0;
        try {
            XposedHelpers.findAndHookMethod(CameraManager.class, "getCameraIdList", FILTER_HOOK);
            hooked++;
        } catch (Throwable t) {
            XposedBridge.log("[x17-camera9-filter] getCameraIdList hook failed: " + t);
        }
        try {
            XposedHelpers.findAndHookMethod(CameraManager.class, "getCameraIdListNoLazy", FILTER_HOOK);
            hooked++;
        } catch (Throwable ignored) {
            // Optional hidden Android framework method; absent on some builds.
        }
        if (hooked > 0) {
            XposedBridge.log("[x17-camera9-filter] universal ID-9 filter active (" + hooked + " CameraManager methods)");
        }
    }
}
