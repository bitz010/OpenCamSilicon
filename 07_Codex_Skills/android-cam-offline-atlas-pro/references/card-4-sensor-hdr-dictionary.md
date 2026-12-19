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

### 2.1 Mandatory 4-Way Cross-Verification Rule (12/14-bit & Multi-Stream Modes)

> **CRITICAL**: A **single-stream 12-bit or 14-bit mode** (e.g. `RAW12` / `RAW14`) is **NOT automatically DCG** (it can be ordinary linear 12/14-bit ADC readout, like `OVX9100 M19`!). Likewise, a **multi-stream mode** (`2×RAW10` / `2×RAW12`) is **NOT automatically DCG** (it can be Stagger2/DOL2, Split-DXG with combine OFF, or Quad+DOL2).

Before labeling ANY `bitWidth >= 12` or `imageStreamCount >= 2` mode as `ON_CHIP_DCG*` / `SPLIT_DXG*` / `*_LOFIC`, you **MUST** cross-check ALL 4 sources:
1. **Cross-Generation Same-Brand KB Register Table**: Compare against verified same-brand sensors across generations in `<KB_ROOT>/hardware-database/<Vendor>/` and `<KB_ROOT>/offline-mode-atlases/` (see Table 2.2 below!).
2. **Same-Sensor Cross-Mode Register Diff**: Inspect `crossModeHdrDiffs` vs same-geometry baseline linear mode (verify actual gain/combine/timing register flips, not just `DT 0x2C/0x2D`).
3. **Sibling `sensor.so` ARM64 Callback & Strings**: Confirm whether `CalculateExposure` / `FillExposureSettings` actually dispatches a DCG/DXG/DSG/LOFIC branch (shared CIT, dual/triple AG slot writes, dynamic combine regs like `0x5006`/`0x501A`) rather than ordinary single-gain linear exposure.
4. **Official CMOS Vendor Spec / Product Description**: Check whether the sensor vendor officially specifies linear 12/14-bit, single-exposure DCG/DSG, DOL/Stagger HDR, or LOFIC for that exact sensor family (if running purely offline without web access, explicitly state `vendor spec unverified offline` rather than fabricating marketing claims).

### 2.2 Verified Cross-Generation Same-Brand Register Reference Table

| Brand · Sensor · Device Sample | Output | Key Mode / Combine / Gain Registers (Hex) | Verified Classification |
|---|---|---|---|
| **OV · OVX9100** (Xiaomi 15 / 15 Pro M20) | `1×RAW14` (`0x2D`) | `3823=06`, `3506/3546/3586=59`, `350D=01`, `5000=2B`, **`5002=41`**, **`6A03=41`** (+ dyn `5006=02`) | **`ON_CHIP_DCG14`** (shared CIT; unique combine mode) |
| **OV · OVX9100** (Xiaomi 15 / 15 Pro M19) | `1×RAW14` (`0x2D`) | `3823=04`, `3506=F8`, `350D=00`, `5000=2B`, **`5002=00`**, **`6A03=00`** | **`SINGLE_STREAM`** (**Plain RAW14, NOT DCG!**) |
| **OV · OVX9100** (Xiaomi 15 / 15 Pro M04/11/16/22) | `2×RAW10` (`0x2B`) | `3823=06`, `3506/3546/3586=59`, `350D=01`, `5000=2B`, **`5002=00`**, **`6A03=00`** | **`SPLIT_DXG_2X10B`** (combine OFF, NOT DCG14) |
| **OV · OVX9100** (Xiaomi 15 / 15 Pro M05/12/17/23) | `2×RAW10` (`0x2B`) | **`3823=84`**, `3506=F8`, `350D=00`, `5000=2B`, `5002=00` | **`STAGGER2_DOL2`** (sequential 2-exp, NOT DCG) |
| **OV · OVX9500** (Xiaomi 17 M03) | `1×RAW14` (`0x2D`) | `3823=06`, `3506/3546/3586=1B/19/98`, `350D=01`, `5000=2F`, **`5002=71`** | **`ON_CHIP_DCG14`** (HCG CIT shared, LCG AG at `3548`) |
| **OV · OV50X** (Xiaomi 17 Ultra M04 / M06) | `1×RAW14` / `2×RAW10` | `5000=2F`, **`5002=75`** (M04 combine) vs **`5002=40`** (M06 split); `3508`=HCG, `3588`=LCG, `3548`=LOFIC | **`DCG_LOFIC`** / **`ON_CHIP_DCG14`** (3rd path proved) |
| **OV · OV50M** (Xiaomi 17 Pro M03) | `1×RAW14` (`0x2D`) | `3823=06`, `5000=35`, `5002=0F` (also `0F` in RAW10!), `6A03=75i` | **`ON_CHIP_DCG14`** (proves `5002`/`6A03` alone cannot classify) |
| **Samsung · S5KGN2 (`0x08E2`)** (Xiaomi 11 Ultra M05/06/07/08/17) | `1×RAW12` / `2×/3×RAW10` | Smart-ISO Pro / iDCG12: **`0x021E=0x0500`** + doubled `LLP` (`M05`) or fast-switch **`0x0B30=0x0100/0x0101`** (`M06` / 60fps `M17` `DCG_Type19`); Stagger DOL2/3: `0x021E=0x0400`, `0x0262=0x0100/0x0200` (`M07/08`) | **`ON_CHIP_DCG12`** (`M05/06/17`) · **`STAGGER2/3`** (`M07/08`) (**NEVER check Sony `0x3172/3182` on Samsung!**) |
| **Samsung · S5KJN5** (Xiaomi 17 Pro M07 / OnePlus 13 M03/09) | `1×RAW12` (`0x2C`) | `0x0112=0C0C` + `0x0722=0x1000` + `.so` DSG callback vs RAW10 | **`ON_CHIP_DCG12`** (Samsung DSG; verify `.so` + `0x0702/0x0722`) |
| **Samsung · S5KJN5** (Xiaomi 15 M08 vs M05) | `2×RAW10` (`0x2B`) | Type 19 DCG cap (`M08`) vs `SHDR` cap (`M05`, `.so` `ModeSwitch: SHDR`) | **`SPLIT_DXG_2X10B`** (`M08`) vs **`STAGGER2_DOL2`** (`M05`) |
| **SmartSens · STX9500U** (Xiaomi 17 Pro/PM) | `1×RAW14` + LOFIC | HCG (`3E08`) + LCG (`3E10`) + LOFIC (`3E26`) 3-path gain control | **`DCG_LOFIC`** (3 independent gain slots proved in `.so`) |
| **Sony · IMX989 / IMX966** (vivo X90 Pro) | `1×RAW14` / `2×RAW10` | `0x0112/13=0E/0E`, **`0x321C=02`**, **`0x3170/71/72=01/00/10`** (DCG16) vs `0x3180/81=01/00` or `01/01` (DOL2/3) | **`ON_CHIP_DCG14`** vs **`STAGGER2/3`** (requires `0x3172` + `0x321C`) |
| **Sony · IMX800 / IMX866 / IMX920** (Xiaomi 13 / iQOO Neo9 Pro) | `2×/3× RAW10` (`0x2B`) | **`0x3170/71=01/00`** (DOL2) & **`01/01`** (DOL3), **NO `0x3172`**, `0x321C=00`, FLL halved, distinct CIT `0x0202/0x0224/0x3162` | **`STAGGER2_DOL2` / `STAGGER3_DOL3`** (**NOT DCG! Sony `0x3170` cross-gen trap!**) |
| **Sony · LYT-818 (`0xA18C`) / LYT-808 (`0x9186`)** (vivo X200U / OnePlus 13) | `1×RAW14/12` / `2×RAW10` | **Sony `+0x10` shift!** Composed DCG14/12: `0x0112=0E/0C`, **`0x3180/81/82=01/00/10(或04)`**, `0x320B=01` (linear 12b: `3180=00, 320B=00`); Split-DXG: `0x0112=0A`, **`0x3180/81/82=01/01/10`**, `0x320B=00`; DOL2: **`0x3190=01`** | **`ON_CHIP_DCG14` / `ON_CHIP_DCG12`** (4K60/30) · **`SPLIT_DXG_2X10B`** · **`STAGGER2_DOL2`** (`LYT-818 256×` / `LYT-808 64×`) |
| **Sony · LN2 / LN4 (CMS Low-Noise)** (`LYT-900` / `LYT-818` / `LYT-808` / `LYT-600` / `IMX989`) | `1×RAW10/12` | LYTIA **`0x3144=01`** (15U `LYT-900 M20/29/38/40`, X200U `LYT-818 M06/M17`) or pre-LYTIA **`0x31A4=01/02`** (`IMX989`) + **1.4×–1.65× wider `LLP`** (OnePlus 13 `C.92` writes `0x3144=00` on all modes!) | **`SINGLE_STREAM` (LN2/LN4 CMS)** — Do NOT confuse plain 12b (`0x3239=01`) or full-PDAF `LLP` with LN2! |
| **Samsung · S5KHP9 (`0x1B73`)** (vivo X200 Ultra vs Mi 15U) | `1×RAW14` / `2×RAW10` | On-chip DCG14 (`M12` 4K60, `M23` 4K30): `1×RAW14`, **`0x0B30=0x010F`** + `.so` `SensorFusion_DCG DCGHDRRatio`; Split-DXG (`M21/22/37/38` vivo, `M10/21/25/32` Mi 15U): `2×RAW10`, `0x0B30=0x0109`; DOL2: `0x0B30=0x0102` | **`ON_CHIP_DCG14`** (vivo) · **`SPLIT_DXG_2X10B`** · **`STAGGER2_DOL2`** |

> **Cross-Brand Lens Role & Companion-Chip Anti-Confusion Rules (Universal)**:
> 1. **NEVER assume `200MP = Main` or `*_wide = Main`**: A 200MP CMOS (`S5KHP9`/`S5KHPE`/`S5KHP3`) can be EITHER a Main camera OR a Periscope Telephoto; some OEMs name the Ultra-Wide `*_wide` while naming the Main sensor with no suffix! Always verify physical lens roles & focal lengths using the firmware's own `camera_config*.xml` / HAL selector JSON / Camera ID mapping / module metadata instead of guessing from filenames.
> 2. **Distinguish Physical Camera Sensors from Virtual/Companion ISP Channels**: Tiny `<25 KB` modules with 0 I²C register writes, non-camera aspect ratios (e.g. `12288×4096 16-bit`), or `tpg` / companion-ISP names are external ISP bridges or test-pattern generators — NEVER misclassify them as physical camera lenses!
> 3. **MediaTek Dimensity `imgsensor.ko` Shared Framework Symbol Trap**: `ocs_atlas.py` natively decodes `vendor_dlkm/lib/modules/imgsensor.ko` (ELF64 `subdrv`) via `.symtab + .rela.rodata + .rela.data` directly in `Card 2`. Shared kernel framework symbols inside `imgsensor.ko` (e.g. `g_sensor_dcg_property`, `do_set_dcg_ae_ctrl`) are generic MTK framework hooks and **NEVER** prove any sensor enables DCG — always verify each sensor's actual `*_setting` register table and `frame_desc_*` streams!
> 4. **Same-CMOS-Vendor-Only Register Cross-Check (Cross-Phone OK, Cross-CMOS-Vendor FORBIDDEN!)**: Cross-checking across different **phone brands** (e.g. Xiaomi `S5KGN2` vs vivo `S5KHP9` vs OnePlus `S5KJN5`) is strongly encouraged **as long as the CMOS sensor vendor is the same**, but **NEVER** apply one CMOS vendor's private registers to another CMOS vendor's sensor (e.g. NEVER check Sony `0x3172/0x3182` to acquit Samsung `S5K*`, or OV `0x3823/0x5002` to judge Sony/Samsung — `ocs_atlas.py sanity` enforces `CROSS_CMOS_VENDOR_CONTAMINATION`!).

### 2.3 Exact `hdrCategory` Decision Table

Use ONLY the exact `hdrCategory` enum values below. **Never upgrade a mode without ALL required evidence!**

| `hdrCategory` | Mandatory Binary Evidence (ALL must hold) | Forbidden Misclassifications |
|---|---|---|
| **`ON_CHIP_DCG14`** (or `12`/`16`) | **1 single image stream** (`imageStreamCount == 1`) with `bitWidth >= 14` (`DT 0x2D`) + explicit DCG combine evidence (`DCGCombine` cap 31, OR static combine reg flip like `0x5002/0x6A03` vs baseline, OR sibling `.so` `"DXG combine"` / shared-CIT callback). | **NEVER** apply to `2×RAW10` (`imageStreamCount >= 2`) modes! **NEVER** apply to plain `VideoNight` RAW14 modes (e.g. OVX9100 M19 where `0x3823=0x04`, `0x5002=0x00`). |
| **`SPLIT_DXG_2X10B`** (or `2X12B`) | **2 image streams** (`IMAGE` + `IMAGE_SHORT`, `bitWidth == 10` or `12`) + `DCG_Type19` (cap 19) or `0x3823=0x06` with combine OFF (`0x5002=0x00`, `0x6A03=0x00`). | Do **NOT** call this "On-Chip DCG14" or "DCG+VS"! The sensor outputs two unmerged RAW10 streams; on-chip synthesis is OFF. |
| **`STAGGER2_DOL2`** / **`STAGGER3_DOL3`** | **2 or 3 image streams** (`IMAGE` + `IMAGE_SHORT` [+ `IMAGE_MID`]) with `SHDR` (cap 8 / 6 / 12) or `Internal_QuadSHDR` (cap 14), or OV `0x3823=0x84` / `.so` `"Stagger2"` / `"FillExposureSettingsFor2Stagger"`. | Do **NOT** label `SINGLE_STREAM` when `imageStreamCount >= 2`. Do **NOT** confuse Stagger2 (two sequential exposures) with DCG (dual conversion gain). |
| **`TCG_LOFIC`** / **`DCG_LOFIC`** | Explicit **3-path gain / LOFIC** evidence in BOTH mode/capability metadata AND driver gain tables (HCG + LCG + 3rd LOFIC gain channel, e.g. SmartSens / OV50X / Kirin LOFIC HAL). | **NEVER** guess LOFIC from marketing rumors! If only 2 gain paths exist (like OVX9100), explicitly state "No hardware LOFIC evidence". |
| **`QUAD_REMOSAIC`** | Single stream (`imageStreamCount == 1`) at full native pixel array (e.g. `8192×6144`, `6528×4896`, `8160×6144`) or `QuadCFA_Remosaic` cap. | Note that full-res Quad/Remosaic modes often have a **lower per-mode `maxAnalogGain`** (e.g. `15.94×` or `16×` vs `63.75×` or `160×` in binned modes). |
| **`ISZ_CROP`** | Single stream with `ISZ_InSensorZoom` (cap 10) or `NonRMSC_SensorCrop` (cap 29). **MUST distinguish optical crop zoom (`2× ISZ` vs `4× ISZ`) AND Remosaic status (`HW-RMSC` vs `Non-RMSC`) using Section 2.4 below!** | **200MP sensors (Main OR Tele/Periscope, e.g. `S5KHP9`/`S5KHP2`/`S5KHP3`/`S5KHPE`/`LYT-901`) have BOTH `2× ISZ` (`bin=2×2`, ~64× AG) AND `4× ISZ` (`bin=1×1`, ~16× AG)!** Never lump 2× and 4× together! |
| **`HFR_VIDEO`** | Single stream with high frame rate (`fps >= 59.5`) aimed at 60/120/240fps video. | Check `maxAnalogGain` separately; sometimes HFR retains full binned gain (`64×`/`160×`). |
| **`SINGLE_STREAM`** | Standard single-stream readout (`imageStreamCount == 1`), including plain non-DCG RAW14 (e.g. OVX9100 M19 `VideoNight` without `DCGCombine`). | Always mention RAW14 in `evidenceNote` if `bitWidth == 14` so readers know it is plain RAW14 rather than DCG14. |

### 2.4 Optical ISZ Zoom Formula (`2× ISZ` vs `4× ISZ` on 200MP Main & Tele) & HW-RMSC vs Non-RMSC

**NEVER guess ISZ magnification!** Compute the exact optical crop zoom deterministically from the binary's `width` and `binning` (`hBinning × vBinning`) fields:

```text
FullSensorWidth = max(width * bin_X) across all modes of this sensor
ISZ_Optical_Zoom = FullSensorWidth / (OutputWidth * bin_X)
```

- **200MP 16-in-1 (Tetra² / Hexa²pixel) Sensors — applies to BOTH 200MP Main AND 200MP Tele/Periscope** (e.g. `S5KHP9`, `S5KHPE`, `S5KHP2`, `S5KHP3`, `LYT-901`, `FullW = 16320` or `16384`):
  - **1× Full-Frame Binned**: `4080 × 4 (bin=4×4) = 16320` → **`1.0×`** (`maxAG` highest, e.g. `128×`)
  - **2× ISZ (Center 1/2 Crop + 2×2 Bin)**: `4080 × 2 (bin=2×2) = 8160` → `16320 / 8160 =` **`2.0× ISZ`** (mid `maxAG`, e.g. `64×`; can also exist at 60fps crop like `3808×2376 bin=2×2`!)
  - **4× ISZ (Center 1/4 Native 1:1 Crop)**: `4080 × 1 (bin=1×1) = 4080` → `16320 / 4080 =` **`4.0× ISZ`** (native 1×1 `maxAG`, e.g. `16×`)
- **50MP 4-in-1 (Quad-Bayer) Sensors** (e.g. `LYT-900`, `OVX9100`, `OV50X`, `FullW = 8192`):
  - **1× Full-Frame Binned**: `4096 × 2 (bin=2×2) = 8192` → **`1.0×`** (`maxAG` e.g. `64×`)
  - **2× ISZ (Center 1/2 Native 1:1 Crop)**: `4096 × 1 (bin=1×1) = 4096` → `8192 / 4096 =` **`2.0× ISZ`** (`maxAG` e.g. `16×`)
- **What is HW-RMSC (硬 RMSC / 片上硬件重排列) vs Non-RMSC (非 RMSC / 原始多合一排列)?**
  - 50MP (`2×2` Quad-Bayer) and 200MP (`4×4` Tetra²/Hexa²pixel) sensors physically group same-color pixels into `2×2` or `4×4` blocks instead of standard `RGGB` Bayer. Converting those blocks back into standard `RGGB` Bayer is called **Remosaic (`RMSC` / 重排列)**:
  - **`Cap 33` (`BayerOut_RMSC`, without `Cap 29`) — HW-RMSC（片上硬件重排列）**: The CMOS sensor's **built-in on-chip hardware Remosaic circuit** converts Quad/Tetra² into standard `RGGB` Bayer *before* MIPI CSI output → **third-party RAW apps (e.g. MotionCam) display normal colors out of the box** without ISP intervention (e.g. Xiaomi 15 Ultra `LYT-900 M03` 2×, `S5KHP9 M38` 2×, `S5KHP9 M39` 4×).
  - **`Cap 29` (`NonRMSC_SensorCrop`) — Non-RMSC（非片上重排列 / 需 ISP 软重排列）**: The sensor bypasses on-chip remosaic and outputs raw `2×2` / `4×4` same-color blocks expecting the SoC ISP/software to remosaic → stock camera works fine, but **third-party direct-RAW apps debayering as standard RGGB will show purple tint / grid artifacts** unless software remosaic is applied.
  - Always check **`hasPdafStream`** alongside `Cap 33/29` (modes without PDAF stream lose phase-detect autofocus).

---

## 3. Gain & Reference ISO Formula (Plain-English Standard)

- **CRITICAL DCG Gain & Effective ISO Rule (`LCG = HCG / DCG_Ratio`)**:
  - NEVER print raw global `1×–MaxAG` / `ISO 50–12800` as if a DCG mode maintains full DCG across the entire analog gain range!
  - In DCG / Split-DXG mode with ratio `R` (`HCG / LCG = R`, e.g. Sony `0x3172` / `0x3182 = 0x10` → `16×`, or Samsung `.so` `DCGHDRRatio = 4× / 16×`):
    - **LCG (highlight/base exposure channel)** tops out at **`MaxAG / R`** (`256 / 16 = 16× = ISO 800` on `LYT-818`; `128 / 4 = 32× = ISO 1600` or `128 / 16 = 8× = ISO 400` on `S5KHP9`), while **HCG (shadow channel)** runs **`(1×R) ~ MaxAG`** (`16–256× = ISO 800–12800` on `LYT-818`).
  - Always verify per-mode `maxAnalogGain` (Quad / 50MP / `2× ISZ` / `4× ISZ` often have much lower caps like `64×` or `16×` than Binning's `256×`/`128×`!) and pass `dcgRatio` or `dcgRatios` in `review.json` `modeOverrides` so `ocs_render.py` splits `LCG / HCG` gain & ISO cleanly.
  - **4 Mandatory Places to Inspect for DCG & ISZ Gain/ISO (Where OEMs Hide Real Limits)**:
    1. **Per-mode `ResolutionData` gain struct in `.bin`** (standard v5 `@0x12C`, shifted OEM v5.2+ like vivo `@0x158` as an 8-byte `float64` counted symbol): catches Quad `64×`, `2× ISZ` `64×`, and `4× ISZ` `16×` caps (if every mode equals `globalMaxAG`, suspect a missed offset -> `FLAT_GAIN_SUSPECT`!).
    2. **Static DCG ratio registers in `.bin`**: Sony `0x3172` (IMX989/LYT-900) or `0x3182` (LYT-818/IMX06C `+0x10` shift) — value `0x04 / 0x08 / 0x10` = `4× / 8× / 16×` ratio; OmniVision `0x3823/0x5002`; Samsung `0x0B30` (`0x010F` = DCG14, `0x0109` = Split-DXG).
    3. **Sibling `com.qti.sensor.*.so` ARM64 exposure callbacks**: inspect `UpdateMaxAnalogGain`, `GetMaxRealGain`, `RealToRegisterGain`, `SensorFusion_DCG DCGHDRRatio` (`udiv` `LCG = HCG / DCGHDRRatio`), and `.rodata` per-mode gain tables — catches hidden software/HAL DCG gain ceilings (e.g. `64×` or `96×` caps not visible in `.bin`!).
    4. **OEM selector JSON/XML (`sensormode-selector/*.json`, `aispsensormodesettings.json`, `camera_config*.xml`)**: secondary cross-check for exact DCG ratio tiers (`DCG1_4`, `DCG1_8`, `DCG1_16`, `DCG_SENSORFUSION`, `Ratio16`), NEVER as a substitute for `.bin`.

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

## 4. Zero-Tolerance Micro-Bug Checklist (8 Real-World Pitfalls — NEVER Repeat!)

1. **NEVER misread `ADCReadoutTime` (`0.5 / 0.8 / 1.1 / 2.5 ms`) as `minAnalogGain`**: In Chromatix v5, offset `0x11C` is `ADCReadoutTime` (matching v3 `0x0EC`), NOT minimum analog gain! CMOS hardware analog gain floor is ALWAYS `>= 1.0×` (`ISO_min >= 1× Base ISO`). Never output `ISO 25` when `1× = ISO 50`!
2. **NEVER assume `12/14-bit single stream = DCG`**: Example — Xiaomi 14 `OVX9000` has 20+ ordinary linear `1×RAW14` modes (`3823=04, 5002=00, 6A03=00`) alongside true `ON_CHIP_DCG14` modes (`3823=06, 3506=59, 350D=01, 5002=41, 6A03=41`). Always apply the 4-Way Cross-Verification Rule!
3. **NEVER assume `2×RAW10 multi-stream = On-Chip DCG14`**: Multi-stream `2×RAW10` with Type 19 DCG cap and `5002=00` is `SPLIT_DXG_2X10B` (on-chip combine OFF); with `SHDR` or `3823=84/C4` it is `STAGGER2_DOL2` / `STAGGER3_DOL3`.
4. **Same `sensorId` ≠ Same Silicon Features**: `OVX9000` (Xiaomi 14), `OVX9100` (Xiaomi 15/15 Pro), and `OVX9500` (Xiaomi 17) ALL return chip ID `0x5650` at `0x300A`, yet their mode tables, Stagger3 vs Split-DXG support, and LOFIC/conversion ratios differ!
5. **`0x5002 bit0` is NOT a universal DCG switch**: On `OVX9000`/`OVX9100`, `5002=41 + 6A03=41 + 3823=06 + DT 0x2D` act together; on `OV50M`, even ordinary RAW10 has `5002=0F`. Always require **stream format + capability + register + `.so` + vendor spec together**.
6. **NEVER claim dual suppliers (`ofilm`/`sunny`/`semco`) are "100% identical" without checking `SUPPLIER_PARITY`**: Always read the `SUPPLIER_PARITY` lines printed by `ocs_atlas.py summary` (e.g. Xiaomi 15 `S5KJN5 M05` differs in PDAF `VC1` vs `VC2`!).
7. **NEVER mix up Quad/Remosaic `quadAG` (`16×`) with Binned `globalMaxAG` (`63.75× / 64× / 160×`)**: Always copy sensor IDs, `globalMaxAG`, `quadAG`, and HDR mode IDs verbatim from `ocs_render.py`'s `VERIFIED LENS FACTS TABLE`.
8. **CSI-2 PHY & Line Rate Math**: Always compute `fline = FLL × FPS`, `T_line = 1 / fline`, `T_read = H / fline` (NEVER `OP_clk / LLP`), and NEVER apply D-PHY `bps/lane` math to `C-PHY` (`3-trio`, ~2.28 bits/sym).
9. **Sony `0x3170` Cross-Gen Reuse Trap**: On `IMX989`/`IMX966`, `0x3170/71/72=01/00/10` + `0x321C=02` is DCG; on earlier `IMX800`/`IMX866`, `0x3170/71=01/00` (2-exp) or `01/01` (3-exp) with NO `0x3172`, `0x321C=00`, halved FLL, and separate CIT shutters (`0x0202`/`0x0224`/`0x3162`) is **DOL/Stagger HDR — NOT DCG!**
10. **Qualcomm OEM `Cap_20 / Cap_21 / Cap_22` Trap**: Never infer DAG/DCG/LOFIC from OEM-redefined capability integers (`Cap_20/21/22`, e.g., Xiaomi puts `Cap_21` on plain linear `S5K3K1 M00`, `IMX800 M01`, `OVX9000 M02`). Always verify by static register diff + `.so` + `<KB_ROOT>/hardware-database/BABY_QUICK_INDEX.md`!
