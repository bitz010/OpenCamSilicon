# OnePlus Pad 3 Pro (`SM8850` / `SC1320CS` + `SC820CS`) Progress Log / 项目进度日志

> **Last Updated**: 2026-12-13  
> **Verification Status**: `live_verified` (Production `v1.0 / v1.1` OC & RAW16 Unlock) · `recovered_source_only` (2-Frame Pseudo-DCG HAL Fusion Subproject)

---

## 1. Completed / 已完成

- [x] **Qualcomm CamX v6 Full Binary Decode & CRC64 Tooling**: Decoded rear `SC1320CS` and front `SC820CS` `.sensormodule.*.bin` and disassembled exposure/gain callbacks.
- [x] **Reversible `persist.vendor.camera.maxRAWSizes=55` + KSU Packaging**: Verified clean `on -> off -> on` rollback and stock camera hot coexistence without patching `camera.qcom.core.so`.
- [x] **Rear `SC1320CS` Pixel-Pure Overclocking (`VT 120 → 168 MHz`, D-PHY 1843.2 Mbps/lane)**:
  - Full 4:3 RAW (`4160×3120`): stock 30 fps → **42.00 fps** (32× analog gain, 4.000 s verified exposure).
  - 16:9 4K RAW (`4160×2336`) & 4K YUV (`3840×2160`): stock 30 fps → **56.00 fps** (0 drops, clean dark floor).
  - Binned 2×2 Video (`1600×1200`): **84.00 fps**; 1080p HFR Video: **120.00 fps**.
- [x] **Front `SC820CS` Pixel-Pure Overclocking (`VT 132 → 192 MHz`, D-PHY 1320 Mbps/lane)**:
  - Full 4:3 RAW (`3264×2448`): stock 30 fps → **43.64 fps**.
  - 16:9 RAW (`3264×1840`) & YUV (`3264×1836`): stock 30 fps → **58.18 fps** (zero jitter).
  - Binned 2×2 Video (`1440×1080`): **87.27 fps**.
- [x] **Hardware Physical Walls Mapped**: Verified pixel-purity / PGA GBW degradation cliff above `VT=168 MHz` (rear) and `VT=192 MHz` (front).
- [x] **2-Frame Bracketed Exposure Pseudo-DCG HAL Fusion (`recovered_source_only`, Source Scrubbed & Host Verified)**:
  - Recovered and scrubbed 174 pure source/header/shader/test/module-script files into [06_OnePlus_Pad3Pro_高通平台/05_伪DCG双帧HDR合成源码/](../../../06_OnePlus_Pad3Pro_高通平台/05_伪DCG双帧HDR合成源码/PAD3PRO_2FRAME_PSEUDO_DCG_AUDIT.md) (zero OEM binaries, zero workstation paths, zero ADB serials).
  - Fixed shader saturation thresholds (`B_H + 0.85×(W_H - B_H)` / `B_H + 0.97×(W_H - B_H)`) and `+0.5` uint rounding; host C++ suite **7/7 PASS**, `control_test.py` **14/14 PASS**, `probe_tools_test.py` **2/2 PASS**.

---

## 2. Not Started / Uncompleted / 未完成与未开始

- [ ] **2-Frame Pseudo-DCG Live Device Acceptance (`recovered_source_only`, NOT `live_verified`)**:
  - Android NDK native link and real Camera provider loading on OnePlus Pad 3 Pro not yet re-verified in this recovery pass.
  - Live Camera 9 enumeration, hot-enable/disable recovery, real donor short/long metadata, stride/fence/vendor-handle semantics, and dual-frame RAW16 output capture lack scrubbed live logs.
  - YUV / JPEG / DNG output encapsulation and optical-flow / geometric / rolling-shutter motion compensation are not implemented.
- [ ] **Front `SC820CS` Analog Gain Cap (`>16×`) & Long-Exposure Extension (`>240 ms`)**: Front sensor callback remains capped at 16× analog gain and 240 ms exposure; further callback/register extension has not been pursued.
- [ ] **High-FPS RAW Exposure Above 60 fps**: CamX filters `>60 fps` sensor modes out of Camera2 RAW enumeration (currently `84 / 87.27 / 120 fps` are YUV/video-only); bypassing CamX's `>60 fps` RAW filter has not been started.
- [ ] **Custom High-Bitrate / 10-bit Hardware Video Encoder Tuning**: No custom `media_codecs` bitrate or 10-bit P010 video stream tuning has been implemented.
- [ ] **Future ColorOS / Android OTA Re-Verification**: Verified on ColorOS 16 (Android 16); later OTA firmware updates are not yet re-tested.
