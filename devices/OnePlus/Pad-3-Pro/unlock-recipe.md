# OnePlus Pad 3 Pro Unlock & Overclock Recipe

> **Reference Case Study**: [10_实机完整案例_OnePlus_Pad3Pro_高通SM8850与思特威超频.md](../../../01_通用移植教程/10_实机完整案例_OnePlus_Pad3Pro_高通SM8850与思特威超频.md) & [06_OnePlus_Pad3Pro_高通平台/README_项目进度.md](../../../06_OnePlus_Pad3Pro_高通平台/README_项目进度.md)

## 1. Multi-Size RAW16 Unlock (Zero Binary Patch to `camera.qcom.core.so`)
- Apply reversible runtime property via `resetprop -n persist.vendor.camera.maxRAWSizes 55` and restart `vendor.camera-provider`.
- On disable (`off`), restore original 3-state (`UNSET` / `EMPTY` / `SET:<orig>`) using `resetprop -n persist.vendor.camera.maxRAWSizes 1 && resetprop -p -d persist.vendor.camera.maxRAWSizes` so persistent property storage stays spotless.
- Unlocks 4 RAW16 sizes on rear `SC1320CS` (`0xC658`) and 3 RAW16 sizes on front `SC080CS` (`0xD154`) without touching `camera.qcom.core.so`.

## 2. CamX v6 `.sensormodule.*.bin` Overclock & Timing Sync
- Decode active `com.qti.sensormodule.*.bin` using `qti_v6_inspect.py --diff-modes` and inspect `sharedValueSymbolRefCounts`.
- For any register write whose value `symbolID` has `refcount > 1`, allocate a **new appended value symbol** rather than mutating in place (prevents cross-mode crop corruption).
- Apply 4-point atomic timing sync across:
  1. Sensor I2C `VTS` (`FLL`) & `HTS` (`LLP`) blanking writes
  2. CamX `ResolutionInformation` (`frameRate`, `frameLengthLines`, `lineLengthPixelClock`) — keep integer-rounded FPS non-colliding so `FindBestSensorMode` never picks the wrong mode
  3. `CameraHWConfiguration.config` `[StaticFPSRange]`
  4. Recompute trailing CamX v6 CRC64 (`qti_v6_inspect.py --write-fixed-crc <new_path>`)

## 3. Analog Gain & Long Exposure Unlock
- Rear `SC1320CS`: raise `maxAnalogGain` to `31x` and extend `maxLineCount` to support `~3952 ms` long exposure in `com.qti.sensormodule.*.bin` and sensor driver callback `.so`.
- Front `SC080CS`: cap `maxAnalogGain` at `16x` (hardware PGA GBW optimal ceiling).

## 4. Reversible KernelSU Packaging
- Stage overlays in `tmpfs` mounted with explicit `exec`, clone SELinux contexts via `stat -c %C` + `chcon`, bind-mount via `nsenter -t 1 -m -- mount --bind`, stop provider before `umount`, and enforce stock SHA-256 verification + mismatch `abort` inside `customize.sh`.
