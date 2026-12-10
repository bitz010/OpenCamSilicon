#!/system/bin/sh
# Read-only test14 diagnostics for WebUI. No user-supplied paths or commands.
# Query budget (3s), tail windows and 40000-byte section caps: engineering limits.
# Exit 0 means the report completed, NOT camera health or successful activation.
set -u
MODDIR=${0%/*}
ROOT=/data/vendor/camera/x17-camera9
CONTROLLER=/data/adb/x17-camera9-controller
PROC=/proc
PROVIDER=/odm/lib64/libmicamera_aidl_provider.so
NDK=/system/lib64/libcamera2ndk.so
SENSOR=/odm/lib64/camera/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so
case "$#:${1:-}" in
    0:) in_init=0 ;;
    1:--in-init-mount) in_init=1 ;;
    *) echo 'DIAGNOSTICS_INVALID_ARGUMENT Only --in-init-mount is accepted.' >&2; exit 2 ;;
esac
[ "$(id -u)" = 0 ] || { echo 'DIAGNOSTICS_ROOT_REQUIRED' >&2; exit 1; }
if [ "$in_init" = 0 ]; then
    exec nsenter -t 1 -m -- /system/bin/sh "$0" --in-init-mount
fi
section() { printf '\n[%s]\n' "$1"; }
# Consume all input, limiting displayed bytes without closing the producer pipe.
# Query status is always retained even when its stdout exceeded the section cap.
cap() {
    LC_ALL=C awk '
        /^query.exit_code=[0-9]+$/ { print; next }
        { if (bytes < 40000) {
            available=40000-bytes-1;
            line=substr($0,1,available); printf "%s\n",line;
            bytes+=length(line)+1;
            if (length($0)>available) truncated=1
        } else truncated=1 }
        END { if (truncated) print "output.truncated=true" }'
}
# Do not follow symlinked module/state roots, lock directories or payload roots.
# Every caller below supplies a literal allowlisted path. No path argument API.
safe_file() {
    [ ! -L "$MODDIR" ] && [ ! -L "$ROOT" ] && [ ! -L "$CONTROLLER" ] &&
    [ ! -L "$ROOT/ksu-monitor.lock" ] && [ ! -L "$MODDIR/payload" ] &&
    [ ! -L "$1" ] && [ -f "$1" ] && [ -r "$1" ]
}
read_state() {
    section "$1"
    if safe_file "$2"; then
        head -c 4096 "$2" 2>/dev/null | cap
        printf '\n'
    elif [ -L "$2" ]; then echo 'state=unsafe_symlink';
    elif [ -e "$2" ]; then echo 'state=unavailable_or_unsafe';
    else echo 'state=missing'; fi
}
marker() {
    if [ -L "$MODDIR/$1" ]; then printf '%s=unsafe_symlink\n' "$1";
    elif [ -e "$MODDIR/$1" ]; then printf '%s=present\n' "$1";
    else printf '%s=missing\n' "$1"; fi
}
hash_file() {
    printf '%s ' "$1"
    if safe_file "$2"; then
        if digest=$(sha256sum "$2" 2>/dev/null); then
            digest=${digest%% *}
            case "$digest" in
                *[!a-f0-9]*|'') echo 'sha256=unavailable' ;;
                *) if [ "${#digest}" -eq 64 ]; then printf 'sha256=%s\n' "$digest";
                   else echo 'sha256=unavailable'; fi ;;
            esac
        else echo 'sha256=unavailable'; fi
    elif [ -L "$2" ]; then echo 'sha256=unsafe_symlink';
    elif [ -e "$2" ]; then echo 'sha256=unavailable_or_unsafe';
    else echo 'sha256=missing'; fi
}
log_tail() {
    section "$1"
    if safe_file "$2"; then
        tail -n "$3" "$2" 2>/dev/null | cap
    elif [ -L "$2" ]; then echo 'log=unsafe_symlink';
    elif [ -e "$2" ]; then echo 'log=unavailable_or_unsafe';
    else echo 'log=missing'; fi
}
mount_lines() {
    section "$1"
    if [ -r "$2" ]; then
        # Literal substring matching avoids interpreting target names as regexes.
        awk -v p="$PROVIDER" -v n="$NDK" -v s="$SENSOR" -v r="$ROOT/" '
            index($0,p)||index($0,n)||index($0,s)||index($0,r) {print}' "$2" |
            tail -n 200 | cap
    else echo 'mountinfo=unavailable'; fi
}
section diagnostics
printf 'schema=1\nmode=read_only\nnamespace=init_mount\nquery.budget_seconds=3\nacceptance=not_assessed\n'
section firmware
for prop in ro.build.fingerprint ro.build.version.incremental ro.build.version.release ro.build.version.security_patch ro.boot.slot_suffix; do
    printf '%s=' "$prop"
    getprop "$prop" 2>/dev/null | head -c 4096
    printf '\n'
done
section selinux
getenforce 2>/dev/null || echo 'SELinux=unavailable'
section hashes
hash_file target.provider "$PROVIDER"
hash_file target.ndk "$NDK"
hash_file target.sensor "$SENSOR"
hash_file payload.provider "$MODDIR/payload/provider.so"
hash_file payload.ndk "$MODDIR/payload/ndk.so"
hash_file payload.sensor "$MODDIR/payload/sensor.so"
section module
marker disable
marker remove
marker activation.enabled
marker autostart.off
read_state autostart.policy "$MODDIR/autostart.off"
read_state boot.id "$PROC/sys/kernel/random/boot_id"
read_state runtime-mode "$ROOT/runtime-mode"
read_state active "$ROOT/ksu-active"
read_state ready "$ROOT/runtime-ready"
read_state recovery "$ROOT/recovery-pending"
read_state aux.receipt "$ROOT/aux-property-owned"
read_state raw.receipt "$ROOT/raw-size-property-owned"
read_state broker.pid "$ROOT/control-broker.pid"
read_state broker.owner "$ROOT/control-broker.owner"
read_state monitor.pid "$ROOT/ksu-monitor.pid"
read_state monitor.lock.pid "$ROOT/ksu-monitor.lock/pid"
read_state monitor.lock.boot "$ROOT/ksu-monitor.lock/boot"
read_state monitor.lock.start "$ROOT/ksu-monitor.lock/start"
section monitor.cmdline
monitor=
if safe_file "$ROOT/ksu-monitor.pid"; then
    monitor=$(head -c 32 "$ROOT/ksu-monitor.pid" 2>/dev/null)
fi
case "$monitor" in
    ''|*[!0-9]*) echo 'monitor.pid=missing_or_invalid' ;;
    *)
        if [ "${#monitor}" -gt 10 ] || [ "$monitor" -le 1 ]; then
            echo 'monitor.pid=invalid'
        elif [ -L "$PROC/$monitor" ] || [ -L "$PROC/$monitor/cmdline" ]; then
            echo 'monitor.cmdline=unsafe_symlink'
        elif [ -r "$PROC/$monitor/cmdline" ]; then
            head -c 4096 "$PROC/$monitor/cmdline" 2>/dev/null | tr '\000' ' '
            printf '\n'
        else echo 'monitor.cmdline=missing_or_unavailable'; fi ;;
esac
section properties
printf 'camera.aux.packagelist='
getprop camera.aux.packagelist 2>/dev/null | head -c 4096
printf '\npersist.vendor.camera.maxRAWSizes='
getprop persist.vendor.camera.maxRAWSizes 2>/dev/null | head -c 4096
printf '\n'
mount_lines mountinfo.self "$PROC/self/mountinfo"
mount_lines mountinfo.init "$PROC/1/mountinfo"
log_tail ksu-service.log "$ROOT/ksu-service.log" 120
log_tail ksu-enumeration.txt "$ROOT/ksu-enumeration.txt" 80
log_tail boot-start.log "$ROOT/boot-start.log" 80
log_tail runtime-preflight.log "$ROOT/runtime-preflight.log" 80
log_tail runtime-action.log "$ROOT/runtime-action.log" 80
log_tail ksu-action.log "$ROOT/ksu-action.log" 80
log_tail ksu-action-service.log "$ROOT/ksu-action-service.log" 80
log_tail control-broker.log "$ROOT/control-broker.log" 80
log_tail controller.boot-install.log "$CONTROLLER/boot-install.log" 80
# install.log may be absent: current controller boot redirects install output to boot-install.log.
log_tail controller.install.log "$CONTROLLER/install.log" 80
log_tail controller.broker-refresh.log "$CONTROLLER/broker-refresh.log" 80

# test42: read-only requested/applied and sparse same-frame exposure diagnostics.
read_state fusion.engine.requested "$ROOT/fusion-engine"
read_state fusion.curve.requested "$ROOT/fusion-curve"
read_state fusion.performance.applied "$ROOT/telemetry/performance.applied"
section camera.fusion.exposure.logcat
if safe_file "$MODDIR/bounded-run.sh"; then
    (
        sh "$MODDIR/bounded-run.sh" 3 logcat -d -v threadtime -t 1200 -s X17_VK_STAGE:I X17_CL_STAGE:I X17Overlay:I X17_CAMERA9:I '*:S' 2>&1
        printf '\nquery.exit_code=%s\n' "$?"
    ) | LC_ALL=C awk '/X17_VK_STAGE|X17_CL_STAGE|X17Overlay|fps84_|preview color|configure compact|exposure_request|exposure_accept|exposure_result|configure_phase|configure GPU failed|LOS GPU dispatch failed|^query.exit_code=/' | tail -n 240 | cap
else echo 'fusion.logcat=unavailable'; fi

section dumpsys.media.camera
if safe_file "$MODDIR/bounded-run.sh"; then
    (
        sh "$MODDIR/bounded-run.sh" 3 dumpsys media.camera 2>&1
        printf '\nquery.exit_code=%s\n' "$?"
    ) | LC_ALL=C awk '
        /^query.exit_code=[0-9]+$/ {print; next}
        /^[ \t]*Camera ID:[ \t]*[0-9]+([ \t]|$)/ {
            v=$0; sub(/^[ \t]*Camera ID:[ \t]*/,"",v); sub(/[^0-9].*$/,"",v);
            print "camera_id=" v; seen=1; next
        }
        /^== Camera device [0-9]+ / {
            v=$0; sub(/^== Camera device /,"",v); sub(/[^0-9].*$/,"",v);
            print "camera_id=" v; seen=1; next
        }
        /^[ \t]*(Active Camera Clients|Active Clients):/ {
            print "Active Camera Clients: [client details omitted]"; seen=1; next
        }
        tolower($0) ~ /(error|failed|denied|exception|timed out|unavailable)/ {
            if (!error_seen++) print "camera.error_line_present=true [details omitted]"
        }
        END {if (!seen) print "camera.summary=unavailable_or_no_supported_fields"}
    ' | tail -n 200 | cap
else echo 'diagnostics unavailable: missing or unsafe bounded-run.sh; no camera query executed'; fi
section enumerate
if safe_file "$MODDIR/bounded-run.sh" && safe_file "$MODDIR/payload/enumerate" && [ -x "$MODDIR/payload/enumerate" ]; then
    (
        sh "$MODDIR/bounded-run.sh" 3 "$MODDIR/payload/enumerate" 2>&1
        printf '\nquery.exit_code=%s\n' "$?"
    ) | tail -n 200 | cap
else echo 'diagnostics unavailable: missing or unsafe bounded-run.sh / payload/enumerate; no enumeration executed'; fi
exit 0
