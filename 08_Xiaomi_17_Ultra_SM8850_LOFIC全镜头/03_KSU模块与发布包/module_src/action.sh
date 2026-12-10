#!/system/bin/sh
set -eu
MODDIR=${0%/*}
ROOT=/data/vendor/camera/x17-camera9
PROC=/proc
. "$MODDIR/profile-transaction.sh"
# Deadline only; readiness still returns immediately. Observed startup can exceed40s.
ACTION_BUDGET=120
ENUM_BUDGET=3
# A click on KSU Execute is explicit user intent. Boot still uses service.sh's OFF gates.
# The runtime controller owns binary-compatibility/idle checks, activation and rollback; its private
# startup entry avoids public Action -> runtime -> public Action recursion.
case "$#:${1:-}" in
    0:)
        exec sh "$MODDIR/runtime-control.sh" force-fusion
        ;;
    1:--start-worker) worker=0 ;;
    1:--bounded-worker) worker=1 ;;
    *) echo 'ACTION_INVALID_ARGUMENT Unsupported argument.' >&2; exit 2 ;;
esac
# Private workers cannot change intent; both gates remain mandatory.
if [ ! -f "$MODDIR/activation.enabled" ] || [ -L "$MODDIR/activation.enabled" ]; then
    echo 'ACTION_NOT_ENABLED Module remains off. Use WebUI to explicitly enable it.'
    exit 1
fi
if [ -e "$MODDIR/disable" ] || [ -e "$MODDIR/remove" ]; then
    echo 'ACTION_DISABLED Module remains off. Use WebUI to explicitly enable it.'
    exit 1
fi
if [ "$(cat "$ROOT/runtime-mode" 2>/dev/null || echo stock)" != fusion ]; then
    echo 'ACTION_STOCK_SELECTED Module remains off. Use WebUI to explicitly enable fusion.'
    exit 1
fi
[ -f "$MODDIR/bounded-run.sh" ] || { echo 'ACTION_NOT_READY Missing bounded-run.sh; repair the module package.' >&2; exit 1; }
boot=$(cat /proc/sys/kernel/random/boot_id)
mkdir -p "$ROOT"
log() { printf '%s %s\n' "$(date -Iseconds)" "$*" | tee -a "$ROOT/ksu-action.log"; }
failure_details() {
    log 'ACTION_NOT_READY Startup was not verified. Inspect ksu-service.log and ksu-action-service.log; use WebUI close-and-restore if needed. Restoration is not confirmed by this failure.'
    for name in ksu-enumeration.txt ksu-action-enumeration.txt ksu-service.log ksu-action-service.log; do
        if [ -f "$ROOT/$name" ]; then
            printf '\n--- %s (last 20 lines) ---\n' "$name"
            tail -n 20 "$ROOT/$name" || :
        fi
    done
    log 'ACTION_DIAGNOSTICS Read diagnostics in WebUI separately; Action does not launch diagnostic subprocesses.'
}
if [ "$worker" -eq 0 ]; then
    log "ACTION_REQUEST module=$MODDIR boot=$boot"
    if sh "$MODDIR/bounded-run.sh" "$ACTION_BUDGET" sh "$0" --bounded-worker; then
        exit 0
    else
        status=$?
        log "ACTION_WORKER_FAILED status=$status"
        failure_details
        exit "$status"
    fi
fi
monitor_running() {
    monitor=$(cat "$ROOT/ksu-monitor.lock/pid" 2>/dev/null) || return 1
    case "$monitor" in *[!0-9]*|'') return 1 ;; esac
    [ "$monitor" -gt 1 ] && kill -0 "$monitor" 2>/dev/null || return 1
    [ "$(cat "$ROOT/ksu-monitor.lock/pid" 2>/dev/null)" = "$monitor" ] || return 1
    [ "$(cat "$ROOT/ksu-monitor.lock/boot" 2>/dev/null)" = "$boot" ] || return 1
    [ -r "$PROC/$monitor/cmdline" ] && tr '\000' '\n' < "$PROC/$monitor/cmdline" | grep -Fxq "$MODDIR/daemon.sh"
}
ready_valid() {
    monitor_running && ready_receipt "$monitor"
}
if exists "$ROOT/recovery-pending"; then
    log 'ACTION_RECOVERY_PENDING Inspect recovery records; explicit verified stock recovery is required before enabling.'
    exit 1
fi
if monitor_running; then
    log "ACTION_ALREADY_RUNNING pid=$monitor"
else
    if [ -e "$ROOT/ksu-active" ] || [ -e "$ROOT/ksu-monitor.pid" ] || [ -e "$ROOT/ksu-monitor.lock" ]; then
        log 'ACTION_REFUSED_STALE_BINDINGS Inspect ownership and recovery records before retrying; no takeover attempted.'
        exit 1
    fi
    [ -f "$MODDIR/service.sh" ] || { log 'ACTION_MISSING_SERVICE Repair the module package.'; exit 1; }
    nohup /system/bin/sh "$MODDIR/service.sh" --start-worker < /dev/null >> "$ROOT/ksu-action-service.log" 2>&1 &
    log "ACTION_STARTED pid=$!"
fi
# One enclosing deadline covers startup, every probe and all retry sleeps.
while :; do
    [ -f "$MODDIR/activation.enabled" ] && [ ! -L "$MODDIR/activation.enabled" ] || exit 1
    [ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] || exit 1
    [ "$(cat "$ROOT/runtime-mode" 2>/dev/null || echo stock)" = fusion ] || exit 1
    ! exists "$ROOT/recovery-pending" || exit 1
    if ready_valid; then
        [ "$(getprop persist.vendor.camera.maxRAWSizes)" = 55 ] || {
            log 'ACTION_RAW_SIZE_FAILED persist.vendor.camera.maxRAWSizes is not 55; startup not accepted.'
            exit 1
        }
        # daemon.sh already verified enumeration_ready before publishing runtime-ready; confirm receipt directly.
        if ready_valid && [ -f "$MODDIR/activation.enabled" ] && [ ! -L "$MODDIR/activation.enabled" ] &&
           [ "$(cat "$ROOT/runtime-mode" 2>/dev/null || echo stock)" = fusion ] &&
           [ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] &&
           [ "$(getprop persist.vendor.camera.maxRAWSizes)" = 55 ]; then
            log "ACTION_READY pid=$monitor enumerationReady=true firstFrameVerified=false persist.vendor.camera.maxRAWSizes=55"
            exit 0
        fi
    fi
    sleep 0.25 2>/dev/null || sleep 1
done
