# OmniVision Automotive & Security On-Chip HDR / PWL Combine Reference (`OX03C10`, `OX08B40`, `OV2778`, `OX05B1S`, `OVX5B`, `OS08A20`, `OS08C10`)

> **Verification Scope**: Cross-checked directly against open-source C/H drivers in [`D-Robotics/x5-libcam-sensor`](https://github.com/D-Robotics/x5-libcam-sensor) (`ovx3c`/`ovx3cstd`, `ovx8b`/`ovx8bstd`, `ov2778`, `ox05b1s`, `ovx5bstd`, `os08a20`, `os08c10`, `ov50h40`, `ov16e10`) and [`wavesvision/kmod-ox05b1s-basic`](https://github.com/wavesvision/kmod-ox05b1s-basic), plus programmatic address intersection against Xiaomi 17 Ultra `OV50X` (`1,697` init records + `43` modes + `929`-slot 5-bank SRAM).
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
| **`0x4319` / `0x431A` / `0x431C`** | **Official `OX03C10` v1.1 Direct 16-Bit (`RAW16`) Force Formatter** (pp. 238–239): `0x4319[7:6]` = `mipi_bitw_force1/0`; **`0x431A[3:0]` (`mipi_bitw_man0`)** = `0:8b, 1:10b, 2:12b, 3:14b, 4:16b, 5:20b, 8..B:24b`; `0x431C[6]` = `mipi_imgdt_force0` + `[5:0]` = manual DT (**`0x6E` forces `RAW16 DT=0x2E`**); `0x4319[1:0]` = SPD/DCG combine gates (`0x01` HDR3 → `0x03` HDR4 → `0x07` dual ROI) | `OX03C10` v1.1 official spec (413p, `3,562` Appendix-A regs); matches `OV50X` `0x6380` (`01=10b, 03=14b → 04=16b` candidate) |
| **`0x431F` & `0x5E00`** | **Official `OX03C10` v1.1 PWL16 Formatter** (pp. 80–81, 239, 379, 385): `0x5E00[1:0]` = `00:12b, 01:14b, 10:16b (hardware reset default 0x02!), 11:20b`; `0x431F[5]` PWL0 enable, `[4:3]` PWL0 precision (`00=12b [0x20], 01=14b [0x28], 10=16b [0x30, Y[32]=65535], 11=20b [0x38]`); `[2]` PWL1 enable (`0x24` = dual-ROI PWL12, NOT PWL16) | `OX03C10` HDR4 PWL12: `431F=0x20, 5E00=0x00, 5002=0x7F`; `OX08B40`: `431F=0x20` (1-ROI) / `0x24` (2-ROI PWL12); `OX05B1S` linear: `431F=0x0A` (both PWL enables `0`) |
| **`0x5000`** | `bit 0` ISP enable; upper bits latch controls | `OX03C10`: `0x8F`; `OX08B40`: `0x87` |
| **`0x5001`** | `bit 5` DG enable; **`bit 4` include SPD in combine**; **`bit 2` split mode**; **`bit 1` bypass combine** | `OX08B40`: HDR3=`0x65` → std & legacy HDR4=`0x75` (exact bit 4 delta!), dual ROI=`0x74` |
| **`0x5002`** | **`bits [7:6]` PWL1/PWL0 enable**; `bit 5` retiming; **`bits [4:0]` statistics engines** (`bit 3` = stats block 3 on `OX03C10`!) | `OX03C10` / `OX08B40` HDR3/4: `0x7F`; `OX08B40` dual ROI: `0xFF` (enables PWL1) |
| **`0x5003`** | **`bit 5` combine enable**; `bit 3` combine sync buffer; `bit 2` LENC; `bit 1` HDR sync buffer | `OX03C10`: `0x7A`; `OX08B40`: HDR3=`0x6A`, HDR4=`0x3A` |
| **`0x5B80` / `0x5C00` / `0x5C80`** | **Three `+0x80` On-Chip HDR Combine Parameter Blocks**: each carries 7 ordered 16-bit big-endian threshold/transition words at `+0x28..+0x35` (`5BA8: 0200 0276 0308 0080 0100 0200 05C6`; `5C28: ... 0040 ... 0533`; `5CA8: 0100 0200 0308 0100 0200 0308 0533`) and weight scalars (`5BAE:AF` halves `0x0100 → 0x0080` in `HDR3→HDR4`) | `OX03C10` 24/27MHz HDR4: `08/08/00`; `OX08B40` HDR3: `C0/C0/C0`, std HDR4: `C8/C8/C0`, legacy HDR4: **`C0` at `0x5C00`** (ruling out `5C00.bit3` as mandatory 4-channel enable) |
| **`0x5E00–0x5E84`** (PWL0) & **`0x5F00–0x5F84`** (PWL1) | **Dual-Context 33-Knee PWL Companding LUTs** (`133` bytes each): `0x5E01+i` bits `[4:0]` (`i=0..32`) store X-step exponents (`08..12` PWL20, `09..16` PWL24), and `0x5E22+3i` store 3-byte big-endian Y increments (`OV_PWL0_1_2F = 0x5E2F` lies inside a 3-byte record and is also `0x01` in `OX03C10` non-24b `OF_PWL`). `0x5F00–0x5F84` serves the 2nd Dual-ROI output context. | `PWL_24BIT` overlay updates 109–133 bytes on `0x5Exx` while keeping 12-bit MIPI `DT=0x2C` transport; `0x6006..8D` (`+0x20`×5), `0x610A–0D`, and `0x6A23–28` (`1920×1080`) encode spatial/ROI bounds |
| **`0x4813` / `0x4814`** | **`0x4813` = four 2-bit Virtual Channel (VC) selectors** (`0xE4`, `0xC9` dual ROI); `0x4814[5:0]` = manual MIPI DT (with separate select bit) | SerDes receiver routes confirm `VC0 DT=0x2C` (RAW12) for PWL12 |

---

## 3. Automotive Legacy, Companion-ISP, Security & Global-Shutter Comparators (`OV2778`, `OVX5B`, `OS08A20`, `OS08C10`, `OX05B1S`)

| Sensor / Module | Chip / Bus ID | HDR / Exposure / Gain Notes | On-Chip PWL, Merge & MIPI Transport Notes |
|---|---|---|---|
| **`OV2775` / `OV2778`** | `2MP` Auto HDR / RGB-IR | `30B6–B7` line time, `30BB` 2-bit CG/gain tier (`00..03`), `315A–5B` gain LUT; `OV2775` adds 3×4×2B WB gains (`3360–77`) & 3×4×3B 24-bit BLC (`3378–9B`) | **`OV2775` (`isp-vvcam`) `0x3190`**: `0x08` (Linear12) / `0x05` (HDR PWL12) / **`0x02` (`DUAL_DCG_NOWAIT`: internal 16-bit DCG `x_bit=16` → 12-bit PWL output `y_bit=12, bit_width=12`, NOT MIPI `DT=0x2E`)** / `0x01` (2DOL); `0x3288–32A7` 16-bit domain knees (`0x3298:99=0x7FFF`); `OV2778` `0x3190=0x02/0x08` + `0x7000–7893` fixed tables |
| **`OVX5B` (`std`)** | Companion ISP **`I²C 0x24`** | Sensor strobe table writes only `0x3A9F–A1`, `0x3B1E–2F` | `0xCC00=0x74` (`bit 2` RAW enable), `0xD006/07=0x2B`, `0x4698/99=00/F8` target **external ISP `0x24`** (serializer `0x0318=0x6B/0x5E`) — never conflate with sensor-die registers |
| **`OS08A20`** | `0x300A/B/C = 53/08/41` | DOL2: Long `3501–02` / `3508–09`, Short `3511–12` / `350C–0D` | Runtime RAW12 switch updates 9 regs ending with **`0x4809 = 0x2B → 0x2C`** (`MIPI_FMT_CTRL`); **`0x4813 = 0x90`** (VC0) → `0x98` (DOL2) |
| **`OS08C10`** | `0x300A = 0x53` | **DAG HDR (12-bit)**: mirrors identical integration `3500–02` to `3540–42`, writes high-gain AG `3548–49` and `8×`-encoded (`word<<3`) low-gain AG `3508–09` | Full `Linear RAW12 (1701M) → DAG RAW12 (1620M)` diff = **124 addresses**; removing RAW10-shared settings (`401B/1E/1F`, `4A11–3F`, `5382–85`) isolates true DAG regs: **`3546` (`71→73`), `5000` (`0F→DF`), `5006/07/23`, `5074` (`DF→D3`), `507A` (`FF→0F`), `5398=01`, `+0x80` paired `53A3/5423` (`01→00`), `5781` (`58→04`), and table-end overwritten `C00A` (`05→95`), `C359–5F`, `C362–66`, `C373–7E`** (`5002=00`, zero `5B–5F` writes) |
| **`OX05B1S`** | `0x300A` 24-bit = `0x580542` | Exposure `3500`/24b, AG `3508`/16b, DG `350A`/24b (linear 10-bit in WavesVision/D-Robotics) | `0x5000[0..6]` documented (pre-ISP, WB, OTP, DPC, bin, win, ISP); writes `0x3E94:95=0x0F5F, 0x3E96:97=0x023C` immediately after `OV50X`'s `0x3E84–0x3E93` window |

---

## 4. Direct Cross-Audit Against Mobile `OV50X` (`1,697` Init + `43` Modes + `929`-Slot 5-Bank SRAM)

Programmatic address intersection across `OV50X`'s complete static + 929-SRAM register set (`0x3400–0xF3FF`):
- **Key Structural Proof (No Stock Automotive PWL Table Loaded in `OV50X`)**:
  1. `OV50X` writes **zero** times to `0x4301 / 0x4319 / 0x431F`, **zero** times to `0x501A–0x5027` (on-chip sensitivity ratios; software pre-compensates `HCG/LCG` via per-channel `AG × DG`), **zero** times to `0x5B80 / 0x5C00 / 0x5C80`, **zero** times to `0x5E00–0x5E81` (sitting inside `OV50X`'s `0x5D80–0x5E7F` inter-window gap), and **zero** times to `0x5F00–0x5F84`.
  2. `OV50X`'s two `0x280`-byte back-end windows `0x5B00–0x5D7F` and `0x5E80–0x60FF` (`+0x380` stride, **23 / 23** exact offset/value/bank/hole match, matching the flagship dual-block tradition of `OV50H40`'s 43/43 `+0x1200` mirror `0x5853–59EF → 0x6A53–6BEF`) **directly collide** at `0x5E82–0x5E83` (`07 0A` in `OV50X` `B2/B3` mirroring `0x5B02–0x5B03`, versus `00 00` in automotive `PWL_24BIT`). Cold-boot readbacks of `0x501A–0x5027`, `0x5E01`, `0x5E2F:30`, `0x5F2F:30`, `0x3E94:95`, and `0x4809` remain the clean live-hardware check for any dormant silicon defaults.
  3. **Concrete Address-Function Drift & Relocation Map**:
     - **`0x5D60–0x5D67`**: LFM SPD difference threshold (`03 40`) on `OX03C10`, vs **4-phase `Q6.10` AWB (`0x0400 = 1.0×`, unwritten mirror `0x60E0–0x60E7`)** on `OV50X`.
     - **`0x6A20–0x6A22` → `0x6380–0x6382` (`−0x6A0` Relocation)**: `OV50H40` writes `03 04 00` at `0x6A20–0x6A22` (`OX08B40/OX03C10` write `00 04 00` / `00 02 00` followed by `0x6A23–28` Dual-ROI `1920×1080`), whereas `OV50X` writes `03 04 00` (14-bit pedestal `1024`) / `01 00 40` (10-bit pedestal `64`) at `0x6380–0x6382`.
     - **`0x5001` / `0x5074` / `0x5003` (43-Mode `OV50X` Binning Counterexample)**: On `OX03C10`/`OX08B40`, `0x5001[4]` enables SPD in combine, `0x5003[5]` enables combine, and `0x5074[6]=0` selects combined output; whereas across all 43 `OV50X` modes (5 SRAM banks + 4×4 explicit tables), **`0x5001` (`3C=1×1, 2C=2×2, 2A=4×4`) and `0x5074` (`53=1×1, 52=2×2 or 4×4`) strictly track binning/readout topology**, and DCG-combining `M4/M7` write `0x5003=0x8E` (`bit 5 = 0`). Never blindly port `0x5001=0x38`, `0x5074=0x13`, or `0x5003=0xAE` onto `OV50X`.
     - **`0x5002`**: On `OX03C10`, `bit 3` is a statistics block and `bits [7:6]` are PWL1/PWL0 enable — so `OV50X`'s `0x5002: 0x75 → 0x7D` (`bit 3`, while `bit 6 = 1` in all 43 modes) requires radiometric pixel verification rather than blind automotive bit-name transfer.
     - **`0x4813`**: Selects **MIPI Virtual Channels (VC)** (`0xE4`, `0xC9`, `0x90`/`0x98`) on `OX03C10`/`OX08B40`/`OS08A20`, while `0x4809` (`MIPI_FMT_CTRL` on `OS08A20`/`OS08C10`/`OV50H40`) and `0x4697` (on `OV50X`) govern CSI data type / bit-depth formatting.
