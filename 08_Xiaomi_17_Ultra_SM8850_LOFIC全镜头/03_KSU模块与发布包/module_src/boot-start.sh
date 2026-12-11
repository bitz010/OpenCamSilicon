#!/system/bin/sh
# Default-on boot worker; waits for boot_completed and camera provider before activating.
set -eu
[ "$#" = 0 ] || exit 2
[ "$(id -u)" = 0 ] || exit 1
MODDIR=${0%/*}
ROOT=/data/vendor/camera/x17-camera9
[ ! -L "$ROOT" ] || exit 1
mkdir -p "$ROOT"
[ -d "$ROOT" ] && [ ! -L "$ROOT" ] || exit 1
chown 0:1000 "$ROOT" 2>/dev/null || true
chmod 755 "$ROOT" 2>/dev/null || true
chcon u:object_r:vendor_camera_data_file:s0 "$ROOT" 2>/dev/null || true
for d in telemetry observations control floatdng; do
    [ ! -L "$ROOT/$d" ] || exit 1
    mkdir -p "$ROOT/$d"
    [ -d "$ROOT/$d" ] && [ ! -L "$ROOT/$d" ] || exit 1
    chown 1047:1000 "$ROOT/$d" 2>/dev/null || true
    chmod 750 "$ROOT/$d" 2>/dev/null || true
    chcon u:object_r:vendor_camera_data_file:s0 "$ROOT/$d" 2>/dev/null || true
done
sh "$MODDIR/cleanup-logs.sh" quiet 2>/dev/null || true
LOG=$ROOT/boot-start.log
[ ! -L "$LOG" ] && { [ ! -e "$LOG" ] || [ -f "$LOG" ]; } || exit 1
exec >> "$LOG" 2>&1
printf '%s BOOT_BEGIN default=exp-12-60\n' "$(date -Iseconds)"
allowed() {
    [ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] && [ ! -e "$MODDIR/autostart.off" ] && [ ! -L "$MODDIR/autostart.off" ]
}
attempt=0
while [ "$attempt" -lt 180 ]; do
    if ! allowed; then echo BOOT_CANCELLED_PERSISTENT_OFF; exit 0; fi
    if [ "$(getprop sys.boot_completed)" = 1 ] &&
       [ "$(getprop init.svc.cameraserver)" = running ] &&
       [ "$(getprop init.svc.vendor.camera-provider)" = running ]; then
        sleep 2
        allowed || exit 0
        printf 'BOOT_FORCE_REQUEST framework_complete=1 uptime=%s\n' "$(cut -d ' ' -f 1 /proc/uptime)"
        result=0
        for try in 1 2; do
            result=0
            sh "$MODDIR/runtime-control.sh" boot-fusion || result=$?
            printf 'BOOT_RESULT try=%s exit_code=%s\n' "$try" "$result"
            if [ "$result" = 0 ]; then exit 0; fi
            sleep 4
        done
        exit "$result"
    fi
    sleep 1
    attempt=$((attempt+1))
done
echo BOOT_TIMEOUT_NOT_STARTED
exit 1
