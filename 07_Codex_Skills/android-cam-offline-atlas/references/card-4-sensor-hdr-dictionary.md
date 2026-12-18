# Card 4: CMOS Sensor & HDR Domain Knowledge Cheat Sheet

This card provides the **verified hardware & firmware prior knowledge** needed to classify sensor modes accurately without hallucinating. Always check this sheet before writing `review.json`.

---

## 1. CMOS Vendor Identification & Typical Register Map

| Vendor | Common Model Prefixes | Typical Chip ID Reg | Typical Exposure / Gain / Mode Registers |
|---|---|---|---|
| **OmniVision** | `OVX9000`, `OVX9100`, `OVX9500`, `OV50X`, `OV50K`, `OV50M`, `OV32B40`, `OV51D` | `0x300A` / `0x300B` (e.g. `0x5650` on OVX9000/9100/9500, `0x3242` on OV32B40) | Frame size/timing: `0x3808/0A/0C/0E` (`W/H/LLP/FLL`). Mode/HDR: `0x3820/21/23`. Exposure/Gain slots: `0x3500/08/0A` (primary), `0x3540/48/4A` (secondary), `0x3580/88/8A` (tertiary). Format/DCG combine: `0x5000`, `0x5002`, `0x5006`, `0x6A03`. |
| **Sony** | `IMX989`, `IMX858`, `IMX890`, `LYT900`, `LYT818`, `LYT600` | `0x0016` / `0x0000` | Bit depth: `0x0112/0113` (`0x0A0A`=RAW10, `0x0C0C`=RAW12, `0x0E0E`=RAW14). Timing: `0x0340` (FLL), `0x0342` (LLP). Exposure/Gain: `0x0202` (CIT), `0x0204` (AG), `0x020E` (DG), `0x0224/0226` (short). DCG/HDR: often `0x3170..3172` or vendor-specific `0x3xxx`. |
| **Samsung** | `S5KHP9`, `S5KHPE`, `S5KJN1`, `S5KJN5`, `S5KGNK`, `S5KGD2` | `0x0000` (e.g. `0x38E1`=JN1, `0x38E5`=JN5) | Page switch: `0x6028` / `0x6F12` or `0xFCFC`. Timing: `0x0340` (FLL), `0x0342` (LLP). Bit depth: `0x0112`. Exposure/Gain: `0x0202` (CIT), `0x0204` (AG), `0x0226` (short CIT), `0x0702` (HDR/WDR). |
| **SmartSens** | `SC580XS`, `SC590XS`, `SC5A0CS`, `STX9500U` | `0x3107` / `0x3108` | Timing: `0x320C` (LLP), `0x320E` (FLL). Exposure/Gain: `0x3E00–0x3E02` (CIT), `0x3E06–0x3E09` (HCG/primary gain), `0x3E10–0x3E16` (secondary/LCG), `0x3E26` (LOFIC/3rd path on TCG+LOFIC chips). |

> **Warning**: Never assume identical register addresses mean identical channel assignment across generations! For example, `OV50X` uses `0x3508+0x3588` for HCG+LCG and `0x3548` for LOFIC, whereas `OVX9100` uses `0x3508+0x3548` for its two paths. Always cross-check the sibling `.so` strings/disassembly.

---

## 2. Hard HDR / DCG / LOFIC Classification Matrix (Anti-Hallucination Rules)

Use ONLY the exact `hdrCategory` enum values below. **Never upgrade a mode without ALL required evidence!**

| `hdrCategory` | Mandatory Binary Evidence (ALL must hold) | Forbidden Misclassifications |
|---|---|---|
| **`ON_CHIP_DCG14`** (or `12`/`16`) | **1 single image stream** (`imageStreamCount == 1`) with `bitWidth >= 14` (`DT 0x2D`) + explicit DCG combine evidence (`DCGCombine` cap 31, OR static combine reg flip like `0x5002/0x6A03` vs baseline, OR sibling `.so` `"DXG combine"` / shared-CIT callback). | **NEVER** apply to `2×RAW10` (`imageStreamCount >= 2`) modes! **NEVER** apply to plain `VideoNight` RAW14 modes (e.g. OVX9100 M19 where `0x3823=0x04`, `0x5002=0x00`). |
| **`SPLIT_DXG_2X10B`** (or `2X12B`) | **2 image streams** (`IMAGE` + `IMAGE_SHORT`, `bitWidth == 10` or `12`) + `DCG_Type19` (cap 19) or `0x3823=0x06` with combine OFF (`0x5002=0x00`, `0x6A03=0x00`). | Do **NOT** call this "On-Chip DCG14" or "DCG+VS"! The sensor outputs two unmerged RAW10 streams; on-chip synthesis is OFF. |
| **`STAGGER2_DOL2`** / **`STAGGER3_DOL3`** | **2 or 3 image streams** (`IMAGE` + `IMAGE_SHORT` [+ `IMAGE_MID`]) with `SHDR` (cap 8 / 6 / 12) or `Internal_QuadSHDR` (cap 14), or OV `0x3823=0x84` / `.so` `"Stagger2"` / `"FillExposureSettingsFor2Stagger"`. | Do **NOT** label `SINGLE_STREAM` when `imageStreamCount >= 2`. Do **NOT** confuse Stagger2 (two sequential exposures) with DCG (dual conversion gain). |
| **`TCG_LOFIC`** / **`DCG_LOFIC`** | Explicit **3-path gain / LOFIC** evidence in BOTH mode/capability metadata AND driver gain tables (HCG + LCG + 3rd LOFIC gain channel, e.g. SmartSens / OV50X / Kirin LOFIC HAL). | **NEVER** guess LOFIC from marketing rumors! If only 2 gain paths exist (like OVX9100), explicitly state "No hardware LOFIC evidence". |
| **`QUAD_REMOSAIC`** | Single stream (`imageStreamCount == 1`) at full native pixel array (e.g. `8192×6144`, `6528×4896`, `8160×6144`) or `QuadCFA_Remosaic` cap. | Note that full-res Quad/Remosaic modes often have a **lower per-mode `maxAnalogGain`** (e.g. `15.94×` or `16×` vs `63.75×` or `160×` in binned modes). |
| **`ISZ_CROP`** | Single stream with `ISZ_InSensorZoom` (cap 10) or `SensorCrop` (cap 29), cropping center pixels without binning. | Usually shares the lower Quad `maxAnalogGain` ceiling (`16×`). |
| **`HFR_VIDEO`** | Single stream with high frame rate (`fps >= 59.5`) aimed at 60/120/240fps video. | Check `maxAnalogGain` separately; sometimes HFR retains full binned gain (`64×`/`160×`). |
| **`SINGLE_STREAM`** | Standard single-stream readout (`imageStreamCount == 1`), including plain non-DCG RAW14 (e.g. OVX9100 M19 `VideoNight` without `DCGCombine`). | Always mention RAW14 in `evidenceNote` if `bitWidth == 14` so readers know it is plain RAW14 rather than DCG14. |

---

## 3. Gain & Reference ISO Formula (Plain-English Standard)

Every offline atlas MUST show **both** hardware analog gain (`×`) **and** a clearly labeled **nominal reference ISO range** so users can read it at a glance:

- **Base Formula**: `ISO_ref = Base_ISO_1x × AnalogGain`
  - Example (`1× = ISO 50`, typical Xiaomi/Huawei nominal UI scale):
    - `1× – 16×` → `ISO 50 – 800`
    - `1× – 63.75×` → `ISO 50 – 3,188`
    - `1× – 160×` → `ISO 50 – 8,000`
  - Example (`1× = ISO 63`, typical calibrated 1× on Xiaomi 17):
    - `1× – 64×` → `ISO 63 – 4,032`
- **Important Honesty Rule**:
  - Offline `.bin` files store **analog gain multipliers (`×`)**, NOT the calibrated ISO 100 sensitivity (`K_ISO` lives in tuning/EEPROM/Camera2 calibration).
  - Therefore ALWAYS label computed ISO values as **"Nominal Reference ISO (`1× = ISO N`)"** and never claim they are live-calibrated Camera2 ISO without device capture.
- **Dual/Triple Gain Ratios (DCG / TCG)**:
  - If HCG/LCG ratio is capped at `R` (e.g. `R = 16×` on Xiaomi 17 PM DCG16, or `R = 10×` on Mate 90 PM TCG), then when HCG hits its ceiling `G_HCG_max`, the paired LCG ceiling at full ratio `R` is `G_HCG_max / R`. Record the **per-mode bin gain ceiling** cleanly and note ratio limits only if proved by `.so` disassembly.

---

## 4. Real-World Pitfalls From Past Audits (Memorize These!)

1. **Same `sensorId` ≠ Same Silicon Features**: `OVX9100` (Xiaomi 15/15 Pro) and `OVX9500` (Xiaomi 17) both return chip ID `0x5650` at `0x300A`, yet their DCG/HDR registers and LOFIC/conversion ratios differ! Never copy conclusions purely by `0x5650`.
2. **`0x5002 bit0` is NOT a universal DCG switch**: On `OVX9100`, `M16 → M20` flips `0x5002: 0x00→0x41` and `0x6A03: 0x00→0x41` TOGETHER with `DT 0x2D` (RAW14) and `OP_clk` change; on `OV50M`, even ordinary RAW10 has `0x5002=0x0F`. Always require **stream format + capability + register + `.so` evidence together**.
3. **Dual Suppliers (`ofilm` / `sunny` / `semco`)**: Keep both supplier modules in the JSON so SHA-256 and mode tables remain 100% auditable, and NEVER assume dual suppliers are identical without checking every column — e.g. on Xiaomi 15 (`dada`), `ofilm` vs `sunny` `S5KJN5` tele3x differ in `M05` PDAF virtual channel (`VC1` vs `VC2`)!
4. **CSI-2 PHY Math**: Never compute `D-PHY bps/lane` for `C-PHY` (`is3Phase == True`, 3-trio symbol encoding `~2.28 bits/sym`). Always label `3-trio C-PHY` vs `4-lane D-PHY` clearly.
5. **Line Rate Formula (`v2_unified` Col 5)**: Always compute `fline = FLL × FPS`, `T_line = 1 / fline`, `T_read = H / fline`. NEVER compute `OP_clk / LLP` as line rate!
