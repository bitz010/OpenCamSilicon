# Xiaomi 13 Pro (nuwa) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

Firmware OS4.0.2.0.XMBCNXM (SM8550, Chromatix v3.5) decoded 4 sensor modules / 41 modes with zero skips: 23mm IMX989 wide (19 modes, OP 2015.9 MHz), 14mm S5KJN1 ultra-wide (6 modes), 75mm 3.2x S5KJN1 floating tele (11 modes), and 26mm OV32C front (5 modes). Bit-depth census: 40/41 modes are RAW10 (DT=0x2B), plus 1 RAW8 mode (OV32C M04 816x612 1-lane AON, DT=0x2A). Zero RAW12/14 modes exist in this build => no factory on-chip DCG14.

## 2. 逆向锚点与推理 / Anchors and Deduction

Anchor nuwa_semco_imx989_wide.bin + .so ARM64 CalculateExposure@0x3ee0. IMX989 baseline M01/M02: 0x3180/81=00/00, 0x31A4=0x00 (LN2 OFF across all 19 modes), 0x320B=0x01, 0x321C=0x00, and 0x3170/71/72 are never written. DOL3 M05/06/17/18 write 0x3180=01 + 0x3181=01 + 0x320B=00 with split CIT (0x0202=0x0A, 0x0224=0x00, 0x0225=0x28, 0x3163=0x40); DOL2 M12 writes 0x3180=01 + 0x3181=00 (0x0224=0x02, 0x0225=0x48), cross-verified by .so string persist.vendor.camera.imx989.DOL2Manual. IMX989 M03/04/15/16 are true 2x ISZ HW-RMSC (0x0900/01=00/11, 0x3205/06=01/01). S5KJN1 tele M07/M09 (2560x1920) write 0x0900=0x0111 (1x1) with center crop (2800,2112)-(5391,4063) => 8160/2560 = 3.19x (~3.2x ISZ, ~240mm equiv).

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

1) On-chip DCG14 & Split-DXG ruled out: 0x3170/71/72 never written anywhere in nuwa IMX989, 0x321C=0x00 everywhere, zero RAW12/14. 2) IMX989 M11 false-positive ISZ corrected: carries Cap 10 (ISZ_InSensorZoom) but is 2x2 full-FOV binning (8192x4608->4096x2304, 0x3205/06=00, AG 64x, only 2 reg diffs vs M02: 0x0110 & 0x3086) => SHDR linear seamless partner of M12 DOL2. 3) S5KJN1 tele M07/M09 DCG_Type19 ruled out as DCG: 1x RAW10 with 0x0702=0x00 and zero Samsung Smart-ISO regs, actually 3.2x ISZ. 4) LN2 ruled out: 0x31A4=0x00 in all 19 IMX989 modes. 5) Cap_35 clones (IMX989 M13-18, JN1 tele M05/06/09/10, JN1 ultra M04/05) have 0 register diffs vs their base modes. 6) OV32C M04 is RAW8 AON (not RAW10). 7) Codename 'nuwa' contains 'uw', fixed via token-boundary role inference.

## 4. 硬件边界与极限 / Hardware Walls and Limits

ARM64 .so CalculateExposure@0x3ee0 verified analog-gain ceilings (1x=ISO 50 reference): IMX989 wide 1.0-64.0x (ISO 50-3200) in binned/DOL/HFR modes and 1.0-16.0x (ISO 50-800) in Quad/2x ISZ (.so bitmask 0x18119 = M00/03/04/08/15/16), DG locked 1.0x; S5KJN1 tele/ultra 1.0-64.0x binned, 1.0-16.0x Quad & 3.2x ISZ (.so M00/M07=0x200), DG locked 1.0x; OV32C front .so hard-clamps AG at 0x0FF0 = 15.9375x (reported 15.9x, ~ISO 795) and hard-clamps DG to 1.0x (0x0400, overriding .bin 1.011x XML constant). Note: IMX989 physical silicon supports on-chip DCG16 RAW14 (verified on vivo X90 Pro via 0x0112/13=0E/0E + 0x3170/71/72=01/00/10 + 0x321C=02 + 0x7533/B8xx) and SM8550 camera.qcom.so natively supports CSIDataTypeRaw14, requiring coordinated .bin streamConfiguration DT=0x2D + LLP + 16x gain floor mod.

## 5. 最小验证闭环 / Minimal Verification Loop

CRC32 verified on all 4 .bin modules; full per-mode I2C register tables extracted and diffed across all 41 modes; ARM64 .so CalculateExposure@0x3ee0 disassembled for IMX989, S5KJN1 tele, and OV32C; cross-checked against Sony IMX989 and Samsung Common-Register-Map KB (strictly same-brand CMOS); strict-final sanity + dual-Chrome 2160px PNG + verification.json passed. Remaining live-device items: Camera2 RAW capture & I2C readback.
