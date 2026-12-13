# Xiaomi 18 Pro (`hongkong` · SM8950) 离线逆向进度日志 / Progress Log

> **Last Updated**: 2026-12-13  
> **Verification Status**: `offline_only`（纯原厂 OTA 固件离线逆向 + ARM64 指令级回放，**尚未实机测试**）  
> **Firmware Baseline**: `OS4.0.36.0.XFRCNXM`（SM8950，1,901/1,901 原厂相机文件 SHA-256 校验通过）  
> **Atlas Standard**: `v2_unified`（中英双语交互网页 + 点击模式号直看 Fill 写列 + 双语 2160px 超清长图）

---

## 1. Completed / 已完成（纯离线固件级）

- [x] **全套原厂相机固件提取与校验**：完整归档 7 份 `sensormodule`（含 `front_temp`）、6 份驱动 ELF、6 份 `com.qti.tuned.hongkong_*.bin`、`camera.qcom.core.so` 及配置（1,901/1,901 SHA-256 一致，全部 BIN CRC64 通过）。
- [x] **4 镜头 / 7 模组 / 9 张 Selector / 174 档全量解码与回放**：覆盖主摄 `wide_a/b`（`0xBF89` CS590XS）、潜望长焦 `tele_a/b`（HP5 `0x1B75`）、超广 `ultra_a`（`OV51D` `0x5144`）、前摄 `front_a` 与 `front_temp`（`0x5144` OV51D 候选），2,045,228 个历史解码值交叉核对零差异。
- [x] **关键勘误与硬件 LOFIC 边界实锤**：证实小米 18 Pro **无硬件 LOFIC**（`M05/M08` 仅为 DCG+VS，`0x3E12/13` 底码 `0x0080 = 1×`）；修正 HP5 真实 AG/积分寄存器地址为 `0x0206 / 0x0226` 及单 AG ISO 640 上限；确认 `M23 4K120` 仅写单组 AG；确认原厂 `1×` 标尺为主/超广/前 **ISO 50**、HP5 **ISO 20**；6 份 ELF `.text → .plt` 间隙均为 `0 B`。
- [x] **双语 `v2_unified` 14 列交互网页与中英双版 2160px 超清图验收通过**：HTML 174 行（内置 `中文 / EN` 一键切换、`?lang=en`、点击模式号直看双语 Fill I²C 写列与第 13 列直读 `实写 ISO 区间 / DCG16`），0 死链、0 外部请求；中文长图 `2160 × 18843 px`（94 行，保留主摄 `v0` & `v1`）与英文长图 `2160 × 18792 px`（94 行）均通过双 Chrome 进程像素级一致校验、63,851 字形零溢出（[verification.json](verification.json)）。

---

## 2. Not Started / Uncompleted / 未开始与待实机验证

- [ ] **真机基线探测与 Camera2 枚举验证**：尚未在实机运行 `dumpsys media.camera` 或无头 `camera2ndk` 验证全部 4 颗镜头可用流。
- [ ] **主摄 DCG 16× 实时解锁与实拍验证**：尚未开展主摄 `0xBF89` DCG 比率锁（16× 满血至 ISO 400 / ISZ ISO 200）及绕过 `0 B` 代码洞的实机方案验证。
- [ ] **全镜头 200MP / 50MP / ISZ / 4K120 / 高速视频解锁与超频压测**：尚未开始任何 `.bin` 模式修改、KernelSU 打包或硬件物理墙实机测试。
- [ ] **前摄 `0x5144` 具体料号确认**：固件内未出现独立料号字符串，当前诚实标为 `OV51D` 候选，待实机 OTP/日志进一步确认。
