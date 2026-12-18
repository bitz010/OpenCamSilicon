# Open-Source Knowledge Base Map (`<KB_ROOT>`)

> Auto-resolved via `CAM_UNLOCK_KB_ROOT` env var, or `<SKILL_DIR>/../..` inside the cloned repository, or the current working directory if `01_通用移植教程/` is present.

## Knowledge Reuse Rule (Reuse Priors, Verify on Target Hardware)
- **Actively reuse `<KB_ROOT>` from Stage 0 onward**: Always look up matching SoC platform notes (`hardware-database/`), same-model or same-sensor device profiles (`devices/*/*/thought-chain.md` & `unlock-recipe.md`), and cross-platform guides (`01_通用移植教程/`, `docs/en/`) up front so you never re-discover solved pitfalls!
- **Verify on the target firmware**: Reuse methodology, register concepts, and known hardware walls—never blind-copy another ROM's hardcoded ELF offsets, binary patch bytes, or SHA-256 checksums without re-verifying against the target phone's own pulled binaries.

## Baby-Proof Fast Entry (Read First — 1-Page Index, Zero Recursive Grep!)
- `BABY_START_HERE.md` — 1-page task router for both humans and local 35B models (Offline OTA Atlas vs. Live Rooted Phone Unlock vs. Register Lookup).
- `hardware-database/BABY_QUICK_INDEX.md` — **MANDATORY 1-page cheat sheet** covering all 4 CMOS vendors (Sony / OmniVision / Samsung / SmartSens), the 6 deadliest cross-gen traps (Sony `0x3170`, `Cap_20/21/22`, RAW14 ≠ DCG, `ADCReadoutTime`), and SoC platform rules.
- `07_Codex_Skills/android-cam-offline-atlas/SKILL.md` — Dedicated 4-Card baby-proof skill for offline OTA sensor mode atlases (v3/v5/v6 + deterministic 14-column bilingual HTML/PNG/MD).
- `offline-mode-atlases/README.md` — All 11 verified bilingual `v2_unified` offline sensor mode atlases.

## Community Hardware Database (Deep-Dive Bibles)
- `hardware-database/<SoC_Vendor>/<SoC>/README.md` — SoC-level HAL stack, `maxRAWSizes` behavior, CamX/MTK invariants.
- `hardware-database/Sony/Common-Register-Map/README.md` (`sony_register_summary.json`) & `hardware-database/Sony/IMX989/README.md` — Cross-generation Sony `IMX*`/`LYT*` register bible (Family A mobile SMIA/CCS vs Family B STARVIS/STARVIS 2, gain law $K$, `CIT_LSHIFT` drift, Stagger/LBMF/DCG/DAG-HDR/Remosaic).
- `hardware-database/OmniVision/Common-Register-Map/README.md` (`omnivision_register_summary.json`), `hardware-database/OmniVision/OV50X/README.md`, & `hardware-database/OmniVision/Automotive-OX-HDR-PWL/README.md` — Cross-generation OmniVision `OV*`/`OX*`/`OS*` SCCB register bible (8-bit / `0xFD` page / 16-bit families, exposure/gain packing, HDR triple/quad banks, Group Hold, automotive `OX03C10`/`OX08B40` on-chip HDR combine & PWL LUTs, and full 43-mode `OV50X` LOFIC+DCG audit).
- `hardware-database/SmartSens/Common-Register-Map/README.md` (`smartsens_register_summary.json`) — Cross-generation SmartSens `SC*` register bible (47 models across `GS`/`CS`/`AI`/`HAI`/`SL`/`IOT`/Classic, `0x32xx` timing & `0x326D` extended VTS, `0x3Exx` exposure/coarse-fine gain/DCG banks, `0x3812` group hold & gain-logic patches, Pad 3 Pro `SC1320CS`/`SC820CS`, and 4-step offline LOFIC hunting blueprint).
- `hardware-database/Samsung/Common-Register-Map/README.md` (`samsung_register_summary.json`) — Cross-generation Samsung ISOCELL `S5K*` register bible (20 model stems across 200MP `HP3SP`/`HPE`, 50MP `GN8`/`GN9SP`/`JN1`/`JN5`, 32MP `GD2`/`JD1`, and telephoto `3K1`/`3M5SX`: direct SMIA `0x0000–0x0FFF`, indirect AHB page-window `0xFCFC`/`0x6028`/`0x602A`/`0x6F12`, composed RAW12 iDCG `0x021E`/`0x0262`/`0x0722`, and `0x0702`/`0x0704` long-exposure shifts).
- `devices/<Brand>/<Model>/device.json`, `capabilities.json`, `unlock-recipe.md`, `thought-chain.md`, `progress.md` — Verified per-device hardware profiles, real OC walls, reverse-engineering thought chains, and honest completed/uncompleted progress logs.
- `docs/en/README.md` — English documentation portal.

## Generic Methodology (`01_通用移植教程/`)
- `README.md` — Knowledge base index and reading order.
- `00_逆向思维链与跨机型排障方法论.md` — Cross-device reverse-engineering thought chains, Qualcomm vs MediaTek divergences, and operational pitfalls.
- `01_传感器与内核驱动.md` — Sensor timing, PLL, registers, kernel driver integration.
- `02_CSI_ISP与相机HAL.md` — CSI-2 PHY, ISP, CamX/CHI vs MTK HAL3 architecture.
- `03_Camera2探测与RAW采集.md` — Camera2 metadata, RAW16/RAW10 verification.
- `04_全像素与传感器内变焦.md` — Full-pixel remosaic & ISZ unlocking.
- `05_双增益_HDR与低噪读出.md` — DCG16 / HDR / analog gain physics.
- `06_高速视频与曝光时序.md` — High-FPS overclocking, VT/OP decoupling, FLL extension.
- `07_对焦校准与多摄成像.md` — PDAF / actuator / multi-camera alignment.
- `08_实测与故障定位.md` — Benchmarking, pixel-purity metrics, failure triage.

## Device-Agnostic Reusable Tools
- `04_内核驱动源码/oc_work/cam2_oc_bench.cpp` — Standalone arm64 Android NDK Camera2 + RAW16/YUV capture & pixel-purity benchmark source (compile with `-O2 -std=c++17 -lcamera2ndk -lmediandk -landroid -static-libstdc++`; measures HW_FPS, frame drops, dark floor, std, Bayer ratios, edge energy on any arm64 Android device).

## Historical Deep-Dive Case Archives (Reusable Reference)
- Cross-device index: `01_通用移植教程/案例索引.md` (quick lookup of previously unlocked sensors, SoCs, and ceilings).
- MediaTek case archive: `01_通用移植教程/09_实机完整案例_*.md`, `02_X90_Pro_项目文档与参考资料/`, `03_KSU模块与发布包/`.
- Qualcomm case archive: `01_通用移植教程/10_实机完整案例_*.md`, `06_OnePlus_Pad3Pro_高通平台/`.
- Xiaomi 17 Ultra SM8850 flagship case: `01_通用移植教程/11_实机完整案例_Xiaomi_17_Ultra_SM8850_OV50X_LOFIC与全镜头解锁.md` and `08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/`. Covers OV50X LOFIC+DCG16 fusion, all-lens unlock, and stock dual-IFE 200MP preservation.

## KB Sync & Upstream PR Checklist (Stage 6 — New Device / New Release)
1. Create or update `<KB_ROOT>/devices/<Brand>/<Model>/` following `HARDWARE_DATABASE_SCHEMA.md` with ALL 5 required files:
   - `device.json`
   - `capabilities.json`
   - `unlock-recipe.md`
   - `thought-chain.md` (**MANDATORY**: reverse-engineering thought chain & pitfalls log!)
   - `progress.md` (**MANDATORY**: honest progress log explicitly listing both **Completed** and **Not Started / Uncompleted** items!)
2. Create or update `<KB_ROOT>/hardware-database/<SoC_Vendor>/<SoC>/README.md` with SoC-level platform notes and link the new device.
3. Update `01_通用移植教程/案例索引.md` with the new device row and key unlocked parameters, and append newly discovered platform divergences or pitfalls to `01_通用移植教程/00_逆向思维链与跨机型排障方法论.md`.
4. Validate before committing or opening an upstream Pull Request:
   - `python scripts/validate_hardware_db.py`
   - `python 07_Codex_Skills/tests/test_skill_tools.py`
5. Keep ALL temporary scratch workspaces, raw `.mcraw`/`.raw` captures, and proprietary OEM binaries outside the KB repository (e.g. `<WORK_DRIVE>/tmp_cam_work/`) and clean them up after syncing.
