# Xiaomi 17 Pro Max (`popsicle` / `SM8850` / `STX9500U`) Progress Log / 项目进度日志

> **Last Updated**: 2026-12-12  
> **Verification Status**: `offline_candidate` (Live MotionCam Pro DCG16 slider verified on real hardware; awaiting full `on → off → on` hash audit for `live_verified`; full Chinese roadmap in [TODO_ROADMAP.md](../../../09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/TODO_ROADMAP.md))  
> **Honest Scope Notice**: So far **ONLY** main-camera `STX9500U` real-time DCG ratio (`Auto / 1.00×–16.00×`) and LOFIC minimum analog gain floor (`Stock 1.40× / 1.00×–4.00×`) are implemented. Everything else (LOFIC fusion, 50MP/ISZ, HFR, overclocking, video streams, and 17 Pro Max secondary lenses) has **NOT** started yet.

---

## 1. Completed / 已完成

- [x] **Main Camera Dual-Vendor (`popsicle` Ofilm & SEMCO) Full 39-Mode Decode**: Verified 0 diffs across all 39 modes (`M00–M38`) and 0 non-(`adrp`/`add`) `.text` diffs vs. Xiaomi 17 Pro (`pandora`), plus `2160px` Chinese mode infographic and interactive HTML reference.
- [x] **Main `STX9500U` Zero-Restart Real-Time DCG Ratio (`Auto / 1.00×–16.00×`) — LIVE HARDWARE VERIFIED**:
  - Unified 4-driver KSU module + WebUI + Apple-rounded floating overlay APK (`v2.2`, Release `v1.3.0`).
  - Verified live on real Xiaomi 17 Pro Max in MotionCam Pro (`4096×3072 @ 29.89fps MCRAW`, `ISO 50 · 1/30s · WB 5000K`): sliding `1.00× ↔ 16.00×` takes effect on the very next frame with zero restart, dropping `below SNR 1` from `34%–35%` to `5%–7%` and eliminating heavy shadow chroma noise.
- [x] **Main `STX9500U` LOFIC Minimum Analog Gain Floor (`Stock 1.40× / 1.00×–4.00×`)**: Real-time driver hook (`0x4888 / 0x48B8`) verified in Unicorn emulation (`LOFIC_AG` gain floor only — **NOT** third-party 14+12 LOFIC image fusion!).

---

## 2. Not Started / Uncompleted / 未完成与未开始

- [ ] **ISO 800 True Analog Gain vs. On-Chip Digital "Fake ISO" PTC Proof**: Run fixed `ISO 800` (and `ISO 200 / 400`) `4×` vs. `16×` shadow-noise comparison in MotionCam to prove whether `STX9500U` `64×–255×` is true analog PGA (full DCG16 to ISO 797) or digital gain (physical ceiling ISO 200).
- [ ] **Complete Reversible `on → off → on` Hash Audit**: Run full lifecycle hash & pixel-purity audit to promote `devices/Xiaomi/17-Pro-Max/` to `live_verified`.
- [ ] **LOFIC Channel Highlight Linearity & Stock Daytime DRC/LTM Check**: Measure `1.00×–4.00×` LOFIC highlight headroom and check daytime stock camera compatibility under locked 16× DCG.
- [ ] **Third-Party 14+12 LOFIC Vulkan Fusion Pipeline (Camera 9 Equivalent)**: **Not started** — no HAL fusion provider for `M4 / M12 / M18 / M27` dual-VC `DT=0x2D RAW14 + DT=0x2C RAW12` yet.
- [ ] **17 Pro Max Secondary-Lens Firmware Extraction & Reverse Engineering**: **Not started** — ultrawide (`PhysicalId 3`), 5× periscope telephoto (`PhysicalId 5`, `GN8`-class), and front (`PhysicalId 17`) `.sensormodule.popsicle_*.bin` & `.so` files have not been dumped or decoded yet.
- [ ] **All-Lens 50MP / 8K / ISZ / `maxRAWSizes=55` Unlocks**: **Not started**.
- [ ] **Low-Res High-FPS (`4K120 M35`, `1080p240 M36`, `720p480 M37`)**: **Not started**.
- [ ] **Sensor Timing Overclocking (`FLL`/`LLP`) & Hardware Wall Sweeps**: **Not started**.
- [ ] **Third-Party Video Streams (YUV / P010 / High-Bitrate Encoders)**: **Not started**.
