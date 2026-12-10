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
- [Xiaomi 17 Ultra](../../../devices/Xiaomi/17-Ultra/device.json) (`live_verified`)


---

## Xiaomi 17 Ultra (`nezha`) SM8850 / Adreno 840 Invariants
1. **Dual-IFE 200MP Width Threshold (`14016 px`)**: Single-IFE/IPP width ceiling is `14016 px`. Stock CamX checks `width > 14016` to split 200MP (`16320×12288`) across dual IFE stripes. Never patch `camera.qcom.sm8850.so` to fake `16384`, which breaks Stock Camera 200MP while third-party `OpMode 0x0` still overflows CSID.
2. **`enableFullsizeQuadRaw=0`**: Setting `enableFullsizeQuadRaw=1` zeros `y >= 1536` (half-frame) on dual-stream Mode 5 (`OV50X` 4096×3072 RAW14+RAW12). Keep it `0`.
3. **Adreno 840 SPIR-V Compiler**: Compute shaders (`linear16.comp`) must be flat-inlined with zero `OpFunctionCall` and zero `OpBitFieldUExtract` to prevent odd-lane miscompilation.
4. **CamX Offline Log Bloat**: Set `enableTxtLogging=0`, `offlineLogNumber=0`, `xiaomiBinLogNumber=0`, `xiaomiBinConfigLogNumber=0` to prevent 20–100+ GB of 50 MB `MiAECDebug_*.log` files under `/data/vendor/camera/offlinelog/`.
5. **ODM Linker Namespace**: Custom HAL providers loaded by `/odm/bin/hw/vendor.qti.camera.provider-service_64` must link against `-lnativewindow -lvulkan -lbinder_ndk -llog -ldl` (never `-landroid`).
6. **`exposeXiaomiFullSizeForQCFA=1` dual-branch skip.** In `camera.qcom.core.so`, both Front and Rear branches can skip `org.codeaurora.qcamera3.quadra_cfa.availableStreamConfigurations (82200002)` and omit `16320x12288` in `xiaomi.scaler.availableStreamConfigurations (81ba0000)`, causing Stock Camera to fall back from 200MP to 50MP. The Xiaomi 17 Ultra fix NOPs both branches on the verified build (`0x568ee0` Front, `0x5690a8` Rear). Verify both tags and the full-size entry in `dumpsys media.camera`. [Verified device findings](../../../devices/Xiaomi/17-Ultra/thought-chain.md)
