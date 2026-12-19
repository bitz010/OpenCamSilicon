# OnePlus 13 (PJZ110) 离线分析进度 / Progress

## 已完成 / Completed

- [x] HTTP-Range streamed ONLY vendor+odm from official ColorOS 16 C.92 OTA (skipped 8.3 GB of unrelated partitions)
- [x] Added generic OPlus shifted Chromatix v5 auto-detection to ocs_atlas.py and decoded all 8 dodge* modules (179 modes, CRC32 OK)
- [x] Disassembled all 5 dodge*.so ARM64 drivers via ocs_so_audit.py and proved LYT-808 4x DCG12 & S5KJN5 4x DCG12 (LCG 20x -> HCG 80x)
- [x] Cross-checked /odm/etc/camera/CameraHWConfiguration.config & camera_engmode.xml to isolate retail 4 cameras vs 2 EVT leftovers
- [x] Passed ocs_atlas.py sanity --strict-final (errors=0 warnings=0) and rendered bilingual v2_unified deliverables

## 未完成 / Not Started & Uncompleted

- [ ] Physical OnePlus 13 (PJZ110) Camera2 RAW16 capture and I2C register readback verification
