#!/system/bin/sh
MODDIR=${0%/*}

# Wait for boot completion
until [ "$(getprop sys.boot_completed)" = "1" ]; do
    sleep 1
done

# Restart provider to ensure Camera 9 is registered with CameraService
sleep 2
log -t DCG_HAL "Triggering vendor.camera-provider restart for Camera 9..."
pkill -9 -f vendor.qti.camera.provider-service_64
