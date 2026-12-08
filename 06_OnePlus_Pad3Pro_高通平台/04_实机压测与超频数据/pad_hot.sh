#!/system/bin/sh
set -e
MNT=/mnt/ksu_pad_hot
TARGETS="
/odm/lib64/camera/com.qti.sensormodule.icelandmain.bin:com.qti.sensormodule.icelandmain.bin:u:object_r:vendor_file:s0
/odm/lib64/camera/com.qti.sensormodule.icelandfront.bin:com.qti.sensormodule.icelandfront.bin:u:object_r:vendor_file:s0
/odm/lib64/camera/com.qti.sensor.icelandfront.so:com.qti.sensor.icelandfront.so:u:object_r:vendor_file:s0
/odm/etc/camera/CameraHWConfiguration.config:CameraHWConfiguration.config:u:object_r:vendor_configs_file:s0
"

unmount_all() {
  for entry in $TARGETS; do
    dst=${entry%%:*}
    nsenter -t 1 -m -- umount "$dst" 2>/dev/null || true
  done
  nsenter -t 1 -m -- umount "$MNT" 2>/dev/null || true
  rm -rf "$MNT"
}

restart_cam() {
  stop vendor.camera-provider
  sleep 1
  start vendor.camera-provider
  sleep 2
  i=0
  while [ "$i" -lt 25 ]; do
    pid=$(pidof vendor.qti.camera.provider-service_64 || true)
    if [ -n "$pid" ]; then
      if [ -x /data/local/tmp/cam2_oc_bench ]; then
        lst=$(su 1000 -c "/data/local/tmp/cam2_oc_bench --list" 2>&1 || true)
        if echo "$lst" | grep -q "id=1 facing=FRONT" && ! echo "$lst" | grep -q "failed"; then
          echo "PROVIDER_READY PID=$pid CAM2_LIST_OK"
          return 0
        fi
      else
        cnt=$(su 1000 -c "dumpsys media.camera" 2>/dev/null | grep -m1 'Number of camera devices:' || true)
        if [ "$cnt" = "Number of camera devices: 2" ]; then
          sleep 4
          echo "PROVIDER_READY PID=$pid $cnt"
          return 0
        fi
      fi
    fi
    sleep 1
    i=$((i + 1))
  done
  echo "PROVIDER_TIMEOUT"
  return 1
}

case "$1" in
  on)
    src="$2"
    unmount_all
    mkdir -p "$MNT"
    chmod 755 "$MNT"
    nsenter -t 1 -m -- mount -t tmpfs -o mode=0755,exec,seclabel tmpfs "$MNT"
    for entry in $TARGETS; do
      dst=${entry%%:*}
      rest=${entry#*:}
      fname=${rest%%:*}
      ctx=${rest#*:}
      if [ -f "$src/$fname" ]; then
        cp "$src/$fname" "$MNT/$fname"
        chmod 644 "$MNT/$fname"
        chcon "$ctx" "$MNT/$fname" 2>/dev/null || true
        nsenter -t 1 -m -- mount --bind "$MNT/$fname" "$dst"
      fi
    done
    restart_cam
    ;;
  off)
    unmount_all
    restart_cam
    ;;
  *)
    echo "usage: $0 on <dir> | off"
    exit 1
    ;;
esac
