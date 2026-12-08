# OmniVision `OV50X` (Light Fusion 1050L / `ovx10500u`) Register & LOFIC+DCG Reference

> **Sensor Class**: 1-inch 50.3MP Quad-Bayer Flagship CMOS with **Hardware LOFIC (Lateral Overflow Integration Capacitor) + 14-bit DCG** (`8192×6144`, 3-trio C-PHY, 1.6 µm native / 3.2 µm binned), deployed as the main wide camera on **Xiaomi 17 Ultra** (`nezha_semco_ovx10500u_wide_i`, HyperOS build `OS3.0.312.0.WPACNXM`).
>
> **Upstream Open-Source Attribution**: All `OV50X` facts below are independently audited from the open-source research project **[`y-g-jiang/Xiaomi17Ultra-lofic-DCG-HDR-Video-8e5-OV50X-drive`](https://github.com/y-g-jiang/Xiaomi17Ultra-lofic-DCG-HDR-Video-8e5-OV50X-drive)** (commit `265af444`, static binary audit of CamX v6.0.0 `SensorDriverData` [892 B, 43 modes, 1,697-reg init], `patch_module.py`, `patch_sensor.py`, and `lofic_mode5_unity.so`). No OEM binaries are distributed in `OpenCamSilicon`.
>
> Cross-generation OmniVision context: [OmniVision Common Register Map](../Common-Register-Map/README.md)

---

## 1. Core Hardware Identity & Fixed Control Tables

| Property | Verified Value | Evidence |
|---|---|---|
| **Module Tag** | `com.qti.sensormodule.nezha_semco_ovx10500u_wide_i` | CamX v6.0.0 `Parameter Parser V6.0.7` |
| **I²C Slave Address** | `0x20` (8-bit) / `0x10` (7-bit) | `SensorDriverData +0x4C` |
| **Chip ID** | Probe: `0x300B == 0x5058` (`mask 0xFFFF`); Stream-off writes `0x300A=0x56, 0x300B=0x50, 0x300C=0x58` (`0x565058`) | `SensorDriverData +0x58..0x60` & sym `80127` |
| **Active Array** | `8192 × 6144` (50.33 MP) | `SensorDriverData +0x2D4..0x2D8` |
| **MIPI PHY** | **3-trio C-PHY** across all 43 modes (`OP_CLK` = `2400 MHz` RAW10 / `1714.3 MHz` RAW14) | Mode array sym `73` (`43 × 484 B`) |
| **Core Timing / AE Registers** | `0x3808/0A` (W/H), `0x380C/0D` (HTS), `0x380E/0F` + `0x3840` (24-bit VTS), `0x3500/40/80` (Expo), `0x3508/48/88` (AG, **`256=1×`**), `0x350A/4A/8A` (DG, **`1024=1×`**) | `SensorDriverData` + `FillExposureSettings` |
| **Init Table** | **1,697 register writes** (begins `0x0103=0x01`, `0x0102=0x01`, `0x0301=0x00`, `0x0304=0x02`, `0x0305=0x23`) | Pointer chain `80205 → 80207 → 80208` |
| **Stream On / Stream Off** | On: `0x0100=0x01` · Off: `0x0100=0x00`, then grp 0/1/2 ID writes (`300A=56`, `300B=50`, `300C=58`) | Syms `80121` & `80127` |
| **Group Hold On / Off** | On: `0x3208=0x00` · Off: `0x3208=0x10`, `0x3208=0xA0` | Syms `80178` & `80184` |

---

## 2. Complete 43-Mode Taxonomy (CamX v6 Symbol `73`)

`14+10` / `10+10` indicates two full-resolution image streams (`dt=0x2D` RAW14 + `dt=0x2B` RAW10). Auxiliary data types `0x19` (PDAF) and `0x1D` (metadata) are listed in `Aux DT`.

| Mode(s) | Primary W×H | Declared FPS | Bin | Image Bits | Aux DT | Mode Family / Notes |
|---|---|---:|---:|---|---|---|
| `0`, `11` | `8192×6144` | 30.0 | 1 | 10 | — | Full 50MP (`M0` patched to `0x5000=0x5F` for native 50MP Quad Bayer; `M11` also has `0x5000=0x5F`) |
| `1`, `12` | `4096×3072`, `4096×2304` | 30.0 | 2 | 10 | `19` | Standard 2×2 binned (`12.58MP` / `9.44MP`) |
| `2`, `13` / `3`, `14` | `4096×3072`, `4096×2304` | 30.0 | 1 | 10 | `19` / — | 2× center crop (`M3`/`M14` write `0x5000=0xDF`) |
| **`4`, `15`** | **`4096×3072`, `4096×2304`** | **30.06** | 2 | **14** | `19, 1D` | **14-bit DCG** (`LLP=1880, FLL=1699`) |
| **`5`, `16`** | **`4096×3072`, `4096×2304`** | **30.04** | 2 | **14+10** | `19, 1D` | **14-bit LOFIC + DCG dual-stream** (`LLP=2944, FLL=1085`) |
| `6`, `17` | `4096×3072`, `4096×2304` | 30.0 | 2 | `10+10` | `19` | Dual RAW10 (`LLP=2358, FLL=1357`) |
| **`7`, `18`** | **`4096×3072`, `4096×2304`** | **30.04** | 1 | **14** | `19` | **2× ISZ Crop 14-bit DCG** (`LLP=1417, FLL=2255`) |
| `8`, `19` | `4096×3072`, `4096×2304` | 30.05 | 2 | `10+10` | — | Dual binned RAW10 |
| `9`, `20` / `10`, `21` | `4096×3072`, `4096×2304` | 30.0 | 2 / 1 | `10+10` | `19` / — | Dual RAW10 using alternate FLL bank `0x38A8–0x38AA` + `0x3288=0xE0/0xE1` |
| `22` | `8192×4608` | 30.0 | 1 | 10 | — | Full-width 16:9 |
| `23`, `24`, `25` | `4096×3072`, `4096×2560` | 60.0 | 2 / 1 | 10 | `19` | 60fps binned (`M23`/`M24`) & 2× crop (`M25`) |
| **`26`** | **`4096×2560`** | **60.08** | 2 | **14** | `19, 1D` | **60fps 14-bit DCG** (`LLP=1880, FLL=850`) |
| **`27`, `41`** | **`4096×2560`, `4096×2304`** | **60.15** | 2 | **14+10** | `19, 1D` | **60fps 14-bit LOFIC + DCG dual-stream** (`LLP=2944, FLL=542`) |
| `28` | `4096×2560` | 60.0 | 2 | `10+10` | `19` | 60fps dual RAW10 |
| **`29`** | **`4096×2560`** | **60.13** | 1 | **14** | `19` | **60fps 2× ISZ Crop 14-bit DCG** (`LLP=1417, FLL=1127`) |
| `30`, `37`/`42`, `38`, `39` | `3200×2400`, `5888×4416`, `2048×1536`, `3072×2304` | 30.0 | 1–2 | 10 | `19` | Intermediate zoom / crop & binned preview modes |
| **`31`** | **`7680×4320`** | **30.05** | 1 | 10 | `19` | **8K 30fps** (1,124 regs) |
| **`32`** | **`4096×2304`** | **120.0** | 2 | 10 | `19` | **4K 120fps** (1,124 regs) |
| **`33`, `34`** | **`1920×1080`, `1280×720`** | **480.0** | 4 | 10 | `19` | **1080p / 720p 480fps** (1,124 regs) |
| `35`, `36` | `2048×1536`, `2048×1152` | 30.0 | 4 | 10 | `19` | 4×4 binned (1,124 regs) |
| **`40`** | **`4096×3072`** | **30.0** | 2 | **10** | `19` | **Critical Counterexample**: shares byte-identical 202-reg mode table with `M5` while declaring RAW10 + 2.4 GHz OP_CLK! |

---

## 3. Exact Mode Register Diffs: DCG vs LOFIC+DCG vs RAW10 vs Native 50MP

### 3.1 `M4` (14-bit DCG) → `M5` (14-bit LOFIC + DCG): All 27 Changed Records

Both mode tables have **202 ordered records** (`sym 4535` vs `sym 5660`). Exactly **27 records across 26 address keys** change (`M15→M16` repeats the exact same 26-key diff; 60fps `M26→M27` repeats 24 keys without the `0x3288/0xFFFF/0x3288` prefix):

| Record Index | Address(es) | `M4 → M5` (Hex) | Verified Meaning / Scope |
|---:|---|---|---|
| `0`, `2` | `0x3288` | `02 → 03`, `12 → 13` | Group/mode sequence bracket around `0xFFFF` burst |
| `1` | `0xFFFF` | **929-value payload (`173` values differ)** | Multi-byte burst payload (`sym 4544 → 5669`; hardware bus semantics unresolved) |
| `26`, `28`, `34` | `0x3494`, `0x3586`, `0x37E4` | `07→06`, `7C→7F`, `20→15` | Analog/sensor timing (`0x37E4` ADC/LOFIC timing `[inferred]`) |
| `47–50` | `0x380C–0x380F` | `07 58 → 0B 80` (**HTS `1880 → 2944`**); `06 A6 → 04 3E` (**VTS `1702 → 1086`**) | Wider line readout time for LOFIC + dual-gain readout *(note: table VTS `1702/1086` vs descriptor FLL `1699/1085`)* |
| `54` | `0x381F` | `6A → 43` | Timing register accompanying HTS/VTS shift |
| `75–78` | `0x3B51–0x3B54` | `FF FF FF FF → 09 78 09 CA` | Multi-exposure / strobe timing block (active only in dual-stream `M5`/`M6`/`M27`) |
| `96` | `0x3F1F` | `00 → 20` | Dual-stream / readout control (`0x20` in `M5`/`M6`/`M27`) |
| `114`, `125` | `0x4697`, `0x480E` | `3F→1F`, **`00→02`** | `0x480E` bit 1 set **only** in LOFIC+DCG modes `M5`/`M16`/`M27`/`M41` (`[inferred]` LOFIC/dual-stream MIPI ctrl) |
| `156–158` | `0x4BC1–0x4BC3` | `40 1F C0 → 20 0F E0` | Halved window/line parameters |
| `166`, `169–170` | `0x5002`, `0x50AE–50AF` | **`75→7D`**, `01→00`, `55→E1` | `0x5002` bit 3 (`75→7D`) set **only** in `M5`/`M16`/`M27`/`M41` (`[inferred]` ISP LOFIC merge bit) |
| `180–181`, `185` | `0xD05B`, `0xD063`, `0xD157` | `1D→25`, `1D→06`, `8A→82` | Extended-page sensor DSP/analog tuning |

> **Important Rigor Boundary (`M40` Counterexample)**: Mode `40` (`4096×3072` RAW10) carries the **exact same 202 ordered register records as `M5`** (including the identical 929-byte `0xFFFF` payload!), yet CamX declares `M40` as single-stream RAW10 (`2.4 GHz OP_CLK`). Therefore, delivered RAW14+RAW10 LOFIC behavior depends on **both** the mode table and CamX/runtime driver configuration — never claim a single isolated register bit alone turns on LOFIC!

### 3.2 `M1` (RAW10) → `M4` (14-bit DCG) Diagnostic Cluster
Across the 7-mode comparison (`M0, M1, M4, M5, M6, M7, M27`), **every RAW14 primary mode (`M4, M5, M7, M27`)** moves this exact register cluster together (`M4→M6` flips `0x4808`/`0x4813` back to RAW10):
- `0x4808: 0x54 → 0x43`, `0x4813: 0x10 → 0x50`, `0x4745: 0x34 → 0x30`
- `0x5002: 0x40 → 0x75` (DCG) / `0x7D` (LOFIC+DCG), `0x5016: 0x01 → 0x21`, `0x3E81: 0x00 → 0x10` (`0x12` in ISZ `M7`)
- `0x62E0/E1: 02 98 → 03 94`, `0x6380/81/82: 01 00 40 → 03 04 00`

### 3.3 Stock 50MP Remosaic → Native 50MP Quad Bayer (`patch_module.py`)
- **Single-register sensor change**: `M0` (`sym 91`, record `#165`) **`0x5000`: `0xDF` → `0x5F`** (clearing bit 7, paired with CamX `enableSensorRemosaic=0` / `noRemosaicCaptureMode=1`).

---

## 4. Runtime Driver (`ovx10500u_sensor.cpp` / `lofic_mode5_unity.so`) & Unity Gain Patch

### 4.1 Verified Dynamic I²C Registers Written by Sensor Library `.so`

| Address(es) | Callback Function | Verified Runtime Behavior |
|---|---|---|
| `0x3840` + `0x380E/0F` | `FillExposureSettings` | Standard 24-bit FLL (`0x3840` = bits `[23:16]`) |
| `0x38A8–0x38AA` | `FillExposureSettings` | Alternate 24-bit FLL bank used for dual-stream modes **`M9`, `M10`, `M20`, `M21`** |
| `0x3288` | `FillExposureSettings` | Writes `0xE0` (`M9`/`M20`) or `0xE1` (`M10`/`M21`) |
| `0x3208`, `0x3209–0x320B`, `0x320D–0x320E` | `FillExposureSettings` | Multi-group sequence (`0x3208`: `11`, `02`, `12`; tail `3209=00, 320A=01, 320B=01, 320D=92, 320E=A1`) |
| `0x4836` | `FillSensorModeSwitchSettings` | Packs long/short image-switch selector into two nibbles (`M5`/`M16`/`M27` write `0x54`; `M41` writes `0x21`) |
| `0x5D60–0x5D67` | `FillAutoWhiteBalanceSettings` | Four 16-bit big-endian AWB gain pairs in **`B, G, G, R`** order (`1024 = 1.0×`, both G pairs equal) |

### 4.2 OTP Conversion-Gain & LOFIC Ratio Calibration (`ConvertSensorCGRatio`)
Reads big-endian 16-bit words from sensor OTP buffer offsets **`0x4001`** and **`0x4003`** (requiring buffer length `>= 0x4004`):
- **CG Ratio** = `8192 / BE16(otp + 0x4001)` (stock fallback default: **`5.45×`**, float `0x40AE6666`)
- **LOFIC Ratio** = `BE16(otp + 0x4003) / (128 × selectedCG)` (stock fallback default: **`13.1×`**, float `0x4151999A`)

### 4.3 `y-g-jiang`'s LOFIC Mode 5 Unity Gain Patch (`patch_sensor.py`)
In `CalculateExposure` (ARM64 PCs `0x4E08`, `0x4E10`, `0x4E50`), the stock Xiaomi driver clamps **Mode 5 Short Analog Gain** to a floor of **`454 / 256 = 1.7734375×`** (float `0x3FE30000`, ceiling `0x0FF0 / 256 = 15.9375×`; Long AG ceiling `0x3FC0 / 256 = 63.75×`; all three digital gains in M5 held at unity `0x0400 = 1.0×` → `01 00 00`).
- `patch_sensor.py` extends `PT_LOAD` (`0x38F8 → 0x3940`) and injects two small conditional stubs (`0x7900`, `0x7920`) checking `mode == 5`:
  - Lowers M5 Short AG float floor **`0x3FE30000` (`1.7734375f`) → `0x3F800000` (`1.0f`)**
  - Lowers M5 Short AG integer floor **`454` → `256` (`1.0×` unity gain)**
  - Replaces `cmp w1, #454` (`0x4E50`) with `cmp w1, w8`, unlocking true `1.0×` base ISO LOFIC+DCG capture without affecting other modes.

---

## 5. Compact 7-Mode Register Diff Matrix (`M0, M1, M4, M5, M6, M7, M27`)

Key distinguishing final-value registers (hex; `--` = omitted by mode table; `M0` reflects patched native 50MP `0x5000=5F`):

```text
Addr            M0 M1 M4 M5 M6 M7 M27  Notes
3494            03 0B 07 06 07 03 06   M5/M27=06 (LOFIC+DCG)
3546 / 3586     74/74 7C/7C 5D/7C 5D/7F 5D/7C 55/74 5D/7F
36AF            00 00 99 99 99 00 99   Binned HDR modes (M4/M5/M6/M27)
37E4            2E 2A 20 15 1A 2A 15   M5/M27=15
380C/0D (HTS)   0510 0590 0758 0B80 0936 0589 0B80  (1296/1424/1880/2944/2358/1417/2944)
380E/0F (VTS)   09A5 08C7 06A6 043E 054D 08D2 021F  (2469/2247/1702/1086/1357/2258/543)
3B51..3B54      FF.. FF.. FF.. 097809CA 05300560 FF.. 097809CA
3E81            00 00 10 10 00 12 10   RAW14 modes (M4/M5/M7/M27)
3F1F            00 00 00 20 20 00 20   Dual-stream (M5/M6/M27)
4745            34 34 30 30 34 30 30   RAW14 modes
4808 / 4813     54/10 54/10 43/50 43/50 54/10 43/50 43/50  RAW10 vs RAW14 cluster
480E            00 00 00 02 00 00 02   ONLY M5/M27 (LOFIC+DCG)
5000            5F 2F 2F 2F 2F 5F 2F   5F=native/crop (M0 patched, M7 ISZ); 2F=binned
5002            40 40 75 7D 40 75 7D   40=RAW10; 75=DCG14; 7D=LOFIC+DCG14
5016            00 01 21 21 21 01 21
50AE / 50AF     00/00 00/00 01/55 00/E1 01/10 00/00 00/E1
62E0 / 62E1     02/98 02/98 03/94 03/94 02/98 03/94 03/94  RAW14 cluster
6380/81/82      01/00/40 01/00/40 03/04/00 03/04/00 01/00/40 03/04/00 03/04/00
D05B / D063     68/4C 00/0F 1D/1D 25/06 1D/1D 00/00 25/06
D157            3C 37 8A 82 8A 3C 82
```

---

## 6. Pending Verification Targets & Hidden Register Exploration

> **Verification Status**: All items in this section are **`unverified_hypothesis` / pending live-hardware experiments** — strictly separated from the static-audited facts in Sections 1–5.
>
> **Hardware Safety Rule**: Never blind-sweep analog bias/power pages (`0x36xx`/`0x37xx`) or OTP programming pages (`0x3Dxx`). Restrict experimental single-variable probes strictly to anchored digital/ISP/MIPI-packing registers (`0x3E81`, `0x3F1F`, `0x4745`, `0x4808`, `0x480E`, `0x4813`, `0x5002`, `0x50AE–0x50AF`, `0x62E0–0x62E1`, `0x6380–0x6382`) while logging live CSI-2 packet `DT` headers and RAW code histograms.

### T1 — Extracting `HCG + LOFIC` (2-Channel Single-Exposure) on Xiaomi 17 Ultra `OV50X`
- **Verified Baseline Fact**: Disassembly of `lofic_mode5_unity.so` (`CalculateExposure` / `FillExposureSettings`) confirms Xiaomi 17 Ultra's 43 modes contain **no stock 2-channel `HCG + LOFIC` (90fps) mode**:
  - `0x340680D0` (`M4, 6, 7, 15, 17, 18, 26, 28, 29`): 2-channel **DCG (`HCG + LCG`)** (`M6/17/28` are `10+10` split `HCG + LCG`, sharing byte-identical 929-byte `0xFFFF` with `M4`)
  - `0x020008010020` (`M5, 16, 27, 41`): 3-channel **DCG + LOFIC** (`14-bit DCG + 10-bit LOFIC`)
  - `0x00380700` (`M8, 9, 10, 19, 20, 21`): 2-exposure **Stagger HDR** (dual `LC`, not LOFIC)
- **Target Experiment A (Disable On-Chip DCG Merge on `M5`)**: Keep `M5`'s LOFIC analog timing (`0xFFFF` 929 B, `0x36AF=0x99`, `0x3B51–54`, `0x480E=0x02`, `0x3F1F=0x20`), apply the `M4→M6` digital-output delta (`0x3E81: 10→00`, `0x4745: 30→34`, `0x4808: 43→54`, `0x4813: 50→10`, `0x62E0/E1: 03/94→02/98`, `0x6380/81/82: 03/04/00→01/00/40`), test `0x5002` = `0x48` vs `0x40`, and switch CamX `M5` Stream 1 to RAW10 (`DT 0x2B`, `2.4 GHz`). Measure ratio between Stream 1 and Stream 2 (`~71×` indicates `HCG + LOFIC`; `~13×` indicates `LCG + LOFIC`). *Caveat*: Retains 3-readout `LLP=2944` (60fps ceiling).
- **Target Experiment B (True 2-Readout 90fps `HCG + LOFIC`)**: Requires a 2-readout pixel-timing `0xFFFF` payload sourced from another `OV50X` firmware/driver that ships the official 2-channel 90fps `HCG + LOFIC` mode table.

### T2 — Probing Hidden 12-bit LOFIC (`14+12` Dual Stream, e.g. Action/Gimbal `OV50X` Configs)
- **Context**: `OV50X` officially supports `10/12/14-bit` RGB RAW, and compact camera deployments (such as `OV50X`-based gimbal cameras) use `14-bit DCG + 12-bit LOFIC` (`14+12`), whereas Xiaomi 17 Ultra only exposes `14+10`.
- **Cross-Audit Refinement (from [Automotive OX/OS HDR-PWL Audit](../Automotive-OX-HDR-PWL/README.md))**: On `OX03C10`/`OX08B40`/`OS08A20`, **`0x4813` is a 4×2-bit MIPI Virtual Channel (VC) selector** (`0xE4`/`0xC9`/`0x90`/`0x98`), NOT a raw bit-depth selector — whereas `OS08A20` uses `0x4809` (`0x2B`=RAW10, `0x2C`=RAW12) and `OX03C10` puts manual DT at `0x4814[5:0]`, and `OS08C10` switches 10-bit→12-bit via `0x5006`, `0x5023`, `0x3546`, and `0x3620/21`. Therefore, probing `14+12` on `OV50X` must first log live CSI-2 packet headers (`VC`, `DT`, `word count`) across `M4`, `M5`, `M6`, and `M40` before assuming `0x4813` controls bit depth.

### T3 — Probing Hidden On-Chip 3-Way Merge (PWL Companded or 16-bit Linear `DT 0x2E`)
- **Cross-Audit Negative Proof**: Programmatic intersection with `OX03C10`/`OX08B40` proves `OV50X`'s `1,697`-reg init and `43` modes write **zero** automotive PWL/combine tables (`0x431F` PWL formatter, `0x501A–0x5027` sensitivity ratios, `0x5B80/5C00/5C80` combine bases, `0x5E01–0x5E81` PWL0 knee curve, and `0x5Fxx` PWL1 bank are all absent; `OV50X`'s `0x5Bxx`/`0x5Exx` writes are `+0x380`-mirrored non-HDR dual-pipe tables). Furthermore, on `OX03C10`, `0x5002` `bit 3` is a statistics block (and `bits [7:6]` are PWL1/PWL0 enable), so `OV50X` `0x5002: 0x75→0x7D` does not prove a LOFIC-merge bit on its own.
- **Prioritized Live-Hardware Probes**:
  1. **CSI-2 Wire Control (`M4` vs `M5` vs `M6` vs `M40`)**: Capture raw CSI packet headers (`VC`, `DT`, `word count`, `line count`) pre-ISP to resolve why identical sensor tables (`M5` vs `M40`) map to different host descriptors.
  2. **I²C Bus Trace**: Capture live sensor I²C traffic from reset through first streaming frame to decode what the opaque 929-byte `0xFFFF` records actually emit on the wire.
  3. **Single-Bank Radiometric Perturbation**: Hold integration fixed on a calibrated light ramp and perturb one gain bank (`0x3508` / `0x3548` / `0x3588`) at a time to verify which physical channel contributes to each output DT (`0x2D` vs `0x2B`), and check for any PWL knee when testing `0x3F1F: 0x20→0x00` or `0x5002` unused bits (`0x7F`/`0xFD`).
  4. **SoC Receiver Caveat**: Even if a sensor profile can emit `DT 0x2E` (RAW16), verify whether the target SoC's CSID/IFE unpacker accepts `DT 0x2E` without dropping frames.

