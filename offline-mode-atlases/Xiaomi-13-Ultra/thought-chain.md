# Xiaomi 13 Ultra (ishtar) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

Firmware OS4.0.2.0.XMACNXM (SM8550, Chromatix v3.5) decoded 5 sensor modules / 62 modes with zero skips: 23mm IMX989 wide (23 modes, OP 2399.9 MHz), 12mm IMX858 ultra-wide (12 modes), 75mm 3.2x IMX858 tele (9 modes), 120mm 5x IMX858 periscope (12 modes), and 26mm OV32C front (6 modes). Bit-depth census: 61/62 modes are RAW10 (DT=0x2B), plus 1 RAW8 mode (OV32C M04 816x612 1-lane AON, DT=0x2A). Zero RAW12/14 modes exist in this build => no factory on-chip DCG14.

## 2. 逆向锚点与推理 / Anchors and Deduction

Anchor ishtar_semco_imx989_wide.bin + three IMX858 .so CalculateExposure@0x3ee0. IMX989 M01/M02/M07/M10/M14/M15/M22 preload 0x3172=0x04 and 0xB804/B83C/B874=008C/0096/00A0, but hold 0x3170=0x00 and 0x321C=0x00 (DCG merge OFF). DOL3 M05/06/18/19 write 0x3180=01 + 0x3181=01 + 0x320B=00 with split CIT (0x0202=0x0C, 0x0224=0x00, 0x0225=0x30, 0x3163=0x80); DOL2 M11 writes 0x3180=01 + 0x3181=00 (0x0224=0x02, 0x0225=0xB0), cross-verified by .so string persist.vendor.camera.imx989.DOL2Manual. All ISZ modes on IMX989 (M03/04/13/16/17/21) and IMX858 (ultra M07/11, tele5x M03/04/10/11) enable on-chip HW-RMSC (0x3205=0x01).

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

1) On-chip DCG14 & Split-DXG ruled out: 0x3172=0x04 is a disabled preload (0x3170=0x00, 0x321C=0x00 everywhere, zero RAW12/14). 2) IMX989 M10 false-positive ISZ corrected: carries Cap 10 (ISZ_InSensorZoom) but is 2x2 full-FOV binning (8192x4608->4096x2304, 0x3205/06=00, AG 64x, only 2 reg diffs vs M02: 0x0110 & 0x3086) => SHDR linear seamless partner of M11 DOL2. 3) IMX858 32x per-mode template trap fixed: .bin resolutionData carried stale 32x, but ARM64 .so@0x3f08/0x3f34/0x4014 hard-clamps input AG at float64 0x4036600000000000 = 22.375x => 10-bit code 978 (0x03D2) = 22.26x (ISO 50-1113), matching module maxAnalogGain=22.3776x. 4) LN2 ruled out across all 4 Sony modules: IMX989 0x31A4=0x00 (all 23 modes) and IMX858 0x3144=0x00 (all 33 modes). 5) Cap_35 clones have 0 register diffs vs base modes; OV32C M04 is RAW8 AON.

## 4. 硬件边界与极限 / Hardware Walls and Limits

ARM64 .so CalculateExposure@0x3ee0 verified analog-gain ceilings (1x=ISO 50 reference): IMX989 wide 1.0-64.0x (ISO 50-3200) binned/DOL/HFR and 1.0-16.0x (ISO 50-800) Quad/ISZ, DG locked 1.0x; IMX858 ultra/tele3x/tele5x 1.0-22.26x (reg 0x03D2, input clamp 22.375x, ISO 50-1113) in binned/HFR modes and 1.0-8.0x (reg 0x0380, ISO 50-400) in Quad/ISZ (.so bitmasks: tele3x M00; ultra 0x881 = M00/07/11; tele5x 0xC19 = M00/03/04/10/11), DG locked 1.0x; OV32C front .so hard-clamps AG at 0x0FF0 = 15.9375x (reported 15.9x, ~ISO 795) and DG at 1.0x (0x0400). Note: IMX989 silicon supports on-chip DCG16 RAW14 (live-verified on vivo X90 Pro) and SM8550 camera.qcom.so natively supports CSIDataTypeRaw14, requiring coordinated .bin streamConfiguration DT=0x2D + LLP + 16x gain floor mod.

## 5. 最小验证闭环 / Minimal Verification Loop

CRC32 verified on all 5 .bin modules; full per-mode I2C register tables extracted and diffed across all 62 modes; ARM64 .so CalculateExposure@0x3ee0 disassembled for IMX989, all three IMX858 lenses, and OV32C; cross-checked against Sony IMX989 & Common-Register-Map KB (strictly same-brand CMOS); strict-final sanity + dual-Chrome 2160px PNG + verification.json passed. Remaining live-device items: Camera2 RAW capture & I2C readback.
