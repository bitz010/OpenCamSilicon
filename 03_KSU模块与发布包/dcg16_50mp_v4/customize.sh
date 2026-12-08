#!/system/bin/sh

[ "$KSU" = true ] || abort '! Install this ZIP in KernelSU Manager.'
module_root=$(readlink -f "$MODPATH") || abort '! Cannot resolve module directory.'
[ -n "$module_root" ] || abort '! Cannot resolve module directory.'
for f in customize.sh device.sh dcg.sh motioncam.sh hot-install.sh payload/calibrate-motioncam; do
  file=$module_root/$f
  [ -f "$file" ] && [ ! -L "$file" ] && [ "$(readlink -f "$file")" = "$file" ] ||
    abort "! Missing or unsafe required file: $f"
  chown 0:0 "$file" && chmod 0755 "$file" || abort "! Cannot set permissions: $f"
done
. "$module_root/device.sh"
supported_device || abort '! Unsupported vivo X90 Pro firmware or kernel.'

verify_payload() (
  local required file count=0
  required='StaticProjectConfig.json calibrate-motioncam libcam.afmgr.so libcam.hal3a.afassitmgr.so
libcam.hal3a.v3.ae.v4l2.so libcam.hal3a.v3.dng.so libcam.halisp.imp.v4l2.so libcam.halisp.v4l2.so
libcam.halsensor.so libcameracustom.so libccd.so libfeature.mcnr.so libmtkcam.logicalmodule.so
libmtkcam_hal_android_device.so libmtkcam_hal_core_featurepolicy.so libmtkcam_hal_core_utils.so
libmtkcam_metastore.so libvcf_platform.so media_codecs_c2.xml x90_dcg_helper1.ko'
  [ ! -L "$module_root/payload" ] || exit 1
  cd "$module_root/payload" || exit 1
  [ -f SHA256SUMS ] && [ ! -L SHA256SUMS ] || exit 1
  set -- $required
  for file do
    [ -f "$file" ] && [ ! -L "$file" ] || exit 1
  done
  for file in ./* ./.[!.]* ./..?*; do
    [ -e "$file" ] || [ -L "$file" ] || continue
    [ -f "$file" ] && [ ! -L "$file" ] || exit 1
    [ "$file" = ./SHA256SUMS ] || count=$((count + 1))
  done
  [ "$count" -eq "$#" ] || exit 1
  awk -v required="$*" '
    BEGIN {
      remaining = split(required, names, " ")
      for (i = 1; i <= remaining; i++) path[names[i]] = 1
    }
    {
      hash = substr($0, 1, 64)
      sep = substr($0, 65, 2)
      name = substr($0, 67)
      if (length(hash) != 64 || hash ~ /[^[:xdigit:]]/ ||
          (sep != "  " && sep != " *") || !(name in path)) exit 1
      delete path[name]
      remaining--
    }
    END { if (remaining != 0) exit 1 }
  ' SHA256SUMS && sha256sum -c SHA256SUMS
)
verify_payload || abort '! Payload integrity check failed.'
ui_print '- DCG starts off. Enabling mounts Virtual Camera ID 9 (64/15408 DCG16) while ID 0 stays Stock 10-bit.'

# KernelSU replaces the live directory before running a hot-install hook.
# Check the installed generation here while MODPATH still names the staged one.
. "$module_root/hot-install.sh"
export MODULE_HOT_INSTALL_REQUEST=false
unset MODULE_HOT_RUN_SCRIPT
if [ "${KSU_HAS_HOT_INSTALL:-}" = true ] && prepare_hot_install "$module_root"; then
  export MODULE_HOT_INSTALL_REQUEST=true
  export MODULE_HOT_RUN_SCRIPT=hot-install.sh
else
  ui_print '- Reboot to finish the DCG update safely.'
fi
