#!/system/bin/sh
# Read-only observation of the fixed profile. Legacy enable is restore cleanup only.
set -u
MODDIR=${0%/*}
ROOT=/data/vendor/camera/x17-camera9
FLAG=$ROOT/preview-performance.off
fail() { echo "PERFORMANCE_TEST_ERROR: $*; performance.applied=unknown" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail 'Root required'
[ "$#" = 1 ] || fail 'Exactly one command required'
[ ! -L "$ROOT" ] && [ -d "$ROOT" ] || fail 'Missing or unsafe state root'
case "$1" in
 status) : ;;
 enable) [ ! -L "$FLAG" ] && { [ ! -e "$FLAG" ] || [ -f "$FLAG" ]; } || fail 'Unsafe legacy flag'; rm -f "$FLAG" ;;
 *) fail 'This release has one optimized profile; legacy preview/transport switches are unavailable' ;;
esac
echo 'performance.requested=optimized'
echo 'performance.raw_egress_requested=direct'
echo 'performance.requested_source=v84_activation_profile; actual_route_below'
STATE=$ROOT/telemetry/performance.applied
observed=0
if [ ! -L "$STATE" ] && [ -f "$STATE" ] && [ "$(wc -c < "$STATE")" -le 4096 ]; then
    SAMPLE_BOOT=$(sed -n 's/^performance.boot_id=//p' "$STATE")
    CURRENT_BOOT=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)
    SAMPLE_PID=$(sed -n 's/^performance.pid=//p' "$STATE")
    case "$SAMPLE_PID" in ''|*[!0-9]*) : ;; *)
        if [ -n "$CURRENT_BOOT" ] && [ "$SAMPLE_BOOT" = "$CURRENT_BOOT" ] && [ -d "/proc/$SAMPLE_PID" ]; then
            sed -n 's/^performance.requested=/performance.configured_request=/p' "$STATE"
            grep -E '^performance\.(preview_color_rejected|preview_content_fps_cap|preview_refreshed|preview_content_ns|preview_wb_source|preview_matrix_valid|preview_readback_bytes|engine_configured|engine_applied|schema|configured_raw_egress|provider_build|pid|frame|sensor_ns|applied|frame_success|preview_route|raw_copy_bytes|raw_fallback|dispatch_wall_us|dispatch_cpu_us|copy_wall_us|copy_cpu_us|frame_wall_us|pre_dispatch_wall_us|window_frames|window_peak_frame|window_peak_wall_us|window_peak_cpu_us|window_peak_exposure_ns|window_peak_iso|window_cpu_mean_us|window_dispatch_wall_max_us|window_dispatch_cpu_max_us|window_pre_dispatch_max_us|window_copy_cpu_max_us|frame_cpu_us)=' "$STATE" || true
            echo 'performance.observation=last_frame_sample_from_live_provider; not_instantaneous_cpu_or_power'
            observed=1
        fi ;;
    esac
fi
[ "$observed" = 1 ] || echo 'performance.applied=awaiting_camera_frame' 
echo 'performance.scope=CL_or_VK_GPU_preview15_RAW_direct; no_phone_power_claim'
