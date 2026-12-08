> **Language**: **English** | [简体中文](thought-chain.zh-CN.md)

# OnePlus Pad 3 Pro — Reverse-Engineering Thought Chain & Pitfalls Log

## 1. Phenomenon & Baseline
- Out of the box on ColorOS 15 (Android 15, Qualcomm SM8850), both rear `SmartSens SC1320CS (0xC658)` and front `SmartSens SC080CS (0xD154)` are capped in Camera2 at `30 fps`, minimal RAW16 output sizes, conservative analog gain, and short max exposure.
- Hardware verification confirms the front sensor's native active array is `3264x2448` (long edge `< 3840`), proving native 4K on the front lens is physically impossible (`not_applicable`) rather than a software omission.

## 2. Reverse-Engineering Anchors & Deduction
- **RAW Size Unlock Anchor**: Before touching `camera.qcom.core.so`, we ran a live single-variable A/B/A probe on Qualcomm CamX property `persist.vendor.camera.maxRAWSizes=55`. Restarting `vendor.camera-provider` and waiting for all Camera2 IDs to re-register immediately exposed 4 RAW16 sizes on rear and 3 RAW16 sizes on front—proving binary patching `camera.qcom.core.so` was completely unnecessary.
- **Sensor Mode & Exposure Anchor**: Decoding `com.qti.sensormodule.*.bin` with `qti_v6_inspect.py` (with full CRC64 verification) yielded exact per-mode `LLP/FLL`, `outputPixelClockHz`, `csiLaneCount`, ordered I2C register writes, and `exposureControlInfo`. Disassembling `com.qti.sensor.*.so` via `elf_arm64_inspect.py` confirmed driver callback bounds for gain and line count.
- **Headless Live Probing**: Because ColorOS blocks `adb install` with interactive USB-install prompts on a locked screen, we compiled a standalone NDK C++17 `camera2ndk` probe (`-static-libstdc++`) and executed it directly via `su 1000` (`AID_SYSTEM`, which holds `android.permission.CAMERA` headlessly) to measure `SENSOR_TIMESTAMP` FPS and RAW16 pixel-purity metrics (`mean`, `std`, dark floor, Bayer ratios, stuck rows).

## 3. Ruled-Out Paths & Pitfalls
- **Pitfall 1 — CamX v6 Shared `symbolID` In-Place Mutation Bug**: Multiple I2C register writes across different modes share the same value `symbolID` (`refcount > 1`). Mutating a shared `FLL`/`LLP` symbol in place silently corrupted output-size/crop registers in another mode (1/4 frame truncation). **Fix**: Track `sharedValueSymbolRefCounts` during decode; whenever `refcount > 1`, append a fresh value symbol and re-point only the target write.
- **Pitfall 2 — `FindBestSensorMode` Rounded-FPS Collision**: Adjacent modes whose floating-point `frameRate` values round to the same integer cause CamX to select the wrong sensor mode, producing a `>15%` merged FPS regression. **Fix**: Use non-colliding floor/exact FPS targets and enforce a mandatory bisect whenever merged FPS drops `>15%` below single-variable clean limits.
- **Pitfall 3 — `dumpsys media.camera | head` `SIGPIPE` Crash**: Early-closing stdout on `dumpsys media.camera` crashes/restarts `vendor.camera-provider`. Always drain `dumpsys` to EOF before parsing.
- **Pitfall 4 — `tmpfs` `noexec` & Toybox `chcon --reference`**: Android Toybox lacks `chcon --reference`, and default `noexec` on `tmpfs` breaks `dlopen` for bound `.so` files. Always mount staging `tmpfs` with explicit `exec` and clone SELinux contexts via `stat -c %C` + `chcon`.

## 4. Hardware Walls & OC Limits
- **Rear `SC1320CS`**: Clean pure-blanking overclock reaches `4160x3120 @ 41.01 fps`, `4160x2336 @ 55.02 fps`, `2104x1560 @ 59.02 fps`, and `1920x1080 @ 58.02 fps` with `31x` analog gain and `3952 ms` max exposure. Pushing HTS/VTS tighter hits the SmartSens PGA gain-bandwidth (GBW) cliff, causing dark-floor and row-noise degradation.
- **Front `SC080CS`**: Clean limits reach `3264x2448 @ 43.29 fps`, `3264x1840 @ 58.03 fps`, and `1632x1224 @ 59.48 fps`, with analog gain optimal at `16x` before GBW saturation.

## 5. Minimal Verification Loop
1. Verify all ZIP members and recomputed CamX v6 `.bin` CRC64 checksums offline.
2. Execute live `on -> status -> off -> status -> on`, verify `/proc/<pid>/map_files` SHA-256 matches patched overlays when `on`, and confirm `persist.vendor.camera.maxRAWSizes` returns to clean `UNSET` when `off`.
3. Capture 2,160 continuous RAW16 frames across all 7 rear + front modes via `su 1000` headless `camera2ndk` probe; confirm 0 frame drops, measured FPS matching declared targets, and pixel-pure Bayer statistics.
