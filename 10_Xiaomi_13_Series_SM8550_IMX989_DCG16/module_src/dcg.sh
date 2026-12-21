#!/system/bin/sh
# IMX989 DCG16 Hot-Toggle & Remote Diagnostic Controller (v1.7)
# - Always re-execs into PID 1 global mount namespace via nsenter (prevents WebUI namespace drift / stuck mounts)
# - Concurrency lock prevents double-tap mount stacking
# - Strict order: stop_camera -> loop unmount_all -> ensure rw tmpfs -> stage distinct inode -> bind -> verify SHA -> start_camera (wait ready)
# - Never runs `mount -o remount,ro,bind` (Android toybox flips the whole backing tmpfs superblock to ro!)
# - Real-time status checks actual mounted .bin AND .so SHA-256 (never lies about 50fps vs 30fps vs half-mounted)
set -u
export PATH="/system/bin:/vendor/bin:/data/adb/ksu/bin:/data/adb/ap/bin:/data/adb/magisk:$PATH"

find_nsenter() {
  for p in /system/bin/nsenter /vendor/bin/nsenter; do
    [ -x "$p" ] && { printf '%s\n' "$p"; return 0; }
  done
  for bb in /data/adb/ksu/bin/busybox /data/adb/ap/bin/busybox /data/adb/magisk/busybox; do
    if [ -x "$bb" ] && "$bb" --list 2>/dev/null | grep -qx nsenter; then
      printf '%s nsenter\n' "$bb"
      return 0
    fi
  done
  return 1
}

if [ "${1:-}" = "--in-init-ns" ]; then
  shift
else
  NS=$(find_nsenter || true)
  if [ -n "$NS" ]; then
    exec $NS -t 1 -m -- /system/bin/sh "$0" --in-init-ns "$@"
  fi
fi

case "$0" in */*) MODDIR=${0%/*} ;; *) MODDIR=. ;; esac
MODDIR=$(readlink -f "$MODDIR") || exit 1
STATE_FILE="$MODDIR/.state"
LOG_FILE="$MODDIR/dcg_ops.log"
LOCK_DIR="/dev/.mi13_dcg16.lock"
DIAG_OUT="/sdcard/Download/mi13_dcg16_diag.txt"
DUMP_DIR="/sdcard/Download/mi13_stock_imx989"
WORK="/mnt/ksu_mi13_dcg16"
TMPFS_TAG="mi13-dcg16-tmpfs"
OLD_OVERLAY_TAG="mi13-dcg16-overlay"
CAM_DIRS="/odm/lib64/camera /vendor/lib64/camera"
TAGS="nuwa ishtar"

ts() { date '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo "now"; }
log() { echo "[$(ts)] $*" >> "$LOG_FILE" 2>/dev/null || true; }

acquire_lock() {
  local tries=0 oldpid=""
  while ! mkdir "$LOCK_DIR" 2>/dev/null; do
    oldpid=$(cat "$LOCK_DIR/pid" 2>/dev/null || echo "")
    if [ -n "$oldpid" ] && ! kill -0 "$oldpid" 2>/dev/null; then
      rm -rf "$LOCK_DIR" 2>/dev/null || true
      continue
    fi
    tries=$((tries + 1))
    if [ "$tries" -ge 30 ]; then
      rm -rf "$LOCK_DIR" 2>/dev/null || true
      mkdir "$LOCK_DIR" 2>/dev/null || true
      break
    fi
    sleep 0.5 2>/dev/null || sleep 1
  done
  echo "$$" > "$LOCK_DIR/pid" 2>/dev/null || true
}

release_lock() {
  rm -rf "$LOCK_DIR" 2>/dev/null || true
}

get_selinux_ctx() {
  ls -Zd "$1" 2>/dev/null | awk '{print $1}'
}

sha_of() {
  local out
  out=$(sha256sum "$1" 2>/dev/null) || return 1
  printf '%s\n' "${out%% *}"
}

is_mounted() {
  if [ -r /proc/1/mountinfo ]; then
    awk -v t="$1" '$5 == t {found=1} END {exit !found}' /proc/1/mountinfo 2>/dev/null
  else
    grep -q " $1 " /proc/mounts 2>/dev/null
  fi
}

umount_all_layers() {
  local target="$1" i=0
  while is_mounted "$target" && [ "$i" -lt 16 ]; do
    umount "$target" >/dev/null 2>&1 || umount -l "$target" >/dev/null 2>&1 || break
    i=$((i + 1))
  done
}

detect_rom_variant() {
  local tag="$1" stock_so="$2"
  local ver="hyperos"
  if [ -f "$stock_so" ]; then
    if tr '\0' '\n' < "$stock_so" 2>/dev/null | grep -Fq "com.xiaomi.camdfx.so"; then
      ver="hyperos"
    else
      if [ -d "$MODDIR/payload/${tag}_miui14" ]; then
        ver="miui14"
      else
        log "WARN: $stock_so has no com.xiaomi.camdfx.so (MIUI 14 ABI), but payload/${tag}_miui14 not bundled!"
        ver="hyperos"
      fi
    fi
  else
    local sdk
    sdk=$(getprop ro.build.version.sdk 2>/dev/null || echo 34)
    if [ "${sdk:-34}" -le 33 ] && [ -d "$MODDIR/payload/${tag}_miui14" ]; then
      ver="miui14"
    fi
  fi
  echo "${tag}_${ver}"
}

stop_camera() {
  log "stop_camera: begin"
  am force-stop com.motioncam.ultra >/dev/null 2>&1 || true
  am force-stop com.motioncam.pro >/dev/null 2>&1 || true
  am force-stop com.android.camera >/dev/null 2>&1 || true

  STOPPED_SVCS=$(getprop | sed -n 's/^\[init\.svc\.\([^]]*camera[^]]*\)\]: \[running\]/\1/p')
  log "stop_camera: svcs=[$STOPPED_SVCS]"
  for s in $STOPPED_SVCS; do
    setprop ctl.stop "$s" >/dev/null 2>&1 || true
  done
  setprop ctl.stop vendor.camera-provider >/dev/null 2>&1 || true
  setprop ctl.stop cameraserver >/dev/null 2>&1 || true

  local i=0
  while [ "$i" -lt 6 ]; do
    if ! pidof vendor.qti.camera.provider-service_64 >/dev/null 2>&1 && \
       ! pidof cameraserver >/dev/null 2>&1; then
      break
    fi
    sleep 0.3 2>/dev/null || sleep 1
    i=$((i + 1))
  done

  killall -9 vendor.qti.camera.provider-service_64 android.hardware.camera.provider-service_64 provider@2.4-service_64 provider@2.7-service_64 cameraserver >/dev/null 2>&1 || true
  sleep 0.5 2>/dev/null || sleep 1
  log "stop_camera: done"
}

start_camera() {
  log "start_camera: begin"
  for s in ${STOPPED_SVCS:-}; do
    setprop ctl.start "$s" >/dev/null 2>&1 || true
  done
  setprop ctl.start vendor.camera-provider >/dev/null 2>&1 || true
  setprop ctl.start cameraserver >/dev/null 2>&1 || true

  local i=0 pid="" cams=""
  while [ "$i" -lt 20 ]; do
    pid=$(pidof vendor.qti.camera.provider-service_64 2>/dev/null || true)
    if [ -n "$pid" ]; then
      break
    fi
    sleep 0.4 2>/dev/null || sleep 1
    i=$((i + 1))
  done

  # Wait for cameraserver to finish enumerating cameras (up to ~7s) so MotionCam/diag sees cameras immediately
  i=0
  while [ "$i" -lt 14 ]; do
    cams=$(dumpsys media.camera 2>/dev/null | sed -n 's/^Number of camera devices: \([0-9][0-9]*\).*/\1/p' | head -n 1)
    if [ -n "$cams" ] && [ "$cams" -gt 0 ] 2>/dev/null; then
      break
    fi
    sleep 0.5 2>/dev/null || sleep 1
    i=$((i + 1))
  done
  log "start_camera: done provider_pid=[$pid] cameras_ready=[${cams:-0}]"
}

unmount_targets() {
  local seen=""
  for dir in $CAM_DIRS; do
    [ -d "$dir" ] || continue
    real_dir=$(readlink -f "$dir" 2>/dev/null || echo "$dir")
    case " $seen " in *" $real_dir "*) continue ;; esac
    seen="$seen $real_dir"

    while grep -q "^${OLD_OVERLAY_TAG} ${real_dir} " /proc/mounts 2>/dev/null; do
      umount "$real_dir" >/dev/null 2>&1 || umount -l "$real_dir" >/dev/null 2>&1 || break
    done
    for tag in $TAGS; do
      umount_all_layers "$real_dir/com.qti.sensormodule.${tag}_semco_imx989_wide.bin"
      umount_all_layers "$real_dir/com.qti.sensor.${tag}_semco_imx989_wide.so"
    done
  done
  rm -rf /dev/mi13_dcg16_runtime >/dev/null 2>&1 || true
}

unmount_work() {
  umount_all_layers "$WORK"
  rmdir "$WORK" >/dev/null 2>&1 || true
}

ensure_work_tmpfs() {
  mkdir -p "$WORK"
  if is_mounted "$WORK"; then
    # Self-heal if an older v1.6 mount left $WORK superblock read-only
    mount -o remount,rw "$WORK" >/dev/null 2>&1 || {
      umount_all_layers "$WORK"
      mount -t tmpfs -o rw,mode=0755,rootcontext=u:object_r:vendor_file:s0 "$TMPFS_TAG" "$WORK" 2>/dev/null || \
        mount -t tmpfs -o rw,mode=0755 "$TMPFS_TAG" "$WORK" || {
          log "tmpfs remount/mount failed"
          return 1
        }
    }
  else
    mount -t tmpfs -o rw,mode=0755,rootcontext=u:object_r:vendor_file:s0 "$TMPFS_TAG" "$WORK" 2>/dev/null || \
      mount -t tmpfs -o rw,mode=0755 "$TMPFS_TAG" "$WORK" || {
        log "tmpfs mount failed"
        return 1
      }
  fi
  chcon u:object_r:vendor_file:s0 "$WORK" 2>/dev/null || true
  return 0
}

count_mounted() {
  local cnt=0 seen=""
  for dir in $CAM_DIRS; do
    [ -d "$dir" ] || continue
    real_dir=$(readlink -f "$dir" 2>/dev/null || echo "$dir")
    case " $seen " in *" $real_dir "*) continue ;; esac
    seen="$seen $real_dir"
    for tag in $TAGS; do
      is_mounted "$real_dir/com.qti.sensormodule.${tag}_semco_imx989_wide.bin" && cnt=$((cnt + 1))
      is_mounted "$real_dir/com.qti.sensor.${tag}_semco_imx989_wide.so" && cnt=$((cnt + 1))
    done
  done
  echo "$cnt"
}

stage_and_bind() {
  local src="$1" dst="$2" stage="$3" default_ctx="$4"
  local ctx rc src_sha dst_sha
  [ -f "$src" ] && [ -f "$dst" ] || return 1
  ctx=$(get_selinux_ctx "$dst")
  case "$ctx" in *:*:*) ;; *) ctx="$default_ctx" ;; esac

  rm -f "$stage" 2>/dev/null || true
  cp -f "$src" "$stage" || { log "cp failed: $src -> $stage"; return 1; }
  chmod 0644 "$stage"
  chown 0:0 "$stage" 2>/dev/null || true
  chcon "$ctx" "$stage" 2>/dev/null || chcon "$default_ctx" "$stage" 2>/dev/null || true
  mount --bind "$stage" "$dst"
  rc=$?
  # NOTE: Do NOT call `mount -o remount,ro,bind "$dst"` on Android toybox!
  # Toybox flips the entire backing tmpfs superblock ($WORK) to read-only, causing the 2nd file's `cp` to fail with EROFS.
  src_sha=$(sha_of "$src" || echo "?")
  dst_sha=$(sha_of "$dst" || echo "?")
  log "bind rc=$rc src=$src dst=$dst ctx=$ctx stage_ctx=$(get_selinux_ctx "$stage") sha_match=$([ "$src_sha" = "$dst_sha" ] && echo OK || echo MISMATCH)"
  [ "$rc" -eq 0 ] && [ "$src_sha" = "$dst_sha" ]
}

mount_mode() {
  local mode="$1" prof="${2:-50}" restart="${3:-1}"
  case "$prof" in
    50|30|30pda|30pdb) ;;
    *) echo "ERROR=invalid-profile:$prof (use 50, 30, 30pda, or 30pdb)" >&2; exit 1 ;;
  esac

  acquire_lock
  trap release_lock EXIT
  log "=== mount_mode mode=$mode prof=$prof ==="

  [ "$restart" = "1" ] && stop_camera
  unmount_targets
  ensure_work_tmpfs || { [ "$restart" = "1" ] && start_camera; echo "ERROR=mount-tmpfs-failed" >&2; exit 1; }

  local mounted=0 expected=0 seen="" used_variant="none"
  for dir in $CAM_DIRS; do
    [ -d "$dir" ] || continue
    real_dir=$(readlink -f "$dir" 2>/dev/null || echo "$dir")
    case " $seen " in *" $real_dir "*) continue ;; esac
    seen="$seen $real_dir"

    for tag in $TAGS; do
      t_bin="$real_dir/com.qti.sensormodule.${tag}_semco_imx989_wide.bin"
      t_so="$real_dir/com.qti.sensor.${tag}_semco_imx989_wide.so"
      [ -f "$t_bin" ] || [ -f "$t_so" ] || continue

      variant=$(detect_rom_variant "$tag" "$t_so")
      used_variant="$variant"
      s_bin="$MODDIR/payload/$variant/sensormodule_dcg${prof}.bin"
      s_so="$MODDIR/payload/$variant/sensor_dcg.so"
      log "auto-selected variant=$variant (stock_bin=$(wc -c < "$t_bin" 2>/dev/null || echo 0)B stock_so=$(wc -c < "$t_so" 2>/dev/null || echo 0)B)"

      if [ "$mode" = "full" ] || [ "$mode" = "bin" ]; then
        if [ -f "$t_bin" ] && [ -f "$s_bin" ]; then
          expected=$((expected + 1))
          stage_and_bind "$s_bin" "$t_bin" "$WORK/${variant}_dcg${prof}.bin" "u:object_r:vendor_file:s0" && mounted=$((mounted + 1))
        fi
      fi
      if [ "$mode" = "full" ] || [ "$mode" = "so" ]; then
        if [ -f "$t_so" ] && [ -f "$s_so" ]; then
          expected=$((expected + 1))
          stage_and_bind "$s_so" "$t_so" "$WORK/${variant}_dcg.so" "u:object_r:vendor_file:s0" && mounted=$((mounted + 1))
        fi
      fi
    done
  done

  if [ "$mounted" -eq 0 ]; then
    log "WARNING: 0 files matched standard nuwa/ishtar semco names"
    unmount_targets
    unmount_work
    [ "$restart" = "1" ] && start_camera
    echo "STATE=off MOUNTED=0 HINT=run-dcg.sh-diag-to-check-actual-imx989-filenames"
    exit 0
  fi

  if [ "$mounted" -lt "$expected" ]; then
    log "ERROR: partial mount aborted (mounted=$mounted expected=$expected); rolling back to stock"
    unmount_targets
    unmount_work
    echo "off" > "$STATE_FILE"
    [ "$restart" = "1" ] && start_camera
    echo "STATE=off ERROR=partial-mount-aborted MOUNTED=${mounted}/${expected}" >&2
    exit 1
  fi

  echo "${mode}:${prof}:${used_variant}" > "$STATE_FILE"
  [ "$restart" = "1" ] && start_camera
  echo "STATE=on VARIANT=$used_variant MODE=$mode PROFILE=${prof}fps MOUNTED=$mounted/$expected VERIFIED=OK"
}

do_off() {
  local restart="${1:-1}"
  acquire_lock
  trap release_lock EXIT
  log "=== do_off ==="
  [ "$restart" = "1" ] && stop_camera
  unmount_targets
  unmount_work
  echo "off" > "$STATE_FILE"
  [ "$restart" = "1" ] && start_camera
  echo "STATE=off PROFILE=stock MOUNTED=$(count_mounted)"
}

do_status() {
  local cnt bin_desc="off" so_desc="off" seen="" live_sha p_sha
  cnt=$(count_mounted)
  for dir in $CAM_DIRS; do
    [ -d "$dir" ] || continue
    real_dir=$(readlink -f "$dir" 2>/dev/null || echo "$dir")
    case " $seen " in *" $real_dir "*) continue ;; esac
    seen="$seen $real_dir"
    for tag in $TAGS; do
      t_bin="$real_dir/com.qti.sensormodule.${tag}_semco_imx989_wide.bin"
      t_so="$real_dir/com.qti.sensor.${tag}_semco_imx989_wide.so"
      [ -f "$t_bin" ] || [ -f "$t_so" ] || continue
      if [ -f "$t_bin" ] && is_mounted "$t_bin"; then
        live_sha=$(sha_of "$t_bin" || echo "")
        bin_desc="mounted-unknown"
        for vdir in "$MODDIR/payload/${tag}_"*; do
          [ -d "$vdir" ] || continue
          vname=${vdir##*/}
          for pf in 50 30 30pda 30pdb; do
            p_sha=$(sha_of "$vdir/sensormodule_dcg${pf}.bin" || echo "")
            if [ -n "$live_sha" ] && [ "$live_sha" = "$p_sha" ]; then
              bin_desc="${vname}:${pf}"
            fi
          done
        done
      fi
      if [ -f "$t_so" ] && is_mounted "$t_so"; then
        live_sha=$(sha_of "$t_so" || echo "")
        so_desc="mounted-unknown"
        for vdir in "$MODDIR/payload/${tag}_"*; do
          [ -d "$vdir" ] || continue
          vname=${vdir##*/}
          p_sha=$(sha_of "$vdir/sensor_dcg.so" || echo "")
          if [ -n "$live_sha" ] && [ "$live_sha" = "$p_sha" ]; then
            so_desc="${vname}:OK"
          fi
        done
      fi
    done
  done
  if [ "$cnt" -gt 0 ]; then
    echo "STATE=on BIN=${bin_desc} SO=${so_desc} MOUNTED=$cnt"
  else
    echo "STATE=off PROFILE=stock MOUNTED=0"
  fi
}

do_dumpstock() {
  acquire_lock
  trap release_lock EXIT
  log "=== do_dumpstock ==="
  local was_on=0 prev=""
  if [ "$(count_mounted)" -gt 0 ]; then
    was_on=1
    prev=$(cat "$STATE_FILE" 2>/dev/null || echo "")
    stop_camera
    unmount_targets
    unmount_work
  fi
  mkdir -p "$DUMP_DIR"
  local copied=0
  for dir in $CAM_DIRS; do
    [ -d "$dir" ] || continue
    for f in "$dir"/*imx989* "$dir"/*IMX989*; do
      [ -f "$f" ] || continue
      cp -f "$f" "$DUMP_DIR/" && copied=$((copied + 1))
    done
  done
  ls -laZ "$DUMP_DIR" > "$DUMP_DIR/MANIFEST.txt" 2>&1 || true
  release_lock
  trap - EXIT
  if [ "$was_on" = "1" ] && [ -n "$prev" ]; then
    case "$prev" in
      full:30pda*) mount_mode full 30pda 1 >/dev/null 2>&1 || true ;;
      full:30pdb*) mount_mode full 30pdb 1 >/dev/null 2>&1 || true ;;
      full:30*)    mount_mode full 30    1 >/dev/null 2>&1 || true ;;
      full:50*)    mount_mode full 50    1 >/dev/null 2>&1 || true ;;
      bin:30*)  mount_mode bin  30 1 >/dev/null 2>&1 || true ;;
      bin:50*)  mount_mode bin  50 1 >/dev/null 2>&1 || true ;;
      so:*)     mount_mode so   30 1 >/dev/null 2>&1 || true ;;
      *)        start_camera ;;
    esac
  fi
  echo "DUMPED=$copied DIR=$DUMP_DIR"
}

do_diag() {
  mkdir -p "$(dirname "$DIAG_OUT")"
  {
    echo "================ MI13 IMX989 DCG16 DIAGNOSTIC REPORT (v1.8) ================"
    echo "Time       : $(ts)"
    echo "State      : $(do_status)"
    echo "Kernel     : $(uname -a 2>&1)"
    echo "SELinux    : $(getenforce 2>&1)"
    echo "Android    : $(getprop ro.build.version.release) (SDK $(getprop ro.build.version.sdk))"
    echo "MIUI/OS    : $(getprop ro.mi.os.version.name) / $(getprop ro.build.version.incremental)"
    echo "Fingerprint: $(getprop ro.build.fingerprint)"
    echo "Product    : vendor.device=$(getprop ro.product.vendor.device) device=$(getprop ro.product.device) model=$(getprop ro.product.model)"
    echo ""
    echo "--- 1. Camera IMX989 files & SELinux contexts ---"
    for dir in /odm/lib64/camera /vendor/lib64/camera /vendor/odm/lib64/camera; do
      echo "[DIR] $dir (real=$(readlink -f "$dir" 2>/dev/null || echo missing))"
      if [ -d "$dir" ]; then
        ls -laZ "$dir" 2>&1 | grep -iE "imx989|total" | head -n 30
        sha256sum "$dir"/com.qti.sensor*imx989* 2>/dev/null || true
      fi
    done
    echo ""
    echo "--- 2. Active PID-1 mounts (camera / ksu / mi13) ---"
    grep -iE "camera|mi13|dcg16|odm" /proc/1/mountinfo 2>&1 || grep -iE "camera|mi13|dcg16|odm" /proc/mounts 2>&1
    echo ""
    echo "--- 3. Running camera services & processes ---"
    getprop | grep -iE "init\.svc\..*camera" 2>&1
    ps -AZ 2>&1 | grep -iE "camera|provider" | head -n 20
    echo ""
    echo "--- 4. dumpsys media.camera (camera count & IDs) ---"
    dumpsys media.camera 2>&1 | grep -iE "Number of camera|Camera [0-9]|Device [0-9]|Facing|Physical|ERROR|unavailable|Status" | head -n 40
    echo ""
    echo "--- 5. dcg_ops.log (recent) ---"
    tail -n 50 "$LOG_FILE" 2>/dev/null || echo "(no ops log yet)"
    echo ""
    echo "--- 6. SELinux avc denials (camera/odm/tmpfs/mi13) ---"
    dmesg 2>/dev/null | grep -iE "avc:.*(camera|odm|mi13|dcg|vendor_file|tmpfs|overlay)" | tail -n 50
    echo ""
    echo "--- 7. logcat -b crash (native/CamX crashes) ---"
    logcat -b crash -d -v time 2>/dev/null | tail -n 80
    echo ""
    echo "--- 8. logcat CamX/CHX/PDAF/dlopen/ERROR (excluding UI/perf spam) ---"
    logcat -d -v time 2>/dev/null | grep -vE "PanelView|TaskView|perf-hal-servic|RenderThread|traced_producer" | grep -E "CamX|CHIUSECASE|CHX|CHICORE|sensormodule|imx989|IMX989|PDAF|pdlib|RawPlain16|dlopen|CANNOT LINK|linker|SIGSEGV|SIGABRT|FATAL|CameraProvider|hal_camera|chromatix|raw14|0x2d|0x2D|Probe|probe|roleId|roleid" | tail -n 160
  } > "$DIAG_OUT" 2>&1
  chmod 0644 "$DIAG_OUT" 2>/dev/null || true
  echo "DIAG_SAVED=$DIAG_OUT SIZE=$(wc -c < "$DIAG_OUT" 2>/dev/null || echo 0)"
}

CMD="${1:-status}"
case "$CMD" in
  on)        mount_mode full "${2:-50}" "${3:-1}" ;;
  off)       do_off "${2:-1}" ;;
  testbin)   mount_mode bin "${2:-30}" "${3:-1}" ;;
  testso)    mount_mode so  "${2:-30}" "${3:-1}" ;;
  toggle)
    if [ "$(count_mounted)" -gt 0 ]; then do_off 1; else mount_mode full "${2:-50}" 1; fi
    ;;
  status)    do_status ;;
  diag)      do_diag ;;
  dumpstock) do_dumpstock ;;
  *)
    echo "Usage: $0 {on [50|30|30pda|30pdb]|off|testbin [30|50]|testso|toggle|status|diag|dumpstock}" >&2
    exit 2
    ;;
esac
