#!/system/bin/sh
set -eu
MODDIR=${1:?module directory required}
ROOT=/data/vendor/camera/x17-camera9
. "$MODDIR/profile-transaction.sh"
LOCKED=0
OWN_TX=0
log() { echo "$(date -Iseconds) $*"; }
failed() { log "FAILED $*"; exit 1; }

finish() {
    status=$?
    trap - EXIT
    trap '' INT TERM
    set +e
    [ "$LOCKED" = 1 ] || exit "$status"
    rollback=0
    if [ "$OWN_TX" = 1 ] && exists "$TX"; then
        restart=no
        if [ -f "$ROOT/.switching-fusion" ] && [ ! -L "$ROOT/.switching-fusion" ]; then
            restart=handoff
        elif [ -e "$TX/quiesce" ]; then
            restart=yes
        fi
        recover_stock "$restart" 9<&- || rollback=1
    fi
    if [ "$status" != 0 ] || [ "$rollback" != 0 ]; then
        # Withdraw current activation marker without permanently locking out autostart across reboots.
        rm -f "$MODDIR/activation.enabled"
    fi
    if [ "$rollback" = 0 ]; then
        rm -f "$ROOT/ksu-monitor.pid"
        retired=$(mktemp -d "$ROOT/.monitor-retired.XXXXXX") &&
            mv "$ROOT/ksu-monitor.lock" "$retired/receipt" && rm -rf "$retired"
    fi
    [ "$rollback" = 0 ] || status=1
    log "STOPPED status=$status"
    exit "$status"
}

publish_ready() {
    (umask 077; printf 'v85 %s %s %s %s %s %s\n' "$boot" "$name" "$(cat "$TX/profile-sha")" "$$" "$1" "$(digest "$TX/rows")" > "$ROOT/runtime-ready.new")
    mv -f "$ROOT/runtime-ready.new" "$ROOT/runtime-ready"
}
enumeration_ready() {
    sh "$MODDIR/bounded-run.sh" 3 "$MODDIR/payload/enumerate" 9<&- > "$ROOT/ksu-enumeration.txt" 2>&1 &&
        enumeration_matches "$ROOT/ksu-enumeration.txt" fusion
}

trap finish EXIT
trap 'exit 0' INT TERM
[ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] || exit 0
[ -f "$MODDIR/activation.enabled" ] && [ ! -L "$MODDIR/activation.enabled" ] || exit 0
[ "$(cat "$ROOT/runtime-mode" 2>/dev/null || echo stock)" = fusion ] || exit 0
! exists "$ROOT/recovery-pending" && ! exists "$TX" || failed 'Verified stock cleanup required before activation'
[ ! -L "$ROOT" ] || failed 'Unsafe runtime directory'
mkdir -p "$ROOT"
chown 0:1000 "$ROOT"
chmod 755 "$ROOT"
for sub in telemetry observations control floatdng; do
    [ ! -L "$ROOT/$sub" ] || failed "Unsafe $sub directory"
    mkdir -p "$ROOT/$sub"
    chown 1047:1000 "$ROOT/$sub"
    chmod 750 "$ROOT/$sub"
done
chcon u:object_r:vendor_camera_data_file:s0 "$ROOT" "$ROOT/telemetry" "$ROOT/observations" "$ROOT/control" "$ROOT/floatdng"
sh "$MODDIR/cleanup-logs.sh" quiet 2>/dev/null || true
exec >> "$ROOT/ksu-service.log" 2>&1
boot=$(cat /proc/sys/kernel/random/boot_id)
open_lock_file "$ROOT/ksu-monitor.guard" || failed 'Unsafe monitor guard'
exec 9< "$ROOT/ksu-monitor.guard"
lock_fd -n 9 || failed 'Monitor guard busy'
# Activation may have been withdrawn while the worker was starting.
[ -f "$MODDIR/activation.enabled" ] && [ ! -L "$MODDIR/activation.enabled" ] || exit 0
[ "$(cat "$ROOT/runtime-mode" 2>/dev/null || echo stock)" = fusion ] || exit 0
! recovery_evidence || failed 'Verified stock cleanup required before activation'
! exists "$ROOT/ksu-monitor.lock" && ! exists "$ROOT/ksu-monitor.pid" || failed 'Stale monitor receipt'
stage=$(mktemp -d "$ROOT/.monitor-prepared.XXXXXX")
chmod 700 "$stage"
printf '%s\n' "$$" > "$stage/pid"
printf '%s\n' "$boot" > "$stage/boot"
sed 's/^.*) //' "/proc/$$/stat" | awk '{print $20}' > "$stage/start"
mv -T "$stage" "$ROOT/ksu-monitor.lock"
LOCKED=1
(umask 077; printf '%s\n' "$$" > "$ROOT/ksu-monitor.pid.new")
mv -fT "$ROOT/ksu-monitor.pid.new" "$ROOT/ksu-monitor.pid"
name=$(cat "$ROOT/runtime-profile")
log "PREPARING profile=$name pid=$$"
# Run these as standalone commands so a failed staging step aborts immediately.
OWN_TX=1
prepare_transaction "$name"
sh "$MODDIR/stock-video-activation.sh" off || log 'OPTIONAL_MANUAL_INITIAL_CLEAR_FAILED'
: > "$TX/quiesce"
sync
previous_service_pid=$(provider_pid)
stop_provider || failed 'Cannot quiesce camera provider'
apply_transaction

original_aux=$(getprop camera.aux.packagelist)
packages=$MODDIR/java-packages.txt
[ "$name" != daily-v84 ] || packages=$MODDIR/profiles/java-packages-v84.txt
: > "$TX/aux-skipped"
: > "$TX/aux-applied"
if applied_aux=$(aux_packages "$original_aux" "$packages" "$TX/aux-skipped" "$TX/aux-applied"); then
    if [ "$applied_aux" != "$original_aux" ]; then
        sh "$MODDIR/aux-property.sh" apply "$applied_aux" || log 'AUX_PROPERTY_APPLY_WARNING'
    fi
else
    log 'AUX_PACKAGE_LIST_WARNING'
fi
if [ ! -e "$ROOT/vendor-aux-property-owned" ] && [ ! -L "$ROOT/vendor-aux-property-owned" ]; then
    orig_vaux=$(getprop vendor.camera.aux.packagelist 2>/dev/null || true)
    vaux_present=0
    if getprop 2>/dev/null | grep -q '^\[vendor\.camera\.aux\.packagelist\]:'; then vaux_present=1; fi
    (umask 077; printf '%s\n%s\n%s\n' "$boot" "$vaux_present" "$orig_vaux" > "$ROOT/vendor-aux-property-owned.new")
    mv -fT "$ROOT/vendor-aux-property-owned.new" "$ROOT/vendor-aux-property-owned"
fi
resetprop -n vendor.camera.aux.packagelist 'com.motioncam.ultra,com.motioncam.pro,com.xiaomi.runin,com.xiaomi.cameratest' || true
sh "$MODDIR/raw-size-property.sh" apply
[ "$(getprop persist.vendor.camera.maxRAWSizes)" = 55 ] || failed 'RAW55 readback failed'
setprop ctl.start "$PROVIDER_SERVICE"
service_ready=0
for attempt in $(seq 1 60); do
    service_pid=$(provider_pid)
    if [ -n "$service_pid" ] && [ "$service_pid" != "$previous_service_pid" ] && profile_provider_mapped "$service_pid"; then service_ready=1; break; fi
    sleep 0.25 2>/dev/null || sleep 1
done
[ "$service_ready" = 1 ] || failed 'New provider did not map the selected library'
camera_ready=0
for attempt in $(seq 1 80); do
    if enumeration_ready && [ "$(provider_pid)" = "$service_pid" ] && profile_provider_mapped "$service_pid"; then
        camera_ready=1
        break
    fi
    sleep 0.25 2>/dev/null || sleep 1
done
[ "$camera_ready" = 1 ] || failed 'CameraService enumeration not ready'
active_transaction || failed 'Active transaction verification failed'
sh "$MODDIR/control-service.sh" "$MODDIR" 9<&-
printf 'v85 %s %s\n' "$boot" "$name" > "$ROOT/ksu-active"
publish_ready "$service_pid"
sh "$MODDIR/stock-video-activation.sh" on || log 'OPTIONAL_MANUAL_ACTIVATION_FAILED'
log "ACTIVE profile=$name provider_pid=$service_pid enumerationReady=true firstFrameVerified=false"
ticks=0
missing=0
restarts=0
last_pid=$service_pid
while [ -f "$MODDIR/activation.enabled" ] && [ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] &&
      [ "$(cat "$ROOT/runtime-mode" 2>/dev/null || echo stock)" = fusion ]; do
    sleep 2
    current_pid=$(provider_pid)
    if [ "$current_pid" != "$last_pid" ]; then
        restarts=$((restarts+1))
        last_pid=$current_pid
        log "PROVIDER_CHANGE count=$restarts pid=$current_pid (no-rollback)"
    fi
    if [ "$(getprop persist.vendor.camera.maxRAWSizes)" != 55 ]; then
        sh "$MODDIR/raw-size-property.sh" apply || true
    fi
    if [ "$current_pid" != "$service_pid" ] || [ ! -e "$ROOT/runtime-ready" ]; then
        rm -f "$ROOT/runtime-ready"
        sh "$MODDIR/stock-video-activation.sh" off || log 'OPTIONAL_MANUAL_WITHDRAW_FAILED'
        if [ -n "$current_pid" ] && profile_provider_mapped "$current_pid" && active_transaction && enumeration_ready &&
           [ "$(provider_pid)" = "$current_pid" ] && profile_provider_mapped "$current_pid"; then
            service_pid=$current_pid
            publish_ready "$service_pid"
            sh "$MODDIR/stock-video-activation.sh" on || log 'OPTIONAL_MANUAL_ACTIVATION_FAILED'
            missing=0
        else
            missing=$((missing+1))
            if [ $((missing % 5)) -eq 1 ]; then
                log "PROVIDER_WAIT missing=$missing pid=$current_pid (no-rollback)"
            fi
        fi
    fi
    ticks=$((ticks+1))
    if [ $((ticks % 5)) = 0 ] || [ -e "$ROOT/control-refresh" ]; then
        active_transaction || failed 'Active mount or runtime file identity changed'
        bpid=$(cat "$ROOT/control-broker.pid" 2>/dev/null || true)
        if [ -e "$ROOT/control-refresh" ] || [ -z "$bpid" ] || ! kill -0 "$bpid" 2>/dev/null; then
            sh "$MODDIR/control-service.sh" "$MODDIR" 9<&- || true
        fi
        rm -f "$ROOT/control-refresh"
    fi
    # Periodically cap log sizes (~every 10 minutes) so logs never accumulate unbounded.
    if [ "$ticks" -ge 300 ]; then
        ticks=0; restarts=0
        sh "$MODDIR/cleanup-logs.sh" quiet 2>/dev/null || true
    fi
done
