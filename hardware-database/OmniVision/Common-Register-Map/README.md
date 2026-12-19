# OmniVision CMOS Image Sensor Cross-Generation Register Map (`OV*`)

> **Verification Scope**: Cross-checked directly against **45 upstream open-source / GPL OmniVision drivers** (Linux mainline, Raspberry Pi, Motorola MediaTek Android 14/16/17) **plus full 43-mode + 1,697-init-register + `.so` reverse-engineering audit of Xiaomi 17 Ultra `OV50X` (Light Fusion 1050L / `ovx10500u`)**.
>
> **Upstream Public Sources**:
> - Linux mainline [`torvalds/linux`](https://github.com/torvalds/linux) (`drivers/media/i2c/ov*.c`, `rdacm20.c`/`rdacm21.c`)
> - Raspberry Pi kernel [`raspberrypi/linux`](https://github.com/raspberrypi/linux) (`ov64a40.c`)
> - Motorola MediaTek GPL camera modules [`MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam`](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam) (`ov64b`, `ov48b`, `mot_aito_ov32b`, `mot_paris_ov32b`, `mot_nice_ov08d`)
> - Xiaomi 17 Ultra `OV50X` LOFIC+DCG open-source project [`y-g-jiang/Xiaomi17Ultra-lofic-DCG-HDR-Video-8e5-OV50X-drive`](https://github.com/y-g-jiang/Xiaomi17Ultra-lofic-DCG-HDR-Video-8e5-OV50X-drive)
>
> Machine-readable JSON summary: [omnivision_register_summary.json](omnivision_register_summary.json) · Flagship LOFIC+DCG deep dive: [OV50X (Light Fusion 1050L)](../OV50X/README.md) · Automotive on-chip HDR/PWL combine: [Automotive OX/OS HDR-PWL](../Automotive-OX-HDR-PWL/README.md)

---

## 1. OmniVision SCCB Addressing Families

Register address width, register value width, and I²C slave address notation are independent across OmniVision chips. Never assume every `OV*` sensor uses 16-bit SCCB addressing:

| Addressing Architecture | Verified Sensors in Corpus | Key Quirk / Behavior |
|---|---|---|
| **Legacy 8-bit SCCB** | `OV7640`, `OV7670`, `OV772x`, `OV7740`, `OV9640`, `OV9650` | Single-byte register offsets (`0x00–0xFF`); e.g. `OV7670` splits gain bits across `0x00` and `0x03`. |
| **8-bit with `0xFF` Bank Select** | `OV2640` | `0xFF=0x00` selects DSP bank; `0xFF=0x01` selects sensor bank. |
| **8-bit with `0xFD` Page Select** | `OV02A10`, `OV02E10`, `OV05C10`, `OV08D10` (+ Moto Nice `OV08D`), `OV2735` | Write page index to `0xFD`, then 8-bit offset; commit frame updates via Page 1 `0x01=0x01`. **Gotcha**: Moto Nice `OV08D` declares `I2C_DT_ADDR_16_DATA_8` in its static context, but its active wire helpers send 8-bit offsets + `0xFD` page switching! |
| **Modern 16-bit SCCB (`0x0100–0x5FFF+`)** | **27 mainline drivers** (`OV01A10`, `02C10`, `08X40`, `13858`, `13B10`, `2659`, `2680`, `2685`, `2732`, `2740`, `4689`, `5640`, `5645`, `5647`, `5648`, `5670`, `5675`, `5693`, `5695`, `6211`, `64A40`, `7251`, `8856`, `8858`, `8865`, `9282`, `9734`) + **`OV32B`, `OV48B`, `OV64B`, `OV50X`** | Standard modern OmniVision architecture. Flagship `OV50X` also writes extended pages `0x61xx–0x63xx`, `0xDxxx`, `0xExxx`, `0xFxxx`. |

---

## 2. Modern 16-Bit OmniVision Register Page Map (`0x0100–0x5FFF+`)

| Page | Verified Functional Domain | Concrete Examples & Exceptions |
|---|---|---|
| `0x01xx` | Stream control & soft reset | `0x0100` stream (`0x01`=on, `0x00`=standby), `0x0103=0x01` software reset (`OV2680`, `OV13B10`, `OV64A40`, `OV50X`). **Exception**: `OV5640` uses `0x3008` for system control. |
| `0x03xx` | Modern PLL dividers & multipliers | `OV64A40` (`0x0301–0x032E`), `OV08X40` (`0x0300`), `OV50X` (`0x0301/0304/0305/...`). Older `OV5640` puts PLL at `0x3034–0x3037` & `0x3108`. |
| `0x30xx` | System Control & Chip ID | `0x300A / 0x300B / 0x300C` Chip ID (`OV64A40=0x566441`, `OV13B10=0x560D42`, `OV08X40=0x560858`, `OV50X=0x565058` / probe `0x300B=0x5058`). **Exception**: automotive `OV10635` uses `0x300A=0xA635` and `0x300C` for SCCB ID control. |
| `0x32xx` | Group Hold / Parameter Latch | `0x3200–0x3203` group addresses, **`0x3208` group access** (`0x00` start → `0x10` end → `0xA0` launch on `OV48B`/`OV64B`/`OV50X`). `OV50X` also uses `0x3209–0x320E` & `0x3288`. |
| `0x35xx` | AEC / AGC Exposure & Gain Banks | Primary Long: `0x3500–02` exposure, `0x3508–09` AG, `0x350A–0C` DG. Multi-exposure banks on `OV64B`/`OV50X`: **`0x3540/48/4A`** & **`0x3580/88/8A`**. **Exception**: `OV01A10` uses `0x3510/13/16` for color digital gains; `OV5640` puts AG at `0x350A/B`. |
| `0x36xx–0x37xx` | Analog / Sensor / ADC Timing | `OV5648` (`0x3600`/`0x3700` analog bases), `OV2680` (`0x370A`), `OV8856` (`0x376B` flip); `OV50X` mode-switches `0x36A5/AF/B0` and `0x37E4` across binning/DCG/LOFIC modes. |
| `0x38xx` | Timing, Windowing, HTS & VTS | `0x3800–07` ROI start/end, `0x3808/0A` output W/H, **`0x380C/0D` HTS**, **`0x380E/0F` VTS**, **`0x3840` VTS high byte [23:16]** (`OV64A40`, `OV48B`, `OV64B`, `OV50X`). `OV50X` adds an alternate 24-bit FLL bank at **`0x38A8–0x38AA`** (modes M9/M10/M20/M21). |
| `0x3Axx–0x3Fxx` | AEC / Strobe / OTP / PSRAM | `OV5648` (`0x3A00` AEC, `0x3B00/01` FREX, `0x3D00/80/81` OTP, `0x3F01/0F` PSRAM); `OV50X` uses `0x3B51–54`, `0x3E81`, `0x3F1F` across HDR/LOFIC modes. |
| `0x40xx` | Black Level Calibration (BLC) | `OV5648` (`0x4000` BLC ctrl, `0x4004` BLC line count). |
| `0x48xx` | MIPI CSI-2 (D-PHY / C-PHY) | `OV5640` (`0x4800` MIPI ctrl, `0x4837` PCLK period); `OV50X` switches `0x4808/480E/4813` across RAW10/RAW14/LOFIC and dynamically writes `0x4836` in `FillSensorModeSwitchSettings`. |
| `0x50xx–0x5Dxx` | On-Chip ISP / Remosaic / AWB | `0x5000` ISP control (`OV08X40`; **`OV50X` M0 bit 7 `0xDF→0x5F` disables on-chip remosaic** for native 50MP Quad Bayer); `OV13858` color gains at `0x5100/02/04`; `OV50X` 4-channel AWB gains (B, G, G, R ×1024) at **`0x5D60–0x5D67`**. |

---

## 3. Cross-Generation Exposure, Analog Gain & Digital Gain Packing

Let `E`, `A`, and `D` be integer exposure, analog gain, and digital gain entering the driver control path (wire bytes listed in ascending register-address order):

| Sensor | Exposure (`0x3500–02` unless noted) | Analog Gain (`0x3508–09` unless noted) | Digital Gain (`0x350A–0C` unless noted) |
|---|---|---|---|
| **`OV5640`** | `E << 4` (1/16-line fractional format; low nibble of `0x3502` cleared for integer lines) | **`0x350A/B`** 10-bit (`16 = 1×`) | — |
| **`OV13858`** | `E << 4` (24-bit) | `A` unchanged (`0x0080` default) | `0x5100/02/04` color gains (`1024 = 1×`) |
| **`OV13B10`** | Direct `E` (24-bit, no shift) | `A << 1` (ctrl `128` → wire **`0x0100` = 1×**) | `1024 = 1×` → `01 00 00` (`(D>>10)&0x03, (D>>2)&0xFF, (D&3)<<6`) |
| **`OV64A40`** | Direct `E` (24-bit) | `A << 1` (ctrl `0x80..0x7FF` → wire `0x0100..0x0FFE`) | — (omitted in Linux V4L2 switch) |
| **`OV08X40`** | `(E << mode.exposure_shift) - mode.exposure_margin` (`2E-8`, `E-2`, `E-8`); short exp at `0x3540` | `A << 1` (ctrl `0x80` → wire **`0x0100` = 1×**) | `1024 = 1×` → `01 00 00` (`(D>>10)&0x1F, (D>>2)&0xFF, (D&3)<<6` — note `0x350C[7:6]`) |
| **`OV48B` / `OV64B` / `OV32B`** | Direct `E` (24-bit); VTS at `0x3840/380E/380F`; `OV64B` stagger halves shutter | `gain * 256 / 1024` → wire **`0x0100` = 1×** (max `15.5×` on 48B/64B, `15.9375×` on 32B) | Initialized at `0x350A–0C` on 48B/64B (runtime setter omitted in MTK ctx) |
| **`OV50X`** (`ovx10500u`) | Direct `E` (24-bit) across `0x3500`, `0x3540`, `0x3580` | **`256 = 1×`** (`0x0100` = 1×, ceiling `0x3FC0 = 63.75×` Long / `0x0FF0 = 15.9375×` Short) | **`1024 = 1×`** → `01 00 00` across `0x350A`, `0x354A`, `0x358A` (`(D>>10)&0x1F, (D>>2)&0xFF, (D&3)<<6`) |
| **`OV08D10`** (Page `0xFD`) | Page 1 `02/03/04`, commit `01=01` (Moto Nice doubles even-rounded shutter) | Page 1 `24` (`0x10 = 1×`, `0xF8 = 15.5×`) | Mainline: Page 1 `21/22` (`D>>1`, `1024 → 02 00`) |

---

## 4. Multi-Exposure HDR Banks & Group Hold Protocol

- **Triple Exposure/Gain Banks (`OV64B` & `OV50X`)**:
  - **Long**: `0x3500–02` (Expo), `0x3508–09` (AG), `0x350A–0C` (DG)
  - **Short**: `0x3540–42` (Expo), `0x3548–49` (AG), `0x354A–4C` (DG) *(also verified as `OV08X40` short exposure base `0x3540`)*
  - **Middle**: `0x3580–82` (Expo), `0x3588–89` (AG), `0x358A–8C` (DG)
  - *(Note: On `OV64B`, driver slot order is Long `3500`, Middle `3580`, Short `3540`; 2-exp stagger uses slots `0` and `2`.)*
- **Ordinary Group-0 Hold (`OV48B`, `OV64B`, `OV50X`)**:
  - Hold On: `0x3208 = 0x00`
  - Hold Off + Launch: `0x3208 = 0x10`, `0x3208 = 0xA0`
  - *(Note: `OV50X` also uses multi-group sequences `0x3208 = 0x11 / 0x02 / 0x12`, `0x3209–0x320E`, and `0x3288 = 0xE0 / 0xE1` in alternate dual-frame modes M9/M10/M20/M21.)*

---

## 5. `OV48C` (`0x4843`, Xiaomi 10 Ultra) DCG12 vs On-Chip Staggered HDR12/14

Verified from Xiaomi 10 Ultra (`cas`, SM8250 `Chromatix v2.0.0`) `.bin` diffs and ARM32 `com.qti.sensor.ov48c_cas.so` disassembly ([Xiaomi 10 Ultra Atlas](../../../offline-mode-atlases/Xiaomi-10-Ultra/cas_传感器模式与增益分析报告.md)):

| Mode Type | `0x3823` | `0x3C00` | `0x5002` | `0x0360` | CSI Output | Driver / `.so` Proof |
|---|---:|---:|---:|---:|---|---|
| **Normal Linear (`M02/M03`)** | `0x04` | `0x00` | `0x16` | `0x01` | 1× RAW10 | `AG 1.0–62.0×` (`0x0100–0x3E00`, 4× HCG step above `4×`) |
| **Single-Exposure Dual Native ISO (`M01`, `ON_CHIP_DCG12`)** | **`0x06`** | `0x00` | **`0x96`** | `0x02` | 1× RAW12 (`0x2C`) | `0x376C=0x00`; `.so @ 0x2824` writes golden HCG/LCG ratio **`4.4×`** to `0x507A–0x507D`; HCG `1–62×` (`0x3508/09`), LCG `1–15.5×` (`0x3548/49`, `0x0F80`) |
| **2-Exp Staggered HDR (`M07`, `STAGGER2_DOL2`)** | **`0x84`** | `0x00` | `0x16` | `0x01` | 2× RAW10 (`VC0+VC1`) | Long `0x3500` + Short `0x3540`, `AG 1.0–15.5×` |
| **3-Exp Staggered HDR (`M08`, `STAGGER3_DOL3`)** | **`0xC4`** | `0x00` | `0x16` | `0x01` | 3× RAW10 (`VC2/1/0`) | `0x3828=0x03`; `.so @ 0x336C` drives `0x3500 / 0x3540 / 0x3580` (`3STG`), `AG 1.0–62.0×` |
| **On-Chip 2-Exp Staggered HDR 12/14-bit (`M09/M10`)** | **`0x84`** | **`0x0D`** | **`0x90`** | `0x02`/`0x03` | 1× RAW12 / RAW14 | **NOT single-exposure DCG!** `.so @ 0x3418/0x3464` computes dual shutters (`0x3501/02` + `0x3541/42`; `M10` fixed `16.0×` L/S ratio), `AG 1.0–15.5×` |
| **48MP / 8K24p Remosaic (`M00/M06`)** | `0x04` | `0x00` | `0x16` | `0x01` | 1× RAW10 | `0x5000=0xEF`; `.so @ 0x20AC` clamps `AG 1.0–15.5×` (`0x0F80`) |

- **Timing trap**: `OV48C` `HTS` (`0x380C/0x380D`) runs on **`SCLK = 115.2 MHz`**, whereas CamX `opPixelClk` (`889.2–1368 MHz`) is the MIPI C-PHY pixel-equivalent clock — always compute active readout time via `H / (FLL × FPS)`.
