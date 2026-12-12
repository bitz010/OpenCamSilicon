# vivo X90 Pro (`MT6985` / Dimensity 9200) Progress Log / 项目进度日志

> **Last Updated**: 2026-12-12  
> **Verification Status**: `live_verified` (Production `dcg16_50mp v4.0`)

---

## 1. Completed / 已完成

- [x] **MTK HAL3 + Kernel V4L2 LKM Architecture**: Full static `libmtkcam_metastore.so` endpoint exposure (23 Camera2 endpoints) + reversible kernel module injection (`dcg.sh on/off/status`).
- [x] **Main IMX989 14-bit DCG16 Open-Gate (`4096×3072`)**: Verified true 14-bit LBIT pipeline + OBC=-256/LSC bypass on dedicated endpoint ID 9 up to **49.96 fps** (plus 30/24 fps, 0 drops).
- [x] **Main IMX989 High-Res & High-FPS RAW/Video**:
  - 50MP Remosaic RAW (`8192×6144`): stock 15 fps → **29.99 fps** (~184k lines/s).
  - 8K RAW & Video (`7680×4320`): stock 24 fps → **43.99 fps**.
  - Open-Gate 4:3 RAW & Video (`4096×3072`): stock 30 fps → **90.02 fps**.
  - 4K+ Video (`4096×2304`): stock 60 fps → **119.90 fps** (HEVC 119.42 fps / 275.5 Mbps / 0 drops).
- [x] **Auxiliary Lenses Unlocked & Overclocked**:
  - Telephoto `IMX758` 4× ISZ RAW: **45.00 fps** (50MP 19.00 fps, 8K 24.00 fps).
  - Ultrawide `IMX663` 1080p RAW & Video: **119.91 fps**.
  - Front `S5KGD2` 3K (`3264×1836`) RAW & Video: **90.18 fps**.
- [x] **Stock Camera Coexistence**: Stock VivoCamera 13.0.51.35 hot launch verified (680 ms, 0 crashes), full reversible on/off rollback verified.

---

## 2. Not Started / Uncompleted / 未完成与未开始

- [ ] **1.4× ISZ 55 fps Stability Wall**: 1.4× ISZ at 55 fps request peaked at 54.97 fps fastest-frame equivalent with 27.48 fps median (dropped to half-rate under line-rate/C-PHY pressure); not yet stabilized at sustained 55 fps.
- [ ] **Ultra-High-FPS Low-Resolution RAW/Video (`1080p @ 240/480 fps`, `720p @ 480 fps`)**: Not yet explored or live-verified across the 4 sensors.
- [ ] **Real-Time Zero-Restart DCG Ratio / Gain Slider**: Current production module uses static/mode-switched DCG16 configuration; live per-frame register slider WebUI/overlay has not been backported.
- [ ] **Newer OriginOS / Android Major OTA Re-Verification**: Offsets and metastore tables are validated on the documented OriginOS firmware; newer major Android OTA builds have not been re-verified.
