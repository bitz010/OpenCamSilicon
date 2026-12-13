#!/system/bin/sh
# Systemless mounting is handled by KernelSU. No provider kill or permissive mode.
MODDIR=${0%/*}
# Retry directory creation if /data/vendor was not ready at post-fs-data.
[ -f /data/vendor/camera/dcg/config ] || sh "$MODDIR/post-fs-data.sh"

# No app is installed or shown during boot. Start only the verified installed companion backend.
[ -f "$MODDIR/overlay.sh" ] && sh "$MODDIR/overlay.sh" background
