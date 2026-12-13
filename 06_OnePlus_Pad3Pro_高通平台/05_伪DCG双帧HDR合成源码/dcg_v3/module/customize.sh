#!/system/bin/sh
# KSU provides MODPATH, ui_print, abort, set_perm.
DONOR=a2de3f8a53c52139e3d2d0d6f089de1deddfcdc371a570568a7d7c942289572f
OLD_SHIM=95f2319a053576d3cb3c5bbb615fe97d6a43fe4095b6d9791a45739957696894
DEVICE=4fef3bb6bd9c2b314a1b5d22b9f8e86ca8475af805461a362bcef303ca84344f
CAMERA=e039061b641be9c96593a7a19338a38bc5ee753962e5235d42f39e90469c7b11
hash_file() { sha256sum "$1" 2>/dev/null | cut -d ' ' -f 1; }
ui_print '- Simulated DCG 3.0: checking exact vendor binaries'
[ "$(hash_file /vendor/lib64/camx.device-impl.so)" = "$DEVICE" ] || abort 'Unsupported camera device ABI'
[ "$(hash_file /vendor/lib64/hw/camera.qcom.so)" = "$CAMERA" ] || abort 'Unsupported camera3 HAL binary'
[ -f "$MODPATH/system/vendor/lib64/libdcg_provider_real.so" ] || abort 'Missing bundled donor'
[ "$(hash_file "$MODPATH/system/vendor/lib64/libdcg_provider_real.so")" = "$DONOR" ] || abort 'Unsupported donor hash'
[ -f "$MODPATH/payload.sha256" ] || abort 'Missing build payload manifest'
(cd "$MODPATH" && sha256sum -c payload.sha256) || abort 'Payload checksum failure'
NEW_SHIM=$(hash_file "$MODPATH/system/vendor/lib64/camx.provider-impl.so")
[ -n "$NEW_SHIM" ] || abort 'Missing provider payload'
CURRENT=$(hash_file /vendor/lib64/camx.provider-impl.so)
case "$CURRENT" in "$DONOR"|"$OLD_SHIM"|"$NEW_SHIM") ;; *) abort 'Vendor provider binary mismatch: only audited OPD2513 binary is supported';; esac
ui_print '- Vendor ABI matched; marketing model is not used as compatibility proof'
set_perm_recursive "$MODPATH" 0 0 0755 0644
for script in control.sh service.sh post-fs-data.sh uninstall.sh; do set_perm "$MODPATH/$script" 0 0 0755; done
set_perm "$MODPATH/system/vendor/lib64/camx.provider-impl.so" 0 0 0644 u:object_r:vendor_file:s0
set_perm "$MODPATH/system/vendor/lib64/libdcg_provider_real.so" 0 0 0644 u:object_r:vendor_file:s0
ui_print '- Default enhancement is disabled. Reboot to load the module.'
