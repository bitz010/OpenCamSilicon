#!/system/bin/sh
# Compatible with KernelSU, APatch, and Magisk; no ROM build-version SHA gate.
DEV=$(getprop ro.product.device)
VDEV=$(getprop ro.product.vendor.device)
if [ "$DEV" != nezha ] && [ "$VDEV" != nezha ]; then
    ui_print "Warning: device prop is ${DEV:-unknown}/${VDEV:-unknown} (expected nezha); continuing."
fi
sh "$MODPATH/upgrade-check.sh" --bundle || abort 'Module bundle validation failed; staged files were not activated.'
rm -f "$MODPATH/bundle.sha256" || abort 'Cannot remove installation-only manifest'
[ ! -L "$MODPATH/activation.enabled" ] || abort 'Unsafe staged activation marker'
rm -f "$MODPATH/activation.enabled" || abort 'Cannot clear staged activation marker'
set_perm_recursive "$MODPATH" 0 0 0755 0644
chmod 755 "$MODPATH"/*.sh "$MODPATH/payload/enumerate" "$MODPATH/payload/x17ctl" "$MODPATH/payload/x17floatd"
sh "$MODPATH/autostart-install.sh" || abort 'Autostart policy setup failed; old state preserved'
# Fresh-install runtime directory bootstrap so first boot never misses required subdirs.
ROOT=/data/vendor/camera/x17-camera9
if [ -d /data/vendor/camera ] && [ ! -L "$ROOT" ]; then
    mkdir -p "$ROOT" 2>/dev/null || true
    if [ -d "$ROOT" ] && [ ! -L "$ROOT" ]; then
        chown 0:1000 "$ROOT" 2>/dev/null || true
        chmod 755 "$ROOT" 2>/dev/null || true
        chcon u:object_r:vendor_camera_data_file:s0 "$ROOT" 2>/dev/null || true
        for d in telemetry observations control floatdng; do
            [ ! -L "$ROOT/$d" ] || continue
            mkdir -p "$ROOT/$d" 2>/dev/null || true
            if [ -d "$ROOT/$d" ] && [ ! -L "$ROOT/$d" ]; then
                chown 1047:1000 "$ROOT/$d" 2>/dev/null || true
                chmod 750 "$ROOT/$d" 2>/dev/null || true
                chcon u:object_r:vendor_camera_data_file:s0 "$ROOT/$d" 2>/dev/null || true
            fi
        done
    fi
fi
ui_print 'Linear16 / Full-ISO HDR curves ready, RAW16 black1024 white65535; DCG/LOFIC dynamic gain aligned.'
ui_print 'ROM build-version SHA gate removed. Compatible across HyperOS 4 builds on nezha.'
ui_print 'v85: boot defaults to exp-12-60 (14+12 60fps + All-Lens + HDR/Noise-Matched Linear); offline camera logs disabled.'
