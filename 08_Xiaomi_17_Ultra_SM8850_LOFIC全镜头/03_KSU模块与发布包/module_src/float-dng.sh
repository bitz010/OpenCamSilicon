#!/system/bin/sh
# One-shot 32-bit IEEE Float Pure Lossless Linear DNG capture & mover for Camera 9.
# Moves finished DNGs out of /data/vendor/camera/x17-camera9/floatdng into /sdcard/DCIM/X17-FloatDNG
# so /data never bloats and Gallery/Lightroom sees them immediately.
set -eu
ROOT=/data/vendor/camera/x17-camera9
STAGE=$ROOT/floatdng
OUT_DIR=/sdcard/DCIM/X17-FloatDNG
CMD=${1:-status}

prep_dirs() {
    [ ! -L "$ROOT" ] && [ ! -L "$STAGE" ] || { echo '{"ok":false,"error":"unsafe path"}'; exit 1; }
    mkdir -p "$STAGE" "$OUT_DIR"
    chown 1047:1000 "$STAGE" 2>/dev/null || true
    chmod 750 "$STAGE" 2>/dev/null || true
    chcon u:object_r:vendor_camera_data_file:s0 "$STAGE" 2>/dev/null || true
}

collect_ready() {
    moved=""
    for f in "$STAGE"/X17_F32_*.dng; do
        [ -f "$f" ] || continue
        name=${f##*/}
        dst="$OUT_DIR/$name"
        mv "$f" "$dst"
        chmod 664 "$dst" 2>/dev/null || true
        am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d "file://$dst" >/dev/null 2>&1 || true
        moved="$dst"
    done
    printf '%s' "$moved"
}

do_snap() {
    prep_dirs
    # Clear any stale uncollected DNGs first
    collect_ready >/dev/null 2>&1 || true
    rm -f "$STAGE/last.json" "$STAGE/trigger"
    : > "$STAGE/trigger"
    chown 1047:1000 "$STAGE/trigger" 2>/dev/null || true
    chmod 660 "$STAGE/trigger" 2>/dev/null || true
    chcon u:object_r:vendor_camera_data_file:s0 "$STAGE/trigger" 2>/dev/null || true

    # Wait up to 8s (40 * 0.2s) for provider_exp.so to write the 32-bit Float DNG
    i=0
    found=""
    while [ "$i" -lt 40 ]; do
        for f in "$STAGE"/X17_F32_*.dng; do
            if [ -f "$f" ]; then
                found="$f"
                break
            fi
        done
        [ -n "$found" ] && break
        sleep 0.2 2>/dev/null || sleep 1
        i=$((i + 1))
    done

    if [ -z "$found" ]; then
        rm -f "$STAGE/trigger"
        echo '{"ok":false,"error":"等待超时：请先在 MotionCam 打开 Camera 9（exp 档位）取景后再抓拍"}'
        exit 0
    fi

    dst=$(collect_ready)
    sz_bytes=$(stat -c %s "$dst" 2>/dev/null || echo 0)
    sz_mb=$(awk -v b="$sz_bytes" 'BEGIN{printf "%.1f", b/1048576}')
    meta=""
    if [ -f "$STAGE/last.json" ]; then
        meta=$(cat "$STAGE/last.json")
    fi
    printf '{"ok":true,"path":"%s","sizeMB":"%s","meta":%s}\n' "$dst" "$sz_mb" "${meta:-null}"
}

case "$CMD" in
    snap)
        do_snap
        ;;
    arm)
        DELAY=${2:-5}
        case "$DELAY" in ''|*[!0-9]*) DELAY=5 ;; esac
        [ "$DELAY" -gt 30 ] && DELAY=30
        prep_dirs
        printf '%s\n' "$DELAY" > "$STAGE/armed"
        (
            sleep "$DELAY"
            rm -f "$STAGE/armed"
            sh "$0" snap > "$STAGE/last-arm-result.json" 2>&1 || true
        ) </dev/null >/dev/null 2>&1 &
        printf '{"ok":true,"armed":true,"delaySec":%s}\n' "$DELAY"
        ;;
    status)
        prep_dirs
        collect_ready >/dev/null 2>&1 || true
        count=0
        latest=""
        for f in "$OUT_DIR"/X17_F32_*.dng; do
            [ -f "$f" ] || continue
            count=$((count + 1))
            latest="$f"
        done
        total_kb=$(du -sk "$OUT_DIR" 2>/dev/null | awk '{print $1}' || echo 0)
        armed=false
        [ -f "$STAGE/armed" ] && armed=true
        printf '{"ok":true,"count":%d,"totalKB":%s,"latest":"%s","armed":%s}\n' "$count" "${total_kb:-0}" "$latest" "$armed"
        ;;
    *)
        echo '{"ok":false,"error":"usage: float-dng.sh [snap|arm [sec]|status]"}'
        exit 2
        ;;
esac
