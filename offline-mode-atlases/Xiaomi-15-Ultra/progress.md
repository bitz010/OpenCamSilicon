# Xiaomi 15 Ultra (xuanyuan) 离线分析进度 / Progress

## 已完成 / Completed

- [x] Deterministic Chromatix v5 decoding + CRC32 verification for all 7 physical sensor modules (204 modes)
- [x] Dual-supplier parity check (LYT900 + HP9 ofilm vs semco = 100% identical) and PDAF VC divergence check
- [x] 4-way cross-verification per Card 4: static register diffs, crossModeHdrDiffs, sibling .so strings, AISPS config + BABY_QUICK_INDEX cross-gen register tables
- [x] Strict anti-hallucination sanity (all 53 multi-stream modes carry hex evidence; no LOFIC/DCG overclaim) and bilingual HTML/MD rendering

## 未完成 / Not Started & Uncompleted

- [ ] Physical-device Camera2 RAW14/RAW10 capture and runtime I2C register readback (0x3170/0x3180/0x0262/0x3823) confirmation
- [ ] Official Sony/Samsung/OV vendor spec-sheet verification (offline: vendor spec unverified offline)
