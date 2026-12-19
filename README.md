> **Language**: **English** | [简体中文](README.zh-CN.md)

# OpenCamSilicon

[![CI](https://github.com/bitz010/OpenCamSilicon/actions/workflows/validate-hardware-db.yml/badge.svg)](https://github.com/bitz010/OpenCamSilicon/actions/workflows/validate-hardware-db.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Qualcomm%20CamX%20%7C%20MediaTek%20HAL3-green.svg)](#1-repository-architecture)
[![QQ Group - MCRAW](https://img.shields.io/badge/QQ%20Group%20%7C%20MCRAW-785344874-12B7F5?logo=tencentqq&logoColor=white)](#5-community--qq-groups)
[![QQ Group - CamSilicon Lab](https://img.shields.io/badge/QQ%20Group%20%7C%20CamSilicon%20Lab-1139551172-12B7F5?logo=tencentqq&logoColor=white)](#5-community--qq-groups)

**Cross-platform Android camera sensor reverse-engineering knowledge base, community hardware database, pixel-pure overclocking toolkit, and fail-closed Codex / AI Agent skills.**

> **Baby-Proof Fast Entry (Local 35B Models & Quickstart)**: Start at **[BABY_START_HERE.md](BABY_START_HERE.md)** (1-page task router) and **[hardware-database/BABY_QUICK_INDEX.md](hardware-database/BABY_QUICK_INDEX.md)** (1-page cross-vendor register & 6-trap cheat sheet) — never run blind recursive scans across the repo!
>
> `OpenCamSilicon` unlocks the real hardware capabilities of Android CMOS image sensors—full-resolution RAW16/RAW10, in-sensor zoom (ISZ), native 14-bit DCG16, extended analog gain & long exposure, and pixel-pure high-FPS overclocking—across both **Qualcomm CamX/CHI** and **MediaTek HAL3** platforms, without flashing physical partitions.
>
> **Compliance & Hygiene**: This repository contains strictly open documentation, reverse-engineering thought chains, original source code/scripts, and AI Agent skills. Zero proprietary OEM binaries (`.so`/`.bin`/`.ko`), zero raw `.mcraw`/`.raw` captures, and zero personal device serials are committed.

---

## 1. Repository Architecture

| Path | Role | Highlights |
|---|---|---|
| **[BABY_START_HERE.md](BABY_START_HERE.md)** | **1-Page Baby-Proof Portal** | Instant routing for local 35B models & humans (Offline OTA Atlas vs. Live Rooted Unlock vs. Register Lookup) + ready-to-use prompt template |
| **[hardware-database/](hardware-database/)** | **Community SoC & CMOS Sensor Register Database** | **[1-Page Quick Index](hardware-database/BABY_QUICK_INDEX.md)** (all 4 vendors + 6 deadly cross-gen traps incl. Sony `0x3170`) + SoC HAL invariants (`SM8850`/`SM8750`/`SM8650`/`SM8550`/`MT6985`) + full **[Sony](hardware-database/Sony/Common-Register-Map/README.md)**, **[OmniVision](hardware-database/OmniVision/Common-Register-Map/README.md)**, **[SmartSens](hardware-database/SmartSens/Common-Register-Map/README.md)** & **[Samsung](hardware-database/Samsung/Common-Register-Map/README.md)** register bibles |
| **[devices/](devices/)** | **Community Device Hardware Database (PR Standard)** | Per-device `device.json`, `capabilities.json`, `unlock-recipe.md`, **mandatory `thought-chain.md`** reasoning log, and **mandatory `progress.md`** (Completed + Not Started log) |
| **[docs/en/](docs/en/README.md)** | **English Documentation Portal** | English architecture index, cross-platform reverse-engineering playbooks, and benchmark summaries |
| **[scripts/validate_hardware_db.py](scripts/validate_hardware_db.py)** | **Local & GitHub Actions PR Gate** | Enforces schema validity, honest verification tiers, zero OEM binaries, mandatory `thought-chain.md`, and mandatory `progress.md` (Completed vs. Not Started) |
| **[01_通用移植教程/](01_通用移植教程/README.md)** | **Full 12-Chapter Cross-Platform Manual (ZH)** | Deep-dive chapters 00–11 covering Sensor I2C/PLL, CSI-2/C-PHY/D-PHY, HAL3/CamX, 50MP/ISZ, DCG16/LOFIC, HFR/SMVR, and complete flagship blueprints |
| **[02_X90_Pro_项目文档与参考资料/](02_X90_Pro_项目文档与参考资料/README_项目进度.md)** | **MediaTek MT6985 Case Archive (vivo X90 Pro)** | IMX989 + IMX758 + IMX663 + S5KGD2 iteration logs, issue closures, and Sony sensor porting references |
| **[03_KSU模块与发布包/](03_KSU模块与发布包/)** | **Reversible KernelSU Module Script Templates** | Partition-safe bind-mount & `on/off/status` shell templates, WebUI, and Python rebuild scripts (source only) |
| **[04_内核驱动源码/](04_内核驱动源码/)** | **Reversible LKM & Headless NDK Benchmark Source** | Runtime `kprobe` register-injection LKM (`x90_dcg_helper_v4.c`) + cross-device headless `camera2ndk` pixel-purity benchmark (`oc_work/cam2_oc_bench.cpp`) |
| **[05_实验数据与备份/](05_实验数据与备份/)** | **Focused Experimental Review Reports** | Camera2 50MP aux access analysis, DCG dark-noise review, and low-ISO PDAF optical review |
| **[06_OnePlus_Pad3Pro_高通平台/](06_OnePlus_Pad3Pro_高通平台/README_项目进度.md)** | **Qualcomm SM8850 Case Archive (OnePlus Pad 3 Pro)** | SmartSens SC1320CS / SC820CS CamX v6 `.sensormodule.*.bin` RE report, CRC64 patcher scripts, physical OC walls, and **2-frame pseudo-DCG HAL fusion source** (`recovered_source_only`) |
| **[08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/](08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/README_项目进度.md)** | **Qualcomm SM8850 Flagship Case #3 (Xiaomi 17 Ultra)** | OV50X 14+12 LOFIC+DCG16 @ 60.2fps Vulkan Provider, Adreno 840 flat-inline SPIR-V, all-lens 50MP/200MP dual-IFE preservation, Apple-rounded floating overlay & 120+ sensor register atlas |
| **[09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/](09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/README_项目进度.md)** | **Qualcomm SM8850 Case #4 (Xiaomi 17 Pro / Pro Max · Early Progress)** | **Completed so far**: STX9500U main-camera real-time DCG ratio (`1×–16×`) & LOFIC gain floor (`1×–4×`) via 481 B ARM64 cave + overlay (`v2.2`, live DCG16 verified on 17 Pro Max MotionCam). **Not started yet**: LOFIC fusion pipeline, 50MP/ISZ/OC, video streams & Max aux lenses ([TODO](09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/TODO_ROADMAP.md)) |
| **[07_Codex_Skills/](07_Codex_Skills/)** | **Four AI Agent / Codex Skills (Small-Model + 1M Pro) + 30 Tests** | `android-cam-offline-atlas` (lean local 35B edition), `android-cam-offline-atlas-pro` (1M frontier ARM64 `.so` disassembly Pro edition), `android-cam-unlock-kb` (4-card live unlock linked to KB), and `android-cam-unlock-standalone` (zero-dependency live unlock) |

---

## 2. Four Fail-Closed Codex / AI Agent Skills (`v8.0` Baby-Proof 4-Card Architecture)

Located under [07_Codex_Skills/](07_Codex_Skills/), these skills are engineered for both **local quantized 35B models (e.g., Qwen4-35B-A3B)** and 1M frontier models using compact 4-card routers, deterministic binary tools, anti-laziness sanity gates, and 3-round circuit breakers:

| Skill | Use Case | Key Capabilities |
|---|---|---|
| **[android-cam-offline-atlas](07_Codex_Skills/android-cam-offline-atlas/SKILL.md)** | **Offline OTA Atlas (Local 35B Small-Model Edition)** | Lean 47-line router + zero-token Python detectives (`RAW12/14 DETECTIVE`, `GAIN_AUDIT`, `FLAT_GAIN_SUSPECT`, `DCG_GAIN_ISO_AUDIT`, `COMPANION_ISP_CHANNEL`) + `Card 0` selective `vendor+odm+vendor_dlkm` unpack + **Qualcomm Chromatix v3.4/v3.5/v5(Xiaomi/vivo/OPlus shifted)/v6 + MediaTek Dimensity `imgsensor.ko` (ELF64 relocation) dual-platform built-in decoders** + OPlus/QRD decoy filter + **2×/4× ISZ & DCG LCG/HCG split ISO** + bilingual HTML/PNG/MD renderer |
| **[android-cam-offline-atlas-pro](07_Codex_Skills/android-cam-offline-atlas-pro/SKILL.md)** | **Deep Silicon Forensics Atlas (1M Commercial Pro Edition)** | Built for 1M-context frontier models (**DeepSeek V4.1F / Claude / Gemini Pro / GPT**): adds **`ocs_so_audit.py` automatic ARM64 `.so` exposure/gain/DCG disassembly & `.rodata` LUT extraction**, full cross-generation vendor register-map cross-checks, OEM HAL usecase mapping, and a **99-point adversarial self-audit checklist** |
| **[android-cam-unlock-kb](07_Codex_Skills/android-cam-unlock-kb/SKILL.md)** | **Live All-Lens Unlock (Connected to KB)** | v8.0 4-card router (Card A Recon → Card B All-Lens Full-Res/HFR → Card C DCG/LOFIC & Pixel Purity → Card D Rollback & 3-Round Breaker) linked to `BABY_QUICK_INDEX.md` + 5-stage `audit_gate.py` |
| **[android-cam-unlock-standalone](07_Codex_Skills/android-cam-unlock-standalone/SKILL.md)** | **Zero-Dependency Standalone Live Unlock** | Shares byte-identical core scripts with `kb` edition; self-contained for blind benchmarks or standalone deployment |

### Quick Install

1. Copy `07_Codex_Skills/android-cam-unlock-standalone` and/or `07_Codex_Skills/android-cam-unlock-kb` into `~/.codex/skills/` (Windows: `%USERPROFILE%\.codex\skills\`).
2. When using `android-cam-unlock-kb`, set `CAM_UNLOCK_KB_ROOT=/path/to/OpenCamSilicon` (or run directly from inside this cloned repository—auto-discovered via `<SKILL_DIR>/../..`).
3. Requirements: Python 3.10+ (`pip install capstone` for ARM64 disassembly), `adb`, a rooted Android device (KernelSU / Magisk), and optionally Android NDK for headless `camera2ndk` (`su 1000`) probing.
4. Run the local test & DB validation suite:
   ```bash
   python scripts/validate_hardware_db.py
   python 07_Codex_Skills/tests/test_skill_tools.py
   ```

### Built-In Anti-Omission & Hardware Physics Guards

- **Full-Lens × Full-Tier × Dual-Track Coverage**: Re-parses raw `dumpsys_media_camera.txt` (catches dropped secondary lenses and truncated dumps), enforces Front `4k` evaluation (real `>= 3840` geometry or evidence-backed `not_applicable`), Rear `full_res` + `4k`/`16x9`/`isz` + `1080p_hfr` (`>= 60 fps`), and both `raw` + `video` tracks.
- **Retail & Stock Spec Floor**: Blocks claiming success below `max(retailSpecFps, stockFps)` (prevents shipping 4K48 on a retail 4K60 lens).
- **Same-Sensor Line-Rate Conservation (`L = FLL × fps`)**: Flags any mode lagging **>10%** behind its own readout group's `L_max` without verified hardware-wall proof (catches modes inheriting slow 8K line timing).
- **Pixel-Pure Overclocking & Hardware-Wall Proof**: Requires hitting real physical ceilings (PGA GBW, CSI bandwidth, frame corruption) and mandatory bisect if merged FPS regresses **>15%** (including CamX v6 shared `symbolID` mutation traps and `FindBestSensorMode` rounded-FPS collisions).
- **Qualcomm `persist.vendor.camera.maxRAWSizes=55` First**: Requires live single-variable A/B/A proof before ever binary-patching `camera.qcom.core.so`.
- **Cryptographic Live Verification Binding**: `06-verification.json` binds `artifactSha256`, `capabilitiesSha256`, `experimentsSha256`, and per-mode live capture measurements.

---

## 3. Community Hardware Database: Contribute via Fork + Pull Request

`OpenCamSilicon` is built as an **open, community-maintained Android camera hardware & reverse-engineering database**. Every merged device expands the shared experience base for both human developers and AI agents worldwide.

- **Contribution Guide**: [CONTRIBUTING.md](CONTRIBUTING.md) ([简体中文](CONTRIBUTING.zh-CN.md))
- **Database Schema & Verification Tiers**: [HARDWARE_DATABASE_SCHEMA.md](HARDWARE_DATABASE_SCHEMA.md) ([简体中文](HARDWARE_DATABASE_SCHEMA.zh-CN.md))
- **Required 4-File Device Bundle (`devices/<Brand>/<Model>/`)**:
  1. `device.json` — Sensors, chip IDs, Camera IDs, HAL stack, firmware build, test environment, and verification status
  2. `capabilities.json` — Verified FPS, resolutions, native bit-depth (rejects `RAW16` container spoofing), DCG/ISZ, line rates, and hardware walls
  3. `unlock-recipe.md` — Register diffs, HAL/CamX/LKM methodology, and reversible KSU instructions (**zero OEM binaries**)
  4. **`thought-chain.md` (Mandatory)** — Reverse-engineering thought chain & pitfalls log (`Phenomenon → Anchors & Deduction → Ruled-Out Paths & Pitfalls → Hardware Walls → Minimal Verification Loop`)
  5. **`progress.md` (Mandatory)** — Honest progress log explicitly separating **Completed** vs. **Not Started / Uncompleted** work (PRs without this file will fail CI)
- **Automated CI Gate**: Every Pull Request is validated automatically by GitHub Actions (`validate_hardware_db.py` + 30-test Skill suite). Unverified entries cannot claim `live_verified`.

---

## 4. Verified Devices

| Device | SoC | Platform | Status | Profile & Thought Chain |
|---|---|---|---|---|
| **vivo X90 Pro** | MediaTek `MT6985` | MTK HAL3 + V4L2 LKM | `live_verified` | [device.json](devices/vivo/X90-Pro/device.json) · [capabilities.json](devices/vivo/X90-Pro/capabilities.json) · [thought-chain.md](devices/vivo/X90-Pro/thought-chain.md) · [progress.md](devices/vivo/X90-Pro/progress.md) |
| **OnePlus Pad 3 Pro** | Qualcomm `SM8850` | Qualcomm CamX v6 | `live_verified` | [device.json](devices/OnePlus/Pad-3-Pro/device.json) · [capabilities.json](devices/OnePlus/Pad-3-Pro/capabilities.json) · [thought-chain.md](devices/OnePlus/Pad-3-Pro/thought-chain.md) · [progress.md](devices/OnePlus/Pad-3-Pro/progress.md) |
| **Xiaomi 17 Ultra** | Qualcomm `SM8850` | CamX v6 + Vulkan Camera 9 Fusion | `live_verified` | [device.json](devices/Xiaomi/17-Ultra/device.json) · [capabilities.json](devices/Xiaomi/17-Ultra/capabilities.json) · [thought-chain.md](devices/Xiaomi/17-Ultra/thought-chain.md) · [progress.md](devices/Xiaomi/17-Ultra/progress.md) |
| **Redmi K70 Pro** *(Community PR #1)* | Qualcomm `SM8650` | Qualcomm CamX / HyperOS 3 | `live_verified` | [device.json](devices/Redmi/K70-Pro/device.json) · [capabilities.json](devices/Redmi/K70-Pro/capabilities.json) · [thought-chain.md](devices/Redmi/K70-Pro/thought-chain.md) · [progress.md](devices/Redmi/K70-Pro/progress.md) |
| **Xiaomi 17 Pro** *(Offline OTA + Unicorn)* | Qualcomm `SM8850` | CamX v6 (`STX9500U` Real-Time DCG/LOFIC) | `offline_candidate` | [device.json](devices/Xiaomi/17-Pro/device.json) · [capabilities.json](devices/Xiaomi/17-Pro/capabilities.json) · [thought-chain.md](devices/Xiaomi/17-Pro/thought-chain.md) · [progress.md](devices/Xiaomi/17-Pro/progress.md) |
| **Xiaomi 17 Pro Max** *(Live DCG16 Slider Verified)* | Qualcomm `SM8850` | CamX v6 (`STX9500U` Real-Time DCG/LOFIC) | `offline_candidate` | [device.json](devices/Xiaomi/17-Pro-Max/device.json) · [capabilities.json](devices/Xiaomi/17-Pro-Max/capabilities.json) · [thought-chain.md](devices/Xiaomi/17-Pro-Max/thought-chain.md) · [progress.md](devices/Xiaomi/17-Pro-Max/progress.md) |

---

## 5. Community & QQ Groups

- **MCRAW Community (MCRAW 交流群)**: QQ Group `785344874`
- **Camera Silicon Lab (相机硅基实验室)**: QQ Group `1139551172`
- **Hardware Submissions & Discussion**: [Fork + Pull Request Guide](CONTRIBUTING.md)

---

## 6. License

- Documentation, scripts, userspace benchmark tools, and Codex Skills are licensed under the **[MIT License](LICENSE)**.
- Linux loadable kernel module (`.c`) source files under `04_内核驱动源码/` are additionally dual-licensed under **GPL-2.0-only** for Linux kernel module interface compatibility.

---

## 7. Offline Reverse-Engineered Sensor Mode Atlases (Unified Bilingual `v2_unified`)

> **Strictly Separated from Live-Verified Devices**: Located under [offline-mode-atlases/](offline-mode-atlases/README.md), this standalone section archives **pure firmware-only offline reverse-engineered sensor mode atlases** produced from official OTA extractions and ARM64 callback emulation. Every entry is strictly `offline_only` and is **never mixed into the main `devices/` live-verified matrix** until real-device capture, pixel-purity, and reversible module verification are completed.

### Mandatory Standards (`v2_unified`, CI-Enforced with Zero Exemptions)

1. **Firmware Integrity & Zero OEM Binaries**: Extract all `sensormodule`, `sensor.so`, `tuned.bin`, and `camera.qcom.core.so` files from official OTA images with full SHA-256 and CRC64 verification; **never commit proprietary OEM binaries (`.so` / `.bin` / `.img` / `.raw` / `.zip`)** or local workstation paths.
2. **Complete Lens, Module, Selector & Multi-Supplier Coverage**: Include every camera, every `sensorVersion` / `selector` table, and every supplier variant; `2160px` infographics may only merge twin rows that are 100% cell-for-cell identical across all 14 columns.
3. **Unified 14-Column Schema + Direct-Read Written ISO Range (Col 13)**: Every mode row must expose Mode/Capabilities, Output/Aspect, FPS, LLP/FLL, Line Rate (`FLL × FPS`) / Line Period / Active Readout Time (`H / fline`), OP MHz / PHY, Main Image Stream (VC/DT/bit/WxH), Short Image Stream, PDAF Stream, META Stream, Analog Gain Range & Actual I²C Register Codes, On-Chip DG, **Written ISO / DCG16** (direct-read `Main ISO min–max`, `LOFIC / VS / HCG ISO min–max`, `Full 16× ≤ ISO xxx`, and `1×` baseline via stock `ISO100Gain` + HAL `FCVTAS` — zero mental math), and Static Register Write Count / Flags.
4. **ARM64 Instruction-Level Callback Replay**: Emulate `CalculateExposure → FillExposureSettings` for every mode to separate reported values from actual I²C register writes. Claiming hardware LOFIC requires mode-enum + actual gain floor/control register + single-exposure (no separate short-shutter register writes) proof; never mislabel `DCG+VS` or software aliases as hardware LOFIC.
5. **Required Bilingual 6-Artifact Bundle**: Each `offline-mode-atlases/<Brand-Model>/` folder must include: (1) standalone offline **bilingual** 14-column interactive HTML (`0` external requests, `0` broken links, 1-click `中文 / EN` toggle + `?lang=en`, click-mode-ID bilingual Fill I²C drawer), (2) **both Chinese & English `2160px`-wide ultra-HD PNG infographics** (dual headless Chrome pixel-identical render, `0` glyph overflow/clipping), (3) independent Markdown analysis report (covering LOFIC register & ratio analysis, with optional standalone 17U-benchmarked dual-stream register manual as provided for 18 Pro Max), (4) **`verification.json`** (`atlasStandard: "v2_unified"`, `bilingual: true`, `png` + `pngEn`, full `outputs` SHA-256), (5) **mandatory `progress.md`**, and (6) **mandatory `thought-chain.md`** covering all 5 reverse-engineering reasoning pillars.

### Archived Offline Sensor Mode Atlases (All 16 Devices Unified to Bilingual `v2_unified`)

| Device (Codename / SoC) | Hardware LOFIC Verdict & Key Findings | Bilingual Interactive HTML (14-Col + Fill Drawer) | 2160px Infographics (ZH / EN) | Deep-Dive Reports & Register Sheets | Progress & Thought Chain |
|---|---|---|---|---|---|
| **iQOO Neo9 Pro** (`PD2339` · Dimensity 9300 `MT6989`) | **First MediaTek Dimensity offline atlas · built-in `mtk-imgsensor-ko` ELF64 reloc decoder** (No DCG / No LOFIC, all 3 sensors / 60 modes 10-bit RAW10; Wide 23mm `IMX920` 28 modes with 4× `STAGGER2_DOL2` `M15/16/19/23` + 5× `2× ISZ` + 50MP/8K30 Quad, Binning floor `1.43–64.0×`; Ultra 15mm `S5KJN1` 4K60/`64×`; Front 16MP `S5K3P9SP` `16×`) | [Neo9 Pro Bilingual HTML](offline-mode-atlases/iQOO-Neo9-Pro/iQOONeo9Pro_全镜头模式表.html) | [ZH PNG](offline-mode-atlases/iQOO-Neo9-Pro/iQOONeo9Pro_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/iQOO-Neo9-Pro/iQOONeo9Pro_Sensor_Mode_Atlas_EN.png) | [Neo9 Pro Report](offline-mode-atlases/iQOO-Neo9-Pro/PD2339_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/iQOO-Neo9-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/iQOO-Neo9-Pro/thought-chain.md) |
| **Huawei Mate 90 Pro Max** (`CMM-AL00` · Kirin 9050) | First HarmonyOS 7 / ANCO 117-key device; main `TCG_2EXP` (`Loficbypass` comment ≠ hardware switch); tele 200MP RAW10 ≠ DNG | [Bilingual HTML](offline-mode-atlases/Huawei-Mate-90-Pro-Max/HuaweiMate90ProMax_全镜头模式表_Astra版.html) | [ZH PNG](offline-mode-atlases/Huawei-Mate-90-Pro-Max/HuaweiMate90ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Huawei-Mate-90-Pro-Max/HuaweiMate90ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [CMM-AL00 Report](offline-mode-atlases/Huawei-Mate-90-Pro-Max/CMM-AL00_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Huawei-Mate-90-Pro-Max/progress.md) · [thought-chain.md](offline-mode-atlases/Huawei-Mate-90-Pro-Max/thought-chain.md) |
| **vivo X200 Ultra** (`PD2454` · SM8750) | **First vivo Qualcomm flagship · Triple-Lens 4K60 14-bit On-Chip DCG14** (Dual 35mm/14mm Sony `LYT-818` `IMX06C` `256×` proves Sony **`+0x10` shift** `0x3180-82=01/00/10` DCG14, `01/01/10` Split-DXG, `0x3190=01` DOL2; 85mm 200MP Periscope `S5KHP9` `128×` enables `M12/M23` on-chip DCG14 `0x0B30=0x010F` + 4× Split-DXG + **2× & 4× ISZ** + 200MP 7.5fps + 720p480; Front 50MP `S5KJN1` 4K60) | [X200U Bilingual HTML](offline-mode-atlases/vivo-X200-Ultra/vivoX200Ultra_全镜头模式表.html) | [ZH PNG](offline-mode-atlases/vivo-X200-Ultra/vivoX200Ultra_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/vivo-X200-Ultra/vivoX200Ultra_Sensor_Mode_Atlas_EN.png) | [X200 Ultra Report](offline-mode-atlases/vivo-X200-Ultra/PD2454_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/vivo-X200-Ultra/progress.md) · [thought-chain.md](offline-mode-atlases/vivo-X200-Ultra/thought-chain.md) |
| **OnePlus 13** (`PJZ110` · SM8750) | **First OnePlus / ColorOS 16 flagship · Main LYT-808 4K60 + Ultra-Wide S5KJN5 Dual 12-bit On-Chip DCG12** (23mm `LYT-808` `0x9186` `64×` proves `M33/34/40/42` 4K60 12-bit DCG12 `4×` ratio `LCG 1–16× / HCG 4–64×` + `2× ISZ`; 15mm `S5KJN5` merged `S+L` twin, ARM64 `.so` proves `M03/09` DCG12 `4×` ratio `LCG 1–20× / HCG 4–80×`; 73mm 3× Periscope `LYT-600/IMX882` `64×` + `2× ISZ`; Front 32MP `IMX615`) | [OP13 Bilingual HTML](offline-mode-atlases/OnePlus-13/OnePlus13_全镜头模式表.html) | [ZH PNG](offline-mode-atlases/OnePlus-13/OnePlus13_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/OnePlus-13/OnePlus13_Sensor_Mode_Atlas_EN.png) | [OnePlus 13 Report](offline-mode-atlases/OnePlus-13/PJZ110_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/OnePlus-13/progress.md) · [thought-chain.md](offline-mode-atlases/OnePlus-13/thought-chain.md) |
| **Xiaomi 18 Pro Max** (`madrid` · SM8950) | **ONLY hardware LOFIC in Xiaomi 18 series** (`0xBFA1 wide_c/d` M06/M12 `LOFIC ISO 58–800`, M17 `58–400`; dynamic `hdrDeclineRatio` cap `V/1.17f`) | [18PM Bilingual HTML](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_全镜头模式表_Astra版.html) | [ZH PNG](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [Main LOFIC](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_madrid_主摄LOFIC深度分析.md) · [Aux/Tuned](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_madrid_副摄与调优分析.md) · [LOFIC Dual-Stream Register & Ratio Manual (vs 17U)](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_LOFIC双流控制寄存器与增益倍率专表_对标17U.md) | [progress.md](offline-mode-atlases/Xiaomi-18-Pro-Max/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-18-Pro-Max/thought-chain.md) |
| **Xiaomi 18 Pro** (`hongkong` · SM8950) | **No hardware LOFIC** (`0xBF89` M05/M08 are `DCG+VS` only, floor `0x0080`; HP5 `1×=ISO 20`) | [18P Bilingual HTML](offline-mode-atlases/Xiaomi-18-Pro/Xiaomi18Pro_全镜头模式表_Astra版.html) | [ZH PNG](offline-mode-atlases/Xiaomi-18-Pro/Xiaomi18Pro_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-18-Pro/Xiaomi18Pro_Sensor_Mode_Atlas_EN_Astra.png) | [18 Pro Report](offline-mode-atlases/Xiaomi-18-Pro/hongkong_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-18-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-18-Pro/thought-chain.md) |
| **Xiaomi 18** (`venice` · SM8950 `art`) | **No hardware LOFIC** (`0xBF89` M05/M08 are `DCG+VS` only; `wide_a/b v0 M05` has `ADC 0/1` diff) | [18 Bilingual HTML](offline-mode-atlases/Xiaomi-18/Xiaomi18_全镜头模式表_Astra版.html) | [ZH PNG](offline-mode-atlases/Xiaomi-18/Xiaomi18_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-18/Xiaomi18_Sensor_Mode_Atlas_EN_Astra.png) | [18 Report](offline-mode-atlases/Xiaomi-18/venice_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-18/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-18/thought-chain.md) |
| **Xiaomi 17 Pro Max** (`popsicle` · SM8850) | **Main `STX9500U` hardware LOFIC** (4 dual-stream LOFIC `ISO 70–797` + `M38` single-stream; `M29` floor `ISO 125`; full OTA completes periscope **`S5KGN8`** incl. 4K120/240/480fps) | [17PM Bilingual HTML](offline-mode-atlases/Xiaomi-17-Pro-Max/Xiaomi17ProMax_全镜头模式表_Astra版.html) | [ZH PNG](offline-mode-atlases/Xiaomi-17-Pro-Max/Xiaomi17ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-17-Pro-Max/Xiaomi17ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [17 Pro Max Report](offline-mode-atlases/Xiaomi-17-Pro-Max/popsicle_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-17-Pro-Max/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-17-Pro-Max/thought-chain.md) |
| **Xiaomi 17 Pro** (`pandora` · SM8850) | **Main `STX9500U` hardware LOFIC** (4 dual-stream LOFIC `ISO 70–797` + `M38` single-stream; Tele `S5KJN5` proven **`M07` RAW12 DSG** `ISO 25–500`, `M06` is RAW10) | [17P Bilingual HTML](offline-mode-atlases/Xiaomi-17-Pro/Xiaomi17Pro_全镜头模式表_Astra版.html) | [ZH PNG](offline-mode-atlases/Xiaomi-17-Pro/Xiaomi17Pro_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-17-Pro/Xiaomi17Pro_Sensor_Mode_Atlas_EN_Astra.png) | [17 Pro Report](offline-mode-atlases/Xiaomi-17-Pro/pandora_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-17-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-17-Pro/thought-chain.md) |
| **Xiaomi 17** (`pudding` · SM8850) | **No verified hardware LOFIC** (`OVX9500` 5× RAW14 DCG, `1×=ISO 64`, 8K `M17` `ISO 44–1020`, full 16× `≤1471`) | [17 Bilingual HTML](offline-mode-atlases/Xiaomi-17/Xiaomi17_全镜头模式表_Astra版.html) | [ZH PNG](offline-mode-atlases/Xiaomi-17/Xiaomi17_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-17/Xiaomi17_Sensor_Mode_Atlas_EN_Astra.png) | [17 Report](offline-mode-atlases/Xiaomi-17/pudding_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-17/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-17/thought-chain.md) |
| **Xiaomi 15 Ultra** (`xuanyuan` · SM8750) | **No hardware LOFIC** (Local Qwen4-SC117 blind exam + silicon audit; Wide 23mm `LYT-900` 3× `ON_CHIP_DCG14` `M04/M12/M24` + 5× Split-DXG + 10× DOL/LBMF + 4K120/480fps; 4.3× 200MP Periscope 100mm `S5KHP9` `128×` w/ 4× Split-DXG + 8K30/4K120/240fps; 3× Tele 70mm `IMX858`; Ultra 14mm `S5KJN5`; Front `OV32B40`) | [15U Bilingual HTML](offline-mode-atlases/Xiaomi-15-Ultra/Xiaomi15Ultra_全镜头模式表.html) | [ZH PNG](offline-mode-atlases/Xiaomi-15-Ultra/Xiaomi15Ultra_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-15-Ultra/Xiaomi15Ultra_Sensor_Mode_Atlas_EN.png) | [15 Ultra Report](offline-mode-atlases/Xiaomi-15-Ultra/xuanyuan_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-15-Ultra/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-15-Ultra/thought-chain.md) |
| **Xiaomi 15 Pro** (`haotian` · SM8750) | **No verified hardware LOFIC** (`OVX9100` `M04/11/16/22` Split DXG (DXG Timing, 2×10b); `M20` is the only on-chip RAW14 DCG mode, E0 first clips at R16 / Q10 5908, request `ISO 1150`; `IMX858` 5× tele `0x03DF`=`ISO 1552` & `1–15×` in-window DG; all `1×=ISO 50` via `libcamxcoreutils.so@0x413B10`) | [15P Bilingual HTML](offline-mode-atlases/Xiaomi-15-Pro/Xiaomi15Pro_全镜头模式表_Astra版.html) | [ZH PNG](offline-mode-atlases/Xiaomi-15-Pro/Xiaomi15Pro_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-15-Pro/Xiaomi15Pro_Sensor_Mode_Atlas_EN_Astra.png) | [15 Pro Report](offline-mode-atlases/Xiaomi-15-Pro/haotian_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-15-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-15-Pro/thought-chain.md) |
| **Xiaomi 15** (`dada` · SM8750) | **No verified hardware LOFIC** (First local Qwen4 delivery; Wide 23mm `OVX9100` unique `M20` DCG14 + 4× Split-DXG; 2.6× Tele 60mm `S5KJN5` `160×` with `ofilm`/`sunny` `M05` PDAF `VC1/VC2` diff; ref `1×=ISO 50`) | [15 Bilingual HTML](offline-mode-atlases/Xiaomi-15/Xiaomi15_全镜头模式表.html) | [ZH PNG](offline-mode-atlases/Xiaomi-15/Xiaomi15_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-15/Xiaomi15_Sensor_Mode_Atlas_EN.png) | [15 Report](offline-mode-atlases/Xiaomi-15/dada_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-15/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-15/thought-chain.md) |
| **Xiaomi 14** (`houji` · SM8650) | **No verified hardware LOFIC** (Solo local Qwen4 delivery; Wide 23mm `OVX9000` 8× `ON_CHIP_DCG14` incl. 4K60 + 4× `STAGGER3_DOL3` `255×`, 16× linear RAW14 excluded; 23/14/75mm focal labels) | [14 Bilingual HTML](offline-mode-atlases/Xiaomi-14/Xiaomi14_全镜头模式表.html) | [ZH PNG](offline-mode-atlases/Xiaomi-14/Xiaomi14_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-14/Xiaomi14_Sensor_Mode_Atlas_EN.png) | [14 Report](offline-mode-atlases/Xiaomi-14/houji_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-14/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-14/thought-chain.md) |
| **Xiaomi 13** (`fuxi` · SM8550) | **No hardware LOFIC / No on-chip DCG14** (Solo local Qwen4 2m57s delivery; Wide 23mm `IMX800` `M08–M11` verified 2/3-exp DOL-HDR via `0x3170/71` + separate CITs, 480/960fps; Ultra 15mm `OV13B10`; 3.2× Tele 75mm `S5K3K1`; Front `OV32C`) | [13 Bilingual HTML](offline-mode-atlases/Xiaomi-13/Xiaomi13_全镜头模式表.html) | [ZH PNG](offline-mode-atlases/Xiaomi-13/Xiaomi13_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-13/Xiaomi13_Sensor_Mode_Atlas_EN.png) | [13 Report](offline-mode-atlases/Xiaomi-13/fuxi_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-13/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-13/thought-chain.md) |
| **Xiaomi 12S Ultra** (`thor` · SM8475) | **No on-chip DCG14 / No hardware LOFIC** (First 100% hands-off solo local Qwen4-SC117 end-to-end delivery: autonomous OTA lookup → mirror-raced `vendor+odm` stream → self-decoded SM8475 Chromatix v3.4 56B symbols → 7-file `v2_unified` atlas; Wide 23mm `IMX989` 4× DOL3 + 1× DOL2 + 480/960fps, `M11` flagged `UNKNOWN_NEEDS_LIVE_TEST`; Ultra 12mm + 5× Tele 120mm dual `IMX586`; Front `OV32C`) | [12SU Bilingual HTML](offline-mode-atlases/Xiaomi-12S-Ultra/Xiaomi12SUltra_全镜头模式表.html) | [ZH PNG](offline-mode-atlases/Xiaomi-12S-Ultra/Xiaomi12SUltra_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-12S-Ultra/Xiaomi12SUltra_Sensor_Mode_Atlas_EN.png) | [12S Ultra Report](offline-mode-atlases/Xiaomi-12S-Ultra/thor_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-12S-Ultra/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-12S-Ultra/thought-chain.md) |

> Full specification: [offline-mode-atlases/README.md](offline-mode-atlases/README.md).
