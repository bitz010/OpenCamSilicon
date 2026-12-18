# Xiaomi Xiaomi 15 (dada) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

All 8 sensor module binaries decoded deterministically via the built-in qti-chromatix-v5 decoder with CRC32 OK: 4 lens types (front OV32B40 0x3242@0x300B, wide OVX9100 0x5650@0x300A, ultra S5KJN1 0x38E1@0x0000, tele S5KJN5 0x38E5@0x0000) x 2 suppliers (ofilm/sunny), 140 modes total (8+32+10+20 per lens). Dual-supplier pairs verified 1:1 identical in mode count, resolution, and HDR registers; only module-bin byte sizes differ marginally.

## 2. 逆向锚点与推理 / Anchors and Deduction

Chip IDs anchored at 0x300A/0x300B (OmniVision) and 0x0000 (Samsung); key static registers cross-mode-diffed: 0x3823 (0x04 normal / 0x06 DXG / 0x84 stagger), 0x5002+0x6A03 combine flip 0x41 vs 0x00 on wide M20, Sony 0x0112/0x0702 watched on tele/ultra; sibling .so strings ('DXG timing shortRealGain...', 'FillExposureSettingsFor2Stagger', 'ModeSwitch: SHDR Sensormode') confirm DXG-combine and Stagger2 branches.

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

2x RAW10 Type19 modes (wide M04/M11/M16/M22, tele M08) are SPLIT_DXG_2X10B, NOT On-Chip DCG14; plain VideoNight RAW14 M19 (0x3823=0x04, 0x5002=0x00) stays SINGLE_STREAM per Card 4 pitfall #2; no hardware LOFIC evidence on any of the 8 modules (only two gain paths), so no TCG_LOFIC/DCG_LOFIC label is claimed anywhere.

## 4. 硬件边界与极限 / Hardware Walls and Limits

Front OV32B40 maxAG 15.9x (~ISO 800 at 1x=50); wide OVX9100 binned maxAG 63.75x (~ISO 3188) with quad/ISZ modes capped at 15.94x; ultra S5KJN1 64.0x (~ISO 3200), quad 16x; tele S5KJN5 160.0x (~ISO 8000) binned, SHDR 80x, quad/ISZ 16x; all modes RAW10 except wide M19/M20 which are RAW14.

## 5. 最小验证闭环 / Minimal Verification Loop

CRC32 verified on all 8 containers during deterministic decode; finalize strict sanity gate re-checks every DCG/LOFIC label against Card 4 evidence rules; remaining live-device items: Camera2 RAW16 capture and I2C register readback on physical hardware.
