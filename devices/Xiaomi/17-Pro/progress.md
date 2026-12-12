# Xiaomi 17 Pro (`pandora` / `SM8850` / `STX9500U`) Progress Log / 项目进度日志

> **Last Updated**: 2026-12-12  
> **Verification Status**: `offline_candidate` (Unified `v2.2` binary & code-cave logic live-validated on sibling Xiaomi 17 Pro Max; full Chinese roadmap in [TODO_ROADMAP.md](../../../09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/TODO_ROADMAP.md))  
> **Honest Scope Notice**: So far **ONLY** main-camera `STX9500U` real-time DCG ratio (`Auto / 1.00×–16.00×`) and LOFIC minimum analog gain floor (`Stock 1.40× / 1.00×–4.00×`) are implemented. Everything else has **NOT** started yet.

---

## 1. Completed / 已完成

- [x] **Full 4-Lens 6-Module 128-Mode Offline Decode (`pandora`)**: Reverse-engineered CamX v6 new layout (`884 B / 472 B`), decoded main `STX9500U` (Ofilm/Sunny, 39 modes), ultrawide `OV50M` (18 modes), 5× tele `S5KJN5` (27 modes), and front `OV50M` (23 modes), and generated the `2160px` Chinese mode infographic.
- [x] **Main `STX9500U` Zero-Restart Real-Time DCG Ratio (`Auto / 1.00×–16.00×`)**: Injected 481 B PIC/BTI ARM64 code cave at `0x7C10` across both `pandora` Ofilm/Sunny drivers with native `pandora_dcgctl`, KSU WebUI, and Apple-rounded floating overlay APK (`v2.2`), passing 11,716 Unicorn checks with 0 diffs and 0 FD leaks.
- [x] **Main `STX9500U` LOFIC Minimum Analog Gain Floor (`Stock 1.40× / 1.00×–4.00×`)**: Hooked `0x4888 / 0x48B8` to allow real-time LOFIC analog gain floor adjustment (`LOFIC_AG` gain multiplier only — **NOT** third-party 14+12 LOFIC image fusion!).

---

## 2. Not Started / Uncompleted / 未完成与未开始

- [ ] **Real Xiaomi 17 Pro (`pandora`) Live Hardware Verification & `on → off → on` Rollback Audit**: Needed to upgrade `verificationStatus` from `offline_candidate` to `live_verified`.
- [ ] **ISO 800 True Analog Gain vs. On-Chip Digital "Fake ISO" PTC Proof**: Confirm on live hardware whether `STX9500U` HCG register `64×–255×` is genuine analog PGA (full DCG16 to ISO 797) or digital amplification (true physical DCG16 ceiling ISO 200 like 17 Ultra `OV50X`).
- [ ] **LOFIC Channel Highlight Headroom & Daytime Stock-Camera DRC/LTM Check**: Live-test `M4/M12/M18/M27/M38` highlight linearity and check whether stock daytime shooting needs `mi_tuning` `dynamic_cg_ratio [8, 16] → [16, 16]`.
- [ ] **Third-Party 14+12 LOFIC Vulkan Fusion Pipeline (Camera 9 Equivalent)**: **Not started** — no HAL fusion provider for `M4 / M12 / M18 / M27` dual-VC `DT=0x2D RAW14 + DT=0x2C RAW12` yet.
- [ ] **All-Lens 50MP / 8K / ISZ / `maxRAWSizes=55` / Tele `S5KJN5` DSG RAW12 / Front & UW `OV50M` RAW14 Unlocks**: **Not started**.
- [ ] **Low-Res High-FPS (`4K120 M35`, `1080p240 M36`, `720p480 M37`, Tele `1080p240`)**: **Not started**.
- [ ] **Sensor Timing Overclocking (`FLL`/`LLP`) & Hardware Wall Sweeps**: **Not started**.
- [ ] **Third-Party Video Streams (YUV / P010 / High-Bitrate Encoders)**: **Not started**.
