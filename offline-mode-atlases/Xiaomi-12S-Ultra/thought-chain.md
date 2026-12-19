# Xiaomi 12S Ultra (thor) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

Decoded 4 lens modules from the Xiaomi 12S Ultra (codename thor, SM8475) HyperOS 3 / Android 15 vendor+odm firmware: wide IMX989 (chip ID 0x0989, 20 modes), tele5x IMX586 (0x0586, 11 modes), ultra IMX586 (0x0586, 11 modes), front OV32C (0x0000, 7 modes) = 49 modes total, 0 skipped. All four are qti-chromatix-v3 containers parsed by Parameter Parser V3.4.0 with CRC32 verified.

## 2. 逆向锚点与推理 / Anchors and Deduction

Static register diff against same-sensor baselines plus the BABY_QUICK_INDEX.md Sony IMX989 row anchor the DOL verdict: DOL stagger enable 0x3180/0x3181 = 01/01 (3-exposure) on M05/M06/M17/M18 and 01/00 (2-exposure) on M19, with per-slot CIT split across 0x0202/0x3162/0x0224. The DCG triplet 0x3170/0x3171/0x3172 is absent in all 20 wide modes and 0x0112=0x0A (RAW10, not 0x0E), so there is no on-chip DCG14. Sibling .so strings corroborate: camera.qcom.so carries stagger and 3584x1512, chi.override.so carries isStaggeredHDR and DOL2Manual, and the wide .so sensorParts lists IMX989.

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

Ruled out on-chip DCG14 and Split-DXG for every lens: no 0x3170/0x3171/0x3172 triplet, 0x321C=0x00 and 0x0112=0x0A on IMX989, while IMX586 tele5x/ultra and OV32C front have imageStreamCount=1 on all modes. Pitfall guards applied: OEM Cap_21 on M11 does not imply DCG because DOL enable 0x3180/0x3181=00/00 and the second stream is a 42-line IMAGE_LONG strip, so M11 is UNKNOWN_NEEDS_LIVE_TEST; the DCG_Type19 capability on ISZ modes M03/M15 is not register-confirmed on-chip DCG.

## 4. 硬件边界与极限 / Hardware Walls and Limits

Per-lens analog gain ceilings (nominal 1x = ISO 50): wide IMX989 global maxAG = 64.0x (nominal ISO 50-3200) with quad/remosaic AG capped at 16.0x; tele5x IMX586 and ultra IMX586 global maxAG = 64.0x (ISO 50-3200); front OV32C global maxAG = 15.9x with maxDigitalGain = 1.011 (ISO 50-795). Only M11 reaches 14-bit (3584x1952); every other mode is 10-bit RAW10 except front M05/M06 which are 8-bit low-resolution. No LOFIC evidence on any lens.

## 5. 最小验证闭环 / Minimal Verification Loop

Deterministic CRC32 verified all 4 chromatix-v3 sensor bins; ocs_atlas.py finalize strict sanity gate returns VERDICT=PASS with markAllReviewed and per-mode register evidence for every imageStreamCount>=2 mode. Remaining live-device verification items: Camera2 RAW14/RAW16 capture, I2C readback of the 0x3180/0x3181 DOL enable and 0x3170-0x3172 DCG triplet, and the true on-sensor behavior of the M11 dual-stream construct.
