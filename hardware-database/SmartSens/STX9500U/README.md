# SmartSens `STX9500U` (Light Fusion 950L / Xiaomi 17 Pro `pandora`) Register & DCG+LOFIC Reference

> **Verification Status**: **`offline_candidate` (static firmware + ARM64 ELF emulation only — zero live-device captures or real-hardware register readback yet).**
>
> **Firmware Provenance**: Independently audited from retail Xiaomi 17 Pro CN OTA `pandora-ota_full-OS4.0.10.0.XBLCNXM` (`odm` / `vendor` / `vendor_dlkm` / `dtbo` SHA-256 verified against OTA manifest). Covers both shipped main-camera variants: `pandora_ofilm_stx9500u_wide_i` and `pandora_sunny_stx9500u_wide_ii`. Zero OEM binaries are distributed in `OpenCamSilicon`.
>
> Cross-generation SmartSens context: [SmartSens Common Register Map](../Common-Register-Map/README.md) · Cross-vendor comparison: [OmniVision OV50X (Xiaomi 17 Ultra)](../../OmniVision/OV50X/README.md)

---

## 1. Core Hardware Identity & CamX Container Notes

| Property | Verified Offline Value | Evidence |
|---|---|---|
| **Module Tags** | `pandora_ofilm_stx9500u_wide_i` / `pandora_sunny_stx9500u_wide_ii` | CamX v6 (`884 B` `SensorDriverData`, `472 B` `ResolutionData`, CRC64 valid) |
| **Chip ID Probe** | `0x3107 == 0xB77D` (`mask 0xFFFF`) | `SensorDriverData` slaveInfo |
| **I²C Slave Address** | `0x20` (8-bit) / `0x10` (7-bit) · MCLK `19.2 MHz` | `SensorDriverData` slaveInfo |
| **Active Array** | `8192 × 6144` (50.33 MP, 3-trio C-PHY across modes) | `SensorDriverData` activeArray |
| **Mode Count & Init** | **39 modes** + **1,636 ordered init writes** (identical register content across Ofilm & Sunny) | Decoded `.sensormodule.*.bin` |
| **Stream On / Off** | On: `0x0100=0x01` · Off: `0x0100=0x00`, then `0x3106=0x08 → 0x00` | Mode/power control tables |
| **Core Timing / Exposure** | FLL `0x320E/0F` (+ `0x326D` bits `[23:16]`), Coarse Expo `0x3E00/01/02`, Additional Expo `0x3E50`, `0x3E04/05` (`+0x3E22`) | `exposureControlInfo` & `FillExposureSettings @0x57D0` |
| **HAL ISO Baseline** | `ISO100Gain = 2.0×` (`1.0× = ISO 50`) | `com.qti.tuned.pandora_*_stx9500u_*.bin` (`aecxarbitration`) |

---

## 2. Verified 3-Channel Hardware Gain Registers (`HCG` / `LCG` / `LOFIC`)

Both `com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so` and `com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so` share **100% identical instruction addresses** in `.text` (`CalculateExposure @0x4030`, `FillExposureSettings @0x57D0`, `ConvertSensorCGRatio @0x7530`; byte differences in `.text` are exclusively `.rodata` log-string pointer offsets).

All three analog gain channels use **linear Q7 fixed-point encoding** (`fcvtzu w, s, #7`, **`0x0080 = 128 = 1.0×`**):

| Physical Channel | `CalculateExposure @0x4030` Slot | `FillExposureSettings @0x57D0` I²C Registers | Bit Packing | Active Modes |
|---|---|---|---|---|
| **HCG (High Conversion Gain / Shadows)** | Pure DCG14: `short` (`[+0x14]`)<br>DCG+LOFIC: `middle` (`[+0x24]`) | **`0x3E07` / `0x3E2C` / `0x3E08` / `0x3E09`** | `[22:18]` / `[17:16]` / `[15:8]` / `[7:0]` | All 10 DCG/LOFIC modes (`M3, M4, M11, M12, M14, M17, M18, M26, M27, M29`) |
| **LCG (Low Conversion Gain / Base ISO)** | `long` (`[+0x04]`) | **`0x3E81` / `0x3E90` / `0x3E82` / `0x3E83`** | `[22:18]` / `[17:16]` / `[15:8]` / `[7:0]` | All 10 DCG/LOFIC modes |
| **LOFIC (Lateral Overflow / Extreme Highlights)** | DCG+LOFIC: `short` (`[+0x14]`)<br>Standalone RAW12 `M38`: `long` (`[+0x04]`) | **`0x3E11` / `0x3E3C` / `0x3E12` / `0x3E13`** | `[22:18]` / `[17:16]` / `[15:8]` / `[7:0]` | `M4, M12, M18, M27` (14+12) + `M38` (standalone RAW12 factory mode) |

### OTP Intrinsic Capacitance Ratios (`ConvertSensorCGRatio @0x7530` & `@0x565C`)
- **`sensorCGRatio` (Intrinsic HCG / LCG)**: default **`10.0×`** (`0x41200000`, sanity window **`[9.0, 11.0]`**; also unconditionally written to `pExposureData +0x78` at `CalculateExposure @0x565C`). Compare `OV50X`: `5.45×`.
- **`sensorLoficRatio` (Intrinsic LCG / LOFIC)**: default **`11.2×`** (`0x41333333`, sanity window **`[10.08, 12.32]`**; parsed from input buffer `+0x4001..+0x4004` via `(base_BE16 + offset_BE16) / 1024`). Compare `OV50X`: `13.10×`.

---

## 3. Exact Real DCG Ratio Calculation & Mode Ceilings

In `CalculateExposure @0x4030`:
- Requested DCG ratio (`ADRC` in pure DCG14 `@0x4208`, or `calcADRC = ADRC / ((LongTG / ShortTG) * sensorLoficRatio)` in 14+12 LOFIC `@0x415C`) is clamped to **`[2.0, 16.0]`**.
- Hardware safety guard enforces **`HCG_reg <= 16 * LCG_reg`** (`@0x4518: lsl w1, w5, #4` and `@0x4714: lsl w14, w13, #4`).
- Therefore, the **effective DCG ratio** at any LCG analog gain is **`min(16.0, HCG_AG_max / LCG_AG)`**, and the **maximum ISO supporting full 16:1 DCG** is **`(HCG_AG_max / 16) * 50`**:

| Mode Group | Modes | Geometry & Format | LCG (`0x3E82/83`) Range | HCG (`0x3E08/09`) Range | **Max ISO for Full DCG16** | **Real DCG @ ISO 797 (`15.94×`)** | Real DCG @ LCG Max |
|---|---|---|---|---|---:|---:|---:|
| **2×2 DCG+LOFIC (Main)** | `M12` (`4096×2560@30`), `M18` (`4096×2304@30`), `M27` (`3936×2208@60`) | 2×2 binned, `RAW14 (0x2D) + RAW12 (0x2C)` | `1.0–128.0×` (`0x80–0x4000`, ISO 50–6400) | **`1.0–255.0×`** (`0x80–0x7F80`, ISO 50–12750) | **ISO 796.875 (≈797)** | **16.0× (Full DCG16)** | `1.99×` @ ISO 6400 |
| **2×2 DCG14 (30fps)** | `M3` (`4096×3072`), `M11` (`4096×2560`), `M17` (`4096×2304`) | 2×2 binned, single `RAW14` (`M11` DT `0x02`) | `1.0–128.0×` (`0x80–0x4000`, ISO 50–6400) | **`1.0–255.0×`** (`0x80–0x7F80`, ISO 50–12750) | **ISO 796.875 (≈797)** | **16.0× (Full DCG16)** | `1.99×` @ ISO 6400 |
| **4:3 LOFIC & 60fps DCG14** | `M4` (`4096×3072@30` 14+12), `M26` (`4096×2560@60` 14b) | 2×2 binned | `1.0–48.0×` (`0x80–0x1800`, ISO 50–2400) | **`1.0–96.0×`** (`0x80–0x3000`, ISO 50–4800) | **ISO 300** | **6.02× (DCG6)** | `2.0×` @ ISO 2400 |
| **1×1 ISZ DCG14** | `M14` (`4096×2560@30`), `M29` (`4096×2560@60`, min `2.5×`=ISO 125) | 1×1 center crop `(2048,1792)`, `RAW14` | `1.0(2.5)–31.875×` (`0x80(0x140)–0xFF0`) | **`1.0(2.5)–63.75×`** (`0x80(0x140)–0x1FE0`) | **ISO 199.2 (≈200)** | **4.0× (DCG4)** | `2.0×` @ ISO 1594 |
| *Reference: Xiaomi 17 Ultra `OV50X`* | `M4/M5/M27` | 2×2 binned | `1.0–63.75×` | `1.0–63.75×` | **ISO 199.2 (≈200)** | **4.0× (DCG4)** | `1.0×` |

> **Honest Offline Boundary**: `0x7F80` (`255×`) fits completely inside `0x3E08/09` (`0x3E07 = 0x3E2C = 0`). Whether the physical silicon maintains pure analog amplification above `64×` or transitions into an on-chip digital stage requires live RAW noise-curve verification on hardware.

### Independent LOFIC Analog Gain (`1.40× – 15.9375×`, Unlockable to `1.0× – 15.9375×`)
- In `M4 / M12 / M18 / M27` (`@0x47E0–0x48D0`) and `M38` (`@0x49EC–0x4A58`), LOFIC short gain is computed as `LOFIC_AG = clamp(ShortTG / hdrDeclineRatio, 1.4, 15.9375)` and encoded to **`0x00B3..0x07F8`** (`1.3984375×..15.9375×`, saturation **ISO 796.875 ≈ 797**), then written to **`0x3E11/3E3C/3E12/3E13`**.
- Mirroring `OV50X`'s `1.7734375×` stock LOFIC floor, `STX9500U` hard-codes a **`1.4×` (`0x3FB33333` / `0x00B3`)** floor at `CalculateExposure @0x4868`, `@0x4874`, `@0x48B8` (and `@0x49F0`, `@0x49FC`, `@0x4A40` for `M38`). Lowering that floor to `1.0f / 0x0080` unlocks the full **`1.0× – 15.9375×`** range (covering the `1.0× – 4.0×` LOFIC gain window used on Xiaomi 17 Ultra).

---

## 4. Strict 39-Mode LOFIC Register Intersection Audit

Intersecting the three matched 30fps pairs `(M3→M4) ∩ (M11→M12) ∩ (M17→M18)` isolates **328 coordinated register changes**. Cross-checking against 60fps LOFIC (`M27`), standalone RAW12 LOFIC (`M38`), and all 34 non-LOFIC modes separates **true 5-mode LOFIC-exclusive controls** from **output-stream selectors**:

| Register(s) | Non-DCG (`M1`) | Pure DCG14 (`M3/11/17`) | 14+12 LOFIC (`M4/12/18/27`) | Standalone RAW12 LOFIC (`M38`) | Strict 39-Mode Role |
|---|---|---|---|---|---|
| **`0x3E1D`** | `0x0F` | `0xFF` | **`0x1D`** | **`0x1D`** | **Cleanest 3-state DCG/LOFIC indicator** (0 false positives across all 39 modes) |
| **`0x3E15`** | `0x00` | **`0x40`** | **`0x40`** | **`0x40`** | Shared DCG + LOFIC enable flag |
| **`0x3250`** | `0x00` | `0x00` | **`0x7F`** | **`0x7F`** | LOFIC readout block flag (`M37` writes `0xFF`; all 29 other modes `0x00`) |
| **`0x5013 / 0x5014`** | `0x01 / 0x00` | `0x81 / 0x10` | **`0x83 / 0x30`** | **`0x83 / 0x30`** | On-chip ISP pipeline mode (`M6` dual-RAW10 uses `0x8F / 0x50`) |
| **`0x363F`** | `0x8C` | `0xD6` | **`0x9F`** | **`0xDF`** | Analog front-end / ADC control (zero false positives) |
| **`0x3664–0x3668`** | `0xF0/E0` | `0xFD/DD` | **`0xC0`** | **`0xD0`** | Analog bias bank |
| **`0x372E`** | `0x00` | `0x00` | **`0x48`** | **`0x08`** | Dual-stream vs single-stream LOFIC timing |
| **`0x380B`** | `0x59` | `0x59` | **`0x5B`** | **`0x56`** | **Stream-combination selector** (`59`=single, `5D`=dual RAW10, `5B`=14+12 LOFIC, `56`=single RAW12 LOFIC) |
| `0x33xx / 0x34xx` (30+ regs) | Baseline | DCG values | LOFIC values | LOFIC values | Pixel-array / overflow capacitor readout timing (`0x3307/12/14/1A/1C/3F/53/6C/6D/B2/B3`, `0x3400/0F/76/84/86`, etc.) |
| `0x1EB2/1ECB`, `0x520E–52E5`, `0x5F8E–5FE2` | Baseline | DCG values | LOFIC values | LOFIC values | Paired multi-channel calibration / pedestal / knee banks |

> **Hardware Rule**: Never claim a single register write (`0x380B` or `0x3250` alone) enables LOFIC. Switching into LOFIC requires loading the full coordinated mode register table.

---

## 5. Offline-Verified Binary Patch Recipe: Lock All Main-Camera DCG Modes to `16.0×`

In stock `OS4.0.10.0.XBLCNXM`, `libmiaec.so` (`MI_AEC::Arrangement::CalculateLoficExpIdx @0x196C88–0x196DA4`) dynamically interpolates `dynamic_cg_ratio` across `[8.0, 16.0]` based on `luxIdx` (`200→8×`, `250→12×`, `300→16×` across all 417 tuning rows).

To force **all 10 DCG / LOFIC+DCG modes** (`M3, M4, M11, M12, M14, M17, M18, M26, M27, M29`) to always request **`16.0×` DCG** while preserving every mode's native hardware HCG/LCG safety ceiling, patch **3 exact ARM64 instructions** at identical file/virtual offsets in **both** `com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so` and `com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so`:

| Offset | Original Instruction (`hex`) | Patched Instruction (`hex`) | Effect |
|---|---|---|---|
| `0x4214` | `b.le 0x42fc` (`4d 07 00 54`) | `b 0x4374` (`58 00 00 14`) | **6 Pure 14-bit DCG modes (`M3/11/14/17/26/29`)**: keeps `s8 = 16.0f` (loaded at `0x4208`) and skips `[2.0, 16.0]` downgrade |
| `0x4440` | `fmov s9, #2.0` (`09 10 20 1e`) | `fmov s9, #16.0` (`09 10 26 1e`) | **4 14+12 LOFIC+DCG modes (`M4/12/18/27`)**: sets `s9 = 16.0f` on the `calcADRC <= 16.0` path (reached regardless of `CORE_INFO` log state) |
| `0x4448` | `b.pl 0x46d8` (`85 14 00 54`) | `b 0x46dc` (`a5 00 00 14`) | Jumps directly past `0x46d8: fmov s9, s8` to `0x46dc` with `s9 = 16.0f`, feeding `0x4704: fmul s9, s9, s0` (`HCG = 16 * LCG`) |

*Unicorn ARM64 offline emulation check*: Across `ADRC ∈ {2, 4, 8, 10, 16}` and `gain ∈ [0.5, 1024]`, all 10 DCG/LOFIC modes produce exact `HCG = min(16 * LCG, HCG_max)` while all 29 non-DCG modes (`M0/M1/M2/M5/M6/.../M38`) remain byte-for-byte identical in output. Live-device brightness/AE interaction remains to be verified on physical `pandora` hardware.
