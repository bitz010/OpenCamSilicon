#!/system/bin/sh
# APK lifecycle is independent of the camera monitor; package-manager failure must not kill capture.
set -eu
umask 077
MODDIR=${0%/*}
enabled() {
    # App installation is automatic while the KSU module is enabled, even when
    # camera fusion is OFF. Never create activation.enabled or change camera mode.
    [ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ]
}
enabled || exit 0
ROOT=/data/adb/x17-camera9-controller
mkdir -p "$ROOT"
chmod 700 "$ROOT"
exec >> "$ROOT/boot-install.log" 2>&1
printf '%s controller boot begin\n' "$(date -Iseconds)"
[ "$(id -u)" = 0 ] || exit 1
attempt=0
while [ "$(getprop sys.boot_completed)" != 1 ]; do
    enabled || exit 0
    attempt=$((attempt+1)); [ "$attempt" -lt 90 ] || { echo 'BOOT_WAIT_TIMEOUT'; exit 1; }
    sleep 2
done
for attempt in 1 2 3; do
    enabled || exit 0
    if sh "$MODDIR/controller-app.sh" install; then
        printf '%s controller ready\n' "$(date -Iseconds)"
        exit 0
    fi
    echo "CONTROLLER_INSTALL_FAILED attempt=$attempt; automatic retry at next boot or when opening controller"
    [ "$attempt" = 3 ] || sleep 5
done
exit 1
