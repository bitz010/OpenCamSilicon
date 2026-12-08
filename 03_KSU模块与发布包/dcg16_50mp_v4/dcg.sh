#!/system/bin/sh

case "$0" in */*) MODDIR=${0%/*}/ ;; *) MODDIR=. ;; esac
MODDIR=$(readlink -f "$MODDIR") && [ -d "$MODDIR" ] || {
  echo 'ERROR=module-directory-unavailable' >&2
  exit 1
}
BUSYBOX=/data/adb/ksu/bin/busybox
TARGET=/vendor/lib64/mt6985
WORK=/mnt/ksu_x90_dcg16
LIBRARIES='libcam.halsensor.so libmtkcam_hal_core_utils.so libmtkcam_hal_android_device.so libcam.hal3a.v3.dng.so libmtkcam_metastore.so libmtkcam_hal_core_featurepolicy.so libcameracustom.so libcam.hal3a.afassitmgr.so libcam.afmgr.so libmtkcam.logicalmodule.so libccd.so libcam.halisp.v4l2.so libcam.halisp.imp.v4l2.so libfeature.mcnr.so libcam.hal3a.v3.ae.v4l2.so'
OVERLAY=x90-dcg16-v27
OVERLAY_LOWERDIR="lowerdir=$WORK/lower:$TARGET"
LEGACY_OVERLAY=x90-dcg16-v21
LEGACY_OVERLAY_V1=x90-dcg16
TMPFS=x90-dcg16-tmpfs
LEGACY_PROPERTY=persist.vendor.camera.maxRAWSizes
RESET_PROP=/data/adb/ksud
DRIVER=x90_dcg_helper_v4
FOREIGN_DRIVERS='x90_dcg_helper1 x90_dcg_helper'
MOTIONCAM=com.motioncam.pro
STATIC_CFG=/product/camera/jsons/StaticProjectConfig.json
CODECS_XML=/vendor/etc/media_codecs_c2.xml
VCF_PLATFORM=/vendor/lib64/libvcf_platform.so
SERVICES='camerahalserver camera3rd-provider-1-0 vivocameraserver cameraserver'
STOP_SERVICES='cameraserver vivocameraserver camera3rd-provider-1-0 camerahalserver'
CODEC_SERVICES='android-hardware-media-c2-hal-1-2 media'
STOP_CODEC_SERVICES='media android-hardware-media-c2-hal-1-2'
ALL_SERVICES="$CODEC_SERVICES $SERVICES"

. "$MODDIR/device.sh"
. "$MODDIR/motioncam.sh"

error() {
  echo "ERROR=$1" >&2
  exit 1
}

mode() {
  if [ -n "$(drivers_loaded "$DRIVER")" ]; then
    echo on
  else
    echo off
  fi
}

overlay_mounted() {
  local entry
  entry=$(mount_entry "$TARGET") && mount_owned "$TARGET" "$entry" || return 1
  case "${entry#* }" in "$OVERLAY "*) return 0 ;; *) return 1 ;; esac
}

module_state() {
  local target state=off
  if [ -n "$(drivers_loaded $FOREIGN_DRIVERS)" ]; then
    if [ "$(mode)" = on ]; then echo mixed; else echo foreign; fi
    return
  fi
  if [ "$(mode)" = on ]; then
    if overlay_mounted && mount_owned "$WORK" &&
      mount_owned "$STATIC_CFG" && mount_owned "$CODECS_XML" &&
      mount_owned "$VCF_PLATFORM" && mount_absent "$PROFILE_DIR"; then
      echo on
      return
    fi
    state=partial
  else
    for target in $MOUNT_TARGETS; do
      mount_absent "$target" || state=partial
    done
  fi
  echo "$state"
}

read_legacy_property() {
  local value rc=0 newline='
'
  value=$(
    "$RESET_PROP" resetprop "$@" "$LEGACY_PROPERTY" 2>&1
    rc=$?
    printf '.' || exit 2
    exit "$rc"
  ) || rc=$?
  case "$rc:$value" in
    "0:"*"$newline.") printf 'present:%s.' "${value%"$newline."}" ;;
    "1:resetprop: $LEGACY_PROPERTY not found."|"1:resetprop: $LEGACY_PROPERTY not found$newline.")
      printf absent ;;
    *) return 1 ;;
  esac
}

write_legacy_property() {
  local value
  if [ "$1" = absent ]; then
    "$RESET_PROP" resetprop -d "$LEGACY_PROPERTY"
  else
    value=${1#present:}
    "$RESET_PROP" resetprop -n "$LEGACY_PROPERTY" "${value%.}"
  fi
}

clear_legacy_property() {
  local entry module result saved
  entry=$(mount_entry "$TARGET") || return 1
  [ -n "$entry" ] || return 0
  mount_owned "$TARGET" "$entry" || { echo "UNOWNED_MOUNT=$TARGET" >&2; return 1; }
  case "${entry#* }" in "$LEGACY_OVERLAY "*|"$LEGACY_OVERLAY_V1 "*) ;; *) return 0 ;; esac
  [ "$previous_property" = present:55. ] || return 0
  for module in /data/adb/modules/*; do
    [ "$module" != "$MODDIR" ] && [ "$module" != /data/adb/modules/dcg16_50mp ] &&
      [ ! -e "$module/disable" ] &&
      [ ! -e "$module/remove" ] && [ -f "$module/system.prop" ] || continue
    grep -q '^[[:space:]]*persist\.vendor\.camera\.maxRAWSizes[[:space:]]*=' "$module/system.prop"
    result=$?
    [ "$result" = 0 ] && return 0
    [ "$result" = 1 ] || return 1
  done
  [ "$(read_legacy_property)" = "$previous_property" ] || return 1
  saved=$(read_legacy_property -P) || return 1
  [ "$saved" != "$previous_property" ] || return 0
  property_changed=true
  write_legacy_property "$saved" && [ "$(read_legacy_property)" = "$saved" ]
}

unmount_libraries() {
  unmount_owned "$TARGET" && unmount_owned "$WORK"
}

prepare_libraries() {
  local lib
  mkdir "$WORK/lower" &&
    chmod 0755 "$WORK/lower" &&
    copy_selinux_label "$TARGET" "$WORK/lower" || return 1
  for lib in $LIBRARIES; do
    cp "$MODDIR/payload/$lib" "$WORK/lower/$lib" &&
      chmod 0644 "$WORK/lower/$lib" &&
      copy_selinux_label "$TARGET/$lib" "$WORK/lower/$lib" || return 1
  done
  mount -t overlay "$OVERLAY" -o "ro,$OVERLAY_LOWERDIR" "$TARGET"
}

mount_libraries() {
  mount_absent "$TARGET" && mount_absent "$WORK" || return 1
  mkdir -p "$WORK" &&
    mount -t tmpfs -o rw,seclabel,mode=0755 "$TMPFS" "$WORK" &&
    prepare_libraries && overlay_mounted
}

# Return 0 for allowed/registered, 2 for disallowed/absent, and 1 for a failed probe.
camera_dump() {
  local producer_rc=0 result=0 confirmation actual
  dumpsys -t "$1" media.camera </dev/null > "$scratch/camera.dump" 2>&1 9>&- || producer_rc=$?
  confirmation=$(LC_ALL=C awk -v producer_rc="$producer_rc" -v probe="$2" -v allow_motioncam="$3" \
    -v motioncam="$MOTIONCAM" -v target_user="$motioncam_user" '
    { sub(/^[[:space:]]+/, ""); sub(/[[:space:]]+$/, "") }
    $0 == "" { next }
    { lines++ }
    $0 == "Can\047t find service: media.camera" { missing_service++; next }
    /^\*+ SERVICE .* DUMP (TIMEOUT|FAILED|ERROR)/ ||
    /^(Error|Failed|Failure|Permission (Denial|denied)|Exception|dumpsys:|DeadObjectException|DUMP TIMEOUT|DUMP ERROR)([[:space:]:]|$)/ ||
    /^(CameraService|Camera service).* (timed out|deadlocked|may be locked)/ ||
    /DEADLOCK|may be deadlocked|CameraStates in use/ { invalid = 1; next }

    $0 == "== Service global info: ==" {
      if (summary || section) invalid = 1
      summary = 1
      next
    }
    /^Active Camera Clients:/ {
      if (!summary || section || $0 != "Active Camera Clients:") invalid = 1
      section = 1
      next
    }
    /^Allowed user IDs:/ {
      if (section != 1 || list != "closed" ||
          $0 !~ /^Allowed user IDs:([[:space:]]*([0-9]+(,[[:space:]]*[0-9]+)*|<None>))?$/)
        invalid = 1
      section = 2
      next
    }
    section == 1 {
      if (list == "" && $0 == "[]") { list = "closed"; next }
      if (list == "" && $0 == "[") { list = "open"; next }
      if (list == "open" && $0 == "]" && records) { list = "closed"; next }
      if (list != "open" ||
          $0 !~ /^\(Camera ID: [^,[:space:]()]+, Cost: [0-9]+, PID: [0-9]+, Score: -?[0-9]+,[[:space:]]*State: -?[0-9]+[[:space:]]*User Id: [0-9]+, Client Package Name: [[:alnum:]_]+(\.[[:alnum:]_]+)*, Conflicting Client Devices: \{([[:alnum:]_.:\/-]+,[[:space:]]*)*([[:alnum:]_.:\/-]+)?\}\)$/) {
        invalid = 1
        next
      }
      records++
      user = $0
      sub(/^.*User Id: /, "", user)
      sub(/,.*/, "", user)
      package = $0
      sub(/^.*Client Package Name: /, "", package)
      sub(/,.*/, "", package)
      if (allow_motioncam != 1 || package != motioncam || user != target_user) disallowed = 1
      next
    }
    summary && !section {
      if (/^Number of camera devices: [0-9]+$/) {
        total_seen++
        total_count = $NF
        next
      }
      if (/^Number of normal camera devices: [0-9]+$/) {
        normal_seen++
        normal_count = $NF
        next
      }
      if (/^Number of public camera devices visible to API1: [0-9]+$/) {
        public_seen++
        public_count = $NF
        next
      }
      if (/^Device [0-9]+ maps to "[^"[:space:]]+"$/) {
        if (map_index[$2 + 0]++ || map_id[$NF]++) invalid = 1
        if ($NF == "\"0\"") registered = 1
        mappings++
        next
      }
      invalid = 1
    }
    function confirmed_negative() { print "confirmed"; exit 2 }
    END {
      if (probe == "stopped" && missing_service == 1 && lines == 1 &&
          (producer_rc == 0 || producer_rc == 1)) {
        print "service-missing"
        exit 2
      }
      if (producer_rc != 0 || invalid || missing_service || section != 2) exit 1
      if (summary != 1 || total_seen != 1 || normal_seen != 1 || public_seen != 1 ||
          normal_count + 0 > total_count + 0 || public_count + 0 > normal_count + 0 ||
          mappings + 0 != normal_count + 0) exit 1
      for (i = 0; i < normal_count + 0; i++)
        if (!(i in map_index)) exit 1
      if (probe == "clients") {
        if (disallowed) confirmed_negative()
        exit 0
      }
      if (probe == "initial") {
        if (disallowed) confirmed_negative()
        print (registered ? "true" : "false")
        exit 0
      }
      if (!registered) confirmed_negative()
    }
  ' "$scratch/camera.dump") || result=$?
  rm -f "$scratch/camera.dump" || return 1
  case "$result:$confirmation:$2" in
    0::*) [ "$2" != initial ]; return $? ;;
    0:true:initial|0:false:initial)
      initial_camera_registered=$confirmation
      return 0 ;;
    2:confirmed:stopped|2:service-missing:stopped)
      camera_service_unlisted &&
        actual=$(running_services) && [ -z "$actual" ] || return 1
      return 2 ;;
    2:confirmed:*) return 2 ;;
    *) return 1 ;;
  esac
}

# Binder receives a pipe while cat writes to the private scratch file.
run_timed_cmd() {
  local seconds=$1 out=$2 status=
  shift 2
  case "$seconds" in ''|0*|*[!0-9]*|??????????*) return 1 ;; esac
  rm -f "$out" "$out.rc" || return 1
  {
    "$BUSYBOX" timeout -k 2 "$seconds" "$@" </dev/null 2>&1 9>&-
    echo "$?" > "$out.rc"
  } | "$BUSYBOX" timeout -s KILL "$((seconds + 2))" /system/bin/cat > "$out" 9>&- ||
    { rm -f "$out.rc"; return 1; }
  [ -f "$out.rc" ] && IFS= read -r status < "$out.rc" || return 1
  rm -f "$out.rc" || return 1
  case "$status" in
    ''|*[!0-9]*) return 1 ;;
    *) return "$status" ;;
  esac
}

camera_service_unlisted() {
  local result=0
  run_timed_cmd 2 "$scratch/services.out" /system/bin/service list &&
    LC_ALL=C awk '
    NR == 1 && /^Found [0-9]+ services:$/ {
      header_seen = 1
      declared = $2
      next
    }
    /^[0-9]+\t[[:alnum:]_.\/-]+: \[[^][]*\]$/ {
      if ($1 + 0 != rows) invalid = 1
      rows++
      name = $0
      sub(/^[0-9]+\t/, "", name)
      sub(/:.*/, "", name)
      if (seen[name]++) invalid = 1
      next
    }
    { invalid = 1 }
    END {
      if (!invalid && header_seen == 1 && rows > 0 && rows == declared + 0 &&
          seen["activity"] && seen["package"] && !seen["media.camera"]) exit 0
      exit 1
    }
  ' "$scratch/services.out" || result=1
  rm -f "$scratch/services.out" || return 1
  return "$result"
}

camera_clients() {
  camera_dump 3 "${2:-clients}" "$1"
}

require_camera_clients() {
  camera_clients "$@"
  case "$?" in
    0) return 0 ;;
    2) error camera-in-use ;;
    *) error camera-status-unavailable ;;
  esac
}

running_services() {
  local svc status running=
  for svc in $ALL_SERVICES; do
    status=$(getprop "init.svc.$svc") || return 1
    case "$status" in
      running) running="${running:+$running }$svc" ;;
      stopped) ;;
      *) return 1 ;;
    esac
  done
  printf '%s\n' "$running"
}

wait_services() {
  local actual attempts=20
  while [ "$attempts" -gt 0 ]; do
    if actual=$(running_services) && [ "$actual" = "$1" ]; then
      return 0
    fi
    attempts=$((attempts - 1))
    sleep 0.25
  done
  actual=$(running_services) && [ "$actual" = "$1" ]
}

main_camera_registered() {
  camera_dump 1 "${1:-registration}" 0
}

stop_services() {
  local svc deadline status actual
  service_failure=
  for svc in $STOP_SERVICES $STOP_CODEC_SERVICES; do
    setprop ctl.stop "$svc" || service_failure=${service_failure:-stop-$svc}
  done
  [ -z "$service_failure" ] || return 1
  wait_services "" || { service_failure=wait-services-stopped; return 1; }

  # Confirm CameraService dropped the old provider before accepting a new registration.
  deadline=$((SECONDS + 5))
  while :; do
    main_camera_registered stopped
    status=$?
    [ "$status" = 2 ] && actual=$(running_services) && [ -z "$actual" ] && return 0
    [ "$SECONDS" -lt "$deadline" ] || { service_failure=wait-camera-absent; return 1; }
    sleep 0.25
  done
}

start_services() {
  local svc actual
  service_failure=
  for svc in $1; do
    actual=$(getprop "init.svc.$svc") || { service_failure=read-$svc; return 1; }
    [ "$actual" = running ] && continue
    setprop ctl.start "$svc" || { service_failure=start-$svc; return 1; }
    case "$svc" in android-hardware-media-c2-hal-1-2|vivocameraserver) sleep 1 ;; esac
  done
  wait_services "$1" || { service_failure=wait-services-running; return 1; }
}

wait_camera() {
  # Init reports running before the provider publishes camera 0.
  local deadline=$((SECONDS + 30))
  until main_camera_registered; do
    [ "$SECONDS" -lt "$deadline" ] || return 1
    sleep 0.5
  done
}

open_motioncam() {
  local rc=0
  run_timed_cmd 10 "$scratch/launch.out" /system/bin/cmd activity start -W --user "$motioncam_user" \
    -n "$MOTIONCAM/.LauncherActivity" || rc=$?
  cat "$scratch/launch.out"
  [ "$rc" = 0 ] && grep -qx 'Status: ok' "$scratch/launch.out"
}

resolve_motioncam_user() {
  run_timed_cmd 5 "$scratch/action.out" /system/bin/cmd activity get-current-user || return 1
  motioncam_user=$(awk '
    NR == 1 && /^[0-9]+$/ { user = $0 }
    END { if (NR != 1 || user == "") exit 1; print user }
  ' "$scratch/action.out")
}

motioncam_installed() {
  local result
  run_timed_cmd 5 "$scratch/action.out" /system/bin/cmd package list packages --user "$motioncam_user" "$MOTIONCAM" ||
    return 1
  result=$(LC_ALL=C awk -v package="package:$MOTIONCAM" '
    !/^package:[[:alnum:]_]+(\.[[:alnum:]_]+)*$/ { invalid = 1 }
    $0 == package { found++ }
    END { if (invalid || found > 1) exit 1; print (found ? "installed" : "absent") }
  ' "$scratch/action.out") || return 1
  case "$result" in installed) return 0 ;; absent) return 2 ;; *) return 1 ;; esac
}

stop_motioncam() {
  run_timed_cmd 5 "$scratch/action.out" /system/bin/cmd activity force-stop --user "$motioncam_user" "$MOTIONCAM" &&
    [ ! -s "$scratch/action.out" ]
}

set_mode() {
  local driver failed=0
  case "$1" in
    on)
      [ -z "$(drivers_loaded $FOREIGN_DRIVERS)" ] || return 1
      [ "$(mode)" = on ] || insmod "$MODDIR/payload/x90_dcg_helper1.ko" || return 1
      [ -z "$(drivers_loaded $FOREIGN_DRIVERS)" ] && [ "$(mode)" = on ]
      ;;
    off)
      for driver in $(drivers_loaded "$DRIVER" $FOREIGN_DRIVERS); do
        rmmod "$driver" || { echo "RMMOD_FAILED=$driver" >&2; failed=1; }
      done
      [ "$failed" = 0 ] && [ -z "$(drivers_loaded "$DRIVER" $FOREIGN_DRIVERS)" ]
      ;;
  esac
}

driver_reboot_required() {
  local marker=$MODDIR/.dcg16-reboot-required boot
  if ! { [ ! -L "$marker" ] && { [ ! -e "$marker" ] || [ -f "$marker" ]; } &&
         boot=$(read_hot_install_boot) && printf '%s\n' "$boot" > "$marker"; }; then
    echo 'ERROR=reboot-marker-write-failed' >&2
  fi
  report_state
  echo 'UPDATE=reboot-required'
  echo "ERROR=$1" >&2
  exit 2
}

apply_mode() {
  clear_legacy_property && unmount_profiles && unmount_libraries || return 1
  [ "$1" = off ] || { mount_libraries && mount_profiles && set_mode on; }
}

snapshot_mounts() {
  local target entry slot backup result
  for target in $MOUNT_TARGETS; do
    entry=$(mount_entry "$target") || { echo "MOUNT_OWNERSHIP_UNVERIFIED=$target" >&2; return 1; }
    [ -n "$entry" ] || continue
    mount_owned "$target" "$entry" || { echo "UNOWNED_MOUNT=$target" >&2; return 1; }
    slot=$snapshot/${target##*/}
    printf '%s\n' "${entry#* }" > "$slot.info" || return 1
    if [ -d "$target" ]; then
      no_nested_mounts "$target" && mkdir "$slot" || return 1
    else
      : > "$slot" || return 1
    fi
    # Record the bind before allowing a signal to trigger snapshot cleanup.
    signal_deferred=true
    result=0
    mount --bind "$target" "$slot" &&
      backup=$(mount_entry "$slot") && [ "${backup#* }" = "${entry#* }" ] &&
      printf '%s\n' "$backup" > "$slot.bind" &&
      "$BUSYBOX" mount --make-private "$slot" &&
      [ "$(mount_entry "$target")" = "$entry" ] || result=1
    resume_transaction_signals
    [ "$result" = 0 ] || return 1
  done
}

cleanup_snapshot() {
  local slot target entry backup failed=0
  [ -n "$snapshot" ] || return 0
  for target in $MOUNT_TARGETS; do
    slot=$snapshot/${target##*/}
    [ -e "$slot" ] || [ -L "$slot" ] || continue
    entry=$(mount_entry "$slot") || { failed=1; continue; }
    [ -n "$entry" ] || continue
    IFS= read -r backup < "$slot.bind" && [ "$entry" = "$backup" ] &&
      { [ ! -d "$slot" ] || no_nested_mounts "$slot"; } &&
      umount -l "$slot" && mount_absent "$slot" || failed=1
  done
  [ "$failed" = 0 ] || return 1
  for target in $MOUNT_TARGETS; do
    slot=$snapshot/${target##*/}
    if [ -d "$slot" ]; then rmdir "$slot" || return 1; else rm -f "$slot" || return 1; fi
    rm -f "$slot.info" "$slot.bind" || return 1
  done
  rm -f "$snapshot/transaction.info" && rmdir "$snapshot" || return 1
  snapshot=
}

restore_mounts() {
  local target entry saved slot backup recorded
  # Detach changed binds before replacing their original backing tmpfs.
  for target in $MOUNT_TARGETS; do
    slot=$snapshot/${target##*/}
    saved=
    [ ! -f "$slot.info" ] || IFS= read -r saved < "$slot.info" || return 1
    entry=$(mount_entry "$target") || return 1
    if [ "${entry#* }" != "$saved" ]; then
      unmount_owned "$target" || return 1
    fi
  done
  for target in "$WORK" "$TARGET" $BIND_TARGETS; do
    slot=$snapshot/${target##*/}
    [ -f "$slot.info" ] || continue
    entry=$(mount_entry "$target") || return 1
    if [ -z "$entry" ]; then
      IFS= read -r saved < "$slot.info" &&
        IFS= read -r recorded < "$slot.bind" &&
        backup=$(mount_entry "$slot") && [ "$backup" = "$recorded" ] &&
        [ "${backup#* }" = "$saved" ] && mount --bind "$slot" "$target" &&
        entry=$(mount_entry "$target") && [ "${entry#* }" = "$saved" ] || return 1
    fi
  done
}

snapshot_mounts_match() {
  local target entry saved slot
  for target in $MOUNT_TARGETS; do
    slot=$snapshot/${target##*/}
    saved=
    [ ! -f "$slot.info" ] || IFS= read -r saved < "$slot.info" || return 1
    entry=$(mount_entry "$target") && [ "${entry#* }" = "$saved" ] || return 1
  done
}

snapshot_restored() {
  snapshot_mounts_match && [ "$(module_state)" = "$state" ] &&
    [ "$(mode)" = "$previous_mode" ] && [ "$(read_legacy_property)" = "$previous_property" ]
}

restore_services() {
  start_services "$previous_services"
}

rollback_transaction() {
  local service_failure current_property
  recovery_step=stop-services
  stop_services || { recovery_step=${service_failure:-$recovery_step}; return 1; }
  if [ "$transaction_phase" = switching ]; then
    if [ "$previous_mode" = off ]; then
      recovery_step=unload-helper
      set_mode off || driver_reboot_required driver-unload-failed
    fi
    recovery_step=restore-mounts
    restore_mounts && snapshot_mounts_match || return 1
    recovery_step=restore-property
    if "$property_changed"; then
      current_property=$(read_legacy_property) || return 1
      if [ "$current_property" != "$previous_property" ]; then
        write_legacy_property "$previous_property" &&
          [ "$(read_legacy_property)" = "$previous_property" ] || return 1
      fi
    fi
    recovery_step=restore-helper
    set_mode "$previous_mode" || return 1
  fi
  recovery_step=verify-backing-state
  snapshot_restored || return 1
  recovery_step=restore-services
  restore_services || { recovery_step=${service_failure:-$recovery_step}; return 1; }
  recovery_step=wait-camera-registration
  if "$initial_camera_registered"; then wait_camera || return 1; fi
  transaction_phase=rolled-back
}

transaction_failed() {
  trap '' INT TERM HUP
  if rollback_transaction; then
    printf 'ERROR=%s-rolled-back\n' "$1" >&2
    exit "${2:-1}"
  fi
  transaction_phase=recovery-failed
  printf 'ERROR=camera-recovery-failed\nCAUSE=%s\nRECOVERY_STEP=%s\nSNAPSHOT=%s\n' \
    "$1" "$recovery_step" "$snapshot" >&2
  exit 2
}

transaction_exit() {
  local rc=$1
  trap - EXIT
  trap '' INT TERM HUP
  if [ -n "$scratch" ]; then
    rm -f "$scratch/camera.dump" \
      "$scratch/services.out" "$scratch/action.out" "$scratch/launch.out" \
      "$scratch/services.out.rc" "$scratch/action.out.rc" "$scratch/launch.out.rc" || {
      printf 'ERROR=probe-cleanup-failed\nPHASE=%s\nTEMP_DIR=%s\n' "$transaction_phase" "$scratch" >&2
      [ "$rc" -ne 0 ] || rc=1
    }
    if [ "$transaction_phase" != recovery-failed ]; then
      if ! cleanup_snapshot || ! rmdir "$scratch"; then
        printf 'ERROR=mount-snapshot-cleanup-failed\nPHASE=%s\nSNAPSHOT=%s\n' \
          "$transaction_phase" "${snapshot:-$scratch}" >&2
        [ "$rc" -ne 0 ] || rc=1
      fi
    fi
  fi
  exit "$rc"
}

transaction_signal() {
  if "$signal_deferred"; then
    if [ -z "$pending_signal" ]; then pending_signal=$1 pending_signal_rc=$2; fi
    return 0
  fi
  case "$transaction_phase" in
    services|switching) transaction_failed "interrupted-$1" "$2" ;;
    legacy-unloaded) driver_reboot_required "interrupted-$1" ;;
  esac
  printf 'ERROR=interrupted-%s\n' "$1" >&2
  exit "$2"
}

resume_transaction_signals() {
  signal_deferred=false
  [ -z "$pending_signal" ] || transaction_signal "$pending_signal" "$pending_signal_rc"
}

report_state() {
  local drivers
  drivers=$(drivers_loaded "$DRIVER" $FOREIGN_DRIVERS)
  echo "STATE=$(module_state)"
  echo "DRIVERS=${drivers:-none}"
}

command=$1
case "$command" in
  status|on|off|restart|hot-install) ;;
  *) error invalid-command ;;
esac
supported_device || error unsupported-device
self_ns=$(readlink /proc/self/ns/mnt) && init_ns=$(readlink /proc/1/ns/mnt) &&
  [ -n "$self_ns" ] && [ -n "$init_ns" ] || error mount-namespace-unavailable
if [ "$self_ns" != "$init_ns" ]; then
  exec /system/bin/nsenter -t 1 -m /system/bin/sh "$MODDIR/dcg.sh" "$command"
  error mount-namespace-enter-failed
fi

umask 077
. "$MODDIR/hot-install.sh"

run_locked() {
  if [ "$command" = status ]; then
    attempts=12
    while :; do
      take_lock -s
      case "$?" in 0) break ;; 2) ;; *) error lock-failed ;; esac
      attempts=$((attempts - 1))
      [ "$attempts" -gt 0 ] || error busy
      sleep 0.25
    done
  else
    take_lock
    case "$?" in 0) ;; 2) error busy ;; *) error lock-failed ;; esac
  fi
  [ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] &&
    [ ! -L "$MODDIR/disable" ] && [ ! -L "$MODDIR/remove" ] || error module-disabled

  if [ "$command" = status ]; then
    report_state
    if hot_install_pending; then echo 'UPDATE=reboot-required'; fi
    exit 0
  fi

  if [ "$command" = hot-install ]; then
    finish_hot_install
    exit $?
  fi
  foreign=$(drivers_loaded $FOREIGN_DRIVERS)
  if [ -n "$foreign" ] && [ "$command" != off ]; then
    report_state
    error foreign-driver-loaded
  fi
  hot_install_pending
  [ "$?" = 1 ] || { [ "$command" = off ] && [ -n "$foreign" ]; } || error reboot-required

  state=$(module_state)
  if [ "$command" = "$state" ]; then
    report_state
    exit 0
  fi

  previous_mode=$(mode)
  desired=$command
  [ "$command" = restart ] && desired=$previous_mode

  transaction_phase=preflight
  scratch=
  snapshot=
  signal_deferred=true
  pending_signal=
  trap 'transaction_exit "$?"' EXIT
  trap 'transaction_signal INT 130' INT
  trap 'transaction_signal TERM 143' TERM
  trap 'transaction_signal HUP 129' HUP
  scratch=$(mktemp -d /dev/.x90_dcg16.XXXXXX) || error private-temp-unavailable
  resume_transaction_signals
  resolve_motioncam_user || error motioncam-user-unavailable
  require_camera_clients 1 initial
  previous_services=$(running_services) || error service-state-unavailable
  previous_property=$(read_legacy_property) || error legacy-property-state-unavailable
  property_changed=false
  motioncam_installed
  case "$?" in
    0) installed=true ;;
    2) installed=false ;;
    *) error motioncam-package-lookup-failed ;;
  esac
  if [ "$command" = restart ] && ! "$installed"; then
    error motioncam-missing
  fi

  transaction_phase=snapshot
  signal_deferred=true
  mkdir "$scratch/snapshot" || error mount-snapshot-failed
  snapshot=$scratch/snapshot
  resume_transaction_signals
  snapshot_mounts || error mount-snapshot-failed
  snapshot_restored || error mount-state-changed
  printf 'state=%s\nmode=%s\nservices=%s\nproperty=%s\ninitial_camera_registered=%s\n' \
    "$state" "$previous_mode" "$previous_services" "$previous_property" "$initial_camera_registered" \
    > "$snapshot/transaction.info" || error mount-snapshot-failed

  if "$installed"; then
    require_camera_clients 1
    stop_motioncam || error motioncam-stop-failed
  fi
  require_camera_clients 0
  transaction_phase=services
  stop_services || transaction_failed camera-stop-failed
  transaction_phase=switching
  if [ "$desired" = off ]; then
    # A failed unload may leave a mixed generation. Keep services stopped.
    signal_deferred=true
    set_mode off || driver_reboot_required driver-unload-failed
    if [ -n "$foreign" ]; then transaction_phase=legacy-unloaded; fi
    resume_transaction_signals
  fi
  if ! { apply_mode "$desired" && [ "$(module_state)" = "$desired" ]; }; then
    [ -z "$foreign" ] || driver_reboot_required legacy-cleanup-failed
    transaction_failed dcg-switch-failed
  fi
  if ! { start_services "$ALL_SERVICES" && wait_camera; }; then
    [ -z "$foreign" ] || driver_reboot_required camera-start-failed
    transaction_failed camera-start-failed
  fi
  transaction_phase=committed
  report_state
  # Closing DCG restores the stock provider and leaves the caller in KernelSU.
  if [ "$command" != off ] && "$installed"; then
    open_motioncam || error motioncam-start-failed-post-commit
  fi
  exit 0
}

run_locked 9>>/dev/.x90_dcg16.lock || error lock-failed
