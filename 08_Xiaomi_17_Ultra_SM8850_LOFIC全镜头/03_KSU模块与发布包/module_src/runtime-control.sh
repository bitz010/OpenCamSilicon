#!/system/bin/sh
# Fixed-path runtime control. Host fixtures do not constitute device acceptance.
set -eu
MODDIR=${0%/*}
ROOT=/data/vendor/camera/x17-camera9
PROC=/proc
. "$MODDIR/profile-transaction.sh"
[ "$(id -u)" = 0 ] || { echo 'Root required' >&2; exit 1; }
if [ "${1:-}" = --in-init-mount ]; then shift; else
    exec nsenter -t 1 -m -- /system/bin/sh "$0" --in-init-mount "$@"
fi
case "$#:${1:-}" in
    1:profiles) cat "$MODDIR/profiles/index"; exit 0 ;;
    2:apply) COMMAND=apply; PROFILE=$2 ;;
    2:force-apply) COMMAND=force-apply; PROFILE=$2 ;;
    1:status|1:stock|1:restore|1:fusion|1:restart|1:force-fusion|1:boot-fusion|1:autostart-on|1:autostart-off)
        COMMAND=$1; PROFILE=exp-12-60 ;;
    *) echo 'Usage: runtime-control.sh profiles | apply <profile> | force-apply <profile> | status | fusion | stock' >&2; exit 2 ;;
esac
case "$COMMAND:$PROFILE" in
    apply:stock|apply:restore|force-apply:stock|force-apply:restore) COMMAND=stock ;;
    apply:*) COMMAND=fusion ;;
    force-apply:*) COMMAND=force-fusion ;;
esac
FORCE=0; BOOT_REQUEST=0; APP_STOP_WARNING=false
case "$COMMAND" in force-fusion) FORCE=1; COMMAND=fusion ;; boot-fusion) FORCE=1; BOOT_REQUEST=1; COMMAND=fusion ;; esac
# All historical restore/restart buttons now mean persistent full restoration.
case "$COMMAND" in restore|restart) COMMAND=stock ;; esac
fail() { echo "$*" >&2; exit 1; }
BOOT=$(cat /proc/sys/kernel/random/boot_id)
valid_boot() { case "$1" in ''|*[!a-f0-9-]*) return 1 ;; esac; }
valid_number() { case "$1" in ''|*[!0-9]*) return 1 ;; esac; }
alive() { valid_number "$1" && [ "$1" -gt 1 ] && kill -0 "$1" 2>/dev/null; }
proc_start() {
    # comm may contain spaces or ')'; field22 is field20 after the last ') '.
    sed 's/^.*) //' "$PROC/$1/stat" 2>/dev/null | awk '{print $20}'
}
daemon_process() {
    [ -r "$PROC/$1/cmdline" ] && tr '\000' '\n' < "$PROC/$1/cmdline" | grep -Fxq "$MODDIR/daemon.sh"
}
requested() { if [ -f "$MODDIR/activation.enabled" ] && [ ! -L "$MODDIR/activation.enabled" ] && [ -f "$ROOT/runtime-mode" ]; then cat "$ROOT/runtime-mode"; else echo stock; fi; }
read_mode() {
    MODE=foreign; ACTIVE_PROFILE=stock
    if secure_tx && active_transaction; then
        MODE=fusion
        ACTIVE_PROFILE=$(cat "$TX/profile")
    elif stock_baseline >/dev/null 2>&1; then
        MODE=stock
    fi
}
inspect_monitor() {
    MONITOR=none; MPID=
    monitor_lock=$ROOT/ksu-monitor.lock
    if exists "$monitor_lock" || exists "$ROOT/ksu-monitor.pid"; then
        MONITOR=unknown
        if exists "$monitor_lock" && { [ -L "$monitor_lock" ] || [ ! -d "$monitor_lock" ]; }; then
            echo "MONITOR_UNSAFE_PATH $monitor_lock" >&2
            return
        fi
        for path in "$ROOT/ksu-monitor.pid" "$monitor_lock/pid" "$monitor_lock/boot" "$monitor_lock/start"; do
            if exists "$path" && { [ -L "$path" ] || [ ! -f "$path" ] || [ ! -r "$path" ]; }; then
                echo "MONITOR_UNSAFE_PATH $path" >&2
                return
            fi
        done
        MPID=$(cat "$monitor_lock/pid" 2>/dev/null || true)
        MBOOT=$(cat "$monitor_lock/boot" 2>/dev/null || true)
        MSTART=$(cat "$monitor_lock/start" 2>/dev/null || true)
        pidfile=$(cat "$ROOT/ksu-monitor.pid" 2>/dev/null || true)
        [ -z "$MBOOT" ] || valid_boot "$MBOOT" || return 0
        [ -z "$MSTART" ] || valid_number "$MSTART" || return 0
        for recorded in "$MPID" "$pidfile"; do
            [ -z "$recorded" ] || { valid_number "$recorded" && [ "$recorded" -gt 1 ]; } || return 0
        done
        [ -z "$MPID" ] || [ -z "$pidfile" ] || [ "$MPID" = "$pidfile" ] || return 0
        MPID=${MPID:-$pidfile}
        if [ -n "$MBOOT" ] && [ "$MBOOT" != "$BOOT" ]; then
            MONITOR=dead
        elif alive "$MPID" && [ "$MBOOT" = "$BOOT" ] && daemon_process "$MPID" &&
             { [ -z "$MSTART" ] || [ "$(proc_start "$MPID")" = "$MSTART" ]; }; then
            MONITOR=live
        elif [ -n "$MPID" ] && [ ! -d "$PROC/$MPID" ]; then
            MONITOR=dead
        elif [ -z "$MPID$MSTART" ] && [ -d "$monitor_lock" ]; then
            # Empty and boot-only legacy receipts require the guard and scan.
            MONITOR=dead
        fi
    fi
    candidates=$(grep -a -l -F "$MODDIR/daemon.sh" "$PROC"/[0-9]*/cmdline 2>/dev/null || true)
    for cmdline in $candidates; do
        [ -r "$cmdline" ] || continue
        candidate=${cmdline%/cmdline}; candidate=${candidate##*/}
        if alive "$candidate" && daemon_process "$candidate"; then
            if [ "$MONITOR" != live ] || [ "$candidate" != "$MPID" ]; then MONITOR=unknown; return; fi
        fi
    done
}
ready_valid() (
    inspect_monitor
    [ "$MONITOR" = live ] && ready_receipt "$MPID"
)
policy_valid() {
    [ ! -L "$MODDIR/autostart.off" ] && [ ! -L "$MODDIR/autostart.off.new" ] || return 1
    [ ! -e "$MODDIR/autostart.off.new" ] || return 1
    [ -e "$MODDIR/autostart.off" ] || return 0
    [ -f "$MODDIR/autostart.off" ] && [ "$(stat -c '%u:%a' "$MODDIR/autostart.off")" = 0:600 ] && [ "$(wc -l < "$MODDIR/autostart.off")" -eq 1 ] && [ "$(cat "$MODDIR/autostart.off")" = disabled-by-user ]
}
write_policy() {
    policy_valid || fail 'Invalid autostart policy; foreign or unsafe state preserved'
    case "$1" in
        on) rm -f "$MODDIR/autostart.off" ;;
        off)
            (umask 077; printf 'disabled-by-user\n' > "$MODDIR/autostart.off.new")
            chmod 600 "$MODDIR/autostart.off.new"
            mv "$MODDIR/autostart.off.new" "$MODDIR/autostart.off"
            ;;
        *) fail 'Invalid boot policy' ;;
    esac
}
close_camera_apps() {
    # Fast path: only force-stop camera packages that currently have a live process, in parallel.
    running=$(ps -A -o ARGS 2>/dev/null || true)
    pids=
    for package in $(cat "$MODDIR/java-packages.txt") com.android.camera com.x17uleica.control; do
        case "$running" in
            *"$package"*)
                sh "$MODDIR/bounded-run.sh" 4 am force-stop "$package" >&2 &
                pids="$pids $!"
                ;;
        esac
    done
    for p in $pids; do
        wait "$p" || APP_STOP_WARNING=true
    done
}
show_status() {
    read_mode
    WANT=$(requested); case "$WANT" in stock|fusion) ;; *) WANT=invalid ;; esac
    BUSY=false
    if exists "$ROOT/runtime-switch.lock"; then
        BUSY=true
    elif exists "$ROOT/runtime-switch.guard"; then
        if ! ( [ -f "$ROOT/runtime-switch.guard" ] && [ ! -L "$ROOT/runtime-switch.guard" ] &&
               lock_fd -n 8 ) 8< "$ROOT/runtime-switch.guard"; then BUSY=true; fi
    fi
    RAW55=false; [ "$(getprop persist.vendor.camera.maxRAWSizes)" != 55 ] || RAW55=true
    RECOVERY=false; if exists "$ROOT/recovery-pending"; then RECOVERY=true; fi
    READY=false; if ready_valid; then READY=true; fi
    AUTO=false; AUTO_VALID=true
    if policy_valid; then [ -e "$MODDIR/autostart.off" ] || AUTO=true; else AUTO_VALID=false; fi
    printf '{"ok":true,"mode":"%s","requestedMode":"%s","busy":%s,"rawSize55":%s,"recoveryPending":%s,"ready":%s,"firstFrameVerified":false,"autoStart":%s,"autoStartValid":%s,"appStopWarning":%s,"profile":"%s","auxApplied":' "$MODE" "$WANT" "$BUSY" "$RAW55" "$RECOVERY" "$READY" "$AUTO" "$AUTO_VALID" "$APP_STOP_WARNING" "$ACTIVE_PROFILE"
    aux_status "$TX/aux-applied"
    printf ',"auxSkipped":'
    aux_status "$TX/aux-skipped"
    printf '}\n'
}
aux_status() {
    if [ "$READY" = true ] && [ -f "$1" ] && [ ! -L "$1" ]; then
        awk 'BEGIN {printf "["} /^[a-zA-Z0-9._]+$/ {printf "%s\"%s\"", sep, $0; sep=","} END {printf "]"}' "$1"
    else
        printf '[]'
    fi
}
[ "$COMMAND" != status ] || { show_status; exit 0; }
valid_boot "$BOOT" || fail 'Invalid boot identity'
# Installation has no OS build-version gate. Runtime validates actual libraries before replacement.
if [ "$COMMAND" = fusion ]; then
    { [ "$(getprop ro.product.device)" = nezha ] || [ "$(getprop ro.product.vendor.device)" = nezha ]; } || fail 'Unsupported device model'
    profile_check "$PROFILE" || exit 1
fi
if [ "$COMMAND" != stock ]; then
    [ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] || fail 'Enable module before fusion/restart; stock recovery remains available'
fi
policy_valid || fail 'Invalid autostart policy; foreign or unsafe state preserved'
[ ! -L "$ROOT" ] || fail 'Unsafe runtime directory'
mkdir -p "$ROOT"
LOCK=$ROOT/runtime-switch.lock
open_lock_file "$ROOT/runtime-switch.guard" || fail 'Unsafe runtime-switch.guard'
exec 8< "$ROOT/runtime-switch.guard"
lock_fd -n 8 || fail 'Runtime switch busy; retry after the current operation'
release_lock() { rm -f "$ROOT/.switching-fusion"; lock_fd -u 8; exec 8<&-; }
trap release_lock EXIT
trap 'exit 1' INT TERM
# Pre-v85 guards were directories. Preserve unfamiliar entries and never race
# an older live controller after upgrading the on-disk scripts.
if exists "$LOCK"; then
    [ -d "$LOCK" ] && [ ! -L "$LOCK" ] || fail "Unsafe legacy switch lock: $LOCK"
    for entry in "$LOCK"/* "$LOCK"/.[!.]* "$LOCK"/..?*; do
        exists "$entry" || continue
        case "${entry##*/}" in
            owner) [ -f "$entry" ] && [ ! -L "$entry" ] || fail "Unsafe legacy lock owner: $entry" ;;
            *) fail "Unknown legacy lock entry: $entry" ;;
        esac
    done
    candidates=$(grep -a -l -F "$MODDIR/runtime-control.sh" "$PROC"/[0-9]*/cmdline 2>/dev/null || true)
    for cmdline in $candidates; do
        candidate=${cmdline%/cmdline}; candidate=${candidate##*/}
        if [ "$candidate" != "$$" ] && alive "$candidate" &&
           tr '\000' '\n' < "$cmdline" 2>/dev/null | grep -Fxq "$MODDIR/runtime-control.sh"; then
            fail "Legacy switch may still be active: $LOCK"
        fi
    done
    if [ -f "$LOCK/owner" ]; then
        read -r lock_boot lock_pid lock_start extra < "$LOCK/owner" || true
        if [ "${lock_boot:-}" = "$BOOT" ] && alive "${lock_pid:-}" &&
           { [ -z "${lock_start:-}" ] || [ "$(proc_start "$lock_pid")" = "$lock_start" ]; }; then
            fail "Legacy switch owner still active: $LOCK"
        fi
        rm "$LOCK/owner"
    fi
    rmdir "$LOCK"
fi
write_mode() {
    [ ! -L "$ROOT/runtime-mode" ] && [ ! -L "$ROOT/runtime-mode.new" ] || fail 'Symlinked runtime state refused'
    printf '%s\n' "$1" > "$ROOT/runtime-mode.new"
    chmod 600 "$ROOT/runtime-mode.new"
    chcon u:object_r:vendor_camera_data_file:s0 "$ROOT/runtime-mode.new"
    mv -f "$ROOT/runtime-mode.new" "$ROOT/runtime-mode"
}
cleanup_monitor_receipt() (
    lock=$ROOT/ksu-monitor.lock
    if exists "$lock"; then
        [ -d "$lock" ] && [ ! -L "$lock" ] || exit 1
        for entry in "$lock"/* "$lock"/.[!.]* "$lock"/..?*; do
            exists "$entry" || continue
            case "${entry##*/}" in
                pid|boot|start) [ -f "$entry" ] && [ ! -L "$entry" ] || exit 1 ;;
                *) echo "RECOVERY_PENDING_PATH $entry (unknown monitor entry)" >&2; exit 1 ;;
            esac
        done
        # Rename the complete receipt away so interruption leaves no half lock.
        retired=$(mktemp -d "$ROOT/.monitor-retired.XXXXXX") || exit 1
        mv "$lock" "$retired/receipt" && rm -rf "$retired" || exit 1
    fi
    if exists "$ROOT/ksu-monitor.pid"; then
        [ -f "$ROOT/ksu-monitor.pid" ] && [ ! -L "$ROOT/ksu-monitor.pid" ] &&
            rm "$ROOT/ksu-monitor.pid" || exit 1
    fi
)
wait_stock() {
    open_lock_file "$ROOT/ksu-monitor.guard" || fail 'Unsafe ksu-monitor.guard'
    exec 9< "$ROOT/ksu-monitor.guard"
    attempt=0
    while [ "$attempt" -lt 300 ]; do
        if lock_fd -n 9; then
            inspect_monitor
            case "$MONITOR" in
                none|dead)
                    if ! cleanup_monitor_receipt; then
                        mark_recovery_pending || true
                        fail "Monitor receipt cleanup failed: $ROOT/ksu-monitor.lock"
                    fi
                    return 0 ;;
                unknown) fail "Monitor ownership unknown: $ROOT/ksu-monitor.lock" ;;
            esac
            lock_fd -u 9
        fi
        sleep 0.25 2>/dev/null || sleep 1; attempt=$((attempt+1))
    done
    fail "Stock restoration wait timed out: $ROOT/ksu-monitor.guard"
}
deactivate() {
    [ ! -L "$MODDIR/activation.enabled" ] || fail 'Symlinked activation state refused'
    rm -f "$MODDIR/activation.enabled"
    write_mode stock
}
persist_off() {
    write_policy off
    deactivate
}
stop_fusion() {
    deactivate
    inspect_monitor
    monitor_was=$MONITOR
    case "$MONITOR" in
        live) kill -TERM "$MPID" 2>/dev/null || : ;;
    esac
    wait_stock
    need_restart=$1
    if recovery_evidence || [ "$monitor_was" = dead ]; then
        need_restart=yes
    elif [ "$monitor_was" = live ]; then
        need_restart=no
    fi
    if [ "$need_restart" = yes ]; then
        if ! recover_stock yes >&2; then fail 'Stock recovery incomplete; see RECOVERY_PENDING diagnostics'; fi
    else
        stock_baseline >&2 || fail 'Stock baseline verification failed'
    fi
    lock_fd -u 9
    exec 9<&-
}
start_fusion() {
    ! exists "$ROOT/recovery-pending" || fail 'Recovery pending; complete verified stock cleanup first'
    [ ! -L "$MODDIR/activation.enabled" ] || fail 'Symlinked activation state refused'
    (umask 077; printf '%s\n' "$PROFILE" > "$ROOT/runtime-profile.new")
    mv -f "$ROOT/runtime-profile.new" "$ROOT/runtime-profile"
    (umask 077; printf 'explicit-user-enable\n' > "$MODDIR/activation.enabled")
    write_mode fusion
    if sh "$MODDIR/action.sh" --start-worker 8<&- >> "$ROOT/runtime-action.log" 2>&1; then
        read_mode
        if ready_valid; then return 0; fi
    fi
    # Surface the real startup error to KSU/WebUI instead of hiding it in a root-only log.
    for name in runtime-action.log ksu-service.log; do
        if [ -f "$ROOT/$name" ] && [ ! -L "$ROOT/$name" ]; then
            printf '\n%s (startup failure tail):\n' "$name" >&2
            tail -n 20 "$ROOT/$name" | head -c 8192 >&2
        fi
    done
    if [ "$BOOT_REQUEST" = 1 ]; then
        deactivate
    else
        persist_off
    fi
    rm -f "$ROOT/.switching-fusion"
    stop_fusion yes
    fail "Activation failed for $PROFILE; inspect ksu-service.log"
}
# Recheck under the transaction lock: an OFF request during boot wait wins.
policy_valid || fail 'Boot policy changed to unsafe state'
if [ "$BOOT_REQUEST" = 1 ] && [ -e "$MODDIR/autostart.off" ]; then fail 'Autostart disabled; boot request cancelled'; fi
case "$COMMAND" in
    autostart-on) write_policy on; release_lock; trap - EXIT; show_status; exit 0 ;;
    autostart-off) write_policy off; release_lock; trap - EXIT; show_status; exit 0 ;;
esac
WANT=$(requested)
case "$COMMAND" in
    stock)
        persist_off
        close_camera_apps
        stop_fusion yes
        sh "$MODDIR/metadata-test.sh" disable >&2 || echo "test26: diagnostic marker cleanup warning; stock bytes already verified" >&2
        ;;
    fusion)
        WANT=$(requested)
        if [ "$FORCE" != 1 ] && [ "$WANT" = fusion ] &&
           [ "$(cat "$ROOT/runtime-profile" 2>/dev/null || true)" = "$PROFILE" ] && ready_valid; then
            write_policy on
        else
            if [ "$FORCE" = 0 ]; then
                sh "$MODDIR/camera-idle-check.sh" || fail 'Camera preflight failed; close the active camera session before switching'
            fi
            preflight_profile "$PROFILE" || fail "Target profile failed preflight: $PROFILE"
            persist_off
            if [ "$BOOT_REQUEST" != 1 ]; then close_camera_apps; fi
            # Skip intermediate stock provider boot/enumeration when switching Fusion -> Fusion.
            (umask 077; : > "$ROOT/.switching-fusion")
            stop_fusion no
            rm -f "$ROOT/.switching-fusion"
            write_policy on
            start_fusion
        fi
        sh "$MODDIR/stock-video-activation.sh" on >&2 || echo 'Optional manual exposure hook unavailable; native fusion remains ready' >&2
        ;;
esac
release_lock
trap - EXIT
show_status
