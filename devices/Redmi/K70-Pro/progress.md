# Redmi K70 Pro (`manet` / `SM8650`) Progress Log / 项目进度日志

> **Last Updated**: 2026-12-12  
> **Verification Status**: `live_verified` (Baseline & Stock Sensor Timing Audit — Community PR #1)

---

## 1. Completed / 已完成

- [x] **Read-Only Live Baseline Audit Across All 4 Sensors**: Verified `OVX8000` (main), `OV50D40` (tele), `OV13B10` (ultrawide), and `OV16A1Q` (front) on HyperOS 3 (Android 16) via `cam2_oc_bench`, kernel CCI debugfs (`cci0`/`cci1`), and `cam_i2c_write_log_event` tracepoint.
- [x] **9 Stock RAW & Video Modes Live-Measured with Real VTS/HTS**:
  - Main `OVX8000`: 4:3 RAW14 (`4096×3072@30`), 16:9 RAW14 (`4096×2304@30`), 4K60 Video (`4096×2304@60`), 1080p120 Video, 1080p240 Video (`fll=1318, llp=237`).
  - Tele `OV50D40`: `4096×3072@30` RAW10; Ultrawide `OV13B10`: `4000×3000@30` RAW10; Front `OV16A1Q`: `2304×1728@30` & `2304×1296@30` RAW10.
- [x] **960 fps Slow-Motion Hardware Truth Proven**: Confirmed via 2,700+ live CCI samples that stock 960 fps stays on the 240 fps sensor readout (`fll=1318, llp=237`) and is 4× software frame interpolation (recorded honestly as `unverified_draft`).
- [x] **Main 14-bit Native ADC Proof**: Confirmed `android.sensor.info.whiteLevel=16383` (14-bit code range) on `OVX8000`.

---

## 2. Not Started / Uncompleted / 未完成与未开始

- [ ] **CamX v3 `.sensormodule.*.bin` Full Offline Decode & CRC32 Patching**: No patched `.sensormodule.*.bin` or reversible KSU unlock module has been built yet (baseline contribution was strictly read-only).
- [ ] **50MP Full-Resolution & ISZ RAW Unlock (`OVX8000` / `OV50D40`)**: High-pixel 50MP (`8192×6144`) and in-sensor zoom modes have not yet been unlocked for third-party Camera2 / MotionCam.
- [ ] **`OVX8000` Hardware DCG / 14-bit Third-Party Mode Unlock & Gain Ratio Analysis**: Sensor `.so` exposure/DCG callback disassembly and forced DCG16 unlocking have not been started.
- [ ] **Third-Party Camera2 4K60 / 1080p120 / 1080p240 / 720p480 Unlock**: High-FPS modes were verified via stock vendor video paths; exposing them to third-party Camera2/RAW apps has not been started.
- [ ] **Sensor Timing Overclocking (`FLL`/`LLP`/`VT`) & Hardware Wall Sweeps**: Not started.
