# Xiaomi 11 Ultra (star) 离线分析进度 / Progress

## 已完成 / Completed

- [x] 流式提取 HyperOS 2 OS2.0.7.0.UKACNXM vendor/odm 相机二进制并分离剔除 mars（小米 11 Pro）混入模块
- [x] 通过 ocs_atlas.py 内置 SM8350 Chromatix v3.0.1 原生解码器完整解码全部 4 颗物理镜头 38 档模式
- [x] 反汇编 star_semco_s5kgn2_wide.so 与双 IMX586 .so 锁定逐模式真实模拟增益硬钳位（16× vs 64×）
- [x] 结合三星 S5K 寄存器字典实锤 S5KGN2 M05/M06/M17 Smart-ISO Pro（ON_CHIP_DCG12）与 M07/M08 DOL2/3
- [x] 完成 2160px 中英双语模式介绍长图、交互式 HTML 与分析报告双进程一致性校验

## 未完成 / Not Started & Uncompleted

- [ ] 真机实拍 RAW/DNG 与 I2C dump 验证 Smart-ISO Pro（M05/M06/M17）实际高光宽容度与 ISO 映射
