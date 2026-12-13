#!/system/bin/sh
MODDIR=${0%/*}

# Set SELinux context and permissions for provider library shim
chcon u:object_r:vendor_file:s0 "$MODDIR/system/vendor/lib64/camx.provider-impl.so"
chmod 644 "$MODDIR/system/vendor/lib64/camx.provider-impl.so"

# Bind mount shim over vendor library
mount -o bind "$MODDIR/system/vendor/lib64/camx.provider-impl.so" /vendor/lib64/camx.provider-impl.so
mount -o bind "$MODDIR/system/vendor/lib64/camx.provider-impl.so" /system/vendor/lib64/camx.provider-impl.so
