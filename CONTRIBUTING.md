> **Language**: **English** | [简体中文](CONTRIBUTING.zh-CN.md)

# Contributing to OpenCamSilicon

Thank you for helping build an open, community-driven Android camera hardware & reverse-engineering knowledge base!

Every new device contributed via **GitHub Fork + Pull Request (PR)** makes both human reverse-engineering and autonomous AI agents (`android-cam-unlock-kb`) smarter on the next phone.

---

## 1. What You Can Contribute (3 Data Pillars + Mandatory Thought-Chain & Progress Logs)

Device entries live under `devices/<Brand>/<Model>/`, while SoC-wide platform invariants live under `hardware-database/<SoC_Vendor>/<SoC>/`:

```text
OpenCamSilicon/
├── hardware-database/
│   ├── Qualcomm/
│   │   ├── SM8550/README.md
│   │   └── SM8850/README.md
│   └── MediaTek/
│       └── MT6985/README.md
├── devices/
│   ├── vivo/
│   │   └── X90-Pro/
│   │       ├── device.json          # 1. Hardware profile (sensors, Camera IDs, HAL, firmware)
│   │       ├── capabilities.json    # 2. Measured results (FPS, resolution, bit-depth, walls, status)
│   │       ├── unlock-recipe.md     # 3. Unlock & OC recipe (registers, patches, reversible KSU notes)
│   │       ├── thought-chain.md     # 4. MANDATORY: Reverse-engineering thought chain & pitfalls log
│   │       └── progress.md          # 5. MANDATORY: Honest progress log (Completed + Not Started / Uncompleted)
│   └── OnePlus/
│       └── Pad-3-Pro/
│           └── ...
├── scripts/
│   └── validate_hardware_db.py      # Shared local + GitHub Actions CI validator
└── .github/
    ├── PULL_REQUEST_TEMPLATE.md
    └── workflows/validate-hardware-db.yml
```

---

## 2. Hard Rules (Enforced Automatically by CI)

1. **Zero Proprietary OEM Binaries or Raw Media Blobs**:
   - Never commit `.so`, `.bin`, `.ko`, `.zip`, `.apk`, `.mcraw`, `.raw`, or `.dng` files.
   - Commit only plain-text JSON, Markdown docs, register diffs, and original open-source scripts/tools.
2. **Mandatory Reverse-Engineering Thought-Chain Log (`thought-chain.md`)**:
   - **PRs that dump numbers without explaining how they were discovered and verified will NOT be merged.**
   - Every device MUST include `thought-chain.md` covering: **Phenomenon & Baseline → Anchors & Deduction → Ruled-Out Paths & Pitfalls → Hardware Walls & OC Limits → Minimal Verification Loop**.
   - English is preferred for global reach (you may optionally include a `thought-chain.zh-CN.md` companion or write in Chinese—the CI validator accepts both English and Chinese section markers).
3. **Mandatory Honest Progress Log (`progress.md` — Completed & Uncompleted Scope)**:
   - **PRs without an explicit progress log listing BOTH completed items AND uncompleted / not-started items will NOT be merged.**
   - Every device MUST include `progress.md` with clear **`Completed` / `已完成`** and **`Not Started / Uncompleted` / `未完成与未开始`** sections so community members and AI agents know immediately what actually works vs. what has not been started yet (e.g., RAW stream vs. video stream, DCG vs. LOFIC fusion, secondary lenses, HFR, overclocking).
4. **Honest Verification Status (Unverified Data Cannot Claim `live_verified`)**:
   - `unverified_draft`: Preliminary specs or hypothesis only; not binary-decoded or live-tested.
   - `offline_candidate`: Target binaries decoded/disassembled and calculated offline; not yet live-tested.
   - `live_verified`: Requires `firmwareVersion`, `testEnvironment`, `verificationEvidence` (`onOffReversibleVerified: true` & `pixelPurityChecked: true`), `overclockWalls` (if overclocked), `achievedFps >= max(retailSpecFps, stockFps)`, and genuine native bit-depth proof for any DCG/12-bit/14-bit/16-bit claim.
5. **Privacy Scrubbing**:
   - Strip personal ADB device serials, IMEIs, real emails, and local workstation paths (`C:\Users\...`, etc.) before committing.

---

## 3. Step-by-Step PR Workflow (Human or AI Agent)

1. **Fork** `bitz010/OpenCamSilicon` and clone your fork locally.
2. Follow [HARDWARE_DATABASE_SCHEMA.md](HARDWARE_DATABASE_SCHEMA.md) to add or update the 5 required files under `devices/<Brand>/<Model>/`:
   - `device.json`
   - `capabilities.json`
   - `unlock-recipe.md`
   - `thought-chain.md`
   - `progress.md` *(Completed + Not Started / Uncompleted checklist)* *(Tip: `android-cam-unlock-kb` Stage 6 generates all 5 files automatically from your workspace checkpoints and `THOUGHT_CHAIN_AND_PITFALLS.md`!)*
3. If your device's SoC does not yet have an entry under `hardware-database/<SoC_Vendor>/<SoC>/README.md`, create one documenting platform-level HAL/CamX/MTK invariants and linking your device.
4. **Run the exact CI validators locally before pushing**:
   ```bash
   python scripts/validate_hardware_db.py
   python 07_Codex_Skills/tests/test_skill_tools.py
   ```
5. Push your branch and open a **Pull Request** using the PR template. Once GitHub Actions passes green and maintainers review the thought chain & verification evidence, your device joins upstream!
