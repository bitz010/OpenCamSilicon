#!/system/bin/sh
set -eu
MODDIR=${0%/*}
ROOT=/data/vendor/camera/x17-camera9
[ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] || exit 0
case "$#:${1:-}" in
    0:)
        # Boot and Action worker are distinct; boot must not recursively acquire runtime lock.
        sh "$MODDIR/controller-boot.sh" </dev/null >/dev/null 2>&1 &
        [ ! -e "$MODDIR/autostart.off" ] && [ ! -L "$MODDIR/autostart.off" ] || exit 0
        exec sh "$MODDIR/boot-start.sh"
        ;;
    1:--start-worker)
        [ -f "$MODDIR/activation.enabled" ] && [ ! -L "$MODDIR/activation.enabled" ] || exit 0
        [ "$(cat "$ROOT/runtime-mode" 2>/dev/null || echo stock)" = fusion ] || exit 0
        sh "$MODDIR/metadata-test.sh" disable || echo "test26: metadata disable not confirmed; startup continues without logging-off guarantee" >&2
        exec nsenter -t 1 -m -- /system/bin/sh "$MODDIR/daemon.sh" "$MODDIR"
        ;;
    *) echo 'Invalid service entry' >&2; exit 2 ;;
esac
