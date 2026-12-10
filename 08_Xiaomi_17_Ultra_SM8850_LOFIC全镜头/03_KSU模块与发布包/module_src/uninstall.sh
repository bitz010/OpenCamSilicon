#!/system/bin/sh
# Removal requests camera rollback first; APK removal is separately guarded by installation ownership.
set -u
MODDIR=${0%/*}
ROOT=/data/vendor/camera/x17-camera9
mkdir -p "$ROOT"
exec >> "$ROOT/uninstall.log" 2>&1
printf '%s uninstall begin\n' "$(date -Iseconds)"
touch "$MODDIR/disable"
camera_ok=0
if sh "$MODDIR/runtime-control.sh" stock; then camera_ok=1; fi
[ "$camera_ok" = 1 ] || echo 'UNINSTALL_ROLLBACK_INCOMPLETE: retain /data/vendor/camera/x17-camera9 evidence; inspect libraries and restore stock before using camera'
app_ok=0
if sh "$MODDIR/controller-app.sh" uninstall; then app_ok=1; else echo 'CONTROLLER_UNINSTALL_INCOMPLETE: inspect /data/adb/x17-camera9-controller'; fi
printf '%s uninstall camera_ok=%s app_ok=%s\n' "$(date -Iseconds)" "$camera_ok" "$app_ok"
sh "$MODDIR/metadata-test.sh" disable || echo "test26: metadata flag cleanup not confirmed" >&2
[ "$camera_ok" = 1 ] && [ "$app_ok" = 1 ]
