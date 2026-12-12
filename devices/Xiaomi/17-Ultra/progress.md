# Xiaomi 17 Ultra (`nezha` / `SM8850` / `OV50X`) Progress Log / 项目进度日志

> **Last Updated**: 2026-12-12  
> **Verification Status**: `live_verified` (Production `v85`, RAW-focused release; see full roadmap in [TODO_ROADMAP.md](../../../08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/TODO_ROADMAP.md))

---

## 1. Completed / 已完成

- [x] **Virtual Camera 9 Hardware LOFIC + DCG16 Vulkan Fusion (`OV50X` `4096×3072 @ 30fps` RAW16)**:
  - Real-time Adreno 840 Vulkan Compute fusion of dual-VC `DT=0x2D RAW14 (DCG16) + DT=0x2C RAW12 / DT=0x2B RAW10 (LOFIC)`.
  - Supports **Full-ISO 50–800 Nonlinear HDR** (calibrated 50/800 ISO fit) and **DCG16 Read-Noise-Matched Pure Linear 16-bit** (ISO capped cleanly at 50–800).
- [x] **32-bit IEEE Float Pure Lossless Linear DNG Capture**: One-tap floating overlay (`◉ 32-bit 无损抓拍`) and WebUI immediate / 5 s timer capture directly saving full shadow + 100% LOFIC highlight dynamic range to `/sdcard/DCIM/X17-FloatDNG/`.
- [x] **All-Lens Third-Party MaxRes RAW10 Unlock**:
  - Main `OV50X` (Cam 2): 50MP (`8192×6144@30`), 8K (`7680×4320@30`), 4K60, 4K120 (`4096×2304`).
  - Front `OV50M` (Cam 1): 50MP RAW10 (`11.0–11.5 fps`), 4K60, 1080p120.
  - Ultrawide `S5KJN5` (Cam 3): 50MP RAW10 (`12.0–24.0 fps`), 4K60, 1080p240.
  - Telephoto `S5KHPE` (Cam 4): 50MP (`8160×6144@24`), 8K30, 4K60, 4K120 (`4080×2304@111`).
- [x] **Stock Camera Full Coexistence & 100GB Log Guard**: Preserves stock Camera zoom, Leica Moments, and native 200MP (`16320×12288`) without crashes; prevents runaway camera debug log bloat.

---

## 2. Not Started / Uncompleted / 未完成与未开始

- [ ] **All Custom Video Streams (YUV / 10-bit P010 / Hardware Recording)**: **0% implemented** — video recording streams are 100% stock; no high-res/high-FPS DCG/LOFIC video stream and no real-time 50MP → 12.5MP GPU supersampling video pipeline yet.
- [ ] **Open-Gate 60 fps (`4096×3072 @ 60fps`) RAW Stream Freeze Fix**: Menu option exists (`exp-*-60`), but enabling 60 fps freezes live in MotionCam (use 30 fps stable tier until fixed).
- [ ] **Continuous High-Resolution DCG / LOFIC RAW Streams (50MP / 8K)**: `exp-50mp-dag-*` / `exp-8k-dag-*` remain experimental placeholders; not yet working reliably.
- [ ] **Low-Resolution High-FPS Modes (`1080p 240/480 fps`, `720p 480 fps`, `4K 120 fps` across aux lenses)**: Not yet unlocked and live-verified for third-party RAW/Video.
- [ ] **Long-Term Sensor Timing Overclocking (`FLL`/`LLP`/PLL)**: Offline ideas only (e.g., `S5KHPE` M06 30→39.4 fps); not stability-tested.
- [ ] **Non-Root Vendor Private Session / `rawr` Client**: Static reverse-engineering completed; standalone client not yet built.
- [ ] **Third-Party Dual-IFE 200MP (`S5KHPE 16320×12288`) Coexistence**: Deferred because patching `camera.qcom.sm8850.so` broke stock 200MP; third-party Camera2 remains single-IFE `<=8192`.
- [ ] **OV50X Native DCG Ratio Deep Hardware Excavation**: Live tests confirmed physical DCG ceiling is not an arbitrary 16× full-ISO range; deeper register excavation remains open.
