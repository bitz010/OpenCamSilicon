# Sony CMOS Image Sensor Cross-Generation Register Map (`IMX*` / `LYT*`)

> **Verification Scope**: Cross-checked directly against **51 upstream open-source / GPL drivers (38 distinct numeric IMX model stems)** plus the **MIPI CCS standard header (`ccs-regs.h`, 410 symbols / 407 unique addresses)** and live-bus `IMX989` DCG16 experiments.
>
> **Upstream Public Sources**:
> - Linux mainline [`torvalds/linux`](https://github.com/torvalds/linux) (`drivers/media/i2c/imx*.c`, `ccs/ccs-regs.h`)
> - Raspberry Pi kernel [`raspberrypi/linux`](https://github.com/raspberrypi/linux) (`rpi-6.12.y`: `imx296`, `imx477`/`imx378`, `imx500`, `imx519`, `imx708`)
> - STARVIS 2 V4L2 drivers [`will127534/imx585-v4l2-driver`](https://github.com/will127534/imx585-v4l2-driver) & [`will127534/imx678-v4l2-driver`](https://github.com/will127534/imx678-v4l2-driver)
> - Motorola MediaTek GPL camera modules [`MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam`](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam) (Android 14 / 16 / 17 branches: `imx214`, `imx258`, `imx334`/`sub`, `imx350`, `imx398`, `imx481`, `imx499`, `imx519`, `imx576`, `imx586`, `imx598`/`lite`, `imx709`, `imx758`/`lite`, `imx766`/`dual`, `imx866`, `imx882` [LYT-600], `imx896` [LYT-700C], `imx917`, `imx966`, `imx989`/`lite`, including official Sony register setting workbooks for `IMX882` & `IMX917`)
>
> Machine-readable JSON summary: [sony_register_summary.json](sony_register_summary.json) · Flagship 1-inch reference: [IMX989](../IMX989/README.md) · LYTIA UHCG reference: [LYT-818 (IMX06C)](../LYT-818/README.md)

---

## 1. Two Completely Distinct Sony Silicon Register Families

Never assume all `IMX*` sensors share the same register map. The 38 verified stems split cleanly into **two incompatible register architectures**, and neither family is 100% uniform internally:

| Family | Endianness (Multi-Byte) | Stream / Standby | Core Timing / Shutter | Covered Verified Stems (38 total) |
|---|---|---|---|---|
| **Family A — Mobile SMIA / MIPI-CCS Descendant** | **Big-endian** (base = high byte, `base+1` = low byte) | `0x0100` (`MODE_SELECT`) | `0x0202` CIT, `0x0204` AG, `0x0340` FLL, `0x0342` LLP (*major exception: `IMX219` Bank A*) | **29 stems**: `IMX111`, `208`, `214`, `219`, `258`, `319`, `350`, `355`, `398`, `412` (`577`), `471`, `477` (`378`), `481`, `499`, `500`, `519`, `576`, `586`, `598`, `708`, `709`, `758`, `766`, `866`, `882` (LYT-600), `896` (LYT-700C), `917`, `966`, `989` |
| **Family B — Industrial / STARVIS / STARVIS 2 Native** | **Little-endian** (base = low byte) | `0x3000` (`STANDBY`) | `0x30xx` native (`VMAX`/`HMAX`/`SHR`/`SHS1`/`GAIN`, **drifts per chip!**) | **9 stems**: `IMX274`, `283`, `290` (`327`/`462`), `296`, `334`, `335`, `415`, `585`, `678` |

> **Boundary Warning**: Do **not** treat `0x0FFF` as the boundary between MIPI CCS standard and Sony private registers — `ccs-regs.h` defines standard capability registers at `0x1000+`. Conversely, `0x0100` can appear as a *data operand* in Family B drivers (e.g., `IMX334` writes value `0x0100` to `IMX334_REG_SYS_MODE`), NOT as a stream address.

---

## 2. Family A — Mobile SMIA / MIPI-CCS Core Controls & Exceptions

### 2.1 Universal Core Registers (Big-Endian)

| Function | Standard Address(es) | Verified Scope & Notable Exceptions |
|---|---|---|
| **Frame Counter** | `0x0005` (8-bit) | Verified on `IMX989`, `989lite`, `966`, `896`, `917`, `882`, `866`, `766`, `758`, `598`. (`IMX709` leaves `PARAM_UNDEFINED`.) |
| **Mode Select (Stream)** | `0x0100` (`0x01`=stream, `0x00`=standby) | Universal across Family A (including `IMX219`). |
| **Image Orientation (Flip/Mirror)** | `0x0101` | Standard across Family A. **Exception**: `IMX219` uses **`0x0172`**. |
| **Group Parameter Hold** | `0x0104` (`0x01`=hold, `0x00`=release) | Standard across Family A (`IMX989`, `IMX111`, CCS). |
| **CSI Signaling / Data Format / Lanes** | `0x0111`, `0x0112–0x0113`, `0x0114` | CCS: `0x0111=0x02` (D-PHY) / `0x03` (C-PHY); `0x0112/13` = 16-bit format (e.g. `0x0A0A` RAW10, `0x0C0C` RAW12, `0x0E0E` RAW14); `0x0114` = lane/trio count minus 1 (`0x02`=3-trio C-PHY, `0x03`=4-lane D-PHY). |
| **Temperature Sensor** | `0x0138` (enable), `0x013A` (read) | Verified active on `IMX989`, `989lite`, `966`, `866`, `766`, `758`, `709`, `598`. Commented out / inactive in Motorola `IMX882`, `896`, `917` contexts. |
| **Coarse Integration Time (CIT / Shutter)** | `0x0202–0x0203` (16-bit) | Standard across Family A. **Exception**: `IMX219` Bank A uses **`0x015A`** (16-bit). |
| **Analog Gain (Global)** | `0x0204–0x0205` (16-bit) | Standard across Family A. **Exceptions**: `IMX111` writes 8-bit **`0x0205`**; `IMX219` uses 8-bit **`0x0157`**. |
| **Digital Gain (Global / 4-ch)** | `0x020E–0x020F` (Gr), `0x0210`, `0x0212`, `0x0214` | Standard across Family A (`0x0100` = 1.0x). **Exception**: `IMX219` uses 16-bit **`0x0158`**. |
| **Frame Length Lines (FLL / VTS)** | `0x0340–0x0341` (16-bit) | Standard across Family A. **Exception**: `IMX219` uses **`0x0160`**. |
| **Line Length Pixel Clock (LLP / HTS)** | `0x0342–0x0343` (16-bit) | Standard across Family A. **Exception**: `IMX219` uses **`0x0162`**. |
| **Sensor ROI & Output Size** | `0x0344/46/48/4A` (X_STA, Y_STA, X_END, Y_END), `0x034C/4E` (X_OUT, Y_OUT) | **Exception**: `IMX219` orders **X_STA, X_END, Y_STA, Y_END** at `0x0164/66/68/6A` and output size at `0x016C/6E`. |
| **Auto Frame Length Extend** | `0x0350` (bit 0) | Active on `IMX989`, `966`, `866`, `766`, `758`; disabled (`0`) in Motorola `IMX896`/`917`/`882` driver contexts. |
| **Digital Crop Window** | `0x0408/0A/0C/0E` (X_OFF, Y_OFF, W, H, 16-bit each) | Standard across mobile Family A (`IMX214` through `IMX989`). |
| **Binning Control** | `0x0900` (mode), `0x0901` (type), `0x0902` (weighting) | E.g. `01/22/08` or `01/22/00` for 2×2 binned, `00/11/0A` or `00/11/00` for full / crop. **Exception**: `IMX219` uses `0x0174/0x0175`. |
| **Single Defect Correction** | `0x0B06` | CCS standard, actively written by mainline `IMX576`. |
| **Seamless / Fast Mode Switch** | `0x3010` (`0x02` enter → `0x00` clear after frame advance) | Executable seamless callback verified across all six flagship drivers: `IMX989`, `966`, `896`, `882`, `766`, `758`. (`IMX989`/`966` also write `0x3248=0x04` on LBMF entry/exit.) |

### 2.2 Generation Drift: Analog Gain Law & Long-Exposure Shift (`CIT_LSHIFT`)

Sony mobile analog gain follows the inverse law $\text{code} = K - \lfloor K \cdot B / g \rfloor$ (where $B = \text{BASEGAIN} = 1024$ in MTK drivers), **but both $K$ and the long-exposure `CIT_LSHIFT` register drift across silicon generations**:

| Sensor | Global AG Range | Gain Constant $K$ | Extra Quantization | `CIT_LSHIFT` Register |
|---|---|---|---|---|
| `IMX258` (Motorola Aito) | 1×–16× | 512 / chip-specific | — | `0x3002` |
| `IMX350` | 1×–16× | Lookup table | — | `0x3028` (3-bit RMW) |
| `IMX477` / `IMX519` / `IMX708` (RPi) | chip-specific | 1024 | — | `0x3100` |
| `IMX500` (RPi AI) | chip-specific | 1024 | — | `0x3100` (`CIT_SHIFT`), `0x3210` (`LONG_EXP_SHIFT`) |
| `IMX586` / `IMX758` | 1×–64× (`586`), 1×–32× (`758`) | **`1024`** | — | **`0x3100`** |
| `IMX598` | 1×–64× | **`1024`** | Rounded: `1024 - (1024*B + (g>>1))/g` | `0x3100` |
| `IMX766` / `766dual` | 1×–64× | **`16384`** | — | **`0x3128`** |
| `IMX866` | 1×–64× | **`16384`** | — | **`0x3150`** |
| `IMX989` / `IMX989lite` | 1×–64× | **`16384`** | — | **`0x3150`** |
| `IMX966` | 1×–64× | **`16384`** | — | **`0x3160`** |
| `IMX896` (LYT-700C) | 1×–64× | **`16384`** | **`(code + 2) / 4 * 4`** | **`0x3160`** |
| `IMX882` (LYT-600) | 1.4287×–64× | **`16384`** | **`(code + 2) / 4 * 4`** | **`0x3160`** |
| `IMX917` | 1×–64× | **`16384`** | **`(code + 2) / 4 * 4`** | **`0x3160`** |
| `LYT-818` (`IMX06C`, vivo X200U) | **1.4287×–256×** (Binning) / 1×–64× (1×1) | **`16384`** ($\lfloor 16384 - 16384/g \rfloor$, max `0x3FC0`) | 1 LSB (no 4-step rounding in `.so`) | **`0x3160`** (`CIT`) / **`0x3161`** (`FLL`) |

> **Audit Note on `0x7FFF` & `0xFFFF`**: On `IMX258`, `0x7FFF` is BOTH `.max_frame_length = 0x7fff` AND a genuine register write (`0x7FFF = 0x03`, independently verified in both Linux mainline `imx258.c` and MTK `imx258mipiraw_Sensor.c`). By contrast, `0xFFFF` in `IMX208`/`IMX290`/`IMX355`/`IMX586` is a software limit constant (`VTS_MAX`/`HMAX_MAX`/EEPROM offset cap), NOT a register address.

---

## 3. Stagger HDR, LBMF, DCG, DAG-HDR & 4-Cell Remosaic (Mobile Flagships)

### 3.1 Multi-Exposure Stagger & LBMF LUT Banks (`IMX989` / `IMX989lite` / `IMX966` / `LYT-808` / `LYT-900`)

All three `IMX989`/`989lite`/`966` flagship drivers share the exact same **Stagger** and **LBMF (`Less Blanking Multi Frame` — Sony register headers call it `EAE-Bracketing`, stride `0x30`)** control layout (each address is the high byte of a 16-bit big-endian pair). **Warning on LYTIA LBMF stride drift**: newer `LYT-808` (`OP13`) places Bank A/B at **`0x0E20 / 0x0E60` (stride `0x40`)**, and `LYT-900` (`Mi15U`) places Bank A/B at **`0x0E20 / 0x0E80` (stride `0x60`)** — see [Cross-Vendor HDR & Readout Rosetta Stone](../../HDR_READOUT_CROSS_VENDOR_ROSETTA.md)!

| Parameter | Stagger Slots `0 / 1 / 2` (2-exp uses `0, 2`) | LBMF LUT Banks `A / B / C` (stride `0x30`) |
|---|---|---|
| **Coarse Integration (CIT)** | `0x0202` / `0x3162` / `0x0224` | `0x0E10` / `0x0E40` / `0x0E70` |
| **Analog Gain** | `0x0204` / `0x3164` / `0x0216` | `0x0E12` / `0x0E42` / `0x0E72` |
| **Digital Gain** | `0x020E` / `0x3166` / `0x0218` | `0x0E14` / `0x0E44` / `0x0E74` |
| **Frame Length (FLL)** | `0x0340` | **`0x0E18` / `0x0E48` / `0x0E78`** |

- Earlier `IMX766` / `IMX866` use slot 1 at **`0x313A / 0x313C / 0x313E`** instead of `0x3162 / 0x3164 / 0x3166`.
- Raspberry Pi `IMX708` HDR (`0x0220=0x01`, `0x0222=0x04`) uses middle exposure/gain at **`0x3116 / 0x3118`**.

### 3.2 HDR / DCG / DAG Mode Switches (Model-Specific — Never Blind-Copy!)

| Sensor(s) | HDR / DCG Mechanism | Verified Registers & Values |
|---|---|---|
| **`IMX989` / `IMX966`** | **DOL Stagger (2-exp / 3-exp)** | `0x3180/0x3181 = 0x01/0x00` (2-exp) or `0x01/0x01` (3-exp) |
| **`IMX989` / `IMX966`** | **Composed DCG 14-bit (RAW14, DT `0x2D`)** | `0x0112/13 = 0x0E/0x0E`, `0x321C = 0x02`, **`0x3170/71/72 = 0x01/0x00/0x10`** (`16x` ratio; `0x04` for `4x`), plus bracketed analog companion writes `0x7533=0x01 → 0xB804/B83C/B874 → 0x7533=0x00` |
| **`IMX989` / `IMX966`** | **Split DCG (dual RAW10)** | `0x0112/13 = 0x0A/0x0A`, `0x321C = 0x00`, `0x3170/71/72 = 0x01/0x00/0x04` |
| **`IMX866`** | **Stagger HDR (CRITICAL COLLISION WARNING!)** | Writes **`0x3170 = 0x01`** in 2-exp **`HDR_RAW_STAGGER`** modes — proves `0x3170` is NOT universally DCG across Sony models! |
| **`IMX766` / `IMX896`** | **DOL Enable / Mode** | `0x33D0` (`DOL_EN`), `0x33D1` (`DOL_MODE`) |
| **`IMX917`** | **DAG-HDR (4:1 HSG/LSG, RAW12)** | **`0x3184 = 0x01`, `0x3186 = 0x04`, `0x320B = 0x01`** (verified directly from Sony's `IMX917` register workbook; driver writes identical gain code to `0x0204/05` and `0x0216/17`) |

### 3.3 4-Cell / On-Chip Remosaic Switches (Matched-Geometry Verified Pairs)

| Sensor(s) | Geometry | Binning (`0x0900/01/02`) | Remosaic (HW Bayer) vs Native 4-Cell RAW |
|---|---|---|---|
| **`IMX989` / `IMX966`** | `4096×3072` center crop (`custom10` vs `custom11`) | `00/11/0A` | **`0x3205/0x3206`**: `01/01` (HW Bayer) → `00/00` (`RAW_4CELL_R`) |
| **`IMX758`** | `4096×3072` crop & `8192×6144` full | `00/11/00` | **`0x32D5`**: `01` (`RAW_4CELL_HW_BAYER_B`) → `00` (`RAW_4CELL_B`) |

### 3.4 Low-Noise Dual/Quad Readout (`LN2` / `LN4` — Correlated Multiple Sampling, CMS)

#### 3.4.1 Silicon Circuit Principle (How LN2 / LN4 Works Under the Hood)

Unlike multi-frame stacking, **LN2 / LN4 is a single-exposure, on-chip Correlated Multiple Sampling (CMS) readout mode** executed inside the pixel's floating diffusion (FD) node and the column single-slope ADC:

1. **Single exposure, zero motion ghosting**: The photodiode integrates light **once**; no multi-frame alignment is needed.
2. **Multiple Reset samples ($R_1, R_2, \dots, R_N$)**: Before transferring charge from the photodiode, the FD node is reset and the column single-slope ADC runs **2 consecutive ramp conversions** (LN2) or **4 conversions** (LN4) on the same reset voltage.
3. **Charge transfer + multiple Signal samples ($S_1, S_2, \dots, S_N$)**: The transfer gate (TX) transfers the photoelectrons onto FD and closes; keeping that exact charge packet undisturbed on FD, the column ADC runs **2 (or 4) consecutive conversions** on the signal voltage.
4. **On-chip differential averaging**:
   $$V_{\text{out}} = \frac{1}{N} \sum_{k=1}^{N} \left(S_k - R_k\right)$$
   *(Ordinary CDS corresponds to $N=1$; LN2 uses $N=2$; LN4 uses $N=4$.)*

- **Why read noise drops by $1/\sqrt{N}$**: The signal charge on FD is identical across all $N$ samples (amplitude stays $1\times$), whereas pixel source-follower (SF) thermal/$1/f$ noise, column amplifier noise, and ADC comparator noise are uncorrelated across samples. Averaging $N$ independent readings reduces random read-noise standard deviation by $1/\sqrt{N}$:
  - **LN2 ($N=2$)**: read noise drops to $1/\sqrt{2} \approx 70.7\%$ (**$-3\text{ dB}$**, roughly **$+0.5\text{ EV}$** shadow DR gain).
  - **LN4 ($N=4$)**: read noise drops to $1/\sqrt{4} = 50\%$ (**$-6\text{ dB}$**, roughly **$+1.0\text{ EV}$** shadow DR gain).
- **Why benefit peaks at high ISO / low light**: Photon shot noise is baked into the single exposure and does **not** decrease with CMS; LN2/LN4 therefore delivers its biggest gain in dark / high-ISO shadow regions where read noise dominates.
- **Why `LLP` always widens by ~1.4×–1.65× (not exact 2.0×)**: Each row must accommodate extra ADC ramp cycles for the repeated reset and signal conversions. Because fixed per-row overheads (reset pulse, charge transfer, horizontal blanking, MIPI packetization) do not double, total line length `LLP` increases by ~1.4×–1.65× rather than strictly 2.0× — trading slightly slower rolling-shutter readout and slightly higher power for cleaner shadows.

| Mechanism | Silicon Action | Primary Benefit | Trade-Off |
|---|---|---|---|
| **LN2 / LN4 (CMS)** | Single exposure + 2×/4× column ADC reads at the same conversion gain, averaged on chip | Cuts dark read noise (`-3 dB` / `-6 dB`, `+0.5` / `+1.0 EV`), zero ghosting | ~1.4×–1.65× longer `LLP`, slightly slower readout & higher power |
| **DCG (Dual Conversion Gain)** | Single exposure + switches FD capacitance to read both HCG & LCG paths | Expands full-scene dynamic range (`+2–3 EV`, highlights + shadows), zero ghosting | Needs dual-stream or 12/14-bit composed readout; bounded by HCG/LCG ratio cap |
| **MFNR (Multi-Frame Stacking)** | Multiple sequential exposures aligned & merged in ISP/AP | Reduces both read noise and photon shot noise | Motion blur / alignment ghosting on moving subjects; high compute cost |

#### 3.4.2 Verified Cross-Generation LN2 / LN4 Registers

| Generation / Sensor Family | LN2 / LN4 Control Register | Verified OEM Binary Evidence |
|---|---|---|
| **Sony LYTIA (`LYT-900`, `LYT-818`, `LYT-808`, `LYT-600/IMX882`)** | **`0x3144`** (`0x00`=OFF, **`0x01`=LN2 ON**) | - **vivo X200 Ultra** (`PD2454.json` `主摄LN2` / `广角LN2` `PHOTOLN2`, `Cap 50`): `LYT-818` Main **`M06`** (`0x3144=01`, `LLP 7557→10754`, `8.3→11.8 ms`, `0x39AC: 01→00`) & UW **`M17`** (`0x3144=01`, `LLP 10640`).<br>- **Xiaomi 15 Ultra** (`LYT-900`, `Cap 34`): **4 active LN2 modes** `M20` (`4096×2560@30`), `M29` (**`4096×2560@60`**), `M38` (`4096×3072@30`), `M40` (`4096×2304@30`) — all write **`0x3144=01`** with `LLP 9664→15872` (`8.5→13.9 ms`).<br>- **OnePlus 13** (ColorOS 16 `C.92`): `LYT-808` (43/43 modes) & `LYT-600` (24/24 modes) both explicitly contain `0x3144` in every mode table, but stock firmware sets **`0x3144=0x00`** across all modes (zero active stock LN2; `LYT-808 M39/M41` is plain 12-bit linear `0x3239=01` with unchanged `LLP=9696`; `LYT-600 M01` `LLP=7500` vs `M13` `4616` is full-density `4096×768` PDAF vs subsampled PDAF, NOT LN2). |
| **Pre-LYTIA (`IMX989`, `IMX920`)** | **`0x31A4`** (`0x00`=OFF, **`0x01`=LN2**, **`0x02`=LN4**) | - **Xiaomi 13 Ultra** `IMX989` mod package: `0x31A4=01` (LN2, `LLP 0x2BA0→0x4B40`) / `0x31A4=02` (LN4, `LLP →0x8AA0`) + 12-bit output.<br>- **iQOO Neo9 Pro** `IMX920`: `0x31A4` present across all 28 modes, stock value `0x00`. |

---

## 4. CSI PHY & Dual/Single PLL Topology (Mobile Flagships)

CCS defines `0x0310` bit 0 as PLL mode (`0`=Single PLL, `1`=Dual PLL — verified in `IMX214`/`IMX355` Single PLL vs `IMX471`/`IMX576` Dual PLL and Sony `IMX882`/`IMX917` Dual PLL workbooks). Notice `IMX219` drifts (`0x0304/05` pre-div, `0x0306` VT mult, `0x030C` OP mult).

| Sensor | PHY | `0x0111` / `0x0114` | Preview VT (`0301 0303 0305 0306/07`) | Preview OP (`030B 030D 030E/0F`) |
|---|---|---|---|---|
| `IMX989` | C-PHY 3-trio | `03 / 02` | `08 02 03 013E` | `01 04 02E7` |
| `IMX966` | C-PHY 3-trio | `03 / 02` | `08 02 04 016E` | `01 04 014E` |
| `IMX917` | C-PHY 3-trio | `03 / 02` | `06 02 03 00FF` | `01 03 012C` |
| `IMX896` (LYT-700C) | C-PHY 3-trio | `03 / 02` | `06 02 04 0154` | `01 03 012C` |
| `IMX882` (LYT-600) | D-PHY 4-lane | `02 / 03` | `05 02 04 016E` (2196 MHz) | `01 06 01F4` (2000 MHz) |
| `IMX866` | C-PHY 3-trio | `03 / 02` | `— 02 03 00B4` | `01 02 0177` |
| `IMX766` | C-PHY 3-trio | `03 / 02` | `05 04 04 0136` | `02 03 011F` |
| `IMX758` | D-PHY 4-lane | `02 / 03` | `05 02 04 016E` | `01 06 0271` |

C-PHY manual timing (`IMX989` 3567 Msps/trio example): `0x0808=0x02` (manual PHY), `0x084E/4F=0x001F` (`T3_PREPARE`), `0x0850/51=0x0019` (`T3_LPX`).

---

## 5. Family B — STARVIS / STARVIS 2 Industrial Native Register Map (Little-Endian)

All multi-byte registers below are **little-endian** (low byte at base address). Notice how **`0x3028` means HMAX on `IMX415` but VMAX on `IMX585`/`IMX678`!**

| Sensor | Standby / Hold | VMAX | HMAX | Shutter | Gain / HCG |
|---|---|---|---|---|---|
| `IMX274` | `0x3000` / — | `0x30F8` (24b) | `0x30F6` (16b) | SHR `0x300C` (16b) | AG `0x300A` (16b), DG `0x3012` (8b) |
| `IMX283` | `0x3000` / — | `0x3038` (24b) | `0x3036` (16b) | SHR `0x303B` (16b) | AG `0x3042` (16b), DG `0x3044` (8b) |
| `IMX290` (`327`/`462`) | `0x3000` / `0x3001` | `0x3018` (24b) | `0x301C` (16b) | SHS1 `0x3020` (24b) | `0x3014` (8b) |
| `IMX296` | `0x3000` / **`0x3008`** | `0x3010` (24b) | `0x3014` (16b) | SHS1 `0x308D` (24b) | `0x3204` (16b) |
| `IMX334` | `0x3000` / `0x3001` | `0x3030` (24b) | `0x3034` (16b) | `0x3058` (24b; 3-exp `3058/5C/60`, RHS `3068/6C`) | `0x30E8` (16b; 3-exp `30E8/EA/EC`) |
| `IMX335` | `0x3000` / `0x3001` | `0x3030` (24b) | `0x3034` (16b) | `0x3058` (24b) | **`0x30E8` (8b)** |
| `IMX415` | `0x3000` / `0x3001` | `0x3024` (24b) | **`0x3028`** (16b) | SHR0 `0x3050` (24b) | `GAIN_PCG_0` `0x3090` (16b) |
| **`IMX585`** (STARVIS 2) | `0x3000` / — | **`0x3028`** (24b) | `0x302C` (16b) | SHR `0x3050` (24b) | AG `0x306C` (16b), **`FDG_SEL0 0x3030`** (`00`=LCG, `01`=HCG) |
| **`IMX678`** (STARVIS 2) | `0x3000` / `0x3001` | **`0x3028`** (24b) | `0x302C` (16b) | SHR `0x3050` (24b) | AG `0x3070` (16b), HCG `0x3030` (will127534) |

**`IMX585` Clear HDR (Hardware On-Chip Dual-Gain Merge)**:
- Normal HCG switch: `FDG_SEL0 0x3030 = 0x00` (LCG) / `0x01` (HCG), `BIN_MODE = 0x3019`.
- Clear HDR mode enable: `WDMODE 0x301A = 0x10`, `COMBI_EN 0x3024 = 0x02`, `EXP_GAIN 0x3081 = 0x02`, HG/LG thresholds `0x36D0 = 0x0FFF`, `0x36D4 = 0x0000`, blend `0x36E2 = 0x00`.
- Clear HDR output bit-depth: **Linear 16-bit** (`0x36EF = 0x00`, `0x3023 = 0x03`) vs **Compressed 12-bit** (`0x36EF = 0x01`, `0x3023 = 0x01`).
