# OmniVision register architecture audit

**The OV50X M4→M5 transition changes 27 ordered register records across 26 address keys.** It adds a full-resolution RAW10 image alongside RAW14, changes line and frame timing, and changes 173 of the 929 values in a single `0xFFFF` record. The comparison establishes an exact programming difference. It does not isolate a silicon LOFIC-enable bit. The strongest counterexample to a standalone RAW14 selector is **M40**: its 202 resolved register records match M5, in order, while its CamX stream descriptor declares a RAW10 primary image. [M4 decode](../OV50X/ov50x_17u_full.json#L18372) · [M5 decode](../OV50X/ov50x_17u_full.json#L20365) · Raw module, symbols 4535, 5660 and 76767 (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/pair_mode0_module.bin`)

**Two individual changes are more firmly attributable.** The native-50MP patch clears bit 7 of M0 register `0x5000`, changing `DF→5F`. The unity patch lowers the **Short analogue-gain floor** in M5 from `454/256 = 1.7734375×` to `256/256 = 1×`. The stock upper clamp on that calculation is `0x0FF0/256 = 15.9375×`. The calculated Short gain can subsequently receive an exposure-offset correction. Module patch (`corpus/sony/raw/y_g_jiang_ov50x_17u/tools/native50_qbayer/patch_module.py:26`) · ELF patch (`corpus/sony/raw/y_g_jiang_ov50x_17u/tools/lofic_unity/patch_sensor.py:42`) · Sensor ELF, PCs `0x4E2C–0x4E58`, `0x4F0C`, `0x64A4–0x64C4` (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`)

## 1. Evidence and scope

The C-driver matrix contains **45 rows**. The Xiaomi CamX module is a separate artifact. At Xiaomi checkout `265af444876c8bb6fa3067f9026645b21d5d2e75`, the module passed its CRC check. I compared all **15,116 ordered mode records**, all **43 stream lists**, all **1,697 initialization records**, and all four fixed tables with the raw module. Recomputing the seven-mode comparison reproduced every one of the analysis pack’s **134 keys and value vectors**. All **272 instruction lines** in the 34 disassembly snippets matched the ELF. This is a read-only static audit. FPS figures are module declarations, and register writes are driver operations rather than measured bus traffic. [Matrix](omnivision_corpus_matrix.json) · [Flagship extraction](../../MediaTek/Common-Register-Map/mtk_flagship_details.json) · [Full decode](../OV50X/ov50x_17u_full.json) · Analysis pack (`corpus/sony/extracted/ov50x_17u_analysis_pack.json`) · [ELF contexts](../OV50X/ov50x_so_reg_contexts.json)

| OV50X artifact | Distributed SHA-256 | Reconstructed stock SHA-256 |
|---|---|---|
| `pair_mode0_module.bin` | `32a715889eb54d601ade4a58cd76ff640b9c89631a2ab6f33fc7c1495cbb200d` | `dd38771f4aa864fda6b80933da794c2097eef8ee12fc748f5189fd98a656e613` |
| `lofic_mode5_unity.so` | `3af9d5797de98db030d1b737983a60100a02a43c269d5e6d5850c324d8341233` | `145b0201b3e5de39ba7ccf7bb7219d96d8ad2a1e3925f9ced8aa41857cec989b` |

Reversing each published patch in memory recovered its declared stock hash. Applying the project’s forward patch then reproduced the distributed bytes. The module’s sensor name is `nezha_semco_ovx10500u_wide_i`. The project identifies the analyzed phone build as `OS3.0.312.0.WPACNXM`. The ELF retains a source-path string ending in `ovx10500u_sensor.cpp` at `0x144D`. The checkout supplies the compiled implementation. Module patch and hashes (`corpus/sony/raw/y_g_jiang_ov50x_17u/tools/native50_qbayer/patch_module.py:8`) · ELF patch and hashes (`corpus/sony/raw/y_g_jiang_ov50x_17u/tools/lofic_unity/patch_sensor.py:6`) · Build reference (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/module_reference.json:2`) · ODM asset names (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/native50_capture.sh:13`)

## 2. Address architecture across the corpus

Register-address width, register-value width, and slave-address notation are independent. OV64A40, for example, uses a 16-bit register address to transfer a 24-bit exposure. OV02E10 reads a 32-bit chip ID over a byte-addressed, page-selected interface. For the 16-bit parts, `0x38xx` below denotes an address range. For a page-selected part, both the page and offset identify the register. OV64A40 bus setup (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov64a40.c:3544`) · OV02E10 page and ID definitions (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov02e10.c:23`)

| Addressing | Collected drivers and source evidence |
|---|---|
| Legacy byte addressing, 6 mainline | `ov7640.c:34`, `ov7670.c:476`, `ov772x.c:1437`, `ov7740.c:1025`, `ov9640.c:170`, `ov9650.c:1482`. For example, OV7670 has gain bits distributed between `0x00` and `0x03`. Linux driver directory (`corpus/sony/raw/linux_mainline/drivers/media/i2c`) · OV7670 definitions (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov7670.c:43`) |
| Byte addressing with `0xFF` bank select, 1 mainline | **OV2640**. `0xFF=00` selects DSP registers and `0xFF=01` sensor registers. OV2640 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov2640.c:153`) |
| Byte addressing with `0xFD` page select, 5 mainline | **OV02A10, OV02E10, OV05C10, OV08D10, OV2735**. OV05C10 encodes the page in a software register number. OV2735 carries it in CCI private bits. OV02A10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov02a10.c:35`) · OV02E10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov02e10.c:23`) · OV05C10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov05c10.c:22`) · OV08D10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08d10.c:21`) · OV2735 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov2735.c:41`) |
| 16-bit addressing, 27 mainline | Source locations for the bus configuration or address serializer are `ov01a10.c:1013`, `ov02c10.c:912`, `ov08x40.c:1401`, `ov13858.c:1072`, `ov13b10.c:757`, `ov2659.c:829`, `ov2680.c:1183`, `ov2685.c:268`, `ov2732.c:674`, `ov2740.c:580`, `ov4689.c:925`, `ov5640.c:1184`, `ov5645.c:542`, `ov5647.c:1217`, `ov5648.c:968`, `ov5670.c:1901`, `ov5675.c:551`, `ov5693.c:1307`, `ov5695.c:715`, `ov6211.c:670`, `ov64a40.c:3544`, `ov7251.c:742`, `ov8856.c:1636`, `ov8858.c:1286`, `ov8865.c:1349`, `ov9282.c:1306`, `ov9734.c:381`. Linux driver directory (`corpus/sony/raw/linux_mainline/drivers/media/i2c`) |
| RPi and Motorola, 6 matrix rows | RPi OV64A40, A14 OV64B, OV48B, Aito OV32B, and A16 Paris OV32B use 16-bit addresses. **A16 Nice OV08D** declares `I2C_DT_ADDR_16_DATA_8` in its static context, but its active custom helpers send one address byte and select pages with `0xFD`. RPi (`corpus/sony/raw/rpi_extra/ov64a40.c:3554`) · [MTK flagship contexts](../../MediaTek/Common-Register-Map/mtk_flagship_details.json) · Paris (`corpus/sony/raw/moto_mtkcam_a16_extra/imgsensor/src-v4l2/common/mot_paris_ov32b_mipi_raw/mot_paris_ov32b_mipiraw_Sensor.c:386`) · Nice wire helpers (`corpus/sony/raw/moto_mtkcam_a16_extra/imgsensor/src-v4l2/common/mot_nice_ov08d_mipi_raw/mot_nice_ov08dSensor_setting.h:23`) |

The raw corpus extends beyond those rows. A17 includes another OV48B and OV64B implementation. The A17 OV64B sensor C file and settings header match their A14 counterparts byte-for-byte. A17 OV48B has different source and settings but retains the single exposure/gain bank. The Linux module drivers also access **OV10635** and **OV10640**. OV10635 checks `0xA635` at `0x300A` and uses `0x300C` for SCCB ID control, a concrete exception to treating `0x300C` as a third silicon-ID byte. OV10640 is reached through the OV490 ISP. There are also OmniVision-branded `OG01A1B`, `OG0VE1B/OG0VA1B`, `OS02G10`, and `OS05B10` sources outside the `ov*.c` filename filter. A17 OV48B (`corpus/sony/raw/moto_mtkcam_a17/imgsensor/src-v4l2/common/ov48b_mipi_raw/ov48bmipiraw_Sensor.c:1627`) · A17 OV64B (`corpus/sony/raw/moto_mtkcam_a17/imgsensor/src-v4l2/common/ov64b_mipi_raw/ov64bmipiraw_Sensor.c:1016`) · OV10635 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/rdacm20.c:35`) · OV10640 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/rdacm21.c:372`) · Linux Kconfig (`corpus/sony/raw/linux_mainline/drivers/media/i2c/Kconfig:401`)

### Register ranges with source-backed meanings

| Range | Verified architecture and exceptions |
|---|---|
| `0x01xx` | `0x0100` is stream control and `0x0103` software reset on multiple modern parts. OV50X has fixed stream-on `0100=01`, and initialization begins `0103=01`, `0102=01`. OV5640 instead uses system control at `0x3008`. A shared address alone does not demonstrate full SMIA compatibility. OV2680 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov2680.c:33`) · OV5640 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5640.c:49`) · [OV50X fixed and init tables](../OV50X/ov50x_17u_full.json) |
| `0x03xx`, `0x30xx`, `0x31xx` | OV64A40 names PLL dividers and multipliers at `0x0301–0x032E`. OV08X40 labels `0x0300` PLL and `0x3012` lane control. OV5640 has ID at `0x300A`, MIPI I/O at `0x300E`, PLL at `0x3034–0x3037`, and root divider at `0x3108`. OV64A40 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov64a40.c:38`) · OV08X40 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08x40.c:582`) · OV5640 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5640.c:53`) |
| `0x32xx` | OV2659 names group addresses `0x3200–0x3203` and group access `0x3208`. Group selection and launch values are sensor- and path-specific. OV50X also emits `0x3209`, `0x320A`, `0x320B`, `0x320D`, `0x320E`, and `0x3288`. OV2659 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov2659.c:61`) · [OV50X contexts](../OV50X/ov50x_so_reg_contexts.json) |
| `0x35xx` | Common exposure and gain range. `0x3500`, `0x3501`, `0x3508`, `0x3509`, and `0x350A` have materially different value widths or functions across drivers. OV01A10 even uses `0x3510`, `0x3513`, `0x3516` for **color digital gains**. A short-exposure assignment at `0x3510` requires chip-specific evidence. OV01A10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov01a10.c:49`) · OV5640 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5640.c:70`) · OV5695 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5695.c:42`) |
| `0x36xx`, `0x37xx` | OV5648 names `0x3600` and `0x3700` analogue-control bases. OV2680 names `0x370A` sensor control. OV5675 uses `0x373D` for format and OV8856 uses `0x376B` for a flip option. OV50X `0x37E4` changes with HDR configuration. Its internal ADC or LOFIC timing function is **[inferred]**. OV5648 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5648.c:139`) · OV2680 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov2680.c:43`) · OV5675 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5675.c:79`) · OV8856 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov8856.c:94`) · OV50X diff (`corpus/sony/extracted/ov50x_17u_analysis_pack.json:45`) |
| `0x38xx` | Window start/end at `0x3800–0x3807`, output width/height at `0x3808/0x380A`, HTS at `0x380C`, VTS at `0x380E/0x380F`. OV64A40, OV48B, OV64B, and an OV50X callback path use `0x3840` for the VTS high byte. OV50X has a second frame-length bank at `0x38A8–0x38AA`. OV01A10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov01a10.c:71`) · OV64A40 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov64a40.c:96`) · OV50X ELF, PCs `0x571C`, `0x5E9C` (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`) |
| `0x3Axx–0x3Fxx` | OV5648 names AEC at `0x3A00`, strobe/FREX at `0x3B00/01`, OTP data/control at `0x3D00/0x3D80/0x3D81`, and PSRAM at `0x3F01/0x3F0F`. OV5640 names 50/60-Hz controls at `0x3C00/01` and sigma-delta control at `0x3C0C`. OV50X `0x3E81` and `0x3F1F` vary by mode. A family-wide DAC/OTP/PSRAM assignment for this entire range is unverified. OV5648 OTP and PSRAM (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5648.c:305`) · OV5640 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5640.c:99`) · OV50X mode differences (`corpus/sony/extracted/ov50x_17u_analysis_pack.json`) |
| `0x40xx`, `0x48xx` | OV5648 names BLC at `0x4000` and BLC line count at `0x4004`. OV5640 names MIPI control at `0x4800` and clock period at `0x4837`. OV50X declares three-trio C-PHY in all 43 modes. Its sensor-library use of the numeric constant `0x4004` is an OTP buffer-length test. OV5648 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5648.c:316`) · OV5640 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5640.c:109`) · OV50X ELF, PC `0x7164` (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`) · [Mode descriptors](../OV50X/ov50x_17u_full.json) |
| `0x50xx`, `0x51xx`, `0x5Dxx` and higher | OV08X40 names `0x5000` ISP control. OV50X M0 uses its bit 7 in the remosaic patch. OV13858 uses `0x5100/02/04` for color gains. OV50X `0x5D60–0x5D67` are verified **AWB writes**. Its CG/LOFIC ratios come from offsets in an OTP buffer. Its modes also program addresses in `0x61xx–0x63xx`, `0xDxxx`, `0xExxx`, and `0xFxxx`. OV08X40 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08x40.c:87`) · OV13858 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov13858.c:71`) · OV50X ELF, PCs `0x6F60`, `0x7160` (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`) · OV50X mode differences (`corpus/sony/extracted/ov50x_17u_analysis_pack.json`) |

## 3. Chip ID, exposure, gain and group hold

### What the probe actually checks

| Sensor | Verified probe or module evidence |
|---|---|
| **OV64A40** | `CCI_REG24(0x300A)` → **`0x566441`**, covering `0x300A/B/C`. Definition (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov64a40.c:108`) · Probe (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov64a40.c:3437`) |
| **OV13B10**, **OV08X40**, **OV13858** | Three-byte reads at `0x300A` compare with **`0x560D42`**, **`0x560858`**, **`0x00D855`**, respectively. OV13B10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov13b10.c:1183`) · OV08X40 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08x40.c:1996`) · OV13858 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov13858.c:1546`) |
| **OV5640** | Two-byte read at `0x300A/B` → **`0x5640`**. Probe (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5640.c:3830`) |
| **OV64B**, **OV48B** | Both read `0x300A/B/C`, high byte first. The raw contexts compare against `OV64B_SENSOR_ID` and `OV48B_SENSOR_ID`. The collected sources contain no numeric definitions corroborating the proposed **`0x566442`** and **`0x564842`**. The flagship extraction has empty `sensorIdDefs` for both. These two numbers remain **unverified in this corpus**. OV64B descriptor (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/ov64b_mipi_raw/ov64bmipiraw_Sensor.c:966`) · OV48B descriptor (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/ov48b_mipi_raw/ov48bmipiraw_Sensor.c:1216`) · Shared probe (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/adaptor-subdrv-ctrl.c:2717`) |
| **OV50X** | The module at file `0x1070A0` declares **`0x300B`, expected `0x5058`, mask `0xFFFF`**. Separately, stream-off symbol 80127 contains writes `300A=56`, `300B=50`, `300C=58`, supporting the byte sequence **`0x565058`**. These are two distinct pieces of evidence. The configured probe checks 16 bits. The decoder also inserts the three-byte ID as a literal. Raw module (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/pair_mode0_module.bin`) · Decoder (`corpus/sony/decode_ov50x_full.py:96`) |
| **Aito and Paris OV32B** | Both specify `0x300B/C`. Aito uses the common two-byte comparison. Paris adds **one** to the assembled value before comparison. Their expected IDs are symbolic in the collected contexts. Aito (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/mot_aito_ov32b_mipi_raw/ov32b_mipiraw_Sensor.c:383`) · Paris probe (`corpus/sony/raw/moto_mtkcam_a16_extra/imgsensor/src-v4l2/common/mot_paris_ov32b_mipi_raw/mot_paris_ov32b_mipiraw_Sensor.c:593`) |
| **Mainline OV08D10**, **Nice OV08D** | Mainline selects page 0 and checks offsets `00/01` → **`0x5608`**. Nice selects page 0 and reads offsets **`01/02`**, then compares with `MOT_NICE_OV08D_SENSOR_ID`. Substituting the mainline numeric ID would lose this probe difference. Mainline probe (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08d10.c:1377`) · Nice probe (`corpus/sony/raw/moto_mtkcam_a16_extra/imgsensor/src-v4l2/common/mot_nice_ov08d_mipi_raw/mot_nice_ov08dmipiraw_Sensor.c:1191`) |

### Exposure and gain packing

`E`, `A`, and `D` below denote the values entering the cited control path. “Wire” denotes the bytes the driver prepares in ascending register-address order.

| Sensor | Exposure | Analogue and digital gain |
|---|---|---|
| **OV5640** | `0x3500–02` receives `E<<4`. The high register uses four bits. Whole-line programming clears the low nibble of `0x3502`. | Ten-bit real gain at **`0x350A/B`**, masked by `0x3FF`. The capture calculation uses **16 = 1×**. `0x350C` is AEC VTS on this chip. Definitions (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5640.c:70`) · Setters (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5640.c:1775`) · Gain scale (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5640.c:2260`) |
| **OV13858** | Three-byte `E<<4` at `0x3500–02`. Both this driver and OV5640 establish a 1/16-line encoding for integer requests. They do not exercise fractional-line requests. | Two-byte `A` unchanged at `0x3508/09`, default **`0x0080`**. The source explicitly labels digital **1024 = 1×** at the three 16-bit color-gain registers `0x5100/02/04`. Analogue `0x80` is verified as the default. Definitions (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov13858.c:58`) · Setters (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov13858.c:1271`) |
| **OV13B10** | Three-byte `E` unchanged at `0x3500–02`. | `A<<1` at `0x3508/09`. Control minimum/default **128** produces wire **`0x0100`**. Digital `D=1024` gives `01 00 00` at `0x350A/B/C`. Setters (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov13b10.c:1002`) · Digital packing (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov13b10.c:863`) |
| **OV64A40**, mainline and RPi | Three-byte `E` unchanged at `0x3500–02`. | `A<<1` at `0x3508/09`. Control `0x80–0x7FF` gives wire `0x0100–0x0FFE` in steps of two. The collected Linux control switch supplies no digital-gain setter. Mainline (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov64a40.c:3287`) · RPi (`corpus/sony/raw/rpi_extra/ov64a40.c:3295`) |
| **OV08X40** | `0x3500–02` receives `(E << mode.exposure_shift) − mode.exposure_margin`. The collected modes include `2E−8`, `E−2`, and `E−8`. `0x3540` is explicitly named short exposure. | `A<<1` at `0x3508/09`. Control default `0x80` gives wire `0x0100`. Digital `1024 = 1×`. The executable setter places the two least significant bits of `D` at **`0x350C[7:6]`** despite the adjacent comment naming `[1:0]`. Mode parameters (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08x40.c:1236`) · Digital packing (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08x40.c:1570`) · Setters (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08x40.c:1707`) |
| **OV48B, OV64B, Aito OV32B** | Ordinary shutter is packed high/middle/low at `0x3500–02`, with no fractional shift at packing time. Frame length goes to `0x3840/0x380E/0x380F`. OV64B stagger mode adjusts the input before packing. | `gain × 256 / BASEGAIN`, with platform `BASEGAIN=0x400`. Wire **`01 00 = 1×`** at `0x3508/09`. OV48B and OV64B allow 15.5×, Aito 15.9375×. OV48B and OV64B initialize `0x350A/B/C`. The three contexts omit the runtime digital-gain mapping, and the shared setter exits when it is absent. Shutter writer (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/adaptor-subdrv-ctrl.c:1182`) · Gain writer (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/adaptor-subdrv-ctrl.c:1634`) · Digital-gain guard (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/adaptor-subdrv-ctrl.c:1840`) · BASEGAIN (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/inc/kd_imgsensor_define_v4l2.h:43`) |
| **OV50X** | `FillExposureSettings` emits direct line-count bits `[23:16]`, `[15:8]`, `[7:0]`. Primary base `0x3500`, auxiliary bases `0x3540`, `0x3580`. | Analogue **256 = 1×**, high byte first. Digital **1024 = 1×**, packed as `01 00 00`. Module symbols 60/61/62 supply DG bases `0x350A/0x354A/0x358A`. These bases are absent from the literal init and mode writes but present in the descriptor. Raw module, symbols 56–62 (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/pair_mode0_module.bin`) · ELF, PCs `0x5B5C–0x5C3C` (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`) |
| **Mainline OV08D10** | Page 1 `02/03/04`, after a calculation using HTS read at `37/38` and the mode’s default VTS. Apply with page 1 `01=01`. | Page 1 `24=(A>>3)&FF`, so control 128 gives wire `10`. Digital `D>>1` goes to page 1 `21/22`, making default `1024` wire `02 00`. Gain (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08d10.c:726`) · Exposure (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08d10.c:782`) |
| **Nice OV08D** | Its normal handler rounds the shutter down to even, doubles it and writes page 1 `02/03/04`. Page 1 `05/06` carries blanking. The over-range branch uses a separate fixed sequence. | Page 1 `24=gain×16/BASEGAIN`, giving `10` at 1× and `F8` at 15.5×. Apply with `01=01`. Digital gain is constrained to 1 in the context. Shutter (`corpus/sony/raw/moto_mtkcam_a16_extra/imgsensor/src-v4l2/common/mot_nice_ov08d_mipi_raw/mot_nice_ov08dmipiraw_Sensor.c:570`) · Over-range branch (`corpus/sony/raw/moto_mtkcam_a16_extra/imgsensor/src-v4l2/common/mot_nice_ov08d_mipi_raw/mot_nice_ov08dmipiraw_Sensor.c:485`) · Gain (`corpus/sony/raw/moto_mtkcam_a16_extra/imgsensor/src-v4l2/common/mot_nice_ov08d_mipi_raw/mot_nice_ov08dmipiraw_Sensor.c:988`) |

For OV13B10, OV08X40 and the traced OV50X path, the digital-gain bytes are **`(D>>10)&mask`, `(D>>2)&0xFF`, `(D&3)<<6`**. The high mask is `0x03` on OV13B10 and `0x1F` on OV08X40 and OV50X. Two other 16-bit-address drivers, OV01A10 and OV02C10, start a **16-bit** exposure at `0x3501`. Their analogue-gain setters at `0x3508` use `A` and `A<<4`, respectively. OV13B10 masks (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov13b10.c:61`) · OV08X40 masks (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov08x40.c:79`) · OV50X ELF, PC `0x5BE0` (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`) · OV01A10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov01a10.c:383`) · OV02C10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov02c10.c:437`)

### HDR banks and group launch

| Driver | Verified behavior |
|---|---|
| **OV64B** | Driver slot order is **Long `3500/3508`, Middle `3580/3588`, Short `3540/3548`**, listed as exposure/analogue-gain bases. Slim video and custom1/2/3 declare two stagger exposures. The common writer uses slots **0 and 2**, divides the two shutters by two before packing and routes gains to the corresponding slots. The middle bank is declared and initialized. Bank declarations (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/ov64b_mipi_raw/ov64bmipiraw_Sensor.c:1016`) · Stagger modes (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/ov64b_mipi_raw/ov64bmipiraw_Sensor.c:595`) · Shutter routing (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/adaptor-subdrv-ctrl.c:1303`) · Gain routing (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/adaptor-subdrv-ctrl.c:1708`) |
| **OV48B** | A14 declares one exposure bank `3500–02`, one gain pair `3508–09`, and `HDR_SUPPORT_NA`. Additional groups in seamless-switch settings do not establish another exposure bank. Context (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/ov48b_mipi_raw/ov48bmipiraw_Sensor.c:1259`) · Seamless settings (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/ov48b_mipi_raw/ov48b_Sensor_setting.h:4426`) |
| **OV50X** | All 43 mode tables program exposure `00 00 80` at each of `3500–02`, `3540–42`, `3580–82`. They program AG `3F C0`, `0F F0`, `0F F0` at `3508–09`, `3548–49`, `3588–89`. M5’s callback uses the same line count for three output records and calculates separate gains. Long maps to `3500/3508/350A`. **[inferred]** Middle maps to `3580/3588/358A` and Short to `3540/3548/354A`. The ELF verifies the named roles and the module verifies the bases. The remaining link is the host’s population of the address-descriptor slots passed by pointer. Module, M5 symbol 5660 and symbols 56–62 (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/pair_mode0_module.bin`) · ELF, PCs `0x654C–0x6794` (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`) |

Ordinary group-0 hold on OV48B, OV64B and OV50X uses **`0x3208=00 → 10 → A0`** for start, end, launch. Aito OV32B has an **empty ordinary hold callback**. Its `01 → 11 → A1` sequence wraps test-pattern writes at `0x50C1/0x50C2`. On OV50X the verified dynamic `E0/E1` writes target **`0x3288`**. The supplied evidence does not establish the proposed family-wide distinction “`0x3208=A0` fast launch, `0x3208=E0` delayed launch.” OV48B hold (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/ov48b_mipi_raw/ov48bmipiraw_Sensor.c:1377`) · OV64B hold (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/ov64b_mipi_raw/ov64bmipiraw_Sensor.c:1135`) · Aito callback (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/mot_aito_ov32b_mipi_raw/ov32b_mipiraw_Sensor.c:490`) · Aito test pattern (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/mot_aito_ov32b_mipi_raw/ov32b_mipiraw_Sensor.c:561`) · [OV50X fixed tables](../OV50X/ov50x_17u_full.json#L89)

## 4. Xiaomi OV50X — all 43 CamX modes

Symbol **73** starts at module offset **`0x107EF9`** and contains 43 records of **484 bytes**. In each record, the stream-list count/reference starts at `+0x24`, FPS at `+0x50`, and register-table count/reference at `+0x98`. The table below gives each mode’s **primary delivered dimensions**, declared binning per axis, image stream depths, and auxiliary data types. A `10+10` or `14+10` entry has two image-sized streams. Auxiliary `19` and `1D` denote hexadecimal DTs `0x19` and `0x1D`. Raw module, symbol 73 (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/pair_mode0_module.bin`) · [43-mode decode](../OV50X/ov50x_17u_full.json) · Independent upstream mode-table reader (`corpus/sony/raw/y_g_jiang_ov50x_17u/tools/native50_qbayer/test_patch_module.py:9`)

| Mode(s), in listed order | Primary dimensions, same order | Declared FPS | Bin | Image bits | Aux DT | Classification |
|---|---|---:|---:|---|---|---|
| 0, 11 | both 8192×6144 | 30 | 1 | 10 | — | Full 50MP. M0 is the patched native route. M11 also contains `5000=5F` |
| 1, 12 | 4096×3072, 4096×2304 | 30 | 2 | 10 | 19 | Binned |
| 2, 13 | 4096×3072, 4096×2304 | 30 | 1 | 10 | 19 | Crop |
| 3, 14 | 4096×3072, 4096×2304 | 30 | 1 | 10 | — | Crop, `5000=DF` |
| **4, 15** | **4096×3072, 4096×2304** | **30.05798** | 2 | **14** | 19, 1D | DCG family |
| **5, 16** | **4096×3072, 4096×2304** | **30.03966** | 2 | **14+10** | 19, 1D | LOFIC+DCG family |
| 6, 17 | 4096×3072, 4096×2304 | 30 | 2 | 10+10 | 19 | Dual RAW10 |
| **7, 18** | **4096×3072, 4096×2304** | **30.04491** | 1 | **14** | 19 | 2× in-sensor crop, DCG family |
| 8, 19 | 4096×3072, 4096×2304 | 30.05455 | 2 | 10+10 | — | Dual binned |
| 9, 20 | 4096×3072, 4096×2304 | 30 | 2 | 10+10 | 19 | Dual binned, alternate FLL bank |
| 10, 21 | 4096×3072, 4096×2304 | 30 | 1 | 10+10 | — | Dual crop, alternate FLL bank |
| 22 | 8192×4608 | 30 | 1 | 10 | — | Full-width widescreen |
| 23 | 4096×3072 | 60 | 2 | 10 | 19 | 12.58MP binned |
| 24 | 4096×2560 | 60 | 2 | 10 | 19 | Binned |
| 25 | 4096×2560 | 60 | 1 | 10 | 19 | Crop |
| **26** | **4096×2560** | **60.08060** | 2 | **14** | 19, 1D | DCG family |
| **27** | **4096×2560** | **60.15077** | 2 | **14+10** | 19, 1D | LOFIC+DCG family |
| 28 | 4096×2560 | 60 | 2 | 10+10 | 19 | Dual RAW10 |
| **29** | **4096×2560** | **60.12651** | 1 | **14** | 19 | 2× in-sensor crop, DCG family |
| 30 | 3200×2400 | 30 | 1 | 10 | 19 | Crop |
| **31** | **7680×4320** | **30.05079** | 1 | 10 | 19 | 8K30 |
| **32** | **4096×2304** | **120** | 2 | 10 | 19 | 4K-width 120 |
| **33, 34** | **1920×1080, 1280×720** | **480** | 4 | 10 | 19 | High-speed 1080p and 720p |
| 35, 36 | 2048×1536, 2048×1152 | 30 | 4 | 10 | 19 | 4× binned |
| 37, 42 | both 5888×4416 | 30 | 1 | 10 | 19 | Crop |
| 38 | 2048×1536 | 30 | 2 | 10 | 19 | 2× binned |
| 39 | 3072×2304 | 30 | 1 | 10 | 19 | Crop |
| **40** | **4096×3072** | **30** | 2 | **10** | 19 | Same ordered sensor settings as M5, different stream declaration |
| **41** | **4096×2304** | **60.15077** | 2 | **14+10** | 19, 1D | Widescreen LOFIC+DCG family |

The DCG/LOFIC names describe the project’s operating families. The image dimensions, bit depths, DTs and rates above are direct module fields. In particular, M15/M16 deliver **9.44MP**, M26/M27 deliver **10.49MP**, and M41 delivers **9.44MP**. Only the 4096×3072 members deliver **12.58MP**. The project’s session code distinguishes a `14+10` DCG request from one that also sets `enableLofic`. Its `module_reference.json` explicitly distinguishes the SmartAE `sensor_mode` enum from the DCG enum. `recipe.json`’s single-timepoint experiment uses `sensor_mode=[17]`. That recipe value cannot identify CamX M17 as the LOFIC RAW14 mode. HDR session code (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/src/local/jc/mainraw/HdrMode.java`) · Reference warning (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/module_reference.json:5`) · SmartAE recipe, `AlgoType_SE.LIST[5]` (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/recipe.json`)

### M4 → M5 — complete ordered difference

Both tables contain 202 records. Their bases are **M4 symbol 4535 at `0x11B5B2`** and **M5 symbol 5660 at `0x11F6C6`**. Indices below are zero-based. Every changed record is accounted for. Raw tables (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/pair_mode0_module.bin`) · [Extracted M4](../OV50X/ov50x_17u_full.json#L18372) · [Extracted M5](../OV50X/ov50x_17u_full.json#L20365)

| Record index | Sensor address(es) | M4 → M5, hex |
|---:|---|---|
| 0 | `3288` | `02 → 03` |
| 1 | `FFFF` | 929-value payload in both. **173 positions differ**. Value symbols `4544 → 5669` |
| 2 | `3288` | `12 → 13` |
| 26, 28, 34 | `3494`, `3586`, `37E4` | `07→06`, `7C→7F`, `20→15` |
| 47–48 | `380C`, `380D` | `07 58 → 0B 80`, HTS **1880 → 2944** |
| 49–50 | `380E`, `380F` | `06 A6 → 04 3E`, table VTS **1702 → 1086** |
| 54 | `381F` | `6A → 43` |
| 75–78 | `3B51`, `3B52`, `3B53`, `3B54` | `FF FF FF FF → 09 78 09 CA` |
| 96 | `3F1F` | `00 → 20` |
| 114, 125 | `4697`, `480E` | `3F→1F`, `00→02` |
| 156–158 | `4BC1`, `4BC2`, `4BC3` | `40 1F C0 → 20 0F E0` |
| 166, 169–170 | `5002`, `50AE`, `50AF` | `75→7D`, `01→00`, `55→E1` |
| 180–181, 185 | `D05B`, `D063`, `D157` | `1D→25`, `1D→06`, `8A→82` |

Four observations constrain the interpretation.

- **The primary image stays RAW14.** M4 declares `4096×3072/0x2D`, `4096×768/0x19`, `512×768/0x1D`. M5 adds `4096×3072/0x2B` as stream type 5 and retains the other three. `0x4808=43`, `0x4813=50`, `0x4836=54`, and `0x5000=2F` are identical in this pair. [M4 and M5 stream descriptors and writes](../OV50X/ov50x_17u_full.json#L18372)
- **Several changes repeat across aspect ratios and rates.** M15→M16 repeats the same 26-key difference. M26→M27 changes 24 keys. Both 60-FPS tables omit the `0x3288/0xFFFF/0x3288` prefix. The `0x480E` bit-1 and `0x5002` bit-3 transitions are verified. Calling either bit **LOFIC enable** is **[inferred]**. Raw symbols 16775, 17900, 33599 and 34709 (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/pair_mode0_module.bin`)
- **Nominal FLL and literal VTS differ.** M4/M5 descriptor FLLs are **1699/1085**, while the tables write **1702/1086**. M27 declares **542** and writes **543**. Calculations using one field should identify which one they use. [Full decode, `fll` and `regs` for M4/M5/M27](../OV50X/ov50x_17u_full.json)
- **M40 rules out identifying the declared image DT solely from this register list.** M5 and M40 have identical resolved mode-setting records, including the 929-value payload. M40 declares RAW10 plus `0x19`, a 2.4-GHz output clock and FLL 1086. M5 declares RAW14+RAW10 plus `0x19/0x1D`, a 1,714,285,714-Hz output clock and FLL 1085. Other CamX configuration or dynamic state must be considered before attributing the delivered format to a single sensor bit. Raw symbols 5660 and 76767 (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/pair_mode0_module.bin`)

### RAW10 → RAW14 — what the values establish

M1→M4 changes **46 final-value keys**. The most diagnostic changes in that comparison are `0x4808:54→43`, `0x4813:10→50`, `0x4745:34→30`, `0x5002:40→75`, `0x5016:01→21`, and `0x3E81:00→10`. Timing changes at `0x37E4`, `0x380C–0x380F`, and `0x381F` accompany them. **No `0x30xx` or `0x40xx` final-value key differs in the entire seven-mode comparison.** M4→M6 changes `0x4808` and `0x4813` back to `54` and `10`, although M6 retains M4’s `0x3288` values and the identical `0xFFFF` payload. Across all 43 modes M40 shares the `43/50` pair with every RAW14 primary. The values establish a mode association. A named MIPI DT bitfield is **[inferred]**. Seven-mode diff (`corpus/sony/extracted/ov50x_17u_analysis_pack.json:45`) · [All modes](../OV50X/ov50x_17u_full.json)

### Stock remosaic → native 50MP Quad Bayer

The strongest single-register result is **M0 `0x5000: DF→5F`**. Symbol 91, record 165, has address `0x5000` at file offset `0x10F772`. The patch replaces its **value reference** at `0x10F77A` from symbol **920** (`DF`, file `0x110F56`) to **13160** (`5F`, file `0x1181BE`), then updates the trailer CRC. The upstream test compares every mode record and asserts that exactly this one value changes. M0 retains `8192×6144`, RAW10, 30 FPS. The capture script also switches CamX remosaic settings. This establishes the sensor-table change and its role in the project’s native capture route. Generalizing the bit to other sensors or all other OV50X modes remains **[inferred]**. Patch (`corpus/sony/raw/y_g_jiang_ov50x_17u/tools/native50_qbayer/patch_module.py:26`) · All-mode comparison test (`corpus/sony/raw/y_g_jiang_ov50x_17u/tools/native50_qbayer/test_patch_module.py:42`) · Capture configuration (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/native50_capture.sh:23`)

## 5. OV50X dynamic controls and the unity ELF

### Three patch sites

The two binaries have identical file length. The patch extends the executable `PT_LOAD` file and memory sizes from `0x38F8` to `0x3940`, covering two conditional stubs. The table gives **ELF file offsets/PCs**. These are distinct from sensor addresses. Patch implementation (`corpus/sony/raw/y_g_jiang_ov50x_17u/tools/lofic_unity/patch_sensor.py:33`) · Patch tests (`corpus/sony/raw/y_g_jiang_ov50x_17u/tools/lofic_unity/test_patch_sensor.py`) · Distributed ELF (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`)

| PC | Stock instruction | Distributed behavior |
|---|---|---|
| `0x4E08` | `0x52A7FC63`, load float bits `0x3FE30000` into `w3` | `0x14000ABE`, branch to `0x7900`. Test mode at `[x21+0x18]`. Select `0x3F800000` for M5 and `0x3FE30000` otherwise. Return to `0x4E0C` |
| `0x4E10` | `0x528038C8`, load `454` into `w8` | `0x14000AC4`, branch to `0x7920`. Select `256` for M5 and `454` otherwise. Return to `0x4E14` |
| `0x4E50` | `0x7107183F`, `cmp w1,#454` | `0x6B08003F`, `cmp w1,w8`. The following conditional select enforces the selected floor |

The Short AG calculation stores its result at `[x20+0x14]`. The log call at `0x4F0C/0x4F54` passes that field as **Short AG** to the Long/Middle/Short format string at `.rodata 0x117D`. All three M5 sensor digital-gain outputs are unity, stored as `1.0f` and `0x0400` at `0x4C24`, `0x4938`, and `0x4E24`. The fill routine encodes each as `01 00 00`. ISP gain is a separate calculation. ELF, `CalculateExposure` at `0x4030`, `FillExposureSettings` at `0x55D0` (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`)

### Register addresses versus numeric immediates

Of the 34 entries in `ov50x_so_reg_contexts.json`, **22 load sensor-register addresses and 12 load numeric constants**. The analysis pack additionally includes halfwords from `movk` instructions. The ELF’s compressed `.gnu_debugdata` resolves local callback names that the pack assigns to `unknown`. The register test was whether the value reaches the address field of a CamX output record. The observed records have stride `0x28`, address at `+0x00`, and value at `+0x18`. [Context JSON](../OV50X/ov50x_so_reg_contexts.json) · Immediate scanner (`corpus/sony/analyze_ov50x_so.py`) · Raw ELF (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`)

| Address | ELF evidence | Verified dynamic use |
|---|---|---|
| `0x38A8–0x38AA` | `FillExposureSettings`, PCs `571C/5728/5734` | Frame length, high/middle/low bytes, selected for M9/M10/M20/M21 |
| `0x3840` | `5E9C`, then `5EB4–5ED4` | High frame-length byte on the other path. Descriptor supplies middle address `0x380E`, with low address `0x380F` |
| `0x3288` | `6084`, `60AC` | Emits `E0` for M9/M20 and `E1` for M10/M21 on this branch |
| `0x3208` | `60CC`, address stores `60E0/60FC/6294` | Emits `11`, `02`, `12` in the traced multi-group sequence |
| `0x3209/0x320A/0x320B/0x320D/0x320E` | `5A88`, `6218`, `6230`, `6244`, `6284`, `62C4` | Completed tail emits `3209=00`, `320A=01`, `320B=01`, `320D=92`, `320E=A1`. No `0x320C` write appears in this sequence. Individual bit names remain unverified |
| `0x4836` | `FillSensorModeSwitchSettings` at `6A90`, address load `6B10`, packing `6B14–6B44` | Packs a selector and table-mapped partner into two nibbles. The two-record branch admits M5/M16/M27. The string at `15EE`, referenced at `6C68`, describes long/short image switching. Static M41 writes `21` here, while M5/M16/M27 write `54` |
| `0x5D60–0x5D67` | `FillAutoWhiteBalanceSettings` at `6F60`, stores `6FE4–706C`, R/G/B log referenced at `70F0` | Four high-byte-first AWB pairs in **B, G, G, R** order, scaled by 1024. Both green pairs receive the same value |

The following entries have different meanings at the cited PCs. All are directly checkable in the same ELF. Sensor ELF (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`)

| Apparent address | PC(s) | Verified operand use |
|---|---|---|
| `0x0100` | `4604`, `47C4`, `493C`, `4BD4`, `516C`, `5278`, `5578`, `5594`, `5D4C` | Gain arithmetic or lower bound. The module separately contains genuine stream writes to `0x0100` |
| `0x3FC0` | `47C0`, `4BD0` | Gain ceiling, decimal 16,320, or `63.75×` at 256 units per × |
| `0x4004` | `7164` | OTP buffer-length threshold. With sufficient data, `ConvertSensorCGRatio` reads big-endian fields at **buffer offsets** `0x4001` and `0x4003` |
| `0x3406` | `40B4`, `575C` | Upper halfword of mode mask `0x340680D0`, consumed by `tst` |
| `0x40AE`, `0x4151` | `7178/717C`, `71C8/71D8` | Upper halves of floating-point defaults `0x40AE6666` ≈ 5.45 and `0x4151999A` ≈ 13.1 for the CG and LOFIC ratios |
| `0x3020`, `0x4163`, `0x4168` | `7318`, `7328`, `73E4` | OIS selector-mask component, then components of doubles `10,000,000.0` and `13,000,000.0` used with line-readout time |

The OTP log is at `.rodata 0x1366`, referenced at `0x7294`. The implementation computes CG from `8192 / BE16(buffer+0x4001)` and LOFIC from `BE16(buffer+0x4003) / (128 × selectedCG)`, with validity checks and fallbacks. This identifies separate evidence for **OTP ratio conversion**, **AWB register programming**, and **gain arithmetic**. Assigning all three to a `0x5Dxx` OTP page would obscure the actual data flow. ELF, `ConvertSensorCGRatio` at `0x7160` (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/lofic_mode5_unity.so`)

### Initialization and fixed tables

Initialization is reachable through the 892-byte `SensorDriverData` object at module file `0x107048`. Its init reference leads through symbols **80205 → 80207 → 80208**. Symbol 80208 starts at `0x1F5F4A` and contains **1,697 records**. This pointer chain independently verifies the extractor’s identification of the largest unused register table as `initSettings`. Raw module (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/pair_mode0_module.bin`) · Extractor’s selection rule (`corpus/sony/decode_ov50x_full.py`)

| Fixed table | Symbol | Ordered sensor writes, hex |
|---|---:|---|
| Stream on | 80121 | `0100=01` |
| Stream off | 80127 | `0100=00, 3208=00, 300A=56, 3208=10, 3208=01, 300B=50, 3208=11, 3208=02, 300C=58, 3208=12` |
| Group hold on | 80178 | `3208=00` |
| Group hold off | 80184 | `3208=10, 3208=A0` |

All four tables match the raw descriptors at `SensorDriverData+0x230`, `+0x23C`, `+0x248`, and `+0x254`. [Fixed-table decode](../OV50X/ov50x_17u_full.json)

## 6. Extraction errors that affect the audit

| Extraction result | Raw-source correction |
|---|---|
| Matrix ranks `0x7FFF` for 14 sensor rows and `0xFFFF` for eight | The named matches include `*_VTS_MAX` **values**. OV01A10 uses `0xFFFF` in blanking-limit arithmetic. Separately, OV50X really has an array-valued record keyed `0xFFFF`. Its binary representation is verified, while its physical bus semantics remain unresolved. [Matrix rankings](omnivision_corpus_matrix.json#L125) · OV01A10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov01a10.c:456`) · OV50X array record (`corpus/sony/extracted/ov50x_17u_analysis_pack.json:1375`) |
| OV05C10 contributes `0x0100` | `OV05C10_MAX_DIG_GAIN=0x100` means **4× digital gain**. The actual digital-gain register starts at page 1 offset `0x21`, and `0x40` means 1×. OV05C10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov05c10.c:50`) |
| Matrix calls `0x0078` a dynamic OV64A40 register and `0xFF00` a Nice OV08D register | `0x78` is a value written to PLL multiplier register `0x0304`. `0xFF00` is a mask in a value expression for a write to byte offset `0x05`. OV64A40 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov64a40.c:3260`) · Nice OV08D (`corpus/sony/raw/moto_mtkcam_a16_extra/imgsensor/src-v4l2/common/mot_nice_ov08d_mipi_raw/mot_nice_ov08dmipiraw_Sensor.c:471`) |
| Matrix ID hints include `0x300A` or truncate six-digit prefixes | `0x300A` is frequently the probe **address**. OV02E10 and OV05C10 define four-byte IDs **`0x45025610`** and **`0x43055610`**. OV02E10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov02e10.c:36`) · OV05C10 (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov05c10.c:30`) |
| 21 of 45 rows have zero extracted table registers | The parser misses CCI-wrapped entries, byte offsets, and four-field records. OV5640 and both OV64A40 copies have real settings tables despite the zero count. The common-register ranking also omits the table-address set from its frequency calculation. Parser (`corpus/sony/extract_all_regs.py:8`) · Ranking (`corpus/sony/extract_all_regs.py:159`) · OV5640 table (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov5640.c:546`) · OV64A40 table (`corpus/sony/raw/linux_mainline/drivers/media/i2c/ov64a40.c:151`) |
| Flagship JSON truncates OV64B banks and includes inactive Nice fields | The nested-array match stops at the first `}`. On Nice, apparent `0100`, `4D12`, `4D13`, `387F` fields come from comments. Active streaming uses page 0 `A0=01/00`. Extractor (`corpus/sony/extract_flagship_details.py:41`) · OV64B declaration (`corpus/sony/raw/moto_mtkcam_a14/imgsensor/src-v4l2/common/ov64b_mipi_raw/ov64bmipiraw_Sensor.c:1016`) · Nice inactive fields (`corpus/sony/raw/moto_mtkcam_a16_extra/imgsensor/src-v4l2/common/mot_nice_ov08d_mipi_raw/mot_nice_ov08dmipiraw_Sensor.c:363`) · Nice stream-on (`corpus/sony/raw/moto_mtkcam_a16_extra/imgsensor/src-v4l2/common/mot_nice_ov08d_mipi_raw/mot_nice_ov08dmipiraw_Sensor.c:964`) |
| Analysis pack reports “134 differing registers” | Precisely **134 differing final-value address keys**. The dictionary drops earlier writes to repeated addresses. M4→M5 loses its first `0x3288` change in that representation, and one key represents 929 values. Comparison implementation (`corpus/sony/analyze_ov50x_so.py`) · [Full ordered records](../OV50X/ov50x_17u_full.json) |

## Appendix. All 134 OV50X difference keys

Each line lists one or more addresses followed by their common seven-value vector in **M0, M1, M4, M5, M6, M7, M27** order. Values are hexadecimal. `--` means the mode table omits the address. It does not imply that hardware reads zero. M0 is the **distributed, patched** module. The last line gives SHA-256 prefixes over the 929 byte-valued elements of each `FFFF` payload. The linked JSON contains every payload element. Raw register-table symbols in column order are **91, 1202, 4535, 5660, 6791, 7902, 34709**. Complete extracted vectors (`corpus/sony/extracted/ov50x_17u_analysis_pack.json:45`) · Raw symbols (`corpus/sony/raw/y_g_jiang_ov50x_17u/app/assets/pair_mode0_module.bin`)

```text
Address(es)                    M0 M1 M4 M5 M6 M7 M27
3288                           11 10 12 13 12 14 --
3494                           03 0B 07 06 07 03 06
3546                           74 7C 5D 5D 5D 55 5D
3586                           74 7C 7C 7F 7C 74 7F
36A5                           22 02 02 02 02 22 02
36AF                           00 00 99 99 99 00 99
36B0,45D0,46D0                 00 80 80 80 80 80 80
37E4                           2E 2A 20 15 1A 2A 15
3800,3890,4B3C,4B40,4B7C,4B80  00 00 00 00 00 08 00
3802                           00 00 00 00 00 06 01
3803                           00 00 00 00 00 00 F8
3804                           20 20 20 20 20 18 20
3806                           18 18 18 18 18 12 16
3807                           2F 2F 2F 2F 2F 2F 37
3808,388C                      20 10 10 10 10 10 10
380A,388E                      18 0C 0C 0C 0C 0C 0A
380C                           05 05 07 0B 09 05 0B
380D                           10 90 58 80 36 89 80
380E                           09 08 06 04 05 08 02
380F                           A5 C7 A6 3E 4D D2 1F
3811                           21 11 11 11 11 22 11
3813,388B                      18 0C 0C 0C 0C 18 10
381F                           9A 8C 6A 43 54 8D 21
3B51,3B53                      FF FF FF 09 05 FF 09
3B52                           FF FF FF 78 30 FF 78
3B54                           FF FF FF CA 60 FF CA
3B81,3B83,3B85                 50 14 14 14 14 50 14
3B87,3B8A,3B8D,3B97,3B9A       08 02 02 02 02 04 01
3B88,3B8B,3B8E                 70 1A 1A 1A 1A 70 C6
3B93,3B95                      51 15 15 15 15 51 15
3B98,3B9B                      6F 19 19 19 19 6F C5
3E81                           00 00 10 10 00 12 10
3F00                           02 02 02 02 02 06 02
3F1F                           00 00 00 20 20 00 20
3F40                           1A 1A 1A 1A 0C 1A 1A
3F46                           0A 0A 0A 0A 05 0A 0A
4506                           01 01 00 00 00 00 00
45CB                           7F 6E 6E 6E 6E 7F 6E
45CE,46CE                      02 03 03 03 03 03 03
4640                           10 08 08 08 08 08 08
4643,4703                      11 15 15 15 15 15 15
4649,4709                      04 20 20 20 20 20 20
468F                           24 24 24 24 36 24 24
4695                           00 00 00 00 10 00 00
4696                           19 19 1D 1D 19 19 1D
4697                           15 15 3F 1F 15 3F 1F
4699                           0A 0A 5A 5A 5A 0A 5A
46CB                           7F 7F 6E 6E 6E 7F 6E
4700                           01 01 08 08 08 01 08
4745                           34 34 30 30 34 30 30
4808                           54 54 43 43 54 43 43
480E                           00 00 00 02 00 00 02
4813                           10 10 50 50 10 50 50
4B3E,4B44,4B7E,4B84            00 00 00 00 00 06 00
4B3F,4B7F,4BBF                 00 00 00 00 00 00 FC
4B41                           40 40 40 40 40 00 40
4B42                           1F 1F 1F 1F 1F 10 1F
4B43                           C0 C0 C0 C0 C0 40 C0
4B45,4B85                      30 18 18 18 18 00 FC
4B46,4B86                      17 0B 0B 0B 0B 0C 0A
4B47,4B87                      D0 E8 E8 E8 E8 30 20
4B81                           40 20 20 20 20 00 20
4B82                           1F 0F 0F 0F 0F 10 0F
4B83                           C0 E0 E0 E0 E0 40 E0
4BC1                           08 40 40 20 40 08 20
4BC2                           00 1F 1F 0F 1F 00 0F
4BC3                           08 C0 C0 E0 C0 08 E0
4BC5                           08 18 18 18 18 08 FC
4BC6                           00 0B 0B 0B 0B 00 0A
4BC7                           08 E8 E8 E8 E8 08 20
4F00                           58 58 58 58 58 48 58
5000                           5F 2F 2F 2F 2F 5F 2F
5002                           40 40 75 7D 40 75 7D
5016                           00 01 21 21 21 01 21
50AE                           00 00 01 00 01 00 00
50AF                           00 00 55 E1 10 00 E1
6101                           01 01 01 01 01 21 01
62E0                           02 02 03 03 02 03 03
62E1                           98 98 94 94 98 94 94
6380                           01 01 03 03 01 03 03
6381                           00 00 04 04 00 04 04
6382                           40 40 00 00 40 00 00
D053                           18 08 18 18 18 00 18
D05B                           68 00 1D 25 1D 00 25
D063                           4C 0F 1D 06 1D 00 06
D06F                           35 0D 2E 2E 2E 00 2E
D0F3,D1DF                      0A 1B 00 00 00 12 00
D0F7,D1E3                      14 00 1B 1B 1B 13 1B
D157                           3C 37 8A 82 8A 3C 82
D15B                           98 46 47 47 47 9E 47
D8E3                           5A 5A 5A 5A 5A 59 5A
E4A7                           7D 7C 7B 7B 7B 83 7B
F067                           0E 0E 0E 0E 0E 2E 0E
F0AE                           09 09 09 09 09 01 09
F133                           20 00 20 20 20 30 20
F24C                           12 08 11 11 11 13 11
F24D                           14 0F 11 11 0F 0F 11
F26C                           92 B3 90 90 90 92 90
F26D                           90 B2 90 90 90 91 90
FFFF, payload SHA-256 prefixes:
  M0  0f8ba70bfcadcf80   M1  3176500b7221dbad   M4  ed70a21e3576ce9d
  M5  95e5b931700acafd   M6  ed70a21e3576ce9d   M7  6bd2970d5e29c96f
  M27 --
```
