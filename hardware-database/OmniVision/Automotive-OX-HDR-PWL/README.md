# OmniVision Automotive & Security On-Chip HDR / PWL Combine Reference (`OX03C10`, `OX08B40`, `OX05B1S`, `OS08A20`, `OS08C10`)

> **Verification Scope**: Cross-checked directly against open-source C/H drivers in [`D-Robotics/x5-libcam-sensor`](https://github.com/D-Robotics/x5-libcam-sensor) (`ovx3c`/`ovx3cstd`, `ovx8b`/`ovx8bstd`, `ox05b1s`, `os08a20`, `os08c10`) and [`wavesvision/kmod-ox05b1s-basic`](https://github.com/wavesvision/kmod-ox05b1s-basic), plus programmatic address intersection against Xiaomi 17 Ultra `OV50X` (`1,697` init records + `15,116` mode records).
>
> Related OmniVision references: [OmniVision Common Register Map](../Common-Register-Map/README.md) · [OmniVision OV50X (Light Fusion 1050L)](../OV50X/README.md)

---

## 1. Automotive 4-Channel Exposure, Gain, Timing & AWB Map (`OX03C10` & `OX08B40`)

Both `OX03C10` (2.5MP 140 dB) and `OX08B40` (8.3MP 4K 140 dB) expose **three integration-time words and four gain channels** (`HCG` and `LCG` share the Large Photodiode integration `DCG_LINE`; Small Photodiode `SPD` and Very-Short `VS` have separate integration words):

| Channel | Integration (MSB first) | Analog Gain (16-bit, `0x0100=1×`) | Digital Gain (24-bit, `01 00 00=1×`) | Per-Channel AWB (`B / Gb / Gr / R`, `0x0400=1×`) |
|---|---|---|---|---|
| **HCG (LPD)** | `0x3501–0x3502` | `0x3508–0x3509` | `0x350A–0x350C` | `0x5280 / 5282 / 5284 / 5286` |
| **LCG (LPD)** | Shares `0x3501–0x3502` | **`0x3588–0x3589`** | **`0x358A–0x358C`** | `0x5480 / 5482 / 5484 / 5486` |
| **SPD** | `0x3541–0x3542` | **`0x3548–0x3549`** | **`0x354A–0x354C`** | `0x5680 / 5682 / 5684 / 5686` |
| **VS** | `0x35C1–0x35C2` | `0x35C8–0x35C9` | `0x35CA–0x35CC` | `0x5880 / 5882 / 5884 / 5886` |

- **Critical Order Note**: The `0x35xx` gain-bank order by ascending address is **`HCG (3508) → SPD (3548) → LCG (3588) → VS (35C8)`**, whereas the AWB bank order is **`HCG (5280) → LCG (5480) → SPD (5680) → VS (5880)`**. Notice that mobile `OV50X` preserves the exact same `0x35xx` ordering (`Long/HCG=3508`, `Short/LOFIC=3548`, `Middle/LCG=3588`)!
- **Per-Channel HTS & VTS**: `HTS_DCG = 0x380C/0D`, `HTS_S = 0x384C/4D`, `HTS_VS = 0x388C/8D`, `VTS = 0x380E/0F`, separate `HTS = 0x386E/6F` (`HMAX = HTS_DCG + HTS_S + HTS_VS`).
- **Sensitivity Ratio Calibration (On-Chip Combine Inputs)**: `OX08B40` reads factory OTP sensitivities (`0x7058/5C/60/64`) and writes them into **`0x501A` (HCG), `0x501E` (LCG), `0x5022` (SPD), `0x5026` (VS)**.
- **Gain Encoding**: AG = `floor(gain * 16) << 4` (step `1/16×`, max `15.5×`); DG = `floor(gain * 1024)` packed as `(D>>10), (D>>2)&0xFF, (D&3)<<6` (max `15.999×`).

---

## 2. On-Chip HDR Combine & PWL Companding Architecture (`OX03C10` & `OX08B40`)

`OX03C10` / `OX08B40` combine 3 exposures (HCG + LCG + VS → **20-bit linear**) or 4 exposures (+ SPD → **24-bit linear**) **on-chip**, then apply a **33-knee Piecewise Linear (PWL) compander** to output a single 12/14/16/20-bit stream (stock automotive drivers ship 12-bit PWL12 over MIPI `DT=0x2C`):

| Register | Verified Silicon Function (`OX03C10` / `OX08B40`) | Observed Values in Drivers |
|---|---|---|
| **`0x431F`** | **PWL Output Formatter**: `bits [7:6]` 24-bit packing; **`bit 5`** PWL0 enable; **`bits [4:3]`** PWL0 precision (`00=12b, 01=14b, 10=16b, 11=20b` → `0x20/28/30/38`); **`bit 2`** PWL1 enable; `bits [1:0]` PWL1 precision | `OX03C10` HDR4: `0x20` (PWL0 12-bit); `OX08B40`: `0x20` (HDR3/4), `0x24` (dual ROI) |
| **`0x5000`** | `bit 0` ISP enable; upper bits latch controls | `OX03C10`: `0x8F`; `OX08B40`: `0x87` |
| **`0x5001`** | `bit 5` DG enable; **`bit 4` include SPD in combine**; **`bit 2` split mode**; **`bit 1` bypass combine** | `OX08B40`: HDR3=`0x65` → HDR4=`0x75` (exact bit 4 delta!), dual ROI=`0x74` |
| **`0x5002`** | **`bits [7:6]` PWL1/PWL0 enable**; `bit 5` retiming; **`bits [4:0]` statistics engines** (`bit 3` = stats block 3 on `OX03C10`!) | `OX03C10` / `OX08B40` HDR3/4: `0x7F`; `OX08B40` dual ROI: `0xFF` (enables PWL1) |
| **`0x5003`** | **`bit 5` combine enable**; `bit 3` combine sync buffer; `bit 2` LENC; `bit 1` HDR sync buffer | `OX03C10`: `0x7A`; `OX08B40`: HDR3=`0x6A`, HDR4=`0x3A` |
| **`0x5B80` / `0x5C00` / `0x5C80`** | **Three On-Chip HDR Combine Blocks** (`5B80[7:6]` L/M/S/VS out, `[4:3]` combine method, `[1:0]` working mode) | `OX03C10` HDR4: `08/08/00`; `OX08B40` HDR3: `C0/C0/C0` → HDR4: `C8/C8/C0` |
| **`0x5E01–0x5E84`** (PWL0) & **`0x5F00–0x5F84`** (PWL1) | **33-Knee PWL Companding LUTs**: for knee `i = 0..32`, `0x5E01+i` bits `[4:0]` store the X-step exponent (`08..12` for 20-bit PWL, `09..16` for 24-bit PWL), and `0x5E22+3i` (3 bytes, high nibble first) store the 20-bit Y increment (ending at `0x5E82–5E84`). Bank 1 mirrors at `0x5Fxx`. | `PWL_24BIT` overlay updates 109–133 bytes on `0x5Exx` (and keeps 12-bit MIPI `DT=0x2C` transport!) |
| **`0x4813` / `0x4814`** | **`0x4813` = four 2-bit Virtual Channel (VC) selectors** (`0xE4`, `0xC9` dual ROI); `0x4814[5:0]` = manual MIPI DT (with separate select bit) | SerDes receiver routes confirm `VC0 DT=0x2C` (RAW12) for PWL12 |

---

## 3. Security & Global-Shutter Comparators (`OS08A20`, `OS08C10`, `OX05B1S`)

| Sensor | Chip ID | HDR / Exposure / Gain Notes | MIPI & ISP Transport Notes |
|---|---|---|---|
| **`OS08A20`** | `0x300A/B/C = 53/08/41` | DOL2: Long `3501–02` / `3508–09`, Short `3511–12` / `350C–0D` | **`0x4809 = 0x2B`** (explicitly commented RAW10) → **`0x2C`** (RAW12); **`0x4813 = 0x90`** (VC0) → `0x98` (DOL2) |
| **`OS08C10`** | `0x300A = 0x53` | **DAG HDR (12-bit)**: copies identical integration `3500–02` to `3540–42`, writes separate AG words to `3548–49` and `(word<<3)` to `3508–09` — direct OmniVision precedent for equal-exposure dual-gain HDR! | `0x480E=0x04`, `0x5000=0xDF`, `0x5002=0x00`; zero writes on `0x5B–0x5F`. Linear 10b→12b diffs include `0x5006: 00→01`, `0x5023: 01→03`, `0x3546: 70→71`, `0x4A00: A1→A0`. |
| **`OX05B1S`** | `0x300A` 24-bit = `0x580542` | Exposure `3500`/24b, AG `3508`/16b, DG `350A`/24b (linear 10-bit in WavesVision/D-Robotics) | `0x5000[0..6]` explicitly documented: pre-ISP, WB gain, OTP, DPC, RAW bin, window, ISP; `0x3010[7:4]` = lane count (2/4). |

---

## 4. Direct Cross-Audit Against Mobile `OV50X` (`1,697` Init + `43` Modes)

Programmatic address intersection across `OV50X`'s `2,522` distinct explicit addresses (`1,552` init + `1,117` mode union, excluding the opaque 929-byte `0xFFFF` payloads):
- Exact shared addresses: **`129`** with `OX03C10`, **`140`** with `OX08B40`, **`117`** with `OS08C10`.
- **Key Negative Proof (No Automotive PWL Curve Uploaded in `OV50X`)**:
  1. `OV50X` writes **zero** times to `0x431F` (PWL formatter), **zero** times to `0x501A–0x5027` (on-chip sensitivity ratios), **zero** times to `0x5B80 / 0x5C00 / 0x5C80` (combine block bases), **zero** times to `0x5E01–0x5E81` (PWL0 knee exponents/table), and **zero** times to page `0x5F` (PWL1).
  2. `OV50X`'s writes on `0x5Bxx` (`5B02–5B60`) and `0x5Exx` (`5E82–5EE0`) — and likewise `0x5C95–5D4B` and `0x6015–60CB` — are **exact `+0x380` mirrored dual-pipe parameter blocks** that only switch in non-HDR modes (`M23/31/32/33/35`), NOT automotive PWL LUTs.
  3. **Concrete Address-Function Drift Warnings** (never blind-copy automotive meanings onto `OV50X`!):
     - **`0x5D60–0x5D67`**: LFM SPD difference threshold (`03 40`) on `OX03C10`, vs **4-channel AWB (`B, G, G, R ×1024`)** on `OV50X`.
     - **`0x5002`**: On `OX03C10`, `bit 3` is a statistics block and `bits [7:6]` are PWL1/PWL0 enable — so `OV50X`'s `0x5002: 0x75 → 0x7D` (`bit 3`) cannot be assumed to be a silicon LOFIC-enable bit without radiometric testing.
     - **`0x4813`**: On `OX03C10`/`OX08B40`/`OS08A20`, `0x4813` selects **MIPI Virtual Channels (VC)** (`0xE4`, `0xC9`, `0x90`/`0x98`), NOT raw bit-depth (`0x4809`/`0x4814` carry manual DT on `OS08A20`/`OX03C10`). Thus `OV50X`'s `0x4813: 0x10 → 0x50` is a strong **VC routing** candidate rather than a standalone RAW10/12/14/16 bit-depth selector!
     - **`0x62E0`**: D65 lens-correction table byte inside `0x62C0–0x637F` on `OX08B40`, giving no cross-chip support for HDR-merge control at `OV50X 0x62E0`.
