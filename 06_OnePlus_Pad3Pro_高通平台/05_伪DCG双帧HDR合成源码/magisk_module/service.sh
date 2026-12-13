#!/system/bin/sh
MODDIR=${0%/*}

# Wait for boot completion
until [ "$(getprop sys.boot_completed)" = "1" ]; do
    sleep 1
done

# Ensure bind mount is active
if ! mount | grep -q "/vendor/lib64/camx.provider-impl.so"; then
    mount -o bind "$MODDIR/system/vendor/lib64/camx.provider-impl.so" /vendor/lib64/camx.provider-impl.so
    mount -o bind "$MODDIR/system/vendor/lib64/camx.provider-impl.so" /system/vendor/lib64/camx.provider-impl.so
fi

# Set default DCG shutter ratio if not configured
if [ -z "$(getprop persist.vendor.camera.dcg.ratio)" ]; then
    setprop persist.vendor.camera.dcg.ratio 4.0
fi

# Restart provider to ensure Camera 9 is recognized by CameraService
sleep 2
log -t DCG_HAL_SHIM "Restarting vendor.camera-provider for Virtual Camera ID 9 registration..."
pkill -9 -f vendor.qti.camera.provider-service_64
