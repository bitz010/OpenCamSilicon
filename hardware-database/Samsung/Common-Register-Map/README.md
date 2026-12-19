# Samsung ISOCELL Cross-Generation CMOS Register Atlas (`S5K*`)

## Verification Scope & Upstream Attribution

The audit covers **24 sensor drivers, 89 sensor C/H files and 7 shared C/H evidence files**. The drivers represent **18 model stems**. The vivo and Xiaomi device records bring coverage to **20 stems** across three device/sensor combinations. The historical device records cover sensor timing or image delivery as specified below. Numeric probe expectations, init-written model words, mode-table values, and on-device results each have their own evidence fields. [Machine-readable atlas](samsung_register_summary.json)

| Snapshot | Drivers | Sensor C/H files | Upstream |
|---|---:|---:|---|
| Motorola base checkout | 0 | 0 | Same Android 14 ref as the expanded snapshot. [Motorola mtkcam](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam) |
| Motorola Android 14 | 8 | 63 | `android-14-release-u3uc34.63-31-6`, `af772d38`. [Motorola mtkcam](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam/tree/af772d38c8d8ac4b2831ba8f1ce36fbb56e62b8a) |
| Motorola Android 16 extra | 0 | 0 | The local supplemental snapshot has no S5K driver or setfile. [Motorola mtkcam](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam) |
| Motorola Android 17 | 3 | 12 | `android-17-release-a171wmh.44-25`, `ce72a73c`. [Motorola mtkcam](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam/tree/ce72a73c45e37020adedaa30686930626a29e2d5) |
| Rockchip Linux `develop-6.1` | 7 | 7 | `3L6xx`, `3L8xx`, `4ECGX`, `5BAF`, `6A3`, `6AA`, `JN1`. [Rockchip kernel](https://github.com/rockchip-linux/kernel/tree/develop-6.1/drivers/media/i2c) |
| Linux mainline | 5 | 5 | `3M5`, `5BAF`, `6A3`, `JN1`, `JN5`; also the CCS header. [Linux media/I²C tree](https://github.com/torvalds/linux/tree/master/drivers/media/i2c) |
| D-Robotics supplemental source | 1 | 2 | `S5KGM1SP` utility and setfile, `e6f147c0`. [Hobot camera](https://github.com/D-Robotics/hobot-camera) |

A driver count is one C entry point per snapshot. Header counts include associated setfile fragments and gain tables. Driver variants `3M5` and `3M5SX` retain separate stems. Rockchip's filename wildcard `xx` is dropped. The parser resolved **140 flat-pair arrays and 15 struct arrays** totaling **69,807 register entries**, plus **7 data-port arrays containing 8,055 source words**. Array declarations occupy 18 files and expand to 52 inputs. File hashes, table symbols, line anchors, and bounded register samples are in the JSON. Totals count static source entries, including alternate modes and snapshot duplicates.

The device evidence comes from vivo X90 Pro `S5KGD2` and Xiaomi 17 Ultra `S5KJN5` ultrawide and `S5KHPE` telephoto. The live Xiaomi Camera2 and stock JPEG measurements have different output paths. The firmware reports establish setfile and driver behavior. [X90 timing experiments](../../../01_通用移植教程/06_高速视频与曝光时序.md) · [X90 project log](../../../02_X90_Pro_项目文档与参考资料/README_项目进度.md) · [Xiaomi live capability records](../../../devices/Xiaomi/17-Ultra/capabilities.json) · [JN5 firmware audit](../S5KJN5/lens_2_s5kjn5_50mp_ultra.report.md) · [HPE firmware audit](../S5KHPE/lens_1_s5khpe_200mp_tele.report.md)

## 1. Samsung ISOCELL Dual-Space Addressing Architecture

### Direct SMIA / MIPI CCS control space

The familiar low register offsets, principally `0x0000–0x0FFF`, sit in the direct control interface. On sensors that use `0xFCFC`, `0x4000` is the core host page seen in the HP3SP, GN8, and JN5 setfiles. A direct register key is the active page and the wire offset. `0x0340` encountered on a private page or inside an SRAM-resident table needs that context before it can be interpreted as active frame length. The low range is an atlas boundary. CCS also defines higher offsets. [MIPI CCS definitions](https://github.com/torvalds/linux/blob/master/drivers/media/i2c/ccs/ccs-regs.h)

MTK `adaptor-i2c.c:170–188` sends a 16-bit register address and 16-bit value as `addr_hi addr_lo value_hi value_lo`. `adaptor-subdrv-ctrl.c:2713–2731` reads the model ID as two **8-bit data** transactions at `0x0000` and `0x0001`. Mainline JN1 and JN5 use 8-bit stream control and 16-bit timing on the same 16-bit-address regmap. Mainline 3M5 defines stream-on as a **16-bit** `0x0100` value at `0x0100`. Older 4ECGX, 5BAF and 6AA also use 16-bit BE words for their command interfaces. Choose the access width from the wire helper and register definition. MTK's `0x20` write ID corresponds to **7-bit `0x10`**; `0x5A` becomes `0x2D` and `0xAC` becomes `0x56`. [Motorola I²C adapter](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam/blob/af772d38c8d8ac4b2831ba8f1ce36fbb56e62b8a/imgsensor/src-v4l2/adaptor-i2c.c) · [Mainline JN5 driver](https://github.com/torvalds/linux/blob/master/drivers/media/i2c/s5kjn5.c) · [Mainline 3M5 driver](https://github.com/torvalds/linux/blob/master/drivers/media/i2c/s5k3m5.c)

### AHB page select and indirect data window

| Wire address | Verified role and example |
|---|---|
| `0xFCFC` | Selects the high part of a direct AHB address. HP3SP mode tables select `0x2000`, `0x2001`, `0x2002`, `0x4000`, and `0x4001`. JN5 Xiaomi auxiliary tables also use `0x2003` and `0x2006`. |
| `0x6028` / `0x602A` | Indirect write page and offset. Mainline JN1 uses `0x2400`, 3M5 firmware upload uses `0x2000`, and GN8 TNP upload uses `0x2003`. `0x6028=0x4000` also appears in JN1 and other setfiles. Record it as a window-selector write. |
| `0x602C` / `0x602E` | Indirect read page and offset. Rockchip `s5kjn1.c:1012–1026` sets them before reading back the corresponding data-port entries. |
| `0x6F12` | Repeated byte-addressed data window. In a 16-bit word burst, each word advances the internal byte offset by **2**. MTK `adaptor_i2c_wr_p16` resends the port address for each I²C chunk and serializes each word BE. |
| `0x6214` / `0x6218` | Model-specific init companions. HP3SP and Vienna 3K1 use `0xFF7D/0x0000`; 3M5SX uses `0x7971/0x7150`. Carry the matched sequence with the setfile. |
| `0x0028` / `0x002A` / `0x002C` / `0x002E` / `0x0F12` | Older versions of the write/read selectors and command port. `s5k5baf.c` selects direct page `0xD000` and targets firmware page `0x7000`. `s5k4ecgx.c` uses the same command offsets under `0xD000`. |

For a mode diff, replay selectors and data in original order. Track the `FCFC` host page and the write and read window pointers independently. Emit each data-port word to `(write_page, write_offset)`, advance the offset, and start a fresh run at each explicit pointer write. Preserve transactions and ordering for firmware payloads, control sequences, repeated writes and register latches. If a table inherits state, recover the preceding call sequence before resolving its keys.

Mainline `s5kjn1.c`, `init_array_setting`, writes `6028=2400 → 602A=1354 → 6F12=0100 → 6F12=7017`. Its first two target words are **`(2400,1354)=0100`** and **`(2400,1356)=7017`**. GN8's `s5kgn8sensor_init` calls `uTnpArrayInit_1` and then bursts `uTnpArrayInit_2` from `(2003,0800)`. Vienna 3K1 starts its burst at `(2000,8E70)`. The 3P9SP TNP path calls `subdrv_i2c_wr_p8` on a byte view of its `u16` array. Its published count is in initializer words. [Mainline JN1 driver](https://github.com/torvalds/linux/blob/master/drivers/media/i2c/s5kjn1.c) · [Motorola sensor sources](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam/tree/af772d38c8d8ac4b2831ba8f1ce36fbb56e62b8a/imgsensor/src-v4l2/common)

The GN8 TNP upload establishes the firmware transport. Xiaomi's JN5 report traces `2003:8000`-area SRAM entries to nested preset words for CSI format and geometry. HPE uses `FCFC` page `0x2400` and preset references at `0x0EB4–0x0ECA`, plus `0x2403` payloads. Those are different layouts for accessing tuning and sequencer data. Associate QPD, remosaic, and iDCG with a matched mode or named callback before labeling individual internal words. The audited selector writes establish `0x2000`, `0x2400`, and `0x4000` examples. They provide no `0x2600` assignment for these features. [JN5 preset reconstruction](../S5KJN5/lens_2_s5kjn5_50mp_ultra.report.md) · [HPE page and preset reconstruction](../S5KHPE/lens_1_s5khpe_200mp_tele.report.md)

## 2. Cross-Generation Core Register Map

| Offset | Function | Corpus anchor |
|---|---|---|
| `0x0000` / `0x0002` | 16-bit model ID and CCS major revision byte | Mainline JN1/JN5 probe a word at `0x0000`. CCS defines `0x0002`; atlas revision values require sensor-specific read evidence. Init code can write version and model words in sequence at `0x0000`. |
| `0x0100` / `0x0101` / `0x0104` | Stream, orientation, group hold | JN1 stream and orientation are byte controls. HP3SP `set_group_hold` and GN8 use `0x0104`; follow each helper's width and hold/release ordering. |
| `0x0112` / `0x0114` / `0x0136` | CSI format, lanes, external clock | `0x0A0A` is the JN5 RAW10 format. JN1 programs a packed `0x0114` word. CCS lane mode refers to the byte field, with `0x03` selecting four lanes. JN5 uses a 16-bit EXTCLK code; `0x1800` encodes 24 MHz. |
| `0x0202` / `0x0204` | Coarse integration time in lines and global analogue gain | HP3SP's control context uses these as word bases. `0x0020` is unity in the common linear analogue-gain encoding. |
| `0x020E` / `0x0210` / `0x0212` / `0x0214` | Digital gain base and SMIA colour-plane anchors | JN5 actively writes `0x020E` and defines `0x0100` as unity. The usual SMIA plane order is Gr/R/B/Gb. Check which fields are exposed or repurposed by the sensor. |
| `0x0300–0x0312` | VT and OP PLL family | JN5 declares VT pre-divider/multiplier/post-scaler `0304/0306/030C` and OP `030E/0310/0312`. Standard CCS assigns a different role to `0x0310`. |
| `0x0340` / `0x0342` | FLL (VTS) and LLP (HTS) | HP3SP preview `1152/3AA0` is 4434 lines and 15008 clocks. Keep software timing units aligned with the actual mode. |
| `0x0344` / `0x0346` / `0x0348` / `0x034A` | Sensor x/y start and x/y end | JN5 names all four directly; a later digital crop can change the output geometry. |
| `0x034C` / `0x034E` | Output width and height | HP3SP custom7 uses `3FC0/2FD0`, yielding 16320×12240. |
| `0x0702` / `0x0704` | CIT / FLL left-shift pair where enabled | GN8, JD1 and 3K1 drive them together. HP3SP static mode tables clear both. |
| `0x0900` / `0x0901` | CCS binning enable/type and Samsung packed variant | HP3SP `0900=3244` in 4×4 preview, `2222` in 2×2 capture, `0011` in full readout. Verify against window, output, and sampling steps. |
| `0x0B30` | Mode preset selection on JN5 | Xiaomi M00 writes `0340=1F40 → 0B30=0100`. The long-table path uses `0B30=01FF`. |

### Chip identity and generation-specific examples

| Model | `0x0000` identity evidence | Verified mode or exception |
|---|---|---|
| `S5KHP3SP` | `0x1B73` init-written; probe symbol `S5KHP3SP_SENSOR_ID` | 4080×3060 preview, 8160×6120 capture, 16320×12240 custom7. `s5khp3spmipiraw_Sensor.c:231–785,962–963`. |
| `S5KHPE` | Xiaomi reports identify the module; numeric ID read unrecorded | Stock 16320×12288 JPEG, with 8160×6144 third-party RAW10. [HPE live and firmware evidence](../S5KHPE/README.md) |
| `S5KGN8` | Probe symbol `MOT_AITO_S5KGN8_SENSOR_ID` | OV/QT custom1 8192×6144, custom6 4096×3072 center crop. `s5kgn8_Sensor_setting.h:98–145,210–257`. |
| `S5KGN9SP` | Probe symbol `S5KGN9SP_SENSOR_ID` | Four 8160×6144 scenarios and a reciprocal gain encoding. `s5kgn9spmipiraw_Sensor.c:85–273,461–464`. |
| `S5KJN1` | `0x38E1` expected probe value in both Linux trees | Mainline 8160×6144, Rockchip 8128×6144; both use `0x2400` window writes. |
| `S5KJN5` | `0x38E5` expected probe value in mainline | Mainline 4096×3072 table; Xiaomi 8192×6144 RAW10 with preset-driven geometry. [JN5 firmware evidence](../S5KJN5/lens_2_s5kjn5_50mp_ultra.report.md) |
| `S5KGM1SP` | `0x08D1` init-written in `s5kgm1sp_setting.h:165,882,1605` | 48MP-class sensor; Hobot output is 4000×3000, 3840×2160 or 1920×1080. Uses 16/16 helpers and kernel gain LUT. |
| `S5KGD2` | vivo report identifies the module; numeric ID read unrecorded | 32MP m9 and 3264×1836 m10, separately tested for OP and VTS timing. [vivo timing report](../../../01_通用移植教程/06_高速视频与曝光时序.md) |
| `S5KJD1` | `0x3841` init-written; probe symbol `MOT_VIENNA_S5KJD1_SENSOR_ID` | 3280×2460 preview and 3280×1848 at a declared 120 fps. `mot_vienna_s5kjd1mipiraw_Sensor.c:225–394,663–673`. |
| `S5K3K1` | `0x30B1` init-written; probe symbol `MOT_VIENNA_S5K3K1_SENSOR_ID` | Vienna preview 3648×2736, `0340=11FA`, `0342=1680`. `mot_vienna_s5k3k1_Sensor_setting.h`, `preview_setting_array`. |
| `S5K3M5SX` / `S5K3M5` | `0x30D5` init-written by Moto SX; expected probe value in mainline 3M5 | Moto SX capture 4208×3120 at declared 30 fps. Mainline 3M5 has an independent 2104×1184 60 fps table. |
| `S5K2T7SP` / `S5K3P9SP` | `0x2174` / `0x3109` init-written; both probe symbols are external | 2T7SP legacy MTK path uses `gain/2`. 3P9SP loads TNP through `0x6F12` and has distinct A14/A17 table inventories. |
| `S5K3L6` / `S5K3L8` | `0x30C6` / `0x30C8` expected probe values in Rockchip | Both use `0x0202`, `0x0204`, and `0x0340`. 3L8 has a supplemental `0x3C1E` stream-start sequence. |
| `S5K4ECGX` / `S5K5BAF` / `S5K6AA` / `S5K6A3` | 4ECGX expects firmware `7000:01A4=4EC0`; 5BAF reads `7000:0152`; no numeric direct ID established for these four | 4ECGX/5BAF/6AA use firmware command windows. 6A3 exposes a V4L2 subdevice with no sensor register read/write path in the audited C file. |

The Motorola snapshots carry the probe references and, for the models shown, the init writes. The included source set lacks the numeric definitions for those Motorola ID macros. Use the probe's expected numeric value when available. A write to `0x0000` is setfile evidence and a camera ID is an Android routing identifier. The JSON leaves missing probe expectations null.

## 3. Exposure, Gain, Long-Exposure Shift & Dual-PLL Overclocking

For ordinary single-exposure modes, `line_time = LLP / VT_pixel_clock`, `exposure_time ≈ CIT × line_time`, and `fps = VT_pixel_clock / (LLP × FLL)` using matching units. Fine integration, shutter quantization, stagger scheduling, and shift registers can change the calculation. V4L2 JN5 writes the exposure control directly to `0x0202` and computes FLL from active height plus VBLANK. GN8/3K1/JD1 apply the mode's fine-integration conversion and clamp before programming CIT and frame timing. Use the mode's exposure margin in the frame-length budget. [Mainline JN5 driver](https://github.com/torvalds/linux/blob/master/drivers/media/i2c/s5kjn5.c)

| Driver family | Exact gain conversion at the control boundary |
|---|---|
| Moto HP3SP, GN8, JD1, 3K1, 3M5SX, 3P9SP | `get_gain2reg(gain) = floor(gain × 32 / BASEGAIN)`. Unity `0x0020` is **`00 20`** after wire address bytes `02 04` in a 16-bit transfer. |
| Mainline JN1 and 3M5 | Integer multiplier to `gain << 5`. Rockchip JN1's V4L2 control already supplies the register code with a minimum of `0x20`. |
| Mainline JN5 | `AG = 32 × gain_x`, `DG = 256 × gain_x` in register-code units. Unity digital is `0x0100` and serializes as `01 00`. |
| Moto GN9SP | `get_gain2reg(gain) = 16384 − floor(16384 × BASEGAIN / gain)`. Unity is **`0x0000`** and 2× is `0x2000`. |
| Moto 2T7SP / Hobot GM1SP | 2T7SP writes `floor(gain/2)` in its driver's gain units; GM1SP passes `s5kgm1sp_again_lut` to the tuning interface. |
| Rockchip 3L6 / 3L8 | Raw register-code controls. Minimum codes are `0x20` and `0x40` respectively. |

The MTK common digital-gain helper `dgain2reg` packs `(floor(dgain/BASE_DGAIN) << 8) | floor((dgain % BASE_DGAIN)/dig_gain_step)` after the driver's range handling, with a step floor of 1. HP3SP advertises step 4 and uses `0x020E/0x020F`. Use the driver-reported register width when applying the result. With byte controls, write or read the two declared offsets separately as the helper specifies. [Motorola common AE code](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam/blob/af772d38c8d8ac4b2831ba8f1ce36fbb56e62b8a/imgsensor/src-v4l2/adaptor-subdrv-ctrl.c)

**Long exposure.** GN8 `s5kgn8_set_long_exposure`, Vienna JD1 and 3K1 choose a shift `s` when the requested CIT exceeds `max_FLL − margin`. They try 1 through 6 with `ceil(CIT / 2^s)` strictly below that threshold, falling through to 7. They write the rounded CIT and `FLL = rounded_CIT + margin`, set both `0x0702/0x0704` to `s`, and clear both on return to ordinary exposure. The effective programmed coarse integration and frame-length counts use the corresponding `2^s` scale. HP3SP declares the base and clears both words in modes, with `long_exposure_support=FALSE`. GN9SP declares `0x3150` and also disables runtime long exposure. 3M5SX and 3P9SP mark their shift address undefined.

**Dual PLL.** The VT clock sets the line budget. The OP PLL sets output-link capacity together with its dividers, PHY and format. On vivo GD2 m9, `0x0306` is the IVT multiplier and `0x0310` is OP. At the approximately 15 fps operating point, OP `325` decimal passed at 14.274 fps mean with one marked drop. OP `360` and `400` failed. The report calculates `2112.5 Mbps/lane` at OP `325`. IVT `161 → 165` failed again after correcting `g_new_pclk_hw` and FLL bookkeeping. The m10 `0x0340` sweep recorded 80.110 and 90.185 fps at 3264×1836. The timing sweep's RAW checker reported `NOISE_OR_PATTERN` even at stock settings, so those figures establish cadence. [vivo X90 Pro timing experiments](../../../01_通用移植教程/06_高速视频与曝光时序.md)

The HP3SP preview declaration gives `2,000,000,000 / (15008 × 4434) ≈ 30.05 fps`. The Xiaomi HPE M11 table gives `6000 × 4880 × 60.10 ≈ 1.760 GHz` effective VT, while its descriptor OpClk is 2.0224512 GHz. Use VT for the frame budget. Validate OP against the receiver and actual packet format, then check delivered timestamps and usable pixels separately. [HPE timing report](../S5KHPE/lens_1_s5khpe_200mp_tele.report.md)

## 4. Smart-ISO Pro, iDCG, Remosaic & Flagship Telephoto Playbook

### Observed composed DCG and multi-exposure hooks

| Sensor and mode | Driver evidence | Matched setfile evidence |
|---|---|---|
| **HP3SP custom5 capture iDCG and custom6 video iDCG** | `s5khp3spmipiraw_Sensor.c:631–739` declares `HDR_RAW_DCG_COMPOSE`, `IMGSENSOR_DCG_RATIO_MODE`, LCG base, `exp_cnt=1`, and fixed `8000/1000` ratio metadata. Main image is RAW12, 4080×3060 or 4080×2296. AE context has CIT/AG/DG bases `0202/0204/020E`. | `addr_data_pair_custom5` and `addr_data_pair_custom6` set `4000:0112=0A0C, 021E=0500, 0260=0000, 0262=0000, 0722=2000`. The matched RAW12 custom2 table has the same output geometry as custom5 and uses `021E=0000, 0260=0001, 0262=0200, 0722=0800`. `s5khp3sp_seamless_custom5` exists; `seamless_switch_support=FALSE` in the static context. |
| **GN8 OV/QT custom4 iDCG** | `s5kgn8mipiraw_Sensor.c:1082–1140,1684–1742` declares `HDR_RAW_DCG_COMPOSE`, LCG base, fixed ratio metadata `1000/1000`, `exp_cnt=2` and LE/ME analogue control ranges 1×–16×. Main image is 4096×2304 RAW12. | Both included `s5kgn8_4096_2304_30fps_IDCG.h` files set `4000:0112=0A0C, 021E=0500, 0262=0000, 0270=2B2B, 0722=2000`. `s5kgn8_seamless_switch` loads the module-variant preset and writes requested LE to `0202` and `le_gain/32` to `0204`. The preset and stream descriptor together establish the format. |
| **Xiaomi 11 Ultra `S5KGN2` (`0x08E2`) Smart-ISO Pro (`M05/M06/M17`) & DOL2/3 (`M07/M08`)** | ARM64 `.so` `.rodata@0x9C0` clamps `M00–M03` (50MP/100MP/8K/2×ISZ) and `M05/M06` (30fps Smart-ISO Pro) to `16×`, `M07/M08` (DOL2/3) to `16×` at `0x1068`, and releases `M04/M09–M18` (incl. `M17` 60fps Smart-ISO Pro `DCG_Type19`) to `64×`. | `M05` sets `0x0112=0x0A0C, 0x021E=0x0500` with doubled `LLP=20096` (vs `M07/M08` DOL `0x021E=0x0400, 0x0262=0x0100/0x0200`); `M06` and `M17` (60fps) select on-chip Smart-ISO Pro ROM presets via `0x0B30=0x0100` and `0x0B30=0x0101`. [Xiaomi 11 Ultra Atlas](../../../offline-mode-atlases/Xiaomi-11-Ultra/star_传感器模式与增益分析报告.md) |
| **GN9SP context slots** | `s5kgn9spmipiraw_Sensor.c:324–373` declares FDOL, DCG and LBMF flags, alternate CIT `3162/0224`, AG `3164/0216`, DG `3166/0218`, and DCG-ratio `3172`. LUT CIT starts at `0E10/0E40/0E70`, with AG +2, DG +4 and FLL +8. | The four audited mode descriptors are `HDR_NONE`. The slot declarations establish the interface. |
| **Xiaomi HPE DCG and multiple image streams** | Firmware disassembly shows `FillExposureSettings` at the `0x5574–0x558C` dispatch and `0x5600–0x5614` writing `0722=0100/0400` for the HCG/LCG branch. M05/10/16/21 have long/short AEB LUT writes. M36 uses a separate dual-VC DCG path. | Seven modes declare a single RAW14 main image in the HCG/LCG branch. M24's DT metadata differs from its setfile. M08/19 have two RAW10 images; their integration schedule is unresolved. [HPE firmware disassembly](../S5KHPE/lens_1_s5khpe_200mp_tele.report.md) |

These calls and values establish driver-managed composed DCG or multiple exposures in the specified modes. **Smart-ISO Pro** is Samsung's branded HDR terminology. The GPL sources establish the `iDCG`/`HDR_RAW_DCG_COMPOSE` labels and their driver ratio metadata. An HCG/LCG ratio measured from pixels, the interpretation of private bits, and model-specific vendor branding each require separate evidence. HP3SP's global capability flags also include stagger FDOL and LBMF. Its published composed modes declare one exposure, so those flags establish no additional running stagger mode in this corpus. [Motorola HP3SP and GN8 source tree](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam/tree/af772d38c8d8ac4b2831ba8f1ce36fbb56e62b8a/imgsensor/src-v4l2/common)

### Mode choice and host limits

| Sensor | Verified starting points |
|---|---|
| **HP3SP, 200MP class** | The 16-to-1, 4×4 preview is 4080×3060, the 2×2 capture is 8160×6120, and full-resolution custom7 uses 1×1 sampling at 16320×12240, declared 7.5 fps. Full-resolution mode selection follows the complete setfile, its stream descriptors and downstream format. A `0x0900` value alone establishes sampling configuration, with no independent proof of CFA remosaic state. |
| **3K1 / 3M5SX telephoto classes** | Vienna 3K1 uses a 3648×2736 30 fps table with LLP/FLL 5760/4602; the standard five advertised scenarios point to that preview table. 3M5SX has 4208×3120 capture at declared 30 fps and 2104×1560 custom2 at 60 fps. Use module-specific OTP/PDAF calibration, crop and receiver configuration from the matching driver. The register tables establish the readout geometry; optical zoom belongs to the module. |
| **Xiaomi JN5 ultrawide** | Full-res `8192×6144 RAW10` measured **12.0 fps** in the current Round 10 record and **24.0 fps** in historical Round 5. Firmware M00 declares 12 fps. M03/07/14 have single-main RAW12 with PDAF, and M02/05 have dual RAW10 images plus their own runtime LUT callbacks. The firmware report labels the audited variant four-lane D-PHY while the model landing page lists three-trio C-PHY; the live capture record establishes output, and the PHY labels lack a common wire capture. [Xiaomi live records](../../../devices/Xiaomi/17-Ultra/capabilities.json) · [JN5 firmware report](../S5KJN5/lens_2_s5kjn5_50mp_ultra.report.md) · [JN5 landing page](../S5KJN5/README.md) |
| **Xiaomi HPE periscope** | Stock M00 is `16320×12288` RAW10 in firmware with `REMOSAIC` capability, and stock Camera delivered a JPEG at that size. M01/M02 use 2×2 and give `8160×6144`; third-party MaxRes measured **24.0 fps** in Round 10. M11 is the 4×4 `4080×3072` 60 fps class. Firmware M09 uses a 2×2 centre crop at the same output size for the 2× ISZ framing; M12 uses 1×1 for the tighter 4× framing. Confirm actual mode IDs when a Camera2 result has shared output geometry. [HPE mode and crop evidence](../S5KHPE/lens_1_s5khpe_200mp_tele.report.md) · [Camera2 results](../../../devices/Xiaomi/17-Ultra/unlock-recipe.md) |

**SM8850 full-resolution routing.** The **14016 px** value is the single-IFE/IPP width threshold in the audited CamX path. HPE's **16320 px** input exceeds it and the stock Camera path selects dual-IFE striping. The project reproduced the `IPP Path input width 16320 Out-of limit 14016` condition. Raising the reported limit to 16384 broke stock striping and still left the ordinary Camera2 path with CSID overflow. Retaining the stock width test and the M00 `REMOSAIC` capability preserved 200MP stock JPEG alongside 50MP/8K Camera2 delivery. This is a host-routing constraint verified on Xiaomi SM8850. [SM8850 live validation](../../../devices/Xiaomi/17-Ultra/thought-chain.md) · [Xiaomi production recipe](../../../devices/Xiaomi/17-Ultra/unlock-recipe.md)

For cross-sensor mode work, start from one known setfile and match the register page, sensor window, sub-sampling or remosaic path, CSI DT/VC and host geometry before changing cadence. A full-resolution RAW10 sensor stream, a successfully delivered Camera2 RAW buffer, and a stock JPEG record are separate checks. Compare timing and pixels at the request's actual mode and output size.
