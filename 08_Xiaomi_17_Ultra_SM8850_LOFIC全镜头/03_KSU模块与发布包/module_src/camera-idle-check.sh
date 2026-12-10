#!/system/bin/sh
# Verify the complete CameraService client section, not completion of vendor detail.
# Read-only camera commands; private files retain exact stdout/stderr and exit status.
set -eu
umask 077
MODDIR=${0%/*}
ROOT=/data/vendor/camera/x17-camera9
NATIVE_BUDGET=3
OUTER_BUDGET=5
[ "$#" = 0 ] || { echo 'PREFLIGHT_INVALID_ARGUMENT' >&2; exit 2; }
[ "$(id -u)" = 0 ] || { echo 'PREFLIGHT_ROOT_REQUIRED' >&2; exit 1; }
[ ! -L "$ROOT" ] || { echo 'PREFLIGHT_UNSAFE_ROOT' >&2; exit 1; }
mkdir -p "$ROOT"
[ -d "$ROOT" ] || { echo 'PREFLIGHT_UNSAFE_ROOT_OWNER' >&2; exit 1; }
case "$(stat -c '%u:%a' "$ROOT")" in 0:700|0:755) ;; *) echo 'PREFLIGHT_UNSAFE_ROOT_OWNER' >&2; exit 1;; esac
LOG=$ROOT/runtime-preflight.log
[ ! -L "$LOG" ] || { echo 'PREFLIGHT_UNSAFE_LOG' >&2; exit 1; }
if [ -e "$LOG" ]; then
    [ -f "$LOG" ] && [ "$(stat -c '%u:%a' "$LOG")" = 0:600 ] || { echo 'PREFLIGHT_UNSAFE_LOG_OWNER' >&2; exit 1; }
fi
: >> "$LOG"
[ ! -L "$MODDIR/bounded-run.sh" ] && [ -f "$MODDIR/bounded-run.sh" ] || { echo 'PREFLIGHT_MISSING_WRAPPER' >&2; exit 1; }
work=$(mktemp -d "$ROOT/camera-preflight.XXXXXXXX")
log() { printf '%s %s\n' "$(date -Iseconds)" "$*" >> "$LOG"; printf '%s\n' "$*" >&2; }
log "PREFLIGHT_BEGIN native_budget=$NATIVE_BUDGET outer_budget=$OUTER_BUDGET evidence=$work"
printf 'started_at=%s\ncommand=dumpsys -t %s media.camera\n' "$(date -Iseconds)" "$NATIVE_BUDGET" > "$work/result"
rc=0
# File capture avoids command-substitution pipes being retained by stray descendants.
sh "$MODDIR/bounded-run.sh" "$OUTER_BUDGET" dumpsys -t "$NATIVE_BUDGET" media.camera > "$work/stdout" 2> "$work/stderr" || rc=$?
printf 'ended_at=%s\nexit_code=%s\n' "$(date -Iseconds)" "$rc" >> "$work/result"
sha256sum "$work/stdout" "$work/stderr" > "$work/SHA256SUMS"
reject() {
    printf 'classification=%s\n' "$1" >> "$work/result"
    log "PREFLIGHT_FAILED reason=$1 exit_code=$rc evidence=$work"
    if [ -s "$work/stderr" ]; then printf 'command stderr (first4096 bytes):\n' >&2; head -c 4096 "$work/stderr" >&2; printf '\n' >&2; fi
    if [ -s "$work/stdout" ]; then printf 'command stdout prefix (first8192 bytes):\n' >&2; head -c 8192 "$work/stdout" >&2; printf '\n' >&2; fi
    # Keep at most 2 recent failed preflight dirs to prevent unbounded storage growth.
    n=0
    for old in $(ls -dt "$ROOT"/camera-preflight.* 2>/dev/null || true); do
        n=$((n+1))
        [ "$n" -le 2 ] || rm -rf "$old" 2>/dev/null || true
    done
    exit 1
}
# 124 is only acceptable when the complete client snapshot already exists. Wrapper
# initialization/ownership failure125 and command failure127 never establish idle.
case "$rc" in 0|124) ;; *) reject command_failed ;; esac
snapshot=$(awk '
BEGIN { seen=0; done=0; unhealthy=0; bad=0; content="" }
!done {
    low=tolower($0)
    if (low ~ /permission denial|permission denied|eacces|eperm|may be deadlocked|no camera hal available|cannot find service|can.t find service/) unhealthy=1
    if ($0 ~ /^[[:space:]]*Active Camera Clients:[[:space:]]*$/) { if (seen) bad=1; seen++; next }
    if ($0 ~ /^[[:space:]]*Allowed user IDs:/) { if (seen!=1) bad=1; done=1; next }
    if (seen) { gsub(/[[:space:]]/, ""); content=content $0 }
}
END {
    if (unhealthy) print "unhealthy"
    else if (bad || seen!=1 || !done || content=="") print "unknown"
    else if (content=="[]") print "idle"
    else print "busy"
}' "$work/stdout")
# Permission errors on stderr are fatal even if a service printed an empty list.
if grep -Eiq 'permission denial|permission denied|EACCES|EPERM' "$work/stderr"; then reject unhealthy; fi
case "$snapshot" in
    idle)
        printf 'classification=idle\n' >> "$work/result"
        log "PREFLIGHT_IDLE complete_client_section=true exit_code=$rc"
        # Clean up 6.5MB dumpsys capture immediately on idle success to prevent disk bloat.
        rm -rf "$work" 2>/dev/null || true
        ;;
    busy) reject busy_close_all_cameras ;;
    unhealthy) reject unhealthy ;;
    *) reject missing_or_malformed_client_section ;;
esac
