#!/system/bin/sh
SKIPUNZIP=0
ui_print "- Xiaomi 17 Pro / Pro Max STX9500U Real-Time DCG Control v2.2.0"

DEV="$(getprop ro.product.vendor.device)"
[ -z "$DEV" ] && DEV="$(getprop ro.product.device)"
ui_print "  [INFO] Device: ${DEV:-unknown} (device/ROM-version hard gate disabled)"

FOUND=0
for name in     com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so     com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so     com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so     com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so; do
    if [ -f "/odm/lib64/camera/$name" ]; then
        ui_print "  [OK] Matched target: $name"
        FOUND=$((FOUND + 1))
    fi
done
[ "$FOUND" -eq 0 ] && ui_print "  [WARN] No pandora/popsicle STX9500U library currently in /odm/lib64/camera."

set_perm_recursive "$MODPATH" 0 0 0755 0644
set_perm "$MODPATH/dcg16.sh" 0 0 0755
set_perm "$MODPATH/action.sh" 0 0 0755
set_perm "$MODPATH/service.sh" 0 0 0755
set_perm "$MODPATH/bin/pandora_dcgctl" 0 0 0755

APK="$MODPATH/controller/Pandora-DCG-Overlay.apk"
if [ -f "$APK" ]; then
    SZ="$(wc -c < "$APK" 2>/dev/null || echo 0)"
    ui_print "- Installing/Upgrading Floating Overlay App v2.2.0 ($SZ B)..."
    OUT="$(pm install -r -S "$SZ" < "$APK" 2>&1 || pm install -r "$APK" 2>&1 || true)"
    ui_print "  $OUT"
fi

ui_print "- Install complete! Remember to grant Root to '17P/PM DCG 悬浮控' in KernelSU."
