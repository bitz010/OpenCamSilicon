#!/system/bin/sh
# Emit default-setting rows for the same journal as the runtime files.
set -eu
ROOT=${1:?runtime directory required}
for name in raw-egress gpu-fused-preview preview-performance.off legacy-fused-preview; do
    path=$ROOT/$name
    [ ! -L "$path" ] && { [ ! -e "$path" ] || [ -f "$path" ]; } || {
        echo "PROFILE_DEFAULTS_ERROR unsafe setting: $path" >&2
        exit 1
    }
done
# fusion-engine is a user-mutable runtime preference written by x17ctl engine;
# keep it outside the immutable mount journal so live engine changes do not trigger rollback.
if [ ! -e "$ROOT/fusion-engine" ] && [ ! -L "$ROOT/fusion-engine" ]; then
    printf 'vulkan\n' > "$ROOT/fusion-engine" 2>/dev/null || true
    chown 1047:1000 "$ROOT/fusion-engine" 2>/dev/null || true
    chmod 644 "$ROOT/fusion-engine" 2>/dev/null || true
    chcon u:object_r:vendor_camera_data_file:s0 "$ROOT/fusion-engine" 2>/dev/null || true
fi
printf 'setting raw-egress @direct - -\n'
printf 'setting gpu-fused-preview @v84-optimized-preview15 - -\n'
printf 'remove preview-performance.off - - -\n'
printf 'remove legacy-fused-preview - - -\n'
