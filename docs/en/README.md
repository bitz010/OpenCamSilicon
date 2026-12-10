> **Language**: **English** | [简体中文总目录](../../01_通用移植教程/README.md)

# OpenCamSilicon — English Documentation Portal

Welcome to the English documentation gateway for **OpenCamSilicon**. All core reverse-engineering playbooks, platform guides, AI Agent skills, and community hardware database schemas are maintained in native English below.

---

## 1. Core Reverse-Engineering Playbooks (English)

These concise, battle-tested engineering manuals distill the full 12-chapter knowledge base into directly actionable cross-platform references:

| Guide | Topic |
|---|---|
| **[Reverse-Engineering Thought Chain](../../07_Codex_Skills/android-cam-unlock-standalone/references/re-thought-chain.md)** | 8-step deductive workflow from unknown rooted Android phone to full sensor/HAL/OC unlock |
| **[Qualcomm CamX / CHI Playbook](../../07_Codex_Skills/android-cam-unlock-standalone/references/qualcomm-camx.md)** | CamX v6 `.sensormodule.*.bin` layout, CRC64, shared `symbolID` trap, `maxRAWSizes=55` rule, and 4-point timing sync |
| **[MediaTek HAL3 & V4L2 Playbook](../../07_Codex_Skills/android-cam-unlock-standalone/references/mediatek-hal3.md)** | `libmtkcam_metastore.so`, `featurepolicy`, kernel `imgsensor`, reversible `kprobe` LKM injection, and 14-bit ISP LBIT |
| **[Sensor Physics & Pixel-Pure Overclocking](../../07_Codex_Skills/android-cam-unlock-standalone/references/sensor-physics-oc.md)** | Retail-spec floor, same-sensor line-rate conservation (`L = FLL × fps`), C-PHY vs D-PHY bandwidth, PGA GBW walls, and native bit-depth vs `RAW16` container |
| **[Android `mksh`, ADB & KernelSU Invariants](../../07_Codex_Skills/android-cam-unlock-standalone/references/android-ksu-pitfalls.md)** | Headless `su 1000` NDK probing, `SIGPIPE`-safe `dumpsys`, `tmpfs` `exec`, `stat -c %C`, `resetprop` persistent purge, and reversible rollback |
| **[Fail-Closed Self-Audit Scorecard](../../07_Codex_Skills/android-cam-unlock-standalone/references/audit-scorecard.md)** | 5-stage checkpoint state machine, 100-point `audit_gate.py v7.2` rules, and built-in 2-pass adversarial red-team audit |

---

## 2. Community Hardware Database & Contribution Guides

- **[Contributing Guide (Fork + PR Workflow)](../../CONTRIBUTING.md)**
- **[Hardware Database Schema (`v1.0`)](../../HARDWARE_DATABASE_SCHEMA.md)**
- **SoC Platform Notes**:
  - [Qualcomm SM8850 (Snapdragon 8 Elite Gen 5)](../../hardware-database/Qualcomm/SM8850/README.md)
  - [Qualcomm SM8650 (Snapdragon 8 Gen 3)](../../hardware-database/Qualcomm/SM8650/README.md)
  - [Qualcomm SM8550 (Snapdragon 8 Gen 2)](../../hardware-database/Qualcomm/SM8550/README.md)
  - [MediaTek MT6985 (Dimensity 9200)](../../hardware-database/MediaTek/MT6985/README.md)
- **CMOS Sensor Register Databases (Cross-Generation Audits)**:
  - [Sony Common Register Map (`IMX*` / `LYT*`, 38 stems + MIPI CCS)](../../hardware-database/Sony/Common-Register-Map/README.md) · [JSON](../../hardware-database/Sony/Common-Register-Map/sony_register_summary.json) · [Sony IMX989 DCG16/ISZ](../../hardware-database/Sony/IMX989/README.md)
  - [OmniVision Common Register Map (`OV*`, 45 drivers)](../../hardware-database/OmniVision/Common-Register-Map/README.md) · [JSON](../../hardware-database/OmniVision/Common-Register-Map/omnivision_register_summary.json) · [OmniVision OV50X (Light Fusion 1050L, 43-mode LOFIC+DCG)](../../hardware-database/OmniVision/OV50X/README.md) · [Automotive OX/OS On-Chip HDR/PWL (`OX03C10`/`OX08B40`/`OS08C10`)](../../hardware-database/OmniVision/Automotive-OX-HDR-PWL/README.md)
  - [SmartSens Common Register Map (`SC*`, 47 models, HDR/DCG & offline LOFIC hunting blueprint)](../../hardware-database/SmartSens/Common-Register-Map/README.md) · [JSON](../../hardware-database/SmartSens/Common-Register-Map/smartsens_register_summary.json)
  - [Samsung ISOCELL Common Register Map (`S5K*`, 20 stems: 200MP `HP3SP`/`HPE`, `GN8` iDCG, `JN1`/`JN5`, telephoto `3K1`/`3M5SX`)](../../hardware-database/Samsung/Common-Register-Map/README.md) · [JSON](../../hardware-database/Samsung/Common-Register-Map/samsung_register_summary.json)
- **Verified Device Entries (with Thought Chains)**:
  - **OnePlus Pad 3 Pro (Qualcomm SM8850)**: [device.json](../../devices/OnePlus/Pad-3-Pro/device.json) · [capabilities.json](../../devices/OnePlus/Pad-3-Pro/capabilities.json) · [unlock-recipe.md](../../devices/OnePlus/Pad-3-Pro/unlock-recipe.md) · [thought-chain.md](../../devices/OnePlus/Pad-3-Pro/thought-chain.md)
  - **Xiaomi 17 Ultra (Qualcomm SM8850, OV50X LOFIC+DCG16)**: [device.json](../../devices/Xiaomi/17-Ultra/device.json) · [capabilities.json](../../devices/Xiaomi/17-Ultra/capabilities.json) · [unlock-recipe.md](../../devices/Xiaomi/17-Ultra/unlock-recipe.md) · [thought-chain.md](../../devices/Xiaomi/17-Ultra/thought-chain.md)
  - **vivo X90 Pro (MediaTek MT6985)**: [device.json](../../devices/vivo/X90-Pro/device.json) · [capabilities.json](../../devices/vivo/X90-Pro/capabilities.json) · [unlock-recipe.md](../../devices/vivo/X90-Pro/unlock-recipe.md) · [thought-chain.md](../../devices/vivo/X90-Pro/thought-chain.md)
  - **Redmi K70 Pro (Qualcomm SM8650, Community PR #1)**: [device.json](../../devices/Redmi/K70-Pro/device.json) · [capabilities.json](../../devices/Redmi/K70-Pro/capabilities.json) · [unlock-recipe.md](../../devices/Redmi/K70-Pro/unlock-recipe.md) · [thought-chain.md](../../devices/Redmi/K70-Pro/thought-chain.md)

---

## 3. Reusable Open-Source Tools & Codex Skills

- **Generic Python CLI Tools** (`07_Codex_Skills/android-cam-unlock-standalone/scripts/`):
  - `cam_recon.py` — Read-only ADB baseline collector (`dumpsys` EOF-drained, streaming `exec-out` tar, `01-baseline.json` builder)
  - `qti_v6_inspect.py` — Qualcomm CamX v6 `.sensormodule.*.bin` decoder, CRC64 verifier/writer, shared `symbolID` auditor, ordered `--diff-modes`
  - `elf_arm64_inspect.py` — ELF64 + AArch64 Capstone disassembler & symbol/string inspector
  - `audit_gate.py` — Authoritative fail-closed v7.2 stage gate & 2-pass adversarial scorer
- **Cross-Device Headless NDK Camera2 Benchmark**: [cam2_oc_bench.cpp](../../04_内核驱动源码/oc_work/cam2_oc_bench.cpp) (compile with Android NDK `-O2 -std=c++17 -lcamera2ndk -lmediandk -landroid -static-libstdc++` and run via `su 1000`)
- **Automated PR Validator**: [scripts/validate_hardware_db.py](../../scripts/validate_hardware_db.py)
- **Complete Chinese Deep-Dive Textbook (Chapters 00–11)**: [01_通用移植教程/README.md](../../01_通用移植教程/README.md)
