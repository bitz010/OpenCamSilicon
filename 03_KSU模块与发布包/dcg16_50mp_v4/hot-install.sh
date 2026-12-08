#!/system/bin/sh

drivers_loaded() {
  local driver loaded=
  for driver in "$@"; do
    [ ! -e "/sys/module/$driver" ] || loaded="${loaded:+$loaded }$driver"
  done
  printf '%s\n' "$loaded"
}

hot_install_idle() {
  local displaced metamodule=/data/adb/metamodule resolved diagnostic
  # KernelSU stashes the replaced generation here before calling the hook.
  for displaced in /data/adb/ksu/hot_install_trash/dcg16_50mp.*; do
    [ ! -e "$displaced" ] && [ ! -L "$displaced" ] || return 1
  done
  [ -z "$(drivers_loaded x90_dcg_helper_v4 x90_dcg_helper1 x90_dcg_helper)" ] &&
    [ ! -e /data/adb/modules/dcg16_meta ] && [ ! -L /data/adb/modules/dcg16_meta ] &&
    [ ! -e /data/adb/modules_update/dcg16_meta ] && [ ! -L /data/adb/modules_update/dcg16_meta ] ||
    return 1
  if [ -e "$metamodule" ] || [ -L "$metamodule" ]; then
    resolved=$(readlink -f "$metamodule") && [ -n "$resolved" ] && [ -d "$resolved" ] &&
      [ "$resolved" != /data/adb/modules/dcg16_meta ] || return 1
  else
    diagnostic=$(LC_ALL=C ls -d "$metamodule" 2>&1) && return 1
    [ "$diagnostic" = "ls: $metamodule: No such file or directory" ] || return 1
  fi
  LC_ALL=C awk '
    function mount_options(options) {
      return options ~ /^(ro|rw)(,[^,[:space:]]+)*$/
    }
    {
      separator = NF - 3
      if (NF < 10 || $separator != "-" ||
          $1 !~ /^[1-9][0-9]*$/ || seen[$1]++ ||
          $2 !~ /^[0-9]+$/ || $3 !~ /^[0-9]+:[0-9]+$/ ||
          $4 !~ /^\// || $5 !~ /^\// || !mount_options($6) ||
          $(NF - 2) !~ /^[[:alnum:]_.-]+$/ || $(NF - 1) == "-" ||
          !mount_options($NF)) {
        invalid = 1
        next
      }
      for (i = 7; i < separator; i++)
        if ($i != "unbindable" && $i !~ /^[[:alnum:]_]+:[^[:space:]]+$/) invalid = 1
      if ($5 == "/") root = 1
    }
    $5 == "/mnt/ksu_x90_dcg16" || $5 == "/mnt/ksu_dcg16_ov" ||
    $4 == "/data/adb/modules/dcg16_meta" || $5 == "/data/adb/modules/dcg16_meta" ||
    index($4, "/data/adb/modules/dcg16_meta/") == 1 ||
    index($5, "/data/adb/modules/dcg16_meta/") == 1 ||
    index($5, "/mnt/ksu_x90_dcg16/") == 1 ||
    index($5, "/mnt/ksu_dcg16_ov/") == 1 { active = 1 }
    {
      source = $(NF - 1)
      if (source == "x90-dcg16-tmpfs" || source == "x90-dcg16" ||
          source == "x90-dcg16-v21" || source == "x90-dcg16-v27" ||
          ($5 == "/vendor/lib64" && $(NF - 2) == "overlay" && source == "KSU"))
        active = 1
    }
    END { exit (!root || invalid || active) }
  ' "$1"
}

read_hot_install_boot() {
  local boot
  IFS= read -r boot < /proc/sys/kernel/random/boot_id && [ -n "$boot" ] || return 1
  printf '%s\n' "$boot"
}

# 0 means current boot, 1 means no pending update, 2 means unusable marker.
hot_install_pending() {
  local marker=$MODDIR/.dcg16-reboot-required boot staged
  [ -e "$marker" ] || [ -L "$marker" ] || return 1
  [ -f "$marker" ] && [ ! -L "$marker" ] && [ -s "$marker" ] || return 2
  boot=$(read_hot_install_boot) || return 2
  staged=$(LC_ALL=C awk '
    NR == 1 && /^[[:xdigit:]-]+$/ && split($0, parts, "-") == 5 &&
    length(parts[1]) == 8 && length(parts[2]) == 4 && length(parts[3]) == 4 &&
    length(parts[4]) == 4 && length(parts[5]) == 12 {
      id = $0
    }
    END { if (NR != 1 || id == "") exit 1; print id }
  ' "$marker") || return 2
  [ "$boot" = "$staged" ]
}

take_lock() {
  local diagnostic rc=0
  diagnostic=$(LC_ALL=C "$BUSYBOX" flock -n "$@" 9 2>&1 9>&9) || rc=$?
  case "$rc:$diagnostic" in
    0:) return 0 ;;
    1:|1:*'Resource temporarily unavailable') return 2 ;;
  esac
  [ -z "$diagnostic" ] || echo "$diagnostic" >&2
  return 1
}

prepare_hot_install() (
  local live=/data/adb/modules/dcg16_50mp marker=$1/.dcg16-reboot-required boot
  local BUSYBOX=/data/adb/ksu/bin/busybox
  [ "${KSU_HAS_HOT_INSTALL:-}" = true ] || exit 1
  [ ! -e "$live" ] && [ ! -L "$live" ] || exit 1
  umask 077
  exec 9>>/dev/.x90_dcg16.lock || exit 1
  take_lock || exit 1
  [ ! -e "$live" ] && [ ! -L "$live" ] &&
    hot_install_idle /proc/1/mountinfo &&
    boot=$(read_hot_install_boot) && [ ! -e "$marker" ] && [ ! -L "$marker" ] &&
    printf '%s\n' "$boot" > "$marker"
)

finish_hot_install() {
  # dcg.sh calls this in init's mount namespace with its exclusive lock held.
  local marker=$MODDIR/.dcg16-reboot-required boot
  if hot_install_pending &&
    [ "$(module_state)" = off ] && hot_install_idle /proc/self/mountinfo &&
    rm -f "$marker"; then
    report_state
    return 0
  fi
  if ! hot_install_pending; then
    if [ ! -L "$marker" ] && { [ ! -e "$marker" ] || [ -f "$marker" ]; } &&
      boot=$(read_hot_install_boot) && printf '%s\n' "$boot" > "$marker"; then
      :
    else
      echo 'ERROR=reboot-marker-write-failed' >&2
    fi
  fi
  echo 'UPDATE=reboot-required'
  echo '- Reboot to finish the DCG update safely.'
  report_state
  return 2
}

if [ "${0##*/}" = hot-install.sh ]; then
  case "$0" in */*) hook_dir=${0%/*}/ ;; *) hook_dir=. ;; esac
  hook_dir=$(readlink -f "$hook_dir") && [ -d "$hook_dir" ] || {
    echo 'ERROR=module-directory-unavailable' >&2
    exit 1
  }
  exec /system/bin/sh "$hook_dir/dcg.sh" hot-install
fi
