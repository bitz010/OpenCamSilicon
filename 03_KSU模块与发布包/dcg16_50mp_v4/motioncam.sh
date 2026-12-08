#!/system/bin/sh

PROFILE_DIR=/data/user/0/com.motioncam.pro/files/settings/lens_profiles/back_24mm_4f7637ba
BIND_TARGETS="$PROFILE_DIR $STATIC_CFG $CODECS_XML $VCF_PLATFORM"
MOUNT_TARGETS="$BIND_TARGETS $TARGET $WORK"

# The workspace and legacy app directory can be missing on a fresh install.
optional_mount_target() {
  [ "$1" = "$WORK" ] || [ "$1" = "$PROFILE_DIR" ]
}

missing_mount_target() {
  local diagnostic rc=0
  [ ! -e "$1" ] && [ ! -L "$1" ] || return 1
  diagnostic=$(LC_ALL=C ls -d "$1" 2>&1) || rc=$?
  [ "$rc" -ne 0 ] && [ "$diagnostic" = "ls: $1: No such file or directory" ]
}

# Report the visible exact mount: ID, source, root, device, type, flags, super options, count.
# A shadowed row, unreadable path, or malformed mount record is an error.
mount_entry() {
  local target anchor=$1 suffix= missing=0 mount_path
  if optional_mount_target "$1" && missing_mount_target "$1"; then
    missing=1
    while missing_mount_target "$anchor"; do
      [ "$anchor" != / ] || return 1
      suffix=/${anchor##*/}$suffix
      anchor=${anchor%/*}
      [ -n "$anchor" ] || anchor=/
    done
  fi
  target=$(readlink -f "$anchor") && [ -n "$target" ] || return 1
  mount_path=$target
  [ "$missing" = 0 ] || mount_path=${target%/}$suffix
  (
    LC_ALL=C awk -v target="$mount_path" -v missing="$missing" '
    FILENAME == ARGV[1] {
      if ($1 == "mnt_id:" && NF == 2 && $2 ~ /^[0-9]+$/) { id = $2; ids++ }
      next
    }
    {
      rows++
      if (NF < 10 || $(NF - 3) != "-" || $1 !~ /^[0-9]+$/ ||
          $2 !~ /^[0-9]+$/ || $3 !~ /^[0-9]+:[0-9]+$/ ||
          $4 !~ /^\// || $5 !~ /^\//) invalid = 1
      if ($1 == id) visible++
    }
    $5 == target {
      count++
      if ($1 == id) {
        if (length($0) > 4096) invalid = 1
        entry = $1 " " $(NF - 1) " " $4 " " $3 " " $(NF - 2) " " $6 " " $NF
      }
    }
    END {
      if (invalid || !rows || ids != 1 || visible != 1 ||
          (count && (missing == 1 || entry == ""))) exit 1
      if (count) print entry, count
    }
    ' /proc/self/fdinfo/8 /proc/self/mountinfo 8<&8
  ) 8<"$target"
}

mount_absent() {
  local entry
  entry=$(mount_entry "$1") && [ -z "$entry" ]
}

mount_owned() {
  local target=$1 entry source root device fstype flags options
  local work_entry work_device expected_root
  local IFS=' '
  if [ "$#" = 2 ]; then
    entry=$2
  else
    entry=$(mount_entry "$target") || return 1
  fi
  # mount_entry emits a bounded, space-delimited record with escaped paths.
  set -f
  set -- $entry
  set +f
  [ "$#" = 8 ] && [ "$8" = 1 ] || return 1
  source=$2 root=$3 device=$4 fstype=$5 flags=$6 options=$7
  case "$target" in
    "$TARGET")
      [ "$fstype" = overlay ] && [ "$root" = / ] || return 1
      case ",$flags," in *,rw,*) return 1 ;; *,ro,*) ;; *) return 1 ;; esac
      case ",$options," in
        *,lowerdir=*,lowerdir=*|*,upperdir=*|*,workdir=*|*,rw,*) return 1 ;;
      esac
      case "$source" in
        "$OVERLAY"|"$LEGACY_OVERLAY"|"$LEGACY_OVERLAY_V1")
          case ",$options," in *,"$OVERLAY_LOWERDIR",*) return 0 ;; esac
          ;;
      esac
      ;;
    "$WORK")
      [ "$fstype" = tmpfs ] && [ "$source" = "$TMPFS" ] && [ "$root" = / ]
      return $?
      ;;
    "$STATIC_CFG"|"$CODECS_XML"|"$VCF_PLATFORM"|"$PROFILE_DIR")
      expected_root=/${target##*/}
      [ "$target" != "$PROFILE_DIR" ] || expected_root=/motioncam
      [ "$fstype" = tmpfs ] && [ "$source" = "$TMPFS" ] && [ "$root" = "$expected_root" ] ||
        return 1
      work_entry=$(mount_entry "$WORK") && mount_owned "$WORK" "$work_entry" || return 1
      work_device=${work_entry#* }
      work_device=${work_device#* }
      work_device=${work_device#* }
      [ "$device" = "${work_device%% *}" ]
      return $?
      ;;
  esac
  return 1
}

no_nested_mounts() {
  local target
  target=$(readlink -f "$1") || return 1
  awk -v prefix="$target/" '
    index($5, prefix) == 1 { found = 1 }
    END { exit (NR == 0 || found) }
  ' /proc/self/mountinfo
}

unmount_owned() {
  local entry
  entry=$(mount_entry "$1") || { echo "MOUNT_OWNERSHIP_UNVERIFIED=$1" >&2; return 1; }
  [ -n "$entry" ] || return 0
  mount_owned "$1" "$entry" || { echo "UNOWNED_MOUNT=$1" >&2; return 1; }
  [ ! -d "$1" ] || no_nested_mounts "$1" || return 1
  umount -l "$1" && mount_absent "$1"
}

unmount_profiles() {
  local target failed=0
  for target in $BIND_TARGETS; do
    unmount_owned "$target" || failed=1
  done
  return "$failed"
}

mount_profiles() {
  local target file
  mount_absent "$PROFILE_DIR" || return 1
  for target in "$STATIC_CFG" "$CODECS_XML" "$VCF_PLATFORM"; do
    mount_absent "$target" || return 1
    file=${target##*/}
    cp "$MODDIR/payload/$file" "$WORK/$file" &&
      chmod 0644 "$WORK/$file" &&
      copy_selinux_label "$target" "$WORK/$file" &&
      mount --bind "$WORK/$file" "$target" &&
      mount_owned "$target" || return 1
  done
}

selinux_label() {
  local listing
  listing=$(ls -Zd "$1") || return 1
  echo "$listing" | awk '
    NR == 1 && $1 ~ /^[^:[:space:]]+:[^:[:space:]]+:[^:[:space:]]+:[^[:space:]]+$/ { label = $1 }
    END { if (NR != 1 || label == "") exit 1; print label }
  '
}

copy_selinux_label() {
  local label effective
  label=$(selinux_label "$1") && chcon "$label" "$2" &&
    effective=$(selinux_label "$2") && [ "$effective" = "$label" ]
}
