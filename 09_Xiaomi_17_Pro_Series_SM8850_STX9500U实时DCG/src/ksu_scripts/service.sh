#!/system/bin/sh
MODDIR="${0%/*}"
LOG="/data/vendor/camera/pandora_dcg_boot.log"
[ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] || exit 0

i=0
while [ "$(getprop sys.boot_completed)" != "1" ] && [ "$i" -lt 60 ]; do
    sleep 2
    i=$((i + 1))
done

mkdir -p /data/vendor/camera 2>/dev/null || true
echo "[boot] $(date 2>/dev/null || echo now) boot_completed=$(getprop sys.boot_completed)" > "$LOG"

# Wait up to 20s for camera provider to initialize
j=0
while [ -z "$(pidof vendor.qti.camera.provider-service_64 2>/dev/null || true)" ] && [ "$j" -lt 10 ]; do
    sleep 2
    j=$((j + 1))
done

if [ ! -f "$MODDIR/.initialized" ]; then
    echo 1 > "$MODDIR/.enabled"
    echo 1 > "$MODDIR/.initialized"
fi

if [ -f "$MODDIR/.enabled" ]; then
    attempt=1
    while [ "$attempt" -le 3 ]; do
        echo "[boot] attempt $attempt..." >> "$LOG"
        if sh "$MODDIR/dcg16.sh" on >> "$LOG" 2>&1; then
            echo "[boot] OK on attempt $attempt" >> "$LOG"
            break
        fi
        sleep 3
        attempt=$((attempt + 1))
    done
fi
