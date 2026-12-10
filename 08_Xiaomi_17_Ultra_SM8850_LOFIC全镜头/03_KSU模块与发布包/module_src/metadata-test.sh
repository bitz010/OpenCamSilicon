#!/system/bin/sh
# v84 opt-in metadata/FPS diagnostic control only. No camera/service/USB/reboot or pixel writes.
set -u
MODDIR=${0%/*}
ROOT=/data/vendor/camera/x17-camera9
DOWNLOAD=/storage/emulated/0/Download
FLAG=$ROOT/inspect-metadata-origins
fail() { echo "METADATA_TEST_ERROR: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail 'Root required'
[ "$#" = 1 ] || fail 'Exactly one literal command required'
case "$1" in enable|disable|status|export) COMMAND=$1 ;; *) fail 'Unknown command' ;; esac
[ ! -L "$MODDIR" ] && [ ! -L "$ROOT" ] && [ -d "$ROOT" ] || fail 'Missing or unsafe module/state root'
flag_safe() { [ ! -L "$FLAG" ] && { [ ! -e "$FLAG" ] || [ -f "$FLAG" ]; }; }
flag_safe || fail 'Diagnostic flag is not a regular file or absent'
case "$COMMAND" in
 enable)
    if [ ! -e "$FLAG" ]; then
        (umask 022; set -C; printf 'v84 metadata/FPS only; no RAW mutation\n' > "$FLAG") || fail 'Cannot create diagnostic flag'
    fi
    chown 1047:1000 "$FLAG" && chmod 644 "$FLAG" && chcon u:object_r:vendor_camera_data_file:s0 "$FLAG" || fail 'Cannot prepare camera-readable diagnostic flag'
    echo 'enabled=true; reopen camera to start next configure; origins:first12 frames/all partials; FPS:first64 changes and frame0..2/mod120; not a pixel fix'
    ;;
 disable)
    [ ! -e "$FLAG" ] || rm -f "$FLAG" || fail 'Cannot remove diagnostic flag'
    echo 'enabled=false; close and reopen camera; current configure retains its original logging decision'
    ;;
 status)
    if [ -f "$FLAG" ]; then echo 'enabled=true'; else echo 'enabled=false'; fi
    echo 'acceptance=NOT_DEVICE_ACCEPTANCE; no pixel mutation; no independent LOFIC shutter control'
    ;;
 export)
    [ -d "$DOWNLOAD" ] && [ ! -L "$DOWNLOAD" ] || fail 'Download directory is missing or symlinked; no export written'
    for script in bounded-run.sh diagnostics.sh; do
        [ -f "$MODDIR/$script" ] && [ ! -L "$MODDIR/$script" ] || fail "Missing or unsafe $script"
    done
    WORK=$ROOT/metadata-export.$$
    (umask 077; mkdir "$WORK") || fail 'Cannot create private export scratch directory'
    cleanup() { rm -f "$WORK/origins.txt" "$WORK/state.txt"; rmdir "$WORK" 2>/dev/null || true; }
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    # Consume full bounded-query output, but retain at most 2MiB. No persistent reader.
    cap() { LC_ALL=C awk '/^(origin.query_exit_code|diagnostics.exit_code)=[0-9]+$/ {print;next} {if(bytes<2097152){left=2097152-bytes-1;line=substr($0,1,left);print line;bytes+=length(line)+1;if(length($0)>left)cut=1}else cut=1}END{if(cut)print "output.truncated=true"}'; }
    ( sh "$MODDIR/bounded-run.sh" 5 logcat -d -v threadtime -s X17_META_ORIGIN:I X17_PERF_PATH:I X17_CAMERA9:I '*:S' 2>&1
      printf '\norigin.query_exit_code=%s\n' "$?"
    ) | cap > "$WORK/origins.txt"
    ( sh "$MODDIR/diagnostics.sh" 2>&1
      printf '\ndiagnostics.exit_code=%s\n' "$?"
    ) | cap > "$WORK/state.txt"
    count=$(grep -c 'X17_META_ORIGIN:' "$WORK/origins.txt" || true)
    perf_count=$(grep -c 'X17_PERF_PATH:' "$WORK/origins.txt" || true)
    stamp=$(date '+%Y%m%d-%H%M%S') || fail 'Cannot obtain export time'
    OUT=$DOWNLOAD/X17-DCG16-v84-$stamp-$$.txt
    # Exclusive create, then keep one open fd; never truncate a prior report/symlink.
    set -C
    exec 3> "$OUT" || fail 'Cannot exclusively create Download export'
    set +C
    {
        echo 'X17 v84 opt-in metadata/FPS diagnostics'
        printf 'export.created_at=%s\n' "$(date '+%Y-%m-%dT%H:%M:%S%z')"
        echo 'acceptance=NOT_DEVICE_ACCEPTANCE'
        echo 'raw_frame_joined=false'
        echo 'origin.capture=existing_logcat_ring; no clearing; may include earlier PID/configures or have lost records'
        echo 'perf.capture=existing_logcat_ring; may include earlier PID/configures or lost records; not RAW joined'
        echo 'perf.limit=first_processed_frame_and_frame_mod120_eq0; line_count_is_not_configure_or_frame_count'
        echo 'perf.fields=requested=optimized|legacy applied=raw16_to_yuv_fused|rgba_cached_plan|legacy|raw_only frame preview_us raw_copy_removed=false; uninterpreted native lines, not a host applied-path assertion'
        echo 'performance.applied=unknown'
        echo 'fps.limit=first64_tuple_changes_plus_first3_or_mod120_frames_per_configure; native_acceptance_is_not_measured_cadence'
        echo 'fps.source=previous_accepted_raw/current_explicit_or_repeat/postpolicy_native/result_sensor_timestamp; no request mutation'
        echo 'origin.keys=PID/bridge-local epoch/frame/partial/scope; epochs can collide across bridge objects'
        echo 'origin.limit=first12_distinct_frames_per_configure_all_their_partials; not a global log-line cap'
        printf 'origin.record_count=%s\n' "$count"
        printf 'perf.line_count=%s\n' "$perf_count"
        if [ -f "$FLAG" ]; then echo 'origin.flag_present=true'; else echo 'origin.flag_present=false'; fi
        echo '[module]'; cat "$MODDIR/module.prop"
        echo '[origin_and_perf_ring_lines]'; cat "$WORK/origins.txt"
        echo '[state]'; cat "$WORK/state.txt"
    } >&3 || fail 'Report write failed; partial file must not be treated as complete'
    exec 3>&-
    echo "export.path=$OUT"
    printf 'export.bytes=%s\n' "$(wc -c < "$OUT")"
    printf 'export.sha256=%s\n' "$(sha256sum "$OUT" | cut -d ' ' -f 1)"
    printf 'origin.record_count=%s\n' "$count"
    printf 'perf.line_count=%s\n' "$perf_count"
    echo '日志仅保存在本机 Download；0条不等于正常，请短录后立即导出。没有自动上传。'
    ;;
esac
