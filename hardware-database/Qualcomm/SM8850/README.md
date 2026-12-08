# Qualcomm SM8850 (Snapdragon 8 Elite Gen 5) Camera Platform Notes

- **SoC Vendor**: Qualcomm
- **SoC Codename**: `SM8850` (`canoe` / `sun` family)
- **Camera HAL Stack**: Qualcomm CamX v6 / CHI (`*.sensormodule.*.bin` + `com.qti.sensor.*.so` + `CameraHWConfiguration.config`)

## Platform-Wide Invariants & Lessons Learned

1. **Mandatory First-Line RAW Unlock (`persist.vendor.camera.maxRAWSizes=55`)**:
   - CamX caps exposed Camera2 `RAW16` sizes via `persist.vendor.camera.maxRAWSizes` (default typically `1`).
   - Always test `resetprop -n persist.vendor.camera.maxRAWSizes 55` + camera provider restart via a single-variable A/B/A test BEFORE touching `camera.qcom.core.so`.
   - Always preserve original 3-state (`UNSET` / `EMPTY` / `SET:<val>`) and clean persistent storage via `resetprop -n KEY 1 && resetprop -p -d KEY`.
2. **CamX v6 `.sensormodule.*.bin` Binary Integrity**:
   - Protected by a trailing 64-bit CRC64 (`poly 0x42F0E1EBA9EA3693`) computed over `blob[:declared_size] + uint32_le(declared_size)` (see `07_Codex_Skills/android-cam-unlock-standalone/scripts/qti_v6_inspect.py`).
   - **Shared `symbolID` Deduplication Trap**: Multiple I2C register writes across different resolution modes frequently share the same value `symbolID` (`refcount > 1`). NEVER overwrite a shared value symbol in place — append a fresh value symbol and re-point only the target register write!
3. **4-Point Atomic Timing Synchronization**:
   - High-FPS overclocking requires updating ALL four layers consistently: sensor I2C `VTS/HTS/PLL` writes → CamX `ResolutionInformation` metadata (`frameRate`, `frameLengthLines`, `lineLengthPixelClock`) → `CameraHWConfiguration.config` (`[StaticFPSRange]`) → Camera2 capture request (`AE_TARGET_FPS_RANGE` / `SENSOR_FRAME_DURATION`).
   - Watch for `FindBestSensorMode` integer-rounded FPS collisions across adjacent modes (use floor / `<0.5 fps` rounded targets).
4. **SELinux & Bind-Mount Hygiene**:
   - Stage overlays in `tmpfs` mounted with explicit `exec` (never `noexec`, which breaks `dlopen` on `com.qti.sensor.*.so`), clone contexts via `stat -c %C` + `chcon` (no `chcon --reference`), and run `nsenter -t 1 -m -- mount --bind ...` with provider stopped before `umount`.

## Verified Devices

- [OnePlus Pad 3 Pro](../../../devices/OnePlus/Pad-3-Pro/device.json) (`live_verified`)
