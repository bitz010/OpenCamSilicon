#!/system/bin/sh
# Fixed argv; timeout kills only the verified direct child, never a process group.
# Private marker/timer receipts avoid reliance on inherited shell signal handlers.
[ "$#" -ge 2 ] || { echo 'Usage: bounded-run.sh SECONDS command [arg ...]' >&2; exit 2; }
seconds=$1; shift
case "$seconds" in ''|*[!0-9]*) echo 'SECONDS must be a positive integer' >&2; exit 2 ;; esac
[ "${#seconds}" -le 5 ] || { echo 'SECONDS out of range (1..99999)' >&2; exit 2; }
while [ "${seconds#0}" != "$seconds" ]; do seconds=${seconds#0}; done
[ -n "$seconds" ] || { echo 'SECONDS must be positive' >&2; exit 2; }
set -f
fail125() { printf 'bounded-run: %s\n' "$*" >&2; exit 125; }
proc_fields() {
    [ -r "/proc/$1/stat" ] || return 1
    IFS= read -r proc_line < "/proc/$1/stat" 2>/dev/null || return 1
    proc_rest=${proc_line##*) }
    [ "$proc_rest" != "$proc_line" ] || return 1
    printf '%s\n' "$proc_rest"
}
start_id() {
    proc_data=$(proc_fields "$1") || return 1
    set -- $proc_data
    [ "$#" -ge 20 ] || return 1
    shift 19
    case "$1" in ''|*[!0-9]*) return 1 ;; esac
    printf '%s\n' "$1"
}
matching() {
    matching_pid=$1; matching_start=$2
    [ -n "$matching_start" ] || return 1
    proc_data=$(proc_fields "$matching_pid" 2>/dev/null) || return 1
    set -- $proc_data
    [ "$#" -ge 20 ] && [ "$1" != Z ] || return 1
    shift 19
    [ "$1" = "$matching_start" ] && kill -0 "$matching_pid" 2>/dev/null
}
child_of() {
    proc_data=$(proc_fields "$1") || return 1
    set -- $proc_data
    [ "$#" -ge 2 ] && [ "$2" = "$expected_parent" ]
}
parent=$$
parent_start=$(start_id "$parent")
[ -n "$parent_start" ] || { echo 'Cannot verify wrapper proc identity' >&2; exit 125; }
uid=$(id -u) || fail125 'state-uid: id -u failed'
base=${TMPDIR:-}
if [ -z "$base" ]; then
    if [ -d /data/local/tmp ] && [ -w /data/local/tmp ]; then base=/data/local/tmp; else base=/tmp; fi
fi
[ -d "$base" ] && [ ! -L "$base" ] || { echo 'Unsafe bounded-run temporary parent' >&2; exit 125; }
base=$(unset CDPATH; cd -P "$base" && pwd -P) || fail125 "state-parent-resolve: $base"
work=$(umask 077; mktemp -d "$base/x17-bounded.XXXXXXXX") || fail125 "state-mktemp: parent=$base"
owner="$parent $parent_start"
[ "${work%/*}" = "$base" ] && [ "${work##*/x17-bounded.}" != "$work" ] || { echo 'Unexpected bounded-run temporary path' >&2; exit 125; }
[ ! -e "$work/owner" ] && [ ! -L "$work/owner" ] || { echo 'Preexisting bounded-run owner receipt' >&2; exit 125; }
[ -d "$work" ] && [ ! -L "$work" ] || fail125 "state-type: not a plain directory: $work"
work_stat=$(stat -c '%u:%a' "$work") || fail125 "state-stat: cannot inspect $work"
# A setgid TMPDIR propagates 2700 through mktemp/umask 077. Clear only
# that inherited bit on this owned, already-private directory. Numeric
# chmod 700 can retain directory SGID on GNU/Linux; g-s is explicit.
case "$work_stat" in
    "$uid:2700") chmod g-s "$work" || fail125 "state-mode-normalize: $work" ;;
    "$uid:700") ;;
    *) fail125 "state-mode: expected $uid:700, got $work_stat: $work" ;;
esac
[ "$(stat -c '%u:%a' "$work")" = "$uid:700" ] || fail125 "state-mode-verify: $work"
(umask 077; printf '%s\n' "$owner" > "$work/owner") || fail125 "state-owner-write: $work"
owned_state() {
    [ "${work%/*}" = "$base" ] && [ "${work##*/x17-bounded.}" != "$work" ] || return 1
    [ -d "$work" ] && [ ! -L "$work" ] && [ "$(stat -c '%u:%a' "$work" 2>/dev/null)" = "$uid:700" ] || return 1
    [ -f "$work/owner" ] && [ ! -L "$work/owner" ] || return 1
    IFS= read -r receipt < "$work/owner" || return 1
    [ "$receipt" = "$owner" ]
}
child=; child_start=; watcher=; watcher_start=
timer=; timer_start=; grace=; grace_start=; initialized=0; interrupted=0
stop_child() {
    if [ -n "$child" ] && matching "$child" "$child_start"; then
        kill -TERM "$child" 2>/dev/null || :
        sleep 1
        if matching "$child" "$child_start"; then kill -KILL "$child" 2>/dev/null || :; fi
    fi
}
on_interrupt() {
    interrupted=$1
    if [ "$initialized" -eq 1 ]; then stop_child; fi
}
finish_watchdog() {
    [ -n "$watcher" ] || return 0
    # Killing both known sleeps wakes/reaps the watcher without relying on TERM.
    # The watcher never creates another timer after publishing this receipt.
    if [ -n "$timer" ] && matching "$timer" "$timer_start"; then kill -KILL "$timer" 2>/dev/null || :; fi
    if [ -n "$grace" ] && matching "$grace" "$grace_start"; then kill -KILL "$grace" 2>/dev/null || :; fi
    wait "$watcher" 2>/dev/null || :
    watcher=
}
cleanup() {
    saved_status=$?
    trap - EXIT
    trap '' HUP INT TERM
    finish_watchdog
    if ! owned_state; then
        echo 'Bounded-run state ownership changed; temporary state preserved' >&2
        exit 125
    fi
    for name in owner timers.new timers timed-out; do
        if [ -L "$work/$name" ] || { [ -e "$work/$name" ] && [ ! -f "$work/$name" ]; }; then
            echo 'Unsafe bounded-run state entry; temporary state preserved' >&2
            exit 125
        fi
    done
    rm -f "$work/owner" "$work/timers.new" "$work/timers" "$work/timed-out"
    rmdir "$work" || { echo 'Unexpected bounded-run state contents; inspect temporary directory' >&2; exit 125; }
    exit "$saved_status"
}
trap 'on_interrupt 129' HUP
trap 'on_interrupt 130' INT
trap 'on_interrupt 143' TERM
trap cleanup EXIT
exec 3<&0
"$@" <&3 3<&- &
child=$!
exec 3<&-
child_start=$(start_id "$child" 2>/dev/null || :)
if [ -z "$child_start" ]; then
    wait "$child" 2>/dev/null
    result=$?
    [ "$result" -ne 125 ] || fail125 'child-exit: command returned 125'
    exit "$result"
fi
(
    trap - EXIT HUP INT TERM
    sleep "$seconds" &
    timer=$!; timer_start=$(start_id "$timer")
    sleep "$((seconds+1))" &
    grace=$!; grace_start=$(start_id "$grace")
    # KILL/reap even on publication failure: inherited TERM cannot delay exit.
    reap_timers() {
        if matching "$timer" "$timer_start"; then kill -KILL "$timer" 2>/dev/null || :; fi
        if matching "$grace" "$grace_start"; then kill -KILL "$grace" 2>/dev/null || :; fi
        wait "$timer" 2>/dev/null || :
        wait "$grace" 2>/dev/null || :
    }
    trap reap_timers EXIT
    printf '%s %s %s %s\n' "$timer" "$timer_start" "$grace" "$grace_start" > "$work/timers.new" || fail125 'watcher-write: timer receipt'
    mv "$work/timers.new" "$work/timers" || fail125 'watcher-publish: timer receipt'
    wait "$timer" 2>/dev/null || exit 0
    if matching "$child" "$child_start"; then
        owned_state || fail125 'watcher-owner: timeout state ownership changed'
        [ ! -L "$work/timed-out" ] && [ ! -e "$work/timed-out" ] || fail125 'watcher-marker-exists: timeout receipt'
        (umask 077; : > "$work/timed-out") || fail125 'watcher-marker-write: timeout receipt'
        if matching "$child" "$child_start"; then kill -TERM "$child" 2>/dev/null || :; fi
        wait "$grace" 2>/dev/null || :
        if matching "$child" "$child_start"; then kill -KILL "$child" 2>/dev/null || :; fi
    fi
# Preserve watcher diagnostics; finish_watchdog reaps it and both sleeps.
) </dev/null >/dev/null &
watcher=$!
watcher_start=$(start_id "$watcher" 2>/dev/null || :)
# Publish both identities before parent cleanup may cancel a fast command.
# No poll sleep: normal fast exits must not wait an extra timer quantum.
while [ ! -f "$work/timers" ]; do
    if ! matching "$watcher" "$watcher_start"; then
        echo 'Bounded-run watcher initialization failed' >&2
        stop_child
        exit 125
    fi
done
owned_state && [ ! -L "$work/timers" ] || { stop_child; fail125 'timer-receipt-owner: state or receipt changed'; }
read -r timer timer_start grace grace_start extra < "$work/timers" || { stop_child; fail125 'timer-receipt-read: cannot read receipt'; }
case "$timer:$timer_start:$grace:$grace_start" in *[!0-9:]*|:*|*::*|*:) stop_child; fail125 'timer-receipt-fields: missing or nonnumeric identity' ;; esac
[ -z "$extra" ] && [ "$timer" -gt 1 ] && [ "$grace" -gt 1 ] || { stop_child; fail125 'timer-receipt-fields: extra field or invalid pid'; }
expected_parent=$watcher
for timer_pid in "$timer" "$grace"; do
    if [ -d "/proc/$timer_pid" ] && ! child_of "$timer_pid"; then
        stop_child
        fail125 "timer-parent: pid=$timer_pid expected_parent=$watcher"
    fi
done
initialized=1
[ "$interrupted" -eq 0 ] || stop_child
wait "$child" 2>/dev/null
result=$?
if [ "$interrupted" -ne 0 ]; then wait "$child" 2>/dev/null || :; fi
finish_watchdog
[ "$interrupted" -eq 0 ] || exit "$interrupted"
if [ -f "$work/timed-out" ]; then exit 124; fi
[ "$result" -ne 125 ] || fail125 'child-exit: command returned 125'
exit "$result"
