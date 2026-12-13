# Xiaomi 18 (`venice` · SM8950 `art`) 离线逆向进度日志 / Progress Log

> **Last Updated**: 2026-12-13  
> **Verification Status**: `offline_only`（纯原厂 OTA 固件离线逆向 + ARM64 指令级回放，**尚未实机测试**）  
> **Firmware Baseline**: `OS4.0.6.0.XEQCNXM`（SM8950 `art`，1,835/1,835 原厂相机文件 SHA-256 校验通过）  
> **Atlas Standard**: `v2_unified`（中英双语交互网页 + 点击模式号直看 Fill 写列 + 双语 2160px 超清长图）

---

## 1. Completed / 已完成（纯离线固件级）

- [x] **全套原厂相机固件提取与校验**：完整归档 6 份 `sensormodule`、6 份驱动 ELF、6 份 `com.qti.tuned.venice_*.bin` 与 `camera.qcom.core.so`（1,835/1,835 SHA-256 一致，全部 BIN CRC64 通过）。
- [x] **4 镜头 / 6 模组 / 8 张 Selector / 161 档全量解码与 21,224 次 ARM64 回放**：覆盖主摄 `wide_a/b`（`0xBF89` CS590XS）、长焦 `tele_a/b`（HP5 `0x1B75`）、超广 `ultra_a`（`0x504D` OV50M 候选）、前摄 `front_a`（`0x5144` OV51D 候选），1,191,678 个标量重解零差异、130,007 项 schema 对照全过。
- [x] **关键勘误与硬件 LOFIC 边界实锤**：证实小米 18 **无硬件 LOFIC**（`0xBF89` M05/M08 仅 DCG+VS，底码 `0x0080 = 1×`）；发现主摄 `wide_a/b` v0 在 `M05` 存在 `ADC 0 / 1` 差异并分表保留；确认 `M23 4K120` Fill 仅写单组 AG；厘清 HP5 BIN 主槽声明（`0x0226/0x0206`）与原厂 Fill 默认实写（`0x0202/0x0204`）及 AEB LUT 行为；保留超广 `0x504D` 与 SmartAE `OV51D` 文案冲突；核实 6 份 ELF `.text → .plt` 间隙（主摄 12 B、长焦 0 B、超广 4 B、前摄 8 B）。
- [x] **双语 `v2_unified` 14 列交互网页与中英双版 2160px 超清图验收通过**：HTML 161 行（内置 `中文 / EN` 一键切换、`?lang=en`、点击模式号直看双语 Fill I²C 写列与第 13 列直读 `实写 ISO 区间 / DCG16`），0 死链、0 外部请求；中文长图 `2160 × 23292 px`（117 行）与英文长图 `2160 × 23285 px`（117 行）均通过双 Chrome 进程像素级一致校验、79,150 字形零溢出（[verification.json](verification.json)）。

---

## 2. Not Started / Uncompleted / 未开始与待实机验证

- [ ] **真机基线探测与 Camera2 枚举验证**：尚未在实机运行 `dumpsys media.camera` 或无头 `camera2ndk` 验证全部 4 颗镜头可用流。
- [ ] **超广 `0x504D` 与前摄 `0x5144` 实机料号确认**：固件内超广 ChipID `0x504D`（OV50M 候选）与 `smartae_hardware_config.json` 的 `OV51D` 文本存在冲突，待实机 I²C/OTP 日志最终确权。
- [ ] **主摄 DCG 16× 解锁与全镜头高像素 / ISZ / 4K120 / 高速视频超频**：尚未开始任何 `.so`/`.bin` 实机补丁、KernelSU 模块打包与硬件墙实拍验证。
