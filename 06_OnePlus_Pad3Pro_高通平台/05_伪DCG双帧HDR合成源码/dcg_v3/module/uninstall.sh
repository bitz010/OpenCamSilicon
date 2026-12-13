#!/system/bin/sh
am force-stop com.dcg.control 2>/dev/null
pkill -f '^/data/adb/modules/simulated_dcg_hal/bin/dcg-control-broker ' 2>/dev/null
rm -f /data/adb/dcg/overlay-broker.lock /data/adb/dcg/overlay-broker.log
# Removing the module and rebooting removes the systemless provider mount.
# Only remove our dedicated state directories; never touch other camera data.
rm -f /data/vendor/camera/dcg/last_error.json /data/vendor/camera/dcg/last_success.json /data/vendor/camera/dcg/config /data/vendor/camera/dcg/status.json
rm -f /data/vendor/camera/dcg/capture_evidence /data/vendor/camera/dcg/evidence-low.raw16 /data/vendor/camera/dcg/evidence-high.raw16 /data/vendor/camera/dcg/evidence-fused.raw16 /data/vendor/camera/dcg/evidence.txt
rmdir /data/vendor/camera/dcg 2>/dev/null
rm -f /data/adb/dcg/config
rmdir /data/adb/dcg 2>/dev/null
