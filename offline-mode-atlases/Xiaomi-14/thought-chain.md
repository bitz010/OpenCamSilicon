# Xiaomi 14 (houji) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

6 sensor module binaries (wide OVX9000 x2 sunny, tele S5KJN1 x2 ofilm/sunny, ultra S5KJN1 sunny, front OV32B40 sunny) decoded deterministically via the built-in qti-chromatix-v3 decoder with CRC32 OK on every container; 125 modes total (wide 42 x2, tele 11 x2, ultra 9, front 10). Dual-supplier wide pair (wide vs wide_ii) and tele pair (ofilm vs sunny) verified byte-identical across ALL mode columns (resolution/bit-width/stream-count/fps/analog-gain/hdrCategory) and identical exposureControlInfo, so no supplier-specific VC/register divergence exists on this device.

## 2. 逆向锚点与推理 / Anchors and Deduction

Chip IDs anchored at 0x300A/0x300B (OmniVision: OVX9000=0x5650, OV32B40=0x3242) and 0x0000 (Samsung S5KJN1=0x38E1). Key static registers cross-mode-diffed against same-geometry baseline: 0x3823 (0x04 normal / 0x06 DCG-combine / 0xC4 3-exposure Stagger), 0x5002+0x6A03 combine flip (0x41 vs 0x00), 0x3506/0x350D gain-timing. Sibling wide .so ARM64 strings 'dcg combine mode' + FillCGRatioSettings/sensorCGratio/needWriteCGRatio confirm the DXG/DCG-combine shared-CIT callback; 'Stagger batch exposure Long/Middle/Short' confirms the 3-Stagger callback; Samsung 0x0702 watched on tele/ultra.

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

Do NOT equate 1x RAW14 with DCG: OVX9000 M02/M03/M06/M12/M15/M18/M21/M28/M32/M34/M36 are plain single-stream RAW14 (0x3823=0x04, 0x5002=0x00, 0x6A03=0x00) and stay SINGLE_STREAM. Only the 8 modes carrying 0x3823=0x06 + 0x5002=0x41 + 0x6A03=0x41 are true ON_CHIP_DCG14. The 3x RAW14 modes (0x3823=0xC4, IMG=3) are STAGGER3_DOL3, NOT DCG. No hardware LOFIC evidence (only 2 gain paths), so the LOFIC_Cand cap on M39/M41 is deliberately NOT upgraded to DCG_LOFIC/TCG_LOFIC. Front OV32B40 M07 (2x RAW10, SHDR) stays STAGGER2_DOL2.

## 4. 硬件边界与极限 / Hardware Walls and Limits

Wide OVX9000 binned maxAnalogGain 63.75x (~ISO 3188 at 1x=ISO 50); its quad/ISZ modes capped at 15.9375x (~ISO 797). Front OV32B40 maxAG 15.9x (~ISO 797). Tele S5KJN1 binned 64.0x (~ISO 3200); ultra S5KJN1 64.0x; both quad/ISZ capped at 16x. All 8 ON_CHIP_DCG14 wide modes run at the 63.75x analog-gain ceiling; nominal 1x = ISO 50.

## 5. 最小验证闭环 / Minimal Verification Loop

CRC32 verified on all 6 containers during deterministic decode; finalize strict sanity gate re-checks every ON_CHIP_DCG14 label against Card 4 evidence rules (register flip + sibling .so/callback + cross-generation KB table + vendor spec) and enforces non-empty evidenceNote + reviewStatus=REVIEWED on all 125 modes. Remaining live-device items: Camera2 RAW16 capture and I2C register readback on physical hardware.
