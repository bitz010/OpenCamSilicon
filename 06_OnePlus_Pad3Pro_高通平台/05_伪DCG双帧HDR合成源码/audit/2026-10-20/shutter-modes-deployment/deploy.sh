#!/system/bin/sh
set -eu
MOD=/data/adb/modules/simulated_dcg_hal
STAGE=/data/local/tmp/dcg-modes-reviewed
BACKUP=/data/adb/dcg-rollback-pre-modes-20261020
mkdir -p "$BACKUP/webroot"
cp -p "$MOD/config.default" "$MOD/module.prop" "$BACKUP/"
cp -p "$MOD/webroot/"* "$BACKUP/webroot/"
cp -p /data/adb/dcg/config "$BACKUP/config-before-deploy"
am force-stop com.motioncam.pro
am force-stop com.dcg.validation
am force-stop com.dcg.control
for broker_pid in $(pidof dcg-control-broker || true); do
 broker_exe=$(tr '\000' '\n' <"/proc/$broker_pid/cmdline" | head -n 1)
 [ "$broker_exe" = "$MOD/bin/dcg-control-broker" ] || { echo 'Unexpected broker path'; exit 1; }
 kill "$broker_pid"
done
stop vendor.camera-provider
[ "$(getprop init.svc.vendor.camera-provider)" = stopped ] || exit 1
cp "$STAGE/camx.provider-impl.so" "$MOD/vendor/lib64/camx.provider-impl.so"
cp "$STAGE/camx.provider-impl.so" "$MOD/system/vendor/lib64/camx.provider-impl.so"
cp "$STAGE/overlay-review.apk" "$MOD/overlay.apk"
cp "$STAGE/overlay-review.apk.sha256" "$MOD/overlay.apk.sha256"
cp "$STAGE/dcg-control-broker" "$MOD/bin/dcg-control-broker"
cp "$STAGE/control.sh" "$STAGE/post-fs-data.sh" "$STAGE/config.default" "$MOD/"
cp "$STAGE/webroot/"* "$MOD/webroot/"
chmod 755 "$MOD/control.sh" "$MOD/post-fs-data.sh" "$MOD/bin/dcg-control-broker"
chmod 644 "$MOD/vendor/lib64/camx.provider-impl.so" "$MOD/system/vendor/lib64/camx.provider-impl.so" "$MOD/overlay.apk" "$MOD/overlay.apk.sha256" "$MOD/config.default" "$MOD/webroot/"*
chcon u:object_r:vendor_file:s0 "$MOD/vendor/lib64/camx.provider-impl.so" "$MOD/system/vendor/lib64/camx.provider-impl.so"
/data/adb/ksu/bin/nm rule add /vendor/lib64/camx.provider-impl.so "$MOD/vendor/lib64/camx.provider-impl.so"
/data/adb/ksu/bin/nm rule add /system/vendor/lib64/camx.provider-impl.so "$MOD/system/vendor/lib64/camx.provider-impl.so"
sha256sum /vendor/lib64/camx.provider-impl.so /system/vendor/lib64/camx.provider-impl.so
start vendor.camera-provider
sleep 2
getprop init.svc.vendor.camera-provider
pidof vendor.qti.camera.provider-service_64
sh "$MOD/control.sh" mode ratio 20833333
