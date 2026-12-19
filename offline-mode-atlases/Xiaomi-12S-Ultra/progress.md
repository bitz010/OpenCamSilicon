# Xiaomi 12S Ultra (thor) 离线分析进度 / Progress

## 已完成 / Completed

- [x] Deterministic Chromatix v3 decoding and CRC32 verification for all 4 lens modules (49 modes, 0 skipped)
- [x] Cross-mode register diff and sibling .so HDR string verification for DOL/Stagger vs DCG classification
- [x] Strict physics and anti-hallucination sanity gate pass plus bilingual HTML/MD/PNG rendering

## 未完成 / Not Started & Uncompleted

- [ ] On-device Camera2 RAW capture and I2C readback to confirm 0x3180/0x3181 DOL enable and resolve the M11 dual-stream behavior
- [ ] Calibrated Camera2 ISO 100 (K_ISO) mapping, which lives in tuning/EEPROM rather than the offline .bin gain multipliers
