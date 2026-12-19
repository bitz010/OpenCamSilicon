# Xiaomi 10 Ultra (cas) 离线分析进度 / Progress

## 已完成 / Completed

- [x] 通过非 A/B MIUI OTA 流式拉取 vendor.new.dat.br + odm 并提取全部 5 颗物理镜头 .bin 与 ARM32 .so
- [x] 通过 ocs_atlas.py 内置 SM8250 Chromatix v2.0.0 原生解码器无损解码全部 5 颗镜头 21 档模式
- [x] 反汇编 32 位 ARM ov48c_cas.so 与 cas_imx586.so 锁定 OV48C 4.4× 黄金 DCG 比率、15.5× vs 62× 钳位与 IMX586 16× vs 64× 钳位
- [x] 精准区分 OV48C M01（单帧 DCG12）、M07/M08（2/3 曝外置 Stagger）与 M09/M10（2 曝片上合成 SHDR 12/14-bit）
- [x] 完成 2160px 中英双语模式介绍长图、交互式 HTML 与分析报告双进程一致性校验

## 未完成 / Not Started & Uncompleted

- [ ] 真机实拍 RAW/DNG 验证 OV48C M01（DCG12）与 M10（片上 14-bit SHDR）实测动态范围与基准 ISO
