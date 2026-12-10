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
| `8`, `19` | `4096×3072`, `4096×2304` | 30.05 | 2 | `10+10` | — | Dual binned RAW10 launching unuploaded 6th selector **`0x3288=0xE5`** (`+0xAC` syms `10017`/`22257`, no `0x05` upload in module) |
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
| **`40`** | **`4096×3072`** | **30.0** | 2 | **10** | `19` | **Dedicated Single-Image LOFIC Route (`VC=[4]`)**: shares byte-identical 202-reg table + `E3` launch with `M5`, declares unique `VC=[4]` RAW10, and has explicit `mode==40` single-bank exposure code in `.so` (`+33C/+344/+368`) |

---

## 2.5 Decoded `0x3280–0x3288` 929-Register Fast-Switch SRAM Engine

The previously opaque 929-byte `0xFFFF` payloads in `OV50X` are **fully decoded and mathematically verified** (comparing the 1,124-reg inline mode `M23` against `(M5 explicit 201 regs minus 0x3288) ∪ (929 SRAM addrs)` yields **1,116 / 1,116 exact address match, symmetric difference = 0**; all 929 ordered slots reproduce `B0` in `M23`/`M32` and `B1` in `M31` byte-for-byte!):
- **Length & Address Planes (`initSettings`)**:
  - `0x3280 = 0x03`, `0x3281 = 0xA1` (`0x03A1 = 929` slots across `925` distinct addresses, with `0xF002` repeated 4× at slots `[0, 919, 922, 923]` as a sub-context selector for `0xD223`/`0xD7CB`).
  - `0x3288 = 0x20 → 0xFFFF[929] → 0x30` (`init[1692]`): loads the **929 register-address high bytes** (`0xF0, 0x30, 0x34...`).
  - `0x3288 = 0x21 → 0xFFFF[929] → 0x31` (`init[1695]`): loads the **929 register-address low bytes** (`0x02, 0x26, 0x04...`).
- **5 Resident Data Banks (`B0..B4`) & Launch (`+0xAC` Auxiliary Table)**:
  - `0x3288 = 0x0n → 0xFFFF[929] → 0x1n` (`n = 0..4`) loads 5 data banks (`B0`=`M1` binned 10b, `B1`=`M0` 50MP/crop, `B2`=`M4/M6` DCG, `B3`=`M5/M16/M40/M41` LOFIC+DCG, `B4`=`M7/M18` 2× ISZ DCG). All 5 banks are also referenced as a shared preload list at `SensorDriverData +0x360` (`sym 88781 → 88783`).
  - Each 202-reg or 199-reg mode references a `+0xA4` pre-table (`0x5101=0x00`) and a `+0xAC` launch sequence (`0x3288=0xEn, 0x3208=0x11, 0x3208=0xA1`). That explains why 60fps `M24..M29` (199 regs) omit the 3-record `0xFFFF` upload — they launch preloaded banks `E0..E4` directly (`M26→E2`, `M27→E3`, `M28→E2`, `M29→E4`).
  - **Notable OEM Anomaly (`M6`)**: `M6` (`4096×3072` 30fps `10+10`) uploads **Bank 2 (`0x02..0x12`)** in its main table and sits in the 2-exp DCG `CalculateExposure` mask (`0x340680D0`, `+D4=10`), yet its `+0xAC` launch table writes **`0x3288=0xE3` (Bank 3)** while sister modes `M17` and `M28` write `0xE2`.
- **Exact `B2 (M4/M6 DCG) → B3 (M5 LOFIC+DCG)` Decoded SRAM Diff (173 slots; 144 strict B3-only)**:
  - Below `0xD000` (65 regs): `0x3026 (98→9A)`, **32× `0x34xx`** (31 strict B3 coordinated nibble controls), `0x35B2 (00→06)`, **8× `0x36xx`** (incl. paired `3631/32` & `3639/3A: 00/00→40/06`), **6× `0x37xx`** (`372B: 06→66`, `372D: 02→12`), `0x3860 (00→40)`, **`0x3B50 (00→01)`** (accompanying explicit `3B51–54`), **7× `0x3Fxx`**, `6× 0x4BBx`, and **`0x50B0/50B1 (00/00 → 04/5D)`** (the **sole** ISP-window SRAM change in `M4→M5`, never overwritten in `M5`'s explicit table — ideal Bank-3 readback marker!). Meanwhile, `0x5017` in SRAM is `0x40` in `M1` and **`0x41`** across all DCG/LOFIC modes (`M4/M5/M6/M7`).
  - High pages `0xD0–0xF3` (108 regs, 87 strict B3-only, incl. dense `0xD468–D473` run & `F002=01` window `D223: 12→10`, `D7CB: 7E→68`).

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

### 3.2 Pure-Register Datapath Isolation (`10+10 Split → 14-bit Merged DCG` & Symmetric 3-Channel Front-End)
Intersecting the full 2,522-register simulated states of `(M6 → M4) ∩ (M17 → M15) ∩ (M28 → M26)` (`10+10` Split DCG → `14-bit` On-Chip Merged DCG, holding `Bank 2` identical) isolates **exactly 28 registers** (zero `0x36xx` analog bias changes and zero `0xD000–0xF3FF` SRAM changes):
- **Per-Stream Output Bit-Depth Register (`0x4697`)**: Packs three 2-bit bit-depth slots (`[5:4]`, `[3:2]`, `[1:0]`; `01` = RAW10, `11` = RAW14, linear interpolation `b = 8 + 2s` → `10` = RAW12):
  - All 32 RAW10 modes (incl. `10+10` `M6/M8/M9/M17/M28`): **`0x15`** (`00_01_01_01`)
  - All 6 single-image RAW14 DCG modes (`M4/M7/M15/M18/M26/M29`): **`0x3F`** (`00_11_11_11`)
  - All 5 `14-bit DCG + 10-bit LOFIC` modes (`M5/M16/M27/M41`, plus byte-identical `M40`): **`0x1F`** (`00_01_11_11` — only high slot `[5:4]` drops from `11` to `01` for the secondary LOFIC stream!)
- **Primary Scale & Output Pedestal (`0x6380–0x6382` & `0x62E0–0x62E1`)**:
  - All RAW10 modes: `0x6380 = 0x01`, `0x6381:6382 = 0x0040` (`64` = `1/16`th of `2^10`), `0x62E0:62E1 = 0x0298`
  - All RAW14 modes: `0x6380 = 0x03`, `0x6381:6382 = 0x0400` (`1024` = `1/16`th of `2^14`), `0x62E0:62E1 = 0x0394`
- **MIPI Packer / Auxiliary DT / Routing Cluster**:
  - `0x4808: 0x54 → 0x43`, `0x4813: 0x10 → 0x50`, `0x4745: 0x34 → 0x30`, `0x3E81: 0x00 → 0x10` (`0x12` in ISZ `M7/M18/M29`)
  - `0x4696: 0x19 → 0x1D` (selects `DT 0x1D` auxiliary stream in `M4/M5/M15/M16/M26/M27/M41`; `M7` ISZ 14-bit DCG omits `DT 0x1D` and keeps `0x4696=0x19`)
  - `0x3B50–0x3B54`: `00 FF FF FF FF` (single image stream) vs `00 05 30 05 60` (`M6/17/28`, `1328/1376 < LLP=2358`), `00 03 80 04 00` (`M8/19`, `896/1024 < LLP=1451`), `01 09 78 09 CA` (`M5/16/27/41`, `2424/2506 < LLP=2944`) — sub-line scheduling window `< LLP`.
- **ISP / On-Chip Merger Control (`0x5002`, `0x5016/17`, `0x50AE–0x50B1`)**:
  - `0x5002`: `0x40` (all RAW10 & split `10+10`) → `0x75` (`0111_0101`, merged 14-bit DCG `M4/M7`) → `0x7D` (`0111_1101`, adds bit 3 `0x08` in LOFIC family `M5/16/27/40/41`).
  - `0x50AE:50AF` (explicit) & `0x50B0:50B1` (SRAM slots `149/150`): `(0, 0)` in `M1/M2` and ISZ 14-bit DCG `M7`; `(272, 0)` in split `M17/M28` (no `DT 0x1D`); `(341, 0)` in `M4/15/26`; **`(225, 1117)`** (`0x00E1`, `0x045D`) in `M5/16/27/41` (`1117 > 1023` exceeds unscaled 10-bit max).
- **3-Way Parallel Front-End & Twin Back-End Architecture, Plus Paired `M5` RAW Pixel Verification**:
  - `init` + SRAM configure three parallel front-end parameter groups: exposure/gain (`0x3500 / 0x3540 / 0x3580`), four 14-offset black-level templates (`0x4000 / 0x4900 / 0x4A00 / 0xC500`, where `0x49F8=0x01`, `0x4AF8=0x03`, and `0xC5xx` omits the `F8..FE` tail), three `+0x40` spatial/crop geometry units (`0x4B30 / 0x4B70 / 0x4BB0`, vertical bounds tracking crop height and C-unit horizontal bounds halving `0x0040–0x1FC0 → 0x0020–0x0FE0` in `M5`), and three `+0x300` pre-ISP channel blocks (`0x5100 / 0x5400 / 0x5700`, `136 / 135 / 135` written offsets with `0x5200=0x14` as the sole structural asymmetry and `32× 0x0050` flat tables at `0x5240 / 0x5540 / 0x5840`), plus `0x344F / 0x3452–0x3455` (`B2: 11 11 11 11 11 → B3: 12 12 21 12 21` nibble routing) and nibble-indexed permutation mux `0xC6xx` (`0..7`).
  - Back-end windows `0x5B00–0x5D7F` and `0x5E80–0x60FF` (`+0x380` stride, separated by an unwritten `0x100`-byte gap `0x5D80–0x5E7F`) match across all **23 / 23** static written offsets, init values, 5 SRAM banks (`slots 218–229` vs `230–241`), 43 mode values, and skipped holes (`0x5B04/0x5E84`, `0x5B07/0x5E87`). Adjacent `0x6260=0x01, 0x6262:63=0x0F7F (3967), 0x6265=0x80 (128)` satisfy **`3967 + 128 = 4095 (0x0FFF)`** (either a 12-bit saturation soft-knee blend window `[3967, 4095]` or a symmetric 12-bit `[128, 3967]` bound pair), while `0x3E84–0x3E93` (`0x05B6 [1462], 0x004C [76], 0x08, 0x0263 [611], 0x0263 [611], 0x016D [365]`) satisfies exact integer shifts `1462 >> 2 = 365` and `611 >> 3 = 76`.
  - Decoding the `+0x08` channel-list symbol pointer in every 89-byte CamX stream descriptor reveals: `M5/M16/M27` declare `{0,1}/0x2D` (main) + `{2,3}/0x2B` (aux) + `{0,1}/0x19` + `{0,1}/0x1D`; 60fps `M41` declares `{0}/0x2D` + `{1}/0x2B`; `M6/M17/M28` declare `{0}/0x2B` + `{1}/0x2B`; and `M40` declares only `{4}/0x2B` + `{0}/0x19` (omitting `0x2D` subscription on the host side while loading `M5`'s exact 202-register sensor table).
  - Unpacking the upstream repo's paired `M5` (`4096×3072`) `RAW14` (`22,020,096 B`) + `RAW10` (`15,728,640 B`) frames confirms: `RAW14` pedestal `p1 = 1024` (`0x0400`); `RAW10` pedestal `p50 = 64` (`0x0040`); `1 DN` dark-step code occupancy in `[2000..3500)` (`998/1500` unique codes) transitioning above the DCG knee to `~4 DN` (`~1/4` code density: `1015/4000` in `[8000..12000)`, `1067/4380` in `[12000..16380)`); median `(RAW14 - 1024)/(RAW10 - 64) ≈ 211.3..212.1` (`≈ 13.2×` after `16×` container normalization); and on `41,511` pixels where `RAW14 = 16383` (clipped), `RAW10` spans `131..1023` (`~3.72 EV` additional highlight headroom, proving stock `M5` does **not** deliver LOFIC highlight extension inside `RAW14`).

### 3.3 Stock 50MP Remosaic → Native 50MP Quad Bayer (`patch_module.py`)
- **Single-register sensor change**: `M0` (`sym 91`, record `#165`) **`0x5000`: `0xDF` → `0x5F`** (clearing bit 7, paired with CamX `enableSensorRemosaic=0` / `noRemosaicCaptureMode=1`).

---

## 4. Runtime Driver (`ovx10500u_sensor.cpp` / `lofic_mode5_unity.so`) & Unity Gain Patch

### 4.1 Verified Dynamic I²C Registers Written by Sensor Library `.so`

| Address(es) | Callback Function | Verified Runtime Behavior |
|---|---|---|
| `0x3840` + `0x380E/0F` | `FillExposureSettings` | Standard 24-bit FLL (`0x3840` = bits `[23:16]`) |
| `0x3500/08/0A`, `0x3580/88/8A`, `0x3540/48/4A` | `FillExposureSettings` | Exact non-monotonic 3-channel binding (verified via `SensorDriverData` symbols `0x38..0x3E` & ARM64 `0x5C90..0x67E0`): **`0x350x` = Long (`HCG`)** (11-reg 1-exp, 19-reg 2-exp DCG, 27-reg 3-exp M5); **`0x358x` = Middle (`LCG`)** (2-exp DCG `M4/M6/M7` & 3-exp `M5/M16/M27/M41`); **`0x354x` = Short (`LOFIC`)** (3-exp `M5/M16/M27/M41` mask `0x00000200_08010020` and standalone 11-reg `mode == 40`, with sub-row exposure compensation **`AG_short *= LC / (LC + 0.76955)`**) |
| `0x38A8–0x38AA` | `FillExposureSettings` | Alternate 24-bit FLL bank used for dual-stream modes **`M9`, `M10`, `M20`, `M21`** |
| `0x3288` | `FillExposureSettings` | Writes `0xE0` (`M9`/`M20`) or `0xE1` (`M10`/`M21`) |
| `0x3208`, `0x3209–0x320B`, `0x320D–0x320E` | `FillExposureSettings` | Multi-group sequence (`0x3208`: `11`, `02`, `12`; tail `3209=00, 320A=01, 320B=01, 320D=92, 320E=A1`) |
| `0x4808` & `0x4836` | `FillSensorModeSwitchSettings` | Packs seamless mode-switch tags `(lut[id] << 4) | id` via `.rodata` LUT `{1, 0, 3, 2}` (static tables write `0x4836 = 0x54` in `M5/M16/M27` vs `0x21` in `M41`) |
| `0x5D60–0x5D67` | `FillAutoWhiteBalanceSettings` | Four 16-bit big-endian `Q6.10` (`fcvtzu #10`, `0x0400 = 1.0×`) AWB gain pairs (`s2, s1, s1, s0`; `+0x380` mirror **`0x60E0–0x60E7`** is unwritten by software) |

### 4.2 OTP Conversion-Gain & LOFIC Ratio Calibration (`ConvertSensorCGRatio`)
Reads big-endian 16-bit words from sensor OTP buffer offsets **`0x4001`** (`u`) and **`0x4003`** (`v`, requiring buffer length `>= 0x4004`):
- **CG Ratio (`HCG / LCG`)** = `8192 / u` (valid sanity window **`[4.905, 5.995]`**, fallback default **`5.45×`** [`0x40AE6666`], runtime clamp `[2.0, 16.0]`; explicitly overridden to **`2.0×`** in `CalculateExposure` `0x4178..0x4194` **only** for `mode ∈ {7, 18, 29}` — the exact three modes in the 43-mode table where **`0x3E81 = 0x12`** instead of `0x10`!). Because binned 14-bit DCG shifts LCG by `~4.0×` while physical `HCG/LCG ≈ 5.45×`, software pre-compensates `5.45 / 4.00 = 1.3625×` across per-channel `AG × DG`.
- **LOFIC Ratio (`LCG / LOFIC`)** = `v / (128 × selectedCG)` (valid sanity window **`[11.79, 14.41]`**, fallback default **`13.10×`** [`0x4151999A`]).
- **Total Intrinsic Span (`HCG / LOFIC`)**: When neither ratio hits fallback/override, `selectedCG` cancels algebraically to **`HCG / LOFIC = v / 128`** (`Q9.7` fixed point; nominal `5.45 × 13.10 = 71.40×` = **`+6.16 EV`** above 12-bit HCG = **`~18.16 bits`** nominal linear span).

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

## 6. Pure-Register Hidden-Mode Verification Matrix (Zero White-Paper Assumptions)

> **Verification Status**: All items in this section are **`unverified_hypothesis` / pending live-hardware experiments** derived strictly from decoded `OV50X` register bitfields, paired `M5` RAW pixel statistics, and sibling OmniVision silicon drivers (`OV50H40`, `OS08A20`, `OS08C10`, `OX08B40`) — strictly separated from the static-audited facts in Sections 1–5.
>
> **Hardware Safety & CSI Capture Protocol**: Never blind-sweep analog bias/power pages (`0x36xx`/`0x37xx`) or OTP pages (`0x3Dxx`). Apply one variable at a time while stopped, verify effective post-`0x3288` readback, capture unfiltered CSI-2 ingress `(VC 0..3, DT, WC, line count, CRC/ECC)` alongside raw unpacked payloads, and abort/reset cleanly if SoF fails to arrive within baseline + 3 frame periods.

### T1 — Hidden 12-bit LOFIC (`14+12` Dual Stream: `DT 0x2D / WC 7168` + `DT 0x2C / WC 6144`) — **Highest-Priority Hidden Format Candidate**
- **Pure-Register Evidence**: In `M4 → M5`, `0x4697` is the **only** modified byte in `0x4680–0x469A` (`0x3F [00_11_11_11] → 0x1F [00_01_11_11]`), isolating bits `[5:4]` as the secondary stream bit-depth slot (`01` = RAW10, `11` = RAW14 → `10` = RAW12 gives **`0x4697 = 0x2F`**). Furthermore, 60fps `M27` runs at `~16.91 Gbps` average payload using the identical `HTS = 0x0B80 (2944)`, `0x4808 = 0x43`, and `0x4836 = 0x54` as 30fps `M5` (`10.14 Gbps` → `10.89 Gbps` at `14+12`), supporting an unchanged-timing first probe.
- **Step-by-Step Probe Sequence (Baseline `M5`)**:
  1. **Known-Code Positive Control (`A1`)**: Change **only `0x4697: 0x1F → 0x3F`** (keeping `HTS=0x0B80, 0x4808=0x43`). Verify whether secondary stream widens to `DT=0x2D, WC=7168` (`14+14`) while retaining LOFIC highlight response. Restore `0x1F`.
  2. **Target `14+12` Probe (`A2`)**: Change **only `0x4697: 0x1F → 0x2F`**. Pass criterion for transport: primary `DT=0x2D, WC=7168` + secondary **`DT=0x2C, WC=6144`** across all `3072` lines with zero CRC errors. Then verify true 12-bit information via fine exposure micro-steps at fixed gain (checking deterministic sub-code progression of `RAW12 mod 4` inside each 10-bit coarse bin).
  3. **Cross-Chip Format Hole Fallback (`A3`)**: If `A2` produces `DT=0x2B, WC=6144` (payload widened without DT tag update) or no change, read back unwritten hole **`0x4809`** (`MIPI_FMT_CTRL` in `OV50H40` and runtime `0x2B → 0x2C` RAW12 switch in `OS08A20`), then test `0x4809 = 0x2C` alone and paired with `0x4697 = 0x2F` while monitoring `0x19/0x1D` auxiliary packets.
  4. **CamX Stream Descriptor Synchronization & Conditional Line-Time Widening (`A4`)**: When `0x4697 = 0x2F` (`M5`) or `0x2A` (`M17`) emits `DT=0x2C, WC=6144`, synchronize the corresponding 89-byte CamX stream descriptor(s) (`+0x0C` `dt: 0x2B → 0x2C`, `+0x21` `bits: 10 → 12`, keeping `+0x0D` `decFmt = 16` and `0x4B30/70/B0` geometry unchanged, recomputing CamX CRC64, and enabling `ImageFormat.RAW12` in the capture reader). Verify real 2-LSB scene information on raw 3-byte CSI groups via `(b2 & 0x33) != 0` and fine-exposure sub-code monotonicity, and trace pedestal sharing via `0x6382: 0x00 → 0x10` (`+16` main vs `+1/+4/0` aux) and `0x4AF8: 0x03 → 0x01`. *Only* if `WC=6144` exhibits load-dependent line-tail truncation/overflow (`+8.33%` line bytes on `M5`, `+20%` on `M17`), widen `0x380C/0D (HTS): 0x0B80 → 0x0C50`.

### T2 — Extracting `HCG + LOFIC` (Dual-Stream Linear Capacity Law First, Then On-Chip Mux & 2-Readout `90 fps` Surgery)
- **Linear Capacity Law (`14+12` Dual-Stream vs Single-Stream Linear Merge)**: Preserving `1 DN` per 12-bit HCG LSB (`3839` net DN above black), a linear `RAW14` container (`16383 − 1024 = 15359` net DN) accommodates at most **`15359 / 3839 = 4.001×` (`+2.00 EV`)** above HCG saturation — clipping **`~4.16 EV`** off the nominal `71.40×` (`18.16-bit`) `HCG / LOFIC` span (`~3.72 EV` relative to measured `M5` `RAW14` clip). Even a hypothetical linear `RAW16` container (`64511 / 3839 = 16.80×` at `BL=1024`, or `16.00×` at `BL=4096`) falls **`2.09..2.16 EV` short** (lossless single-word linear encoding requires `~274k` codes = **19-bit integer**). Because `OV50X` repurposes `0x5E82:83` to `B2/B3` twin-window parameters (`07 0A`) rather than loading an automotive `0x5E00` PWL LUT, **`14-bit DCG + 12-bit LOFIC` (`0x4697 = 0x2F`) + host linear/FP16 fusion** is the lossless optimum.
- **Ordered Experimental Roadmap**:
  1. **Zero-Write `M5 ↔ M40` Unfiltered VC Capture & Hole Readback**: Capture unfiltered CSI packets on `M5` vs `M40` to determine whether `M40` still transmits `DT=0x2D/WC=7168` on the wire while CamX subscribes only to `{4}/0x2B`, and perform cold/post-bank readbacks of unwritten holes (`0x3E94..97`, `0x4620..23`, `0x4809`, `0x501A..27`, `0x507A..7B`, `0x50B0..B1`, `0x5E01..04`, `0x5E21`, `0x5E2F..30`, `0x5F2F..30`, `0x60E0..E7`, `0x6260..65`).
  2. **Source Fingerprinting & Twin-Window Topology**: Lock AE/AWB on `M17` (`E2`) and `M5` (`E3`); perturb one runtime AG group at a time (`0x3508/09` = HCG, `0x3588/89` = LCG, `0x3548/49` = LOFIC) to tag all three channels, and test `0x5D60:61 = 0x0400 → 0x0440` (`+6.25%`) vs `0x60E0:61` to distinguish parallel main/aux processing contexts from cascaded stages.
  3. **Test `M6` (`B2` Upload + `0x3288=0xE3` Launch) vs `M17` (`E2`) & Consumer Nibble Mux `0x344F`**: Compare cold-boot `M6`, warm `M5 → M6`, and `M6 (E2)`; on `M5` (keeping dual streams live), perturb `B3` slot `025` **`0x344F: 0x12 → 0x11 / 0x22`** (then slots `026–029` `0x3452–55`) to test whether `RAW14` highlight slope switches from `0x3588` (LCG) to `0x3548` (LOFIC).
  4. **Bypass DCG Merge on `M5` (`Bank 3`)**: Test `0x5002 ∈ {0x7D, 0x75, 0x48, 0x40}` and `B3` slots `94/95` (`0x3F6F: 0xEF→0xFF`, `0x3F71: 0xFD→0xFF`), plus `M15/M17` `0x3E81 ∈ {0x00, 0x10, 0x12}` (with locked AG/DG) and `0x6263: 0x7F → 0x5F/0x9F` / `0x6265: 0x80 → 0x70`.
  5. **Big-Endian `0xD000–0xF3FF` 929-SRAM Timing & 2-Readout LCG-Removal Surgery (`M41 → ~90.23 fps` / `M5 → ~45.06 fps`)**: High-page readout timing uses **16-bit big-endian** event counters (`0xD468–0xD473`: three `24-tick` pairs `369→393, 444→468, 633→657` collapsing in `B3` to `[0,1], [0,0], [0,0]` — preserve `0xD46B=0x01` sentinel; `0xDFCC–0xDFD3` & `0xE018–0xE01F`: reversed-order `48/14-tick` mirror pairs) alongside `320` isolated single-byte slots and strict `0xF002 = 00 → 01 → 02 → 00` page switching (`0xD223=0x33` in Page 0 vs `0x10` in Page 1). Never blind-overlay `B3` diff slots onto `B0`; instead, trace the **158 pure dual-gain slots** (`B0=B1 ≠ B2=B3=B4`, led by 6× `0x0276` at `0xDDC6..0xDE26` and 6× `0x02BB` at `0xDDEA..0xDE66`) via `+1`-tick edge perturbations and rail-current waveforms, disable the verified LCG conversion phase, and only then compress `HTS` past the latest active event (`0xDD8E:8F = 0x0301 [769]`) toward the ideal `3/2` speedup (`M41` `4096×2304`: `60.15 → ~90.23 fps`; `M5` `4096×3072`: `30.04 → ~45.06 fps`).

### T3 — Upgrading Split `HCG + LCG` (`M17 / M6[E2] / M28`) from `10+10` to `12+12`
- **Pure-Register Basis**: `M6/M17` share `Bank 2` with 14-bit merged `M4`. Starting from clean `B2/E2` mode **`M17`**, write **only `0x4697: 0x15 → 0x2A` (`00_10_10_10`)** while holding `0x4808=0x54` and `HTS=0x0936`.
- **Diagnostics**: Expect dual `DT=0x2C, WC=6144` (`+20%` line bytes). If only one stream responds, probe single-slot codes `0x25`, `0x19`, `0x16` to map `[5:4]`, `[3:2]`, `[1:0]` individually; then test `0x6380–6382: 01 00 40 → 02 01 00` for dark-pedestal scaling (`64 → 256`), verify 2-LSB exposure sub-codes on both HCG and LCG, and port to `M6 (forced E2)` and 60fps `M28`.

### T4 — Probing `0x5002 / 0x50AE–0x50B1` On-Chip 3rd-Stage Arithmetic & `RAW16` (`DT 0x2E`) Register Matrix (Stage-3 9-Agent × 2-Round Consensus)
- **Empirical 16-Bit Capacity Correction (Real `M5` Dark Noise `σ_dark = 2.11 DN₁₂`)**: Measured single-CFA dark read noise on Xiaomi 17 Ultra `M5` `RAW14` is `2.11 DN₁₂` (`12-bit HCG` scale), giving `16.99 EV` real dynamic range (`18.06` code-domain stops across `274,105` equiv DN). Mapping the full `M5` linear span into linear 16-bit incurs only **`0.204 EV` DR loss at `BL=0` (`65,535` steps, `q=4.183 DN₁₂`)** or **`0.228 EV` at `BL=4,096` (`61,439` steps, `q=4.461 DN₁₂`)** — confirming linear 16-bit easily holds ~18 stops with virtually zero DR loss, while expanding `M4/M7` linear DCG ceiling from `4×` (`14-bit`) to `16×` (`16-bit`).
- **Fixed C-PHY Link (`24.0 Gb/s`) & `HTS` Physics**: Across all 43 modes, PLL (`0x0300..0x0361`) never changes (`2.40 GHz × 10 = 1.7143 GHz × 14 = 1.5000 GHz × 16 = 24.0 Gb/s`). Switching to `RAW16` requires **zero PLL change**:
  - `M5 / M27 / M41` single-stream `RAW16` (`WC = 0x2000 = 8,192 B/line`) drops payload by **`-33.33%`** vs stock dual-stream (`7,168 + 5,120 = 12,288 B/line`), keeping `HTS = 0x0B80` with wide link margin (whereas dual `RAW16 + RAW10` rises to `13,312 B/line`).
  - `M4 / M7` add `+1,024 B/line` (`+0.341 µs/line`): test stock `HTS` (`0x0758` / `0x0589`) first, widening to `×16/14` margin (`0x0865` / `0x0654`, `~26.3 fps`) only if CRC/line-drop occurs.
  - Full-res `M0` (`8192×6144`) `RAW16` requires `24.159 Gb/s` at 30fps and is physically capped at **`29.802 fps`** at fixed `24.0 Gb/s`.
- **Critical 43/43-Mode `0x3288` 5-Bank Topology Counterexample (Do NOT Blindly Port `OX03C10` `0x5001/0x5074/0x5003`)**:
  - Aligning all 43 modes (35 explicit/short modes + 8 `199`-reg modes `M8/19/24..29` inheriting `Bank 0..4`) proves **`0x5001` (`3C=1×1, 2C=2×2, 2A=4×4`)**, **`0x5074` (`53=1×1, 52=2×2 or 4×4`)**, `0x5200` (`34/14/16`), and `0x6100` (`01/40/00`) strictly track **binning/readout topology** rather than `OX03C10` combiner gates (e.g., 1-exp `M0/M31` write `3C/53`, while 3-exp `M5` writes `2C/52`; and DCG-merging `M4/M7` write `0x5003=0x8E` with `bit 5 = 0`). True multi-exposure SRAM markers are **`0x5017 = 0x41`** & **`0x4505/450C = 09/80`** (Banks `2/3/4`), and Bank-3 (`M5`) unique fingerprint is **`0x50B0:B1 = 0x045D`** + `0x3F31..71 = 65/05/5C/03/05/EF/FD`. Never blindly write `0x5001=0x38`, `0x5074=0x13`, or `0x5003=0xAE` on `OV50X`.
- **Single-Variable Pure-Register `RAW16` Bench Sequence**:
  1. **Baseline `M4 / M7` (`RAW16` Entry)**: First write **only `0x6380: 0x03 → 0x04`** (matches `OX03C10` `0x431A[3:0]` enum `01=10b, 03=14b, 04=16b` and `OV50H40` `0x6A20..22 = 03 04 00`; secondary probe `0x07`, tertiary `0x05`), keeping `0x6381:82=04 00`, `0x62E0:E1=03 94`, and all VFIFO/MIPI regs (`4697=3F, 4709=20, 4745=30, 4808=43, 480E=00, 4813=50`) unchanged; verify `DT=0x2E & WC=0x2000 (8192 B)` on the same long packet.
  2. **De-Padding, Black Pedestal & Legacy Window**: Test **`0x62E1: 0x94 → 0x90`** (`[3:2]: 10→01→00`; then `0x62E0=0x04`) via calibrated optical ramp (`x mod 4 != 0` & `x > 16383` excludes `RAW14 << 2` and right-aligned `RAW14`), then **`0x6381: 0x04 → 0x10`** (`0x1000 = 4096` = `1/16`th of `2^16`). Independently verify whether automotive manual force window `0x4319[6]=1` gates `0x431A[3:0]=03↔01` (`WC 7168↔5120`), and check `0x6263: 7F→3F` if highlight clips at the old `4×` exposure point.
  3. **Probing `M5` 3-Exposure On-Chip Combine (`Bank 3`, `0x50B0:B1=04 5D`)**: Keep dual-stream `VC1` live to map the exact illumination band where `VC0` clips while `VC1` (LOFIC) rises; test single-bit native probe **`0x5002: 0x7D → 0x75`** (`bit 3`) and `0x3F1F: 20→00` before testing single-stream routing (`0x4697=0x3F`, `0x480E=0x00`). On-chip 3-exposure merge is accepted **only** if a single `DT=0x2E, WC=0x2000` stream reproduces repeatable highlight slope in the former `VC1`-only band (disappearance of `VC1` alone proves only routing drop).

---

## 7. Live-Silicon Hardware Verification Results (`Xiaomi 17 Ultra / OS4.0.4.0`, `2026-12-09`)

> **Verification Status**: **`live_silicon_verified`** on physical **`nezha_semco_ovx10500u_wide_i`** (`CCI0` slave `0x20`, chip ID `0x565058`, `CSID[2]` C-PHY 3-Trio `24 Gbps`, stock `sensormodule.bin` SHA256 `dd38771f...e613`) using live CCI0 I²C register read/write, Snapdragon CSID hardware C-PHY header sniffing (`ife_csid_rx_capture_debug = (DT << 12) | (VC << 4) | 1`, `ife_csid_debug = 0x40`), `0x3208` Group Hold latching, and 48 full-resolution `4096×3072` `RAWMIPI14 + RAWMIPI10` frame captures.

| Experiment | Verdict | Live Silicon Proof |
| :--- | :--- | :--- |
| **`T4` Native `RAW16` (`DT=0x2E, WC=8192`)** | **DISPROVEN ON SILICON (Not Supported)** | 1. **`0x4697`** is the MIPI TX 3-channel 2-bit packer (`[5:4]=VC2 LOFIC`, `[3:2]=VC1`, `[1:0]=VC0 DCG`); live CSID C-PHY capture verified all 4 physical codes: `00` = **8-bit (`WC=4096`)**, `01` = **10-bit (`DT=0x2B, WC=5120`)**, `10` = **12-bit (`DT=0x2C, WC=6144`)**, `11` = **14-bit (`DT=0x2D, WC=7168`)**; `0x4697=0xFF` remained `DT=0x2D, WC=7168`.<br>2. **`0x6380`** physically has only **2 writable bits (`mask=0x03`, `0x04 → 0x00`)** and is **not** a bit-width selector: pixel dumps across `{0,1,2,3}` proved `bit[1]` toggles the `0x6381:82=1024` pedestal (`p50: 1521 → 584`) and `bit[0]` toggles 1-bit quantization (`uniq: 3656 → 1896`).<br>3. **`0x6381:6382`** physically has only **12 bits (`0x6381 mask=0x0F`, max `0x0FFF=4095`)** — cannot even store 16-bit BL `4096 (0x1000)`.<br>4. `OX03C10` 16-bit/PWL registers **`0x4319..0x431F`, `0x4814`, `0x5E00` do not exist** in silicon (write `0x05` → readback `0x00`).<br>5. MIPI manual DT sweeps (`0x4808/09/0A=0x2E`, `0x4745`) emitted zero `DT=0x2E` packets. |
| **`T1` Hidden `14+12` & `14+14` Dual-Stream LOFIC (`M5`)** | **CONFIRMED ON SILICON (Physical Wire)** | In locked `M5` (`res index: 5, DCGPLUSVS`), baseline (`0x4697=0x1F`) transmits `VC0: DT=45 (0x2D), WC=7168` + `VC2: DT=43 (0x2B), WC=5120`.<br>- **`0x4697=0x2F`** (both live I²C and native Frame-0 `vref`-patched `sensormodule.bin`): CSID RX captured **`VC2: DT=44 (0x2C RAW12), WC=6144`** alongside `VC0: DT=45, WC=7168`.<br>- **`0x4697=0x3F`**: CSID RX captured **`VC0: DT=45, WC=7168`** + **`VC2: DT=45 (0x2D RAW14), WC=7168`**.<br>*(Note: stock Xiaomi `com.android.camera` `MCTFE port[52]` expects `RAWMIPI10`, so host CHI/RDI1 pipeline adjustment is needed to ingest `VC2 RAW12/14`.)* |
| **`T4` 3-Exposure On-Chip Combine (`HCG+LCG+LOFIC → single stream`)** | **DISPROVEN ON SILICON (2-Exp DCG + Split LOFIC Only)** | 1. **`0x50B0`** physically has only **2 writable bits (`mask=0x03`)**, paired with `0x50AE` (`mask=0x03`): live `M5` reads `0x50AE:AF = 00 E1 (225)` and `0x50B0:B1 = 00 5D (93)` (10-bit counters, debunking the `0x045D` Bank-3 combiner hypothesis).<br>2. **Gold-standard lamp-overflow re-test via standalone `X17DualRaw` (zero stock camera, locked `Mode 5`, `16.667 ms`, `~38,600` pure LOFIC-overflow pixels with `VC0==16383` and `VC2=120..1023`, locked `1.00×` unity LOFIC gain)**:<br>   - **Silicon-verified analog gain map (corrects prior static assumption)**: **`0x3548:49` = HCG gain** (`4×` → `VC0` shadows `4.003×`, `VC2` unchanged), **`0x3508:09` = LCG gain** (`4×` → `VC0` mid-hi rises, `VC2` unchanged), **`0x3588:89` = LOFIC (VS) gain** (`03 1C [3.11×] → 01 00 [1.00×]` → `VC2` lamp overflow drops `3.14×` `463→191`, `VC0` 100% unchanged).<br>   - **Complete 8-bit map of `0x5002` (`M5=0x7D`)**: `bit[0]` = 2-exp DCG combine (`7C` clamps `VC0` at knee `1928`), `bit[1]` = halt (`7F`), `bit[2]` = DCG scaling (`79` boosts `VC0` `5.63×`), `bit[5]` = 14-bit expansion + 1024 BL (`5D` drops `VC0` max to `5484`), `0x40` drops `VC0` to 10-bit `1023`; `bits [3,4,6,7]` have zero merge effect (`VC2` untouched across all 8 bits).<br>   - Across all 28 Group-Hold latched variants (`0x5001..04`, `0x3F1F`, `0x344F={11,22,21}`, `0x3E80/81`, `0x6263`, `0x50AE..B1`, `0x4BC1..C3`), **zero** merged `VC2` LOFIC highlights into `VC0` (`sat%` locked at `0.507%–0.510%`). |
| **`T5` On-Chip `HCG + LOFIC → VC0` Remux & 2-Stage Cascaded Combine** | **DISPROVEN ON SILICON (Single Hardwired `HCG+LCG` Combiner)** | Verified across 54 live + standby-reloaded (`0x0100: 0→1`) `X17DualRaw` tests (`pure_lofic_ovf = 41,576` px) + CSID packet sniffs:<br>1. **No `LCG → LOFIC` input mux into `VC0`**: `0x3494/98/99`, `0x3F31/36/3C/4C/52`, `0x3F40/46`, `0x5011/15/17`, `0x3E84/8F/91`, `0x6302/0A/48/49`, `0x3586/35B2` produced zero LOFIC coupling into `VC0` (`fullsat%` locked `0.581%–0.583%`). `0x5016={01,12}`, `0x5015=03`, `0x468F=36`, `0x4696=19`, and standby-reloaded `0x3448..57` swaps halted C-PHY output (`0` packets across all VCs). `0x62E0:E1=02 98` shifted `VC0` midtones (`4250 → 3750`) identically at `1×` and `4×` LOFIC gain (pure LCG/DCG parameter).<br>2. **No 2nd combiner / loopback**: Live register census found only ONE combiner block (`0x3E80..3EA3`, live ratio `0x3E84:85 = 0x05AA ≈ 5.66×` + `0x6300..6329` knee `0x0333/0x03B8`); `0x3E00..3E7F` and `0x5E00..5E7F` are all-zero; `+0x380` mirrored blocks `0x5B02/5E82` & `0x5B05/5E85` had 0.00% effect on `VC0`/`VC2` even after `0x0100: 0→1` reload.<br>3. **Physics wall for direct `HCG+LOFIC` linear RAW14**: At HCG knee (`VC0≈1850..2000`), `VC2` net signal is only `4 DN` (`1×`) / `13 DN` (`3.11×`) (`~50–70×` gap → severe SNR cliff + only `219–307` DN left for HCG in linear RAW14 without PWL). |
| **`T6` 444-Register One-by-One Live Silicon Atlas (`W1–W5`, `0x3440..0x6387`)** | **COMPLETED (`444` Unique Digital Regs)** | On-phone ARM64 12.5MP full-frame sweep (`450` probes, `444` unique safe digital regs):<br>1. **`0x6383[4:0]` = Internal ISP Bit-Depth (`0..16`) — Gate-Level Proof of 14-Bit MIPI Truncation**: `0x06→max=63` (6b), `0x0A→1023` (10b), `0x0C→4095` (12b), `0x0E→16383` (14b stock), **`0x0F` (15b)** yields exact slope `2.065×` (`(32767-1024)/(16383-1024)`) that **wraps modulo `16384`** (`19611→3227`, `26207→9823`, `31343→14959`), and **`0x10/0x1E/0xFF` (16b)** yields `4×` wrapping modulo `16384` — directly proving the internal ISP ALU reaches 16-bit while the downstream bus to MIPI TX (`0x4697`) physically truncates to 14-bit (`& 0x3FFF`).<br>2. **New Live Digital Gain & Quantizer Map**: **`0x350A`** = HCG digital gain (`01→02` boosts `VC0` shadows `2×`, `mid0` unchanged), **`0x354A`** = LCG digital gain (`01→02` boosts `VC0` midtones `+3290`, shadows unchanged), **`0x358A`** = LOFIC digital gain (`VC2` `2×`); **`0x6372:73`** = secondary `VC2` LOFIC digital gain (`U6.10`, `0x0400=1.0×`: `02→0.499×`, `08→2.00×`); **`0x636C`** = `VC0` quantizer/dither bit (`10→08/04/20` drops unique codes `5350→3950` with identical mean).<br>3. **Full Map**: `8` newly discovered pixel-active regs (+ `5` positive controls), `27` stream-halt/control regs (incl. `0x6283` Ch0 enable vs inactive `0x6293/62A3`), `48` hardware read-only/status mirror regs (`0x3530..35BF`, `0x480F..3F`, `0x5D68..76`, `0x62B4..BF`, `0x6301/42..4B/84..87`), and `361` live-writable/shadowed regs. |
| **`T7` Relocated PWL Hunt & Full-Chip 10-Subsystem Architecture Verification** | **NO RELOCATED PWL; FULL 4-STREAM C-PHY & SUBSYSTEMS VERIFIED** | Combined 7 parallel `gpt-6.2-astra` reports (`pwl_1..5`, `chip_3`, `chip_4`), 2,270-reg full-chip live read-only census, and live `0x6383=0x10` (16-bit wraparound) + CSID hardware checks:<br>1. **Relocated PWL disproven across all candidates**: `0x431F={20,28,FF}` reads back `0x00`; `0x5F00..5FFF` reads back `12 13 15 19... 5F13=2A, 5F84..8B=0FFF 0BA5 0858 05FA` — exact byte-for-byte `+0x380` mirror of `0x5B80..5C7F` (not automotive PWL1); `0x5002={BD,FD}`, `0x5073=02`, `0x500F=08`, `0x5029={00,60}`, `0x5003=EE`, `0x6300=03`, `0x622C:2D` swap all failed to remove `16384` wraparound; `0xC5C0..CB` proved to be a live drifting 4-ch monitor (`32F2→32C8`), not a static LUT; `0x6329` decoded as DCG combiner internal normalization bit-width (`0E/0D` normal, `0C→0B→0A` doubles gain per bit); `0x62E0:E1` (`02 90/98/9C`) clamps ~320k midtone pixels to `3750 DN` (`02 94` normal); CSID `DT=0x30..0x37` (DPCM) zero hits.<br>2. **All 4 simultaneous `Mode 5` C-PHY streams verified on CSID wire**: `VC0/DT=45 (RAW14)/WC=7168` (DCG), `VC2/DT=43 (RAW10)/WC=5120` (LOFIC), **`VC0/DT=25 (0x19)/WC=5120`** (4096×768 2PD), and **`VC0/DT=29 (0x1D)/WC=640`** (512×768 2×2 DCG PDAF spatial metadata).<br>3. **Full-chip subsystem map**: `0x3820[2]` = live V-Flip, `0x3821[2]` = live H-Mirror (both VCs); `0x5146..5345 / 5446..5645 / 5746..5945` (`+0x300` ×3) = 3-exposure PDC + DPC front-ends; `0x40xx/49xx/4Axx` = 3-ch BLC; `0x5000[7]` (`DF` vs `5F`) = 50MP QBC Remosaic vs native Quad-Bayer; `0x6304..27` = DCG combine thresholds (`ThreSLow/High`, `CombineThreL`); `0x6400..647F` & `0x7000..71FF` = live factory calibration SRAM (LSC / 2PD). |


---

## 6. Live Silicon Verification Addendum (Xiaomi 17 Ultra OS4 v85)

- **14-bit DCG16 + 12-bit LOFIC @ 60.2 fps (`exp-12-60`)**: Live verified on Xiaomi 17 Ultra (`nezha`, HyperOS `OS4.0.4.0.XPACNXM`) using `0x4697 = 0x2F` (`DT=0x2D` RAW14 + `DT=0x2C` RAW12) with `enableFullsizeQuadRaw=0` (`quad=256/256/256/256`, `err=0`).
- **Unfused DCG14 Dark-Noise Law (`10 µs` dark frames)**:
  - Measured: `ISO 50` `σ_read = 1.228 ADU` (`13.61 stops` DCG14, all 4 LSBs active), `ISO 100` `2.007 ADU` (`12.90 stops`), `ISO 200` `3.560 ADU` (`12.08 stops`); DCG16 analog gain ceiling confirmed at `ISO 797` (`main_gain = 15.9375×`).
  - Empirical law: `σ_read(g) ≈ 0.45 + 0.78 * g`.
- **M31 8K RAW14 DAG Hardware Wall**: Patching Bank 4 LUT, RAW14 DAG scalars, and `opClkHz = 1,714,285,714 Hz` (`7.999999998 Gbps` / `3500 Msps` C-PHY) produces valid `SOF → 18.394 ms → EOF` on OV50X, yet `CSID[2] IPP_0` measures `w:0 h:0` (leading hypothesis: requires unshipped OmniVision 8K-DAG SRAM microcode). Standard 8K RAW10 @ `30.0 fps` works cleanly.
- **Bundled Full-Chip Register Atlas & Reports**:
  - [OV50X Full-Chip Master Handbook](OV50X_FULL_CHIP_MASTER_HANDBOOK_20261209.md)
  - [OV50X On-Chip Merger & 16-bit Consensus](OV50X_ONCHIP_MERGER_AND_16BIT_CONSENSUS.md)
  - [`ov50x_17u_full.json`](ov50x_17u_full.json) · [`ov50x_929_decoded.json`](ov50x_929_decoded.json) · [`ov50x_so_reg_contexts.json`](ov50x_so_reg_contexts.json) · [`ov50x_subsystems.txt`](ov50x_subsystems.txt) · [`ov50x_wide_i_summary.txt`](ov50x_wide_i_summary.txt)
