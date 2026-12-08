> **Language**: **English** | [简体中文](HARDWARE_DATABASE_SCHEMA.zh-CN.md)

# OpenCamSilicon Hardware Database Schema (`v1.0`)

This document specifies the directory layout, JSON schemas, verification tiers, and mandatory thought-chain log format enforced across `hardware-database/` and `devices/` by [scripts/validate_hardware_db.py](scripts/validate_hardware_db.py) in both local checks and GitHub Actions CI.

---

## 1. Directory Layout

### SoC Platform Entries: `hardware-database/<SoC_Vendor>/<SoC>/`
- `<SoC_Vendor>`: `Qualcomm`, `MediaTek`, `Samsung`, `Google`, `HiSilicon`, `Unisoc`, etc.
- `<SoC>`: Standard silicon identifier (e.g., `SM8550`, `SM8850`, `MT6985`, `MT6991`, `Exynos2400`).
- Must contain a substantive `README.md` summarizing the HAL stack, platform invariants (e.g., Qualcomm `persist.vendor.camera.maxRAWSizes=55`, CamX binary format, MTK metastore/LKM behavior), and links to verified devices.

### Device Entries: `devices/<Brand>/<Model>/`
- Use ASCII letters, digits, and hyphens for directory names (e.g., `devices/vivo/X90-Pro/`, `devices/OnePlus/Pad-3-Pro/`, `devices/Xiaomi/17-Ultra/`).
- **Must contain all 4 files**:
  1. `device.json` — Hardware metadata, firmware build, test environment, and complete sensor/Camera ID inventory
  2. `capabilities.json` — Per-lens / per-mode benchmark matrix, RAW/Video paths, bit-depth, line-rate parameters, and hardware walls
  3. `unlock-recipe.md` — Unlock & overclock methodology (register diffs, HAL/CamX/LKM approach; **zero OEM binaries**)
  4. `thought-chain.md` — **Mandatory reverse-engineering thought chain & pitfalls log**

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
  "codename": "OPD2415 / PLK110",
  "socVendor": "Qualcomm",
  "soc": "SM8850",
  "halStack": "Qualcomm CamX v6 / CHI",
  "firmwareVersion": "ColorOS 15 (Android 15)",
  "verificationStatus": "live_verified",
  "testEnvironment": {
    "androidVersion": "15",
    "kernelVersion": "6.6.x-android15",
    "rootMethod": "KernelSU",
    "probeTool": "Headless NDK C++17 camera2ndk probe executed via su 1000"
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
    "summary": "2160 RAW16 frames verified across rear+front modes with 0 drops and clean Bayer stats"
  },
  "modes": [
    {
      "cameraId": "0",
      "modeId": "rear_full_4x3_raw",
      "tier": "full_res",
      "path": "raw",
      "readoutGroup": "full_1x1",
      "width": 4160,
      "height": 3120,
      "fll": 3240,
      "llp": 2160,
      "nativeBitDepth": "RAW10",
      "dcg": false,
      "isz": false,
      "stockFps": 30.0,
      "retailSpecFps": 30.0,
      "achievedFps": 41.01,
      "verificationStatus": "live_verified",
      "notes": "VT/OP decoupled pure blanking OC"
    }
  ],
  "overclockWalls": [
    {
      "cameraId": "0",
      "lastCleanPoint": "41.01 fps @ 4160x3120",
      "firstHardwareWall": "Further HTS/VTS tightening hits PGA GBW cliff",
      "productionTarget": "41.01 fps"
    }
  ]
}
```

**Physics & Anti-Spoof Checks**:
- `tier == "4k"` requires long edge `>= 3840`; `tier == "8k"` requires long edge `>= 7000`.
- Every `live_verified` mode requires `achievedFps >= max(retailSpecFps, stockFps)` (0.6 fps measurement tolerance).
- Any mode with `dcg: true` or native `12-bit`/`14-bit`/`16-bit`/`DCG16` claims MUST provide `nativeBitDepthEvidence` proving genuine sensor ADC/register/histogram bit-depth (Android `RAW16` container alone is rejected).
- When `verificationStatus == "live_verified"` and any mode exceeds `stockFps`, `overclockWalls[]` MUST be non-empty.

---

## 5. `thought-chain.md` Specification (Mandatory)

Every device directory MUST include a substantive `thought-chain.md` (`>= 400` chars, zero placeholders) covering all **5 reasoning pillars**:

1. **`## 1. Phenomenon & Baseline`**: Gap between stock Camera2 / retail specs and CMOS silicon capabilities.
2. **`## 2. Reverse-Engineering Anchors & Deduction`**: Exact binaries, symbols, structs, registers, or kernel callbacks that control the active pipeline.
3. **`## 3. Ruled-Out Paths & Pitfalls`**: Dead ends eliminated and real traps encountered (e.g., shared `symbolID`, `FindBestSensorMode` rounded-FPS collisions, `maxRAWSizes`, `SIGPIPE`, SELinux/tmpfs `noexec`).
4. **`## 4. Hardware Walls & OC Limits`**: Real physical ceilings reached (PGA GBW, CSI link bandwidth, line-rate `L = FLL × fps`, dark floor, thermal).
5. **`## 5. Minimal Verification Loop`**: Reproducible steps to toggle on/off, verify rollback, and measure pixel purity.
