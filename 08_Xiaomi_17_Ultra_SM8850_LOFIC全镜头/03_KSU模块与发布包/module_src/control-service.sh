#!/system/bin/sh
# Fixed module broker API. A successful stop includes an orphan scan.
set -eu
umask 077
ROOT=/data/vendor/camera/x17-camera9
PROC=/proc
PACKAGES=/data/system/packages.list
MODDIR=${0%/*}
[ "$#" -ge 1 ] && [ "$#" -le 2 ] && [ "$1" = "$MODDIR" ] || { echo 'CONTROL_INVALID_ARGUMENT' >&2; exit 2; }
COMMAND=${2:-start}
case "$COMMAND" in start|stop) ;; *) echo 'CONTROL_INVALID_COMMAND' >&2; exit 2 ;; esac
fail() { echo "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail 'CONTROL_ROOT_REQUIRED'
[ ! -L "$MODDIR" ] && [ ! -L "$MODDIR/payload" ] || fail 'CONTROL_UNSAFE_MODULE'
BROKER=$MODDIR/payload/x17ctl
CONTROL=$ROOT/control
pidfile=$ROOT/control-broker.pid
ownerfile=$ROOT/control-broker.owner
ARCHIVES=$ROOT/control-broker.archive
BOOT=$(cat /proc/sys/kernel/random/boot_id) || fail 'CONTROL_BOOT_UNAVAILABLE'
valid_boot() {
    [ "${#1}" -eq 36 ] || return 1
    case "$1" in *[!a-f0-9-]*) return 1 ;; esac
    case "$1" in ????????-????-????-????-????????????) return 0 ;; *) return 1 ;; esac
}
valid_pid() {
    case "$1" in ''|0*|*[!0-9]*) return 1 ;; esac
    [ "${#1}" -le 10 ] && [ "$1" -gt 1 ] && [ "$1" -le 2147483647 ]
}
valid_start() { case "$1" in ''|0*|*[!0-9]*) return 1 ;; esac; [ "${#1}" -le 19 ]; }
valid_uid() { case "$1" in ''|0*|*[!0-9]*) return 1 ;; esac; [ "${#1}" -le 10 ] && [ "$1" -le 2147483647 ]; }
valid_boot "$BOOT" || fail 'CONTROL_INVALID_BOOT'
[ -d "$PROC" ] && [ -r "$PROC" ] || fail 'CONTROL_PROC_UNAVAILABLE'
[ ! -L "$ROOT" ] || fail 'CONTROL_UNSAFE_ROOT'
if [ -e "$ROOT" ]; then
    [ -d "$ROOT" ] && [ "$(stat -c %u "$ROOT")" = 0 ] || fail 'CONTROL_UNSAFE_ROOT'
fi
# State and starttime are read together; comm may contain spaces or ')'.
proc_fields() {
    valid_pid "$1" && [ ! -L "$PROC/$1" ] && [ ! -L "$PROC/$1/stat" ] || return 1
    sed 's/^.*) //' "$PROC/$1/stat" 2>/dev/null |
        awk 'NF>=20 && $20 ~ /^[0-9]+$/ {print $1, $20}'
}
proc_start() { proc_fields "$1" | awk '{print $2}'; }
live() {
    fields=$(proc_fields "$1") || return 2
    if [ -z "$fields" ]; then [ ! -d "$PROC/$1" ] && return 1; return 2; fi
    case "$fields" in Z\ *|X\ *) return 1 ;; esac
    kill -0 "$1" 2>/dev/null || return 2
}
# Strict argv: native executable, serve, numeric UID, and no fourth argument.
# The scan also recognizes malformed serve argv as owned, so it cannot hide it.
broker_kind() {
    [ ! -L "$PROC/$1/cmdline" ] && [ -r "$PROC/$1/cmdline" ] || return 1
    tr '\000' '\n' < "$PROC/$1/cmdline" | LC_ALL=C awk -v binary="$BROKER" '
        NR==1 {exe=$0} NR==2 {op=$0} NR==3 {uid=$0}
        END {
            if (exe==binary && op=="serve") {
                if (NR==3 && uid ~ /^[1-9][0-9]*$/ && length(uid)<=10 && uid<=2147483647) print uid;
                else print "own-invalid"
            } else print "other"
        }'
}
scan_others() {
    allowed=$1
    # Single-pass grep across /proc/*/cmdline (replaces 1,000+ per-PID forks, ~400x faster).
    matches=$(grep -a -l -F "$BROKER" "$PROC"/[0-9]*/cmdline 2>/dev/null || true)
    for cmdline in $matches; do
        [ -e "$cmdline" ] || continue
        candidate=${cmdline%/cmdline}; candidate=${candidate##*/}
        [ "$candidate" != 1 ] || continue
        valid_pid "$candidate" || fail 'CONTROL_SCAN_INVALID_PID'
        if live "$candidate"; then :; else
            scan_status=$?
            [ "$scan_status" = 1 ] && continue
            [ ! -d "$PROC/$candidate" ] && continue
            fail 'CONTROL_SCAN_IDENTITY_UNAVAILABLE'
        fi
        before=$(proc_start "$candidate")
        kind=$(broker_kind "$candidate") || {
            [ ! -d "$PROC/$candidate" ] && continue
            fail 'CONTROL_SCAN_CMDLINE_UNAVAILABLE'
        }
        after=$(proc_start "$candidate")
        [ -n "$after" ] || { [ ! -d "$PROC/$candidate" ] && continue; fail 'CONTROL_SCAN_IDENTITY_UNAVAILABLE'; }
        [ "$before" = "$after" ] || fail 'CONTROL_SCAN_PROCESS_CHANGED'
        case "$kind" in
            other) : ;;
            *) [ "$candidate" = "$allowed" ] || fail "CONTROL_UNRECORDED_BROKER pid=$candidate" ;;
        esac
    done
}
safe_state_file() {
    [ ! -L "$1" ] && [ -f "$1" ] && [ -r "$1" ] && [ "$(stat -c %u "$1")" = 0 ]
}
# Read only; no malformed/foreign state is overwritten or sourced.
load_receipts() {
    FORMAT=none; PID=; START=; OWNER_BOOT=; PID_TEXT=; OWNER_TEXT=
    [ ! -L "$pidfile" ] && [ ! -L "$ownerfile" ] || fail 'CONTROL_SYMLINK_RECEIPT'
    if [ -e "$pidfile" ]; then
        safe_state_file "$pidfile" && [ "$(wc -l < "$pidfile")" = 1 ] && [ "$(wc -c < "$pidfile")" -le 12 ] || fail 'CONTROL_INVALID_PID_RECEIPT'
        PID_TEXT=$(cat "$pidfile")
        valid_pid "$PID_TEXT" || fail 'CONTROL_INVALID_PID_RECEIPT'
        PID=$PID_TEXT; FORMAT=legacy
    fi
    if [ -e "$ownerfile" ]; then
        safe_state_file "$ownerfile" && [ "$(stat -c %a "$ownerfile")" = 600 ] && [ "$(wc -l < "$ownerfile")" = 1 ] && [ "$(wc -c < "$ownerfile")" -le 100 ] || fail 'CONTROL_INVALID_OWNER_RECEIPT'
        OWNER_TEXT=$(cat "$ownerfile")
        read -r version OWNER_BOOT owner_pid START extra < "$ownerfile" || fail 'CONTROL_INVALID_OWNER_RECEIPT'
        [ "$version" = v2 ] && [ -z "$extra" ] && valid_boot "$OWNER_BOOT" && valid_pid "$owner_pid" && valid_start "$START" || fail 'CONTROL_INVALID_OWNER_RECEIPT'
        [ "$OWNER_TEXT" = "v2 $OWNER_BOOT $owner_pid $START" ] || fail 'CONTROL_INVALID_OWNER_RECEIPT'
        [ -z "$PID" ] || [ "$owner_pid" = "$PID" ] || fail 'CONTROL_OWNER_PID_MISMATCH'
        PID=$owner_pid; FORMAT=v2
        if [ "$OWNER_BOOT" = "$BOOT" ]; then
            [ -n "$PID_TEXT" ] && [ "$(stat -c %a "$pidfile")" = 600 ] || fail 'CONTROL_CURRENT_OWNER_PID_MISSING_OR_UNSAFE'
        fi
    fi
}
unchanged_receipts() {
    if [ -n "$PID_TEXT" ]; then
        safe_state_file "$pidfile" && [ "$(cat "$pidfile")" = "$PID_TEXT" ] || fail 'CONTROL_PID_RECEIPT_CHANGED'
    else [ ! -e "$pidfile" ] && [ ! -L "$pidfile" ] || fail 'CONTROL_PID_RECEIPT_CHANGED'; fi
    if [ -n "$OWNER_TEXT" ]; then
        safe_state_file "$ownerfile" && [ "$(stat -c %a "$ownerfile")" = 600 ] && [ "$(cat "$ownerfile")" = "$OWNER_TEXT" ] || fail 'CONTROL_OWNER_RECEIPT_CHANGED'
    else [ ! -e "$ownerfile" ] && [ ! -L "$ownerfile" ] || fail 'CONTROL_OWNER_RECEIPT_CHANGED'; fi
}
archive_receipts() {
    reason=$1
    scan_others ''
    unchanged_receipts
    [ ! -L "$ARCHIVES" ] || fail 'CONTROL_UNSAFE_ARCHIVE'
    if [ ! -e "$ARCHIVES" ]; then mkdir "$ARCHIVES" || fail 'CONTROL_ARCHIVE_CREATE_FAILED'; fi
    [ -d "$ARCHIVES" ] && [ "$(stat -c '%u:%a' "$ARCHIVES")" = 0:700 ] || fail 'CONTROL_UNSAFE_ARCHIVE'
    archive=$(mktemp -d "$ARCHIVES/$reason.XXXXXX") || fail 'CONTROL_ARCHIVE_CREATE_FAILED'
    printf '%s\n' "$reason" > "$archive/reason" || fail 'CONTROL_ARCHIVE_WRITE_FAILED'
    if [ -n "$OWNER_TEXT" ]; then mv "$ownerfile" "$archive/owner" || fail 'CONTROL_ARCHIVE_OWNER_FAILED'; fi
    if [ -n "$PID_TEXT" ]; then mv "$pidfile" "$archive/pid" || fail 'CONTROL_ARCHIVE_PID_FAILED'; fi
    [ ! -e "$pidfile" ] && [ ! -L "$pidfile" ] && [ ! -e "$ownerfile" ] && [ ! -L "$ownerfile" ] || fail 'CONTROL_ARCHIVE_INCOMPLETE'
    echo "CONTROL_BROKER_ARCHIVED reason=$reason"
    FORMAT=none; PID=; START=; PID_TEXT=; OWNER_TEXT=
    EMPTY_VERIFIED=true
}
verify_owned() {
    live "$PID" || return 1
    [ "$(proc_start "$PID")" = "$START" ] || return 1
    KIND=$(broker_kind "$PID") || return 1
    valid_uid "$KIND" || return 1
    [ "$(proc_start "$PID")" = "$START" ]
}
stop_owned() {
    # Verify/signal only this owner; archive_receipts scans once after it exits.
    verify_owned || fail 'CONTROL_OWNER_PROCESS_CHANGED'
    unchanged_receipts
    verify_owned || fail 'CONTROL_OWNER_PROCESS_CHANGED'
    kill -TERM "$PID" || fail 'CONTROL_BROKER_SIGNAL_FAILED'
    for attempt in 1 2 3 4 5; do
        if live "$PID"; then
            [ "$(proc_start "$PID")" = "$START" ] || fail 'CONTROL_STOP_PID_REUSED'
            sleep 1
        else
            stop_status=$?
            [ "$stop_status" = 1 ] || fail 'CONTROL_STOP_IDENTITY_UNAVAILABLE'
            archive_receipts "stopped-$FORMAT"
            echo 'CONTROL_BROKER_STOPPED'
            return 0
        fi
    done
    if live "$PID"; then
        fail 'CONTROL_BROKER_STOP_TIMEOUT'
    else
        stop_status=$?
        [ "$stop_status" = 1 ] || fail 'CONTROL_STOP_IDENTITY_UNAVAILABLE'
    fi
    archive_receipts "stopped-$FORMAT"
    echo 'CONTROL_BROKER_STOPPED'
}
EMPTY_VERIFIED=false
load_receipts
OWN_LIVE=false
case "$FORMAT" in
    v2)
        if [ "$OWNER_BOOT" != "$BOOT" ]; then
            # A prior-boot PID can refer to any current process. Never signal it.
            archive_receipts prior-boot
        elif live "$PID"; then
            verify_owned || fail 'CONTROL_CURRENT_OWNER_MISMATCH'
            OWN_LIVE=true
        else
            state_status=$?
            [ "$state_status" = 1 ] || fail 'CONTROL_CURRENT_OWNER_UNAVAILABLE'
            archive_receipts current-boot-dead
        fi ;;
    legacy)
        if live "$PID"; then
            START=$(proc_start "$PID")
            valid_start "$START" || fail 'CONTROL_LEGACY_IDENTITY_UNAVAILABLE'
            KIND=$(broker_kind "$PID") || fail 'CONTROL_LEGACY_CMDLINE_UNAVAILABLE'
            if valid_uid "$KIND"; then
                verify_owned || fail 'CONTROL_LEGACY_PROCESS_CHANGED'
                OWN_LIVE=true
            else archive_receipts unmatched-legacy; fi
        else
            state_status=$?
            [ "$state_status" = 1 ] || fail 'CONTROL_LEGACY_IDENTITY_UNAVAILABLE'
            archive_receipts unmatched-legacy
        fi ;;
    none) : ;;
esac
stop_floatd() {
    fpidfile=$ROOT/floatdng-broker.pid
    if [ -f "$fpidfile" ] && [ ! -L "$fpidfile" ]; then
        fpid=$(cat "$fpidfile" 2>/dev/null || true)
        if valid_pid "$fpid"; then
            kill -TERM "$fpid" 2>/dev/null || true
        fi
        rm -f "$fpidfile" 2>/dev/null || true
    fi
}
ensure_floatd() {
    fbin=$MODDIR/payload/x17floatd
    fscript=$MODDIR/float-dng.sh
    fpidfile=$ROOT/floatdng-broker.pid
    [ -f "$fbin" ] && [ -x "$fbin" ] && [ -f "$fscript" ] || return 0
    if [ -f "$fpidfile" ] && [ ! -L "$fpidfile" ]; then
        fpid=$(cat "$fpidfile" 2>/dev/null || true)
        if valid_pid "$fpid" && kill -0 "$fpid" 2>/dev/null; then
            fcmd=$(tr '\000' ' ' < "$PROC/$fpid/cmdline" 2>/dev/null || true)
            case "$fcmd" in *x17floatd\ "$1"\ *) return 0 ;; esac
            kill -TERM "$fpid" 2>/dev/null || true
        fi
        rm -f "$fpidfile" 2>/dev/null || true
    fi
    nohup "$fbin" "$1" "$fscript" >/dev/null 2>&1 < /dev/null &
    printf '%s\n' "$!" > "$fpidfile"
    chmod 600 "$fpidfile" 2>/dev/null || true
}
if [ "$COMMAND" = stop ]; then
    stop_floatd
    if [ "$OWN_LIVE" = true ]; then
        stop_owned
    else
        # Archival already proved no orphan; do not repeat that full scan.
        [ "$EMPTY_VERIFIED" = true ] || scan_others ''
        echo 'CONTROL_BROKER_STOPPED'
    fi
    exit 0
fi
# Fixed, bounded package-manager query. A missing fallback is not a camera error.
uid=
if [ ! -L "$MODDIR/bounded-run.sh" ] && [ -f "$MODDIR/bounded-run.sh" ]; then
    if listing=$(sh "$MODDIR/bounded-run.sh" 5 cmd package list packages -U com.x17uleica.control 2>/dev/null); then
        uid=$(printf '%s\n' "$listing" | sed -n 's/^package:com\.x17uleica\.control uid:\([0-9][0-9]*\)$/\1/p')
    fi
fi
if ! valid_uid "$uid"; then
    uid=
    if [ ! -L "$PACKAGES" ] && [ -f "$PACKAGES" ] && [ -r "$PACKAGES" ]; then
        while read -r package candidate rest; do
            if [ "$package" = com.x17uleica.control ] && valid_uid "$candidate"; then uid=$candidate; break; fi
        done < "$PACKAGES"
    fi
fi
valid_uid "$uid" || { echo 'CONTROL_APP_NOT_INSTALLED WebUI remains available'; exit 0; }
if [ "$OWN_LIVE" = true ]; then
    verify_owned && [ "$KIND" = "$uid" ] || fail 'CONTROL_CURRENT_OWNER_UID_MISMATCH'
    ensure_floatd "$uid"
    if [ "$FORMAT" = legacy ]; then
        # Keep legacy evidence; do not fabricate a receipt for an earlier boot.
        echo 'CONTROL_BROKER_ALREADY_RUNNING legacy-exact'
    else echo 'CONTROL_BROKER_ALREADY_RUNNING'; fi
    exit 0
fi
[ ! -L "$BROKER" ] && [ -f "$BROKER" ] && [ -x "$BROKER" ] || fail 'CONTROL_UNSAFE_EXECUTABLE'
[ ! -L "$CONTROL" ] && [ ! -L "$CONTROL/request" ] || fail 'CONTROL_UNSAFE_REQUEST'
mkdir -p "$CONTROL" || fail 'CONTROL_DIRECTORY_FAILED'
chown 1047:1000 "$CONTROL" && chmod 755 "$CONTROL" && chcon u:object_r:vendor_camera_data_file:s0 "$CONTROL" || fail 'CONTROL_DIRECTORY_LABEL_FAILED'
if [ ! -e "$CONTROL/request" ]; then "$BROKER" set 16 1 || fail 'CONTROL_REQUEST_INIT_FAILED'; fi
[ -f "$CONTROL/request" ] && [ ! -L "$CONTROL/request" ] || fail 'CONTROL_UNSAFE_REQUEST'
chcon u:object_r:vendor_camera_data_file:s0 "$CONTROL/request" || fail 'CONTROL_REQUEST_LABEL_FAILED'
logfile=$ROOT/control-broker.log
[ ! -L "$logfile" ] || fail 'CONTROL_UNSAFE_LOG'
if [ -e "$logfile" ]; then safe_state_file "$logfile" || fail 'CONTROL_UNSAFE_LOG'; fi
: >> "$logfile"
chmod 600 "$logfile" || fail 'CONTROL_LOG_MODE_FAILED'
scan_others ''
unchanged_receipts
NEW_PID=; NEW_START=; KEEP=false; owner_tmp=; pid_tmp=
cleanup_start() {
    if [ "$KEEP" = false ] && [ -n "$NEW_PID" ] && [ -n "$NEW_START" ]; then
        if [ "$(proc_start "$NEW_PID")" = "$NEW_START" ]; then
            new_kind=$(broker_kind "$NEW_PID" 2>/dev/null || true)
            if valid_uid "$new_kind"; then kill -TERM "$NEW_PID" 2>/dev/null || :; fi
        fi
    fi
    [ -z "$owner_tmp" ] || rm -f "$owner_tmp"
    [ -z "$pid_tmp" ] || rm -f "$pid_tmp"
}
trap cleanup_start EXIT
trap 'exit 1' INT TERM
nohup "$BROKER" serve "$uid" >> "$logfile" 2>&1 < /dev/null &
NEW_PID=$!
NEW_START=$(proc_start "$NEW_PID")
sleep 0.1
PID=$NEW_PID; START=$NEW_START
valid_start "$START" && verify_owned && [ "$KIND" = "$uid" ] || fail 'CONTROL_BROKER_START_FAILED'
scan_others "$PID"
unchanged_receipts
owner_tmp=$(mktemp "$ROOT/.control-broker-owner.XXXXXX") || fail 'CONTROL_RECEIPT_CREATE_FAILED'
pid_tmp=$(mktemp "$ROOT/.control-broker-pid.XXXXXX") || fail 'CONTROL_RECEIPT_CREATE_FAILED'
printf 'v2 %s %s %s\n' "$BOOT" "$PID" "$START" > "$owner_tmp"
printf '%s\n' "$PID" > "$pid_tmp"
chmod 600 "$owner_tmp" "$pid_tmp" || fail 'CONTROL_RECEIPT_MODE_FAILED'
# Hard links publish new records without replacing any concurrently-created state.
ln "$owner_tmp" "$ownerfile" || fail 'CONTROL_OWNER_COMMIT_REFUSED'
ln "$pid_tmp" "$pidfile" || fail 'CONTROL_PID_COMMIT_REFUSED'
load_receipts
verify_owned || fail 'CONTROL_BROKER_COMMIT_NOT_VERIFIED'
KEEP=true
ensure_floatd "$uid"
echo "CONTROL_BROKER_STARTED uid=$uid pid=$PID"
