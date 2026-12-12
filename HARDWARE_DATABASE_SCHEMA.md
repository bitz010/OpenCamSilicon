> **Language**: **English** | [简体中文](HARDWARE_DATABASE_SCHEMA.zh-CN.md)

# OpenCamSilicon Hardware Database Schema (`v1.0`)

This document specifies the directory layout, JSON schemas, verification tiers, mandatory thought-chain log, and mandatory progress log format enforced across `hardware-database/` and `devices/` by [scripts/validate_hardware_db.py](scripts/validate_hardware_db.py) in both local checks and GitHub Actions CI.

---

## 1. Directory Layout

### SoC Platform Entries: `hardware-database/<SoC_Vendor>/<SoC>/`
- `<SoC_Vendor>`: `Qualcomm`, `MediaTek`, `Samsung`, `Google`, `HiSilicon`, `Unisoc`, etc.
- `<SoC>`: Standard silicon identifier (e.g., `SM8550`, `SM8850`, `MT6985`, `MT6991`, `Exynos2400`).
- Must contain a substantive `README.md` summarizing the HAL stack, platform invariants (e.g., Qualcomm `persist.vendor.camera.maxRAWSizes=55`, CamX binary format, MTK metastore/LKM behavior), and links to verified devices.

### Device Entries: `devices/<Brand>/<Model>/`
- Use ASCII letters, digits, and hyphens for directory names (e.g., `devices/vivo/X90-Pro/`, `devices/OnePlus/Pad-3-Pro/`, `devices/Xiaomi/17-Ultra/`).
- **Must contain all 5 files**:
  1. `device.json` — Hardware metadata, firmware build, test environment, and complete sensor/Camera ID inventory
  2. `capabilities.json` — Per-lens / per-mode benchmark matrix, RAW/Video paths, bit-depth, line-rate parameters, and hardware walls
  3. `unlock-recipe.md` — Unlock & overclock methodology (register diffs, HAL/CamX/LKM approach; **zero OEM binaries**)
  4. `thought-chain.md` — **Mandatory reverse-engineering thought chain & pitfalls log**
  5. `progress.md` — **Mandatory honest progress log explicitly separating Completed vs. Not Started / Uncompleted items**

---

## 2. Verification Status Tiers (Fail-Closed Honesty)

Every device and mode MUST declare `verificationStatus`. Unverified data can **never** claim `live_verified`:

| Status | Meaning | Merge Requirements |
|---|---|---|
| `unverified_draft` | Preliminary notes or hypothesis | Clearly labeled unverified; cannot claim confirmed results |
| `offline_candidate` | Decoded/disassembled from target firmware | Backed by binary/register reasoning in `thought-chain.md` |
| `live_verified` | Live-verified on hardware with reversible toggle | Requires `firmwareVersion`, `testEnvironment`, `verificationEvidence` (`onOffReversibleVerified: true` & `pixelPurityChecked: true`), `overclockWalls` (when overclocked), and `achievedFps >= max(retailSpecFps, stockFps)` |

---

## 3. `device.json` Specification

```json
{
  "schemaVersion": 1,
  "brand": "OnePlus",
  "model": "Pad 3 Pro",
  "codename": "PLK110 / OP611FL1 / OPD2513",
  "socVendor": "Qualcomm",
  "soc": "SM8850",
  "halStack": "Qualcomm CamX v6 / CHI",
  "firmwareVersion": "ColorOS 16 (Android 16)",
  "verificationStatus": "live_verified",
  "testEnvironment": {
    "androidVersion": "16",
    "kernelVersion": "6.6.x-android16",
    "rootMethod": "KernelSU",
    "probeTool": "cam2_oc_bench (headless camera2ndk via su 1000)"
  },
  "cameras": [
    {
      "cameraId": "0",
      "facing": "back",
      "role": "main",
      "sensorModel": "SmartSens SC1320CS",
      "chipId": "0xC658",
      "nativeResolution": "4160x3120",
      "csiPhy": "4-lane D-PHY 10-bit",
      "stockMaxFps": 30,
      "retailSpecMaxFps": 30,
      "notes": "Single rear 13MP sensor"
    }
  ]
}
```

**Mandatory checks**:
- `schemaVersion == 1`
- Non-empty, non-placeholder strings for `brand`, `model`, `socVendor`, `soc`, `halStack`, `firmwareVersion`
- Valid `verificationStatus` in `{unverified_draft, offline_candidate, live_verified}`
- `testEnvironment` includes `androidVersion`, `rootMethod`, `probeTool`
- Non-empty `cameras[]` with unique `cameraId`, valid `facing` (`back`/`front`/`external`), `role`, `sensorModel`, `nativeResolution`
- Matching platform doc exists at `hardware-database/<socVendor>/<soc>/README.md`

---

## 4. `capabilities.json` Specification

```json
{
  "schemaVersion": 1,
  "verificationStatus": "live_verified",
  "verificationEvidence": {
    "onOffReversibleVerified": true,
    "pixelPurityChecked": true,
    "summary": "480 v1.0 acceptance frames (120 RAW + 360 YUV) + 100 v1.1 16:9 RAW16 frames verified with 0 drops and clean pixel purity"
  },
  "modes": [
    {
      "cameraId": "0",
      "modeId": "rear_m0_full_4x3_raw",
      "tier": "full_res",
      "path": "raw",
      "readoutGroup": "full_1x1",
      "width": 4160,
      "height": 3120,
      "fll": 3200,
      "llp": 1250,
      "nativeBitDepth": "RAW10",
      "dcg": false,
      "isz": false,
      "stockFps": 30.0,
      "retailSpecFps": 30.0,
      "achievedFps": 42.0,
      "verificationStatus": "live_verified",
      "notes": "VT 120->168 MHz + FLL=3200/LLP=1250"
    }
  ],
  "overclockWalls": [
    {
      "cameraId": "0",
      "lastCleanPoint": "42.00 fps @ 4160x3120 (VT=168 MHz)",
      "firstHardwareWall": "Further VT/blanking tightening hits PGA GBW pixel-purity cliff",
      "productionTarget": "42.00 fps"
    }
  ]
}
```

**Physics & Anti-Spoof Checks**:
- `tier == "4k"` requires long edge `>= 3840`; `tier == "8k"` requires long edge `>= 7000`.
- Every `live_verified` mode requires `achievedFps >= max(retailSpecFps, stockFps)` (0.5 fps measurement tolerance). Draft (`unverified_draft`) and offline (`offline_candidate`) modes may leave unknown `fll`/`llp`/`stockFps`/`achievedFps` as `null`.
- Every `mode.cameraId` and `overclockWalls[].cameraId` must match a declared `cameraId` in `device.json`.
- Any mode with `dcg: true` or native `12-bit`/`14-bit`/`16-bit`/`DCG16`/`RAW16` claims MUST provide `nativeBitDepthEvidence` proving genuine sensor histogram/ADC/register/LBIT bit-depth (Android `RAW16` container alone is rejected).
- When `verificationStatus == "live_verified"`, there must be at least one `live_verified` mode, and if any mode exceeds `stockFps`, `overclockWalls[]` MUST be non-empty.

---

## 5. `thought-chain.md` Specification (Mandatory)

Every device directory MUST include a substantive `thought-chain.md` (`>= 400` chars, zero placeholders) covering all **5 reasoning pillars**:

1. **`## 1. Phenomenon & Baseline`**: Gap between stock Camera2 / retail specs and CMOS silicon capabilities.
2. **`## 2. Reverse-Engineering Anchors & Deduction`**: Exact binaries, symbols, structs, registers, or kernel callbacks that control the active pipeline.
3. **`## 3. Ruled-Out Paths & Pitfalls`**: Dead ends eliminated and real traps encountered (e.g., shared `symbolID`, `FindBestSensorMode` rounded-FPS collisions, `maxRAWSizes`, `SIGPIPE`, SELinux/tmpfs `noexec`).
4. **`## 4. Hardware Walls & OC Limits`**: Real physical ceilings reached (PGA GBW, CSI link bandwidth, line-rate `L = FLL × fps`, dark floor, thermal).
5. **`## 5. Minimal Verification Loop`**: Reproducible steps to toggle on/off, verify rollback, and measure pixel purity.

---

## 6. `progress.md` Specification (Mandatory)

Because camera reverse-engineering spans many independent tracks (RAW streams, video streams, DCG ratio, LOFIC 14+12 fusion, full-res/ISZ, high-FPS HFR, sensor overclocking, and secondary lenses), every device directory MUST include a substantive `progress.md` (`>= 200` chars, `>= 2` section headings, `>= 2` structured checklist/bullet/table items, zero `TBD`/`FIXME`/`placeholder` stubs) covering BOTH mandatory pillars:

1. **`## 1. Completed` / `已完成`**: Explicitly list what has actually been decoded, implemented, or live-verified—clearly distinguishing RAW streams vs. video streams and offline decoding vs. live hardware proof.
2. **`## 2. Not Started / Uncompleted` / `未完成与未开始`**: Explicitly list every major capability that has NOT been completed or started yet (e.g., LOFIC fusion pipeline, 50MP/ISZ/8K unlocks, low-res HFR, sensor overclocking, third-party video streams, secondary lenses, or pending live verification).
