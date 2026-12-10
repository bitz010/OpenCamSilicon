#!/system/bin/sh
# Called after APK installation/open; never starts a camera session or switches modes.
set -eu
MODDIR=${0%/*}
[ -f "$MODDIR/activation.enabled" ] && [ ! -L "$MODDIR/activation.enabled" ] || exit 0
[ "$(cat /data/vendor/camera/x17-camera9/runtime-mode 2>/dev/null || echo stock)" = fusion ] || exit 0
ROOT=/data/vendor/camera/x17-camera9
[ "$(id -u)" = 0 ] || exit 1
[ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] || exit 0
[ "$(cat "$ROOT/runtime-mode" 2>/dev/null || echo stock)" = fusion ] || exit 0
[ ! -e "$ROOT/recovery-pending" ] || exit 0
boot=$(cat /proc/sys/kernel/random/boot_id)
pid=$(cat "$ROOT/ksu-monitor.pid" 2>/dev/null || true)
case "$pid" in ''|*[!0-9]*) exit 0;; esac
[ "$pid" -gt 1 ] && kill -0 "$pid" 2>/dev/null || exit 0
[ "$(cat "$ROOT/ksu-monitor.lock/boot" 2>/dev/null)" = "$boot" ] || exit 0
case "$(tr '\000' ' ' < "/proc/$pid/cmdline" 2>/dev/null)" in *"$MODDIR/daemon.sh"*) ;; *) exit 0;; esac
[ -f "$ROOT/runtime-ready" ] || exit 0
(umask 077; printf '%s\n' "$boot" > "$ROOT/control-refresh.new")
mv -f "$ROOT/control-refresh.new" "$ROOT/control-refresh"
