> **Language**: **English** | [简体中文](thought-chain.zh-CN.md)

# OnePlus Pad 3 Pro — Reverse-Engineering Thought Chain & Pitfalls Log

## 1. Phenomenon & Baseline
- Out of the box on ColorOS 16 (Android 16, Qualcomm SM8850P `canoe`, `PLK110 / OP611FL1 / OPD2513`), both rear `SmartSens SC1320CS (0xC658)` and front `SmartSens SC820CS (0xD154)` are capped in Camera2 at `30 fps`, single-size RAW16, `16x` analog gain (ISO 1600), and short exposure (`260.4 ms` rear / `333.3 ms` front).
- Hardware verification confirms the front sensor's native active array is `3264x2448` (long edge `< 3840`), proving native 4K on the front lens is physically impossible (`not_applicable`) rather than a software omission.

## 2. Reverse-Engineering Anchors & Deduction
- **RAW Size Unlock Anchor**: Before touching `camera.qcom.core.so`, we tested Qualcomm CamX property `persist.vendor.camera.maxRAWSizes=55` via a live single-variable A/B/A probe. Restarting `vendor.camera-provider` unlocked Camera2 RAW16/RAW10/RAW_PRIVATE across all `<= 60 fps` sensor modes (including rear `4160x2336 @ 56fps` and front `3264x1840 @ 58.18fps` in v1.1), while `> 60 fps` HFR modes (`84 / 120 / 87 fps`) remain video-only by CamX `InitializeScalerStaticCaps` design—proving binary patching `camera.qcom.core.so` was unnecessary.
- **Decoupled VT/OP PLL & Exposure Anchor**: Decoding `com.qti.sensormodule.icelandmain.bin` and `icelandfront.bin` with `qti_v6_inspect.py` (CRC64 over `body + uint32_le(len(body))`) exposed stock `LLP=1250` (rear), PLL dividers, and per-mode register tables; disassembling `com.qti.sensor.icelandmain.so` via `elf_arm64_inspect.py` exposed the `32x` analog gain callback path.
- **Headless Live Probing**: Because ColorOS blocks `adb install` on locked screens, we compiled `cam2_oc_bench.cpp` (`-static-libstdc++`) and executed it headlessly via `su 1000` (`AID_SYSTEM`) to capture `HW_FPS`, timestamps, frame drops, and pixel-purity stats across all 7 production modes.

## 3. Ruled-Out Paths & Pitfalls
- **Pitfall 1 — CamX v6 Shared `symbolID` In-Place Mutation Bug**: Multiple register writes across modes can share the same value `symbolID` (`refcount > 1`). Mutating a shared `FLL`/`LLP` value in place silently corrupts unrelated output-size/crop registers in another mode (1/4 frame truncation). **Fix**: Always append a new value symbol whenever `refcount > 1`.
- **Pitfall 2 — `FindBestSensorMode` Rounded-FPS Collision**: Adjacent modes rounding to the same integer FPS cause CamX to pick the wrong sensor mode. **Fix**: Synchronize integer FPS ranges (`42/56/84/120` rear, `43/58/87` front) in `CameraHWConfiguration.config` and `ResolutionInformation`.
- **Pitfall 3 — `dumpsys media.camera | head` `SIGPIPE` Crash**: Early-closing stdout on `dumpsys media.camera` crashes/restarts `vendor.camera-provider`. Always drain to EOF.
- **Pitfall 4 — `tmpfs` `noexec` & Toybox `chcon --reference`**: Mount staging `tmpfs` with explicit `exec` and clone SELinux labels via `stat -c %C` + `chcon`.
- **Pitfall 5 — `maxRAWSizes` 3-State Rollback**: Distinguishing absent (`UNSET`) vs present-empty (`EMPTY`) requires checking both `getprop` and `resetprop -P`, not `getprop` string alone.

## 4. Hardware Walls & OC Limits
- **Rear `SC1320CS`**: Decoupling `OP` (`1324.8 -> 1843.2 Mbps/lane`) and raising `VT` (`120 -> 168 MHz`) with `LLP=1250 / FLL=3200` delivered pixel-pure `42.00 fps` (4160×3120 RAW), `56.00 fps` (4160×2336 RAW16 & 4K YUV), `84.00 fps` (1600×1200 YUV), and `120.00 fps` (1080p YUV), with `32x` analog gain and `4.000s` accepted exposure (`10s` single-frame OK, two-frame timed out). Pushing `VT` further degrades dark-floor / PGA GBW pixel purity.
- **Front `SC820CS`**: Raising `VT` (`132 -> 192 MHz`) and `D-PHY` (`660 -> 1320 Mbps/lane`) delivered pixel-pure `43.64 fps` (3264×2448 RAW), `58.18 fps` (3264×1840 RAW16 & 3264×1836 YUV), and `87.27 fps` (1440×1080 YUV), with `240 ms` verified exposure and stock `16x` analog callback cap.

## 5. Minimal Verification Loop
1. Verify `rebuild_pad3pro_v10.py --self-test` (`36/36 PASS`) and CamX v6 CRC64 validity on all `.bin` payloads.
2. Execute live `padcam.sh on`, `padcam.sh status`, `padcam.sh off`, `padcam.sh on` and confirm `mounts=4/4` ↔ `mounts=0/4`, `maxRAWSizes=55` ↔ deleted/restored, and stock `com.oplus.camera` hot launch with zero crashes.
3. Capture all 7 production modes via headless `cam2_oc_bench` (`480` v1.0 frames: `120` RAW + `360` YUV, plus `100` v1.1 16:9 RAW16 frames: `50` rear + `50` front) and verify `0` drops and `PIXEL_INTEGRITY=PASS`.

## 6. 2-Frame Pseudo-DCG HAL Fusion Architecture & Evidence Boundary
- **Two Separate Evidence Chains**: `SC1320CS` sensor overclocking/RAW unlock answers what the CMOS and CamX modes can natively output (`live_verified`), whereas the 2-frame pseudo-DCG subproject (`05_伪DCG双帧HDR合成源码/`) explores combining two bracketed exposures at the Camera HAL layer into a single synthetic RAW16 output buffer (`recovered_source_only`).
- **Legacy Shim vs `dcg_v3`**: The legacy `hal_shim/dcg_shim.cpp` relied on fixed vtable offsets, fixed request stride, and global frame parity, which breaks under dropped/reordered frames or multi-session switching. `dcg_v3/native/` (`provider.cpp`, `capture.inc`, `gpu.cpp`, `gpu.comp`) replaces this with per-frame metadata, timestamp, frame-duration, fence, and buffer-lease pairing, computing exposure ratio `M = (ISO_high / ISO_low) * (T_high / T_low)` in linear CFA RAW16 space with highlight roll-off and ghost-threshold fallback to the low frame.
- **Honest Limits**: Current fusion performs per-CFA-pixel linear blending without optical flow, geometric alignment, rolling-shutter motion compensation, or live-calibrated `SC1320CS` noise models; output is scoped to RAW16 only (no DNG/YUV/JPEG yet). Passing 23/23 host tests validates pairing logic, math, and failure rollback, not live OnePlus Pad 3 Pro Camera 9 capture.
