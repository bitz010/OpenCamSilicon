#!/system/bin/sh
MODDIR=${0%/*}

# Restore SELinux contexts
chcon u:object_r:hal_camera_default_exec:s0 "$MODDIR/system/vendor/bin/hw/vendor.qti.camera.provider-service_64"
chcon u:object_r:vendor_file:s0 "$MODDIR/system/vendor/lib64/libdcg_shim.so"
chcon u:object_r:vendor_file:s0 "$MODDIR/system/vendor/lib64/libdcg_engine.so"

chmod 755 "$MODDIR/system/vendor/bin/hw/vendor.qti.camera.provider-service_64"
chmod 644 "$MODDIR/system/vendor/lib64/libdcg_shim.so"
chmod 644 "$MODDIR/system/vendor/lib64/libdcg_engine.so"

# Bind mount patched binary over vendor binary
mount -o bind "$MODDIR/system/vendor/bin/hw/vendor.qti.camera.provider-service_64" /vendor/bin/hw/vendor.qti.camera.provider-service_64
