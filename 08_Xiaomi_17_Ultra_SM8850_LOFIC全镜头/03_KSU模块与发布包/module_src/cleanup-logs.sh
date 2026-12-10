#!/system/bin/sh
# Safe bounded camera log inspector & pruner. Keeps stdout pure JSON.
set -eu
ROOT=/data/vendor/camera/x17-camera9
OFFLINE=/data/vendor/camera/offlinelog
IPE=/data/vendor/camera/IPEDumps
AFTERSALE=/data/vendor/camera/aftersalelog
[ "$(id -u)" = 0 ] || { echo '{"ok":false,"error":"Root required"}'; exit 1; }
CMD=${1:-status}
case "$CMD" in status|clean|quiet) ;; *) echo '{"ok":false,"error":"Usage: cleanup-logs.sh status|clean|quiet"}'; exit 2 ;; esac

dir_kb() {
    if [ -d "$1" ] && [ ! -L "$1" ]; then
        du -sk "$1" 2>/dev/null | awk '{print $1+0}'
    else
        echo 0
    fi
}
count_preflight() {
    c=0
    for d in "$ROOT"/camera-preflight.*; do
        [ -e "$d" ] && c=$((c+1))
    done
    echo "$c"
}
module_log_kb() {
    total=0
    for f in "$ROOT"/*.log "$ROOT"/camera-preflight.* "$ROOT"/*.previous-*; do
        [ -e "$f" ] && [ ! -L "$f" ] || continue
        sz=$(du -sk "$f" 2>/dev/null | awk '{print $1+0}')
        total=$((total + sz))
    done
    echo "$total"
}
cap_log() {
    f=$1
    [ -f "$f" ] && [ ! -L "$f" ] || return 0
    sz=$(stat -c %s "$f" 2>/dev/null || echo 0)
    if [ "$sz" -gt 262144 ]; then
        tmp="${f}.trim.$$"
        # Truncate and rewrite the existing inode in place so live daemon fds stay attached and mode/owner are preserved.
        if tail -n 200 "$f" > "$tmp" 2>/dev/null; then
            cat "$tmp" > "$f" 2>/dev/null || true
        fi
        rm -f "$tmp"
    fi
}

BEFORE_OFF=$(dir_kb "$OFFLINE")
BEFORE_IPE=$(dir_kb "$IPE")
BEFORE_AFTER=$(dir_kb "$AFTERSALE")
BEFORE_MOD=$(module_log_kb)
BEFORE_TOTAL=$((BEFORE_OFF + BEFORE_IPE + BEFORE_AFTER + BEFORE_MOD))

if [ "$CMD" = clean ] || [ "$CMD" = quiet ]; then
    # 1. Clear CamX offline debug dumps (MiAECDebug_*.log, MemoryDebugInfo.txt, dmaDump.txt)
    if [ -d "$OFFLINE" ] && [ ! -L "$OFFLINE" ]; then
        find "$OFFLINE" -maxdepth 2 -type f \( -name '*.log' -o -name '*.txt' -o -name '*.bin' -o -name '*.gz' -o -name '*.milog' \) -exec rm -f {} + >/dev/null 2>&1 || true
    fi
    if [ -d "$IPE" ] && [ ! -L "$IPE" ]; then
        find "$IPE" -maxdepth 2 -type f -exec rm -f {} + >/dev/null 2>&1 || true
    fi
    if [ -d "$AFTERSALE" ] && [ ! -L "$AFTERSALE" ]; then
        find "$AFTERSALE" -maxdepth 2 -type f -exec rm -f {} + >/dev/null 2>&1 || true
    fi
    # 2. Remove stale camera-preflight.* evidence dirs (each ~6.5MB)
    if [ -d "$ROOT" ] && [ ! -L "$ROOT" ]; then
        rm -rf "$ROOT"/camera-preflight.* 2>/dev/null || true
        # Keep only newest 2 .previous-* archive receipts per type
        for prefix in aux-property-owned raw-size-property-owned; do
            n=0
            for old in $(ls -t "$ROOT/${prefix}.previous-"* 2>/dev/null || true); do
                n=$((n+1))
                [ "$n" -le 2 ] || rm -f "$old" 2>/dev/null || true
            done
        done
        # 3. Trim module logs > 256KB to last 200 lines
        for lf in "$ROOT/ksu-service.log" "$ROOT/runtime-action.log" "$ROOT/ksu-action.log" \
                  "$ROOT/ksu-action-service.log" "$ROOT/boot-start.log" \
                  "$ROOT/runtime-preflight.log" "$ROOT/control-broker.log"; do
            cap_log "$lf"
        done
    fi
fi

[ "$CMD" != quiet ] || exit 0
AFTER_OFF=$(dir_kb "$OFFLINE")
AFTER_IPE=$(dir_kb "$IPE")
AFTER_AFTER=$(dir_kb "$AFTERSALE")
AFTER_MOD=$(module_log_kb)
AFTER_TOTAL=$((AFTER_OFF + AFTER_IPE + AFTER_AFTER + AFTER_MOD))
FREED=$((BEFORE_TOTAL - AFTER_TOTAL))
[ "$FREED" -ge 0 ] || FREED=0
PRE=$(count_preflight)
printf '{"ok":true,"offlinelogKB":%s,"dumpKB":%s,"moduleLogKB":%s,"totalKB":%s,"freedKB":%s,"preflightCount":%s}\n' \
    "$AFTER_OFF" "$((AFTER_IPE + AFTER_AFTER))" "$AFTER_MOD" "$AFTER_TOTAL" "$FREED" "$PRE"
