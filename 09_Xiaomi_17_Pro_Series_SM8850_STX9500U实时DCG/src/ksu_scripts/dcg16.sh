#!/system/bin/sh
# Unified reversible controller v2.2.0 for Xiaomi 17 Pro (pandora) & 17 Pro Max (popsicle)
set -u
export PATH="/system/bin:/vendor/bin:/data/adb/ksu/bin:/data/adb/ap/bin:/data/adb/magisk:$PATH"
MODDIR="${0%/*}"
STATE_FILE="$MODDIR/.enabled"
CTRL_STATE="$MODDIR/.ctrl_state"
CTL_BIN="$MODDIR/bin/pandora_dcgctl"
STAGE_DIR="/data/vendor/camera/.pandora_stage"
BOOT_LOG="/data/vendor/camera/pandora_dcg_boot.log"
OVERLAY_APK="$MODDIR/controller/Pandora-DCG-Overlay.apk"
OVERLAY_PKG="com.pandora.dcgcontrol"
OVERLAY_VERCODE=220

TARGETS="
com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so:05e6e012fafff77de83ae99cf3c008d2a16204c4d14bfe08029bd30a2345de02
com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so:4b20729a713c524d59b1f6919a26b0f9f41199d35f6df24aa32e0f750215667c
com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so:f28f16b0fb1e3a853ce27436dc64cc8a4a79c575300d7b5b818eb682c6393527
com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so:ca5d1bca2fa3b2cdc671a531ec6de045667501df909b1ad9373c2509f79da260
"

find_nsenter() {
    for p in /system/bin/nsenter /vendor/bin/nsenter; do
        [ -x "$p" ] && { printf '%s
' "$p"; return 0; }
    done
    for bb in /data/adb/ksu/bin/busybox /data/adb/ap/bin/busybox /data/adb/magisk/busybox; do
        if [ -x "$bb" ] && "$bb" --list 2>/dev/null | grep -qx nsenter; then
            printf '%s nsenter
' "$bb"
            return 0
        fi
    done
    return 1
}

if [ "${1:-}" = "--in-init-ns" ]; then
    shift
else
    NS="$(find_nsenter || true)"
    if [ -n "$NS" ]; then
        exec $NS -t 1 -m -- /system/bin/sh "$0" --in-init-ns "$@"
    fi
fi

sha_of() {
    out="$(sha256sum "$1" 2>/dev/null)" || return 1
    printf '%s
' "${out%% *}"
}

is_mounted_pid1() {
    awk -v t="$1" '$5 == t {found=1} END {exit !found}' /proc/1/mountinfo 2>/dev/null
}

ensure_ctrl_initialized() {
    mkdir -p /data/vendor/camera || return 1
    if [ -f "$CTRL_STATE" ]; then
        set -- $(cat "$CTRL_STATE")
        if [ "$#" -ge 4 ]; then
            "$CTL_BIN" set "$1" "$2" "$3" "$4" >/dev/null || return 1
            return 0
        fi
    fi
    "$CTL_BIN" set fixed 16.00 stock 1.40 >/dev/null || return 1
}

restart_camera_provider() {
    old_pid="$(pidof vendor.qti.camera.provider-service_64 2>/dev/null || true)"
    setprop ctl.restart vendor.camera-provider 2>/dev/null || true
    i=0
    while [ "$i" -lt 16 ]; do
        cur_pid="$(pidof vendor.qti.camera.provider-service_64 2>/dev/null || true)"
        if [ -n "$cur_pid" ] && [ "$cur_pid" != "$old_pid" ]; then
            return 0
        fi
        sleep 0.5 2>/dev/null || sleep 1
        i=$((i + 1))
    done
    # Fallback only if init restart did not rotate provider PID
    if [ -n "$old_pid" ]; then
        kill -TERM "$old_pid" 2>/dev/null || true
        sleep 1
    fi
}

stage_and_mount_one() {
    name="$1"; patch="$2"
    src="$MODDIR/payload/$name"
    tgt="/odm/lib64/camera/$name"
    [ -f "$src" ] && [ -f "$tgt" ] || return 2

    src_sha="$(sha_of "$src")" || { echo "ERR: cannot hash $src"; return 1; }
    [ "$src_sha" = "$patch" ] || { echo "ERR: payload SHA mismatch on $name"; return 1; }

    if is_mounted_pid1 "$tgt"; then
        cur_sha="$(sha_of "$tgt" || true)"
        if [ "$cur_sha" = "$patch" ]; then
            echo "  [OK] already mounted: $name"
            return 0
        fi
        echo "ERR: foreign mount already present on $tgt (sha=$cur_sha), refusing to overwrite"
        return 1
    fi

    # Copy target exact uid/gid/mode/SELinux context (17 Ultra live-verified pattern)
    details="$(stat -c '%u %g %a %C' "$tgt" 2>/dev/null || true)"
    uid=0; gid=0; mode=644; ctx="u:object_r:vendor_file:s0"
    if [ -n "$details" ]; then
        set -- $details
        uid="${1:-0}"; gid="${2:-0}"; mode="${3:-644}"; ctx="${4:-u:object_r:vendor_file:s0}"
    fi

    mkdir -p "$STAGE_DIR" || { echo "ERR: mkdir $STAGE_DIR failed"; return 1; }
    chmod 0755 "$STAGE_DIR" || true
    stage="$STAGE_DIR/$name"
    cp -f "$src" "$stage" || { echo "ERR: cp $name to stage failed"; return 1; }
    chown "$uid:$gid" "$stage" || { echo "ERR: chown $uid:$gid failed on $stage"; return 1; }
    chmod "$mode" "$stage" || { echo "ERR: chmod $mode failed on $stage"; return 1; }
    chcon "$ctx" "$stage" || { echo "ERR: chcon $ctx failed on $stage"; return 1; }

    mount --bind "$stage" "$tgt" || mount -o bind "$stage" "$tgt" || { echo "ERR: mount --bind failed on $tgt"; return 1; }
    mount -o remount,ro,bind "$tgt" 2>/dev/null || true

    # Post-mount verification
    if ! is_mounted_pid1 "$tgt"; then
        echo "ERR: post-mount verify failed (not in /proc/1/mountinfo): $tgt"
        return 1
    fi
    got_sha="$(sha_of "$tgt" || true)"
    if [ "$got_sha" != "$patch" ]; then
        echo "ERR: post-mount SHA mismatch on $tgt (got $got_sha, want $patch)"
        umount "$tgt" 2>/dev/null || true
        return 1
    fi
    echo "  [MOUNTED] $name (ctx=$ctx sha=${got_sha%%????????*}...)"
    return 0
}

umount_one() {
    tgt="/odm/lib64/camera/$1"
    if is_mounted_pid1 "$tgt"; then
        umount "$tgt" 2>/dev/null || umount -l "$tgt" 2>/dev/null || { echo "ERR: umount failed on $tgt"; return 1; }
    fi
    return 0
}

cmd_on() {
    mounted_ok=0
    mounted_list=""
    failed=0
    for entry in $TARGETS; do
        name="${entry%%:*}"
        patch="${entry##*:}"
        stage_and_mount_one "$name" "$patch"
        rc=$?
        if [ "$rc" -eq 0 ]; then
            mounted_ok=$((mounted_ok + 1))
            mounted_list="$mounted_list $name"
        elif [ "$rc" -eq 1 ]; then
            failed=1
            break
        fi
    done

    if [ "$failed" -ne 0 ] || [ "$mounted_ok" -eq 0 ]; then
        for n in $mounted_list; do
            umount_one "$n" || true
        done
        [ "$mounted_ok" -eq 0 ] && [ "$failed" -eq 0 ] && echo "ERR: no pandora/popsicle STX9500U library found in /odm/lib64/camera"
        return 1
    fi

    if ! ensure_ctrl_initialized; then
        echo "ERR: failed to initialize /data/vendor/camera/pandora_dcg_ctrl.bin"
        return 1
    fi
    echo 1 > "$STATE_FILE"
    restart_camera_provider
    cmd_status
    return 0
}

cmd_off() {
    err=0
    for entry in $TARGETS; do
        name="${entry%%:*}"
        umount_one "$name" || err=1
    done
    rm -f "$STATE_FILE"
    restart_camera_provider
    cmd_status
    return "$err"
}

cmd_status() {
    echo "=== Xiaomi 17 Pro / Pro Max STX9500U Real-Time DCG v2.2.0 ==="
    echo "  device=$(getprop ro.product.vendor.device) uid=$(id -u) pid1_ns=$(readlink /proc/1/ns/mnt 2>/dev/null || echo ?)"
    prov_pid="$(pidof vendor.qti.camera.provider-service_64 2>/dev/null || true)"
    echo "  provider_pid=${prov_pid:-none}"
    for entry in $TARGETS; do
        name="${entry%%:*}"
        tgt="/odm/lib64/camera/$name"
        if [ -f "$tgt" ]; then
            st="STOCK"
            is_mounted_pid1 "$tgt" && st="MOUNTED"
            sh="$(sha_of "$tgt" || echo err)"
            echo "  $name: $st (sha256=$(printf '%s' "$sh" | cut -c1-16))"
        fi
    done
    if [ -f /data/vendor/camera/pandora_dcg_ctrl.bin ]; then
        echo "  ctrl: $(ls -lZ /data/vendor/camera/pandora_dcg_ctrl.bin 2>/dev/null || ls -l /data/vendor/camera/pandora_dcg_ctrl.bin)"
    else
        echo "  ctrl: missing (stock passthrough)"
    fi
    if [ -f "$BOOT_LOG" ]; then
        echo "  boot_log: $(tail -n 3 "$BOOT_LOG" 2>/dev/null | tr '
' ' ')"
    fi
    "$CTL_BIN" get 2>&1 || true
}

install_or_upgrade_overlay() {
    [ -f "$OVERLAY_APK" ] || { echo "ERR: missing $OVERLAY_APK"; return 1; }
    cur_vc="$(dumpsys package "$OVERLAY_PKG" 2>/dev/null | awk -F= '/versionCode=/{print $2; exit}' | awk '{print $1}')"
    if [ -z "$cur_vc" ] || [ "$cur_vc" -lt "$OVERLAY_VERCODE" ] 2>/dev/null; then
        sz="$(wc -c < "$OVERLAY_APK")"
        pm install -r -S "$sz" < "$OVERLAY_APK" || pm install -r "$OVERLAY_APK" || return 1
    fi
    appops set "$OVERLAY_PKG" SYSTEM_ALERT_WINDOW allow 2>/dev/null || true
}

cmd_launch_overlay() {
    install_or_upgrade_overlay || return 1
    am start -n "$OVERLAY_PKG/.MainActivity" --ez overlay true
}

case "${1:-status}" in
    on) cmd_on ;;
    off) cmd_off ;;
    status) cmd_status ;;
    get) "$CTL_BIN" get ;;
    set)
        shift
        mkdir -p /data/vendor/camera
        "$CTL_BIN" set "$@"
        ;;
    install-overlay) install_or_upgrade_overlay ;;
    launch-overlay) cmd_launch_overlay ;;
    *)
        echo "Usage: $0 on | off | status | get | set <auto|fixed> <dcg> <stock|custom> <lofic> | install-overlay | launch-overlay"
        exit 2
        ;;
esac
