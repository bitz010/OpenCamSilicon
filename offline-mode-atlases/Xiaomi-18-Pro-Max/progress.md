# Xiaomi 18 Pro Max (`madrid` · SM8950) 离线逆向进度日志 / Progress Log

> **Last Updated**: 2026-12-13  
> **Verification Status**: `offline_only`（纯原厂 OTA 固件离线逆向 + ARM64 Unicorn 指令级仿真，**尚未实机测试**）  
> **Firmware Baseline**: `OS4.0.36.0.XEOCNXM`（SM8950，167/167 原厂相机文件 SHA-256 校验通过）  
> **Atlas Standard**: `v2_unified`（中英双语交互网页 + 点击模式号直看 Fill 写列 + 双语 2160px 超清长图）

---

## 1. Completed / 已完成（纯离线固件级）

- [x] **全套原厂相机固件按需提取与校验**：通过 Sparse EROFS 按需提取全部 9 份 `sensormodule`、9 份原版 `sensor.so`、9 份 `com.qti.tuned.madrid_*.bin`、`camera.qcom.core.so`、`dtbo` 及 128+ 配置文件（167/167 SHA-256 完整一致）。
- [x] **4 镜头 / 9 模组 / 13 张 Selector / 281 档全量解码与回放**：覆盖主摄 `wide_a/b`（`0xBF89`）与 `wide_c/d`（`0xBFA1`）、潜望长焦 `tele_a/b`（HP5 `0x1B75`）、超广 `ultra_a`（`OV51D` `0x5144`）、前摄 `front_a/b`（`0x5144`）。
- [x] **原厂 ISO 标尺二进制实锤**：从 9 份 `Chromatix 7.0.0` `tuned.bin` + `camera.qcom.core.so`（`0xFA5EB4 / 0xFA5FF8 FCVTAS`）确认主摄/超广/前摄 `1× = ISO 50`（`ISO100Gain=2.0`），HP5 长焦 `1× = ISO 20`（`ISO100Gain=5.0`）。
- [x] **硬件 LOFIC 边界与增益倍率彻底查清**：确认 18 系列仅 `0xBFA1 wide_c/d` 的 `M06 / M12 / M17` 为真硬件 LOFIC（每帧 18 写，不写 `0x3E22/04/05` 短曝光时间）；实锤动态 `hdrDeclineRatio` 门限 `1.000001`、上限 `V / 1.17f`、LOFIC 通路 `0x0095 (1.164×) ~ 16× / 8×`、HCG/LOFIC 模拟码比最高 `54.98×`（完成 `wide_c/d` 各 60,180 次串联回放）。
- [x] **对标 17 Ultra 成品的 LOFIC 静态/动态控制寄存器专表**：完成 `v0/v1` `M04 vs M05 vs M06/M12/M17` 纯净隔离（`v1` 260 个三档共享严格核心地址 + 49 个双流共开地址 + `v0 M15/16/17` 2,165 写 `preModeSettings` 反例），并在 Unicorn 模拟内存验证 `0x478C / 0x4BCC / 0x4D40` 三处原位定值补丁。
- [x] **双语 `v2_unified` 14 列交互网页与中英双版 2160px 超清图验收通过**：HTML 281 行（内置 `中文 / EN` 一键切换、`?lang=en`、点击模式号直看双语 Fill I²C 写列与第 13 列直读 `实写 ISO 区间 / DCG16`），0 死链、0 外部请求；中文长图 `2160 × 29776 px`（173 行）与英文长图 `2160 × 29761 px`（173 行）均通过双 Chrome 进程像素级一致校验、112,486 字形零溢出（[verification.json](verification.json)）。

---

## 2. Not Started / Uncompleted / 未开始与待实机验证

- [ ] **真机获取与物理芯片核对**：尚未在真机上确认零售批硬件搭载 `0xBFA1 (wide_c/d)` 还是 `0xBF89 (wide_a/b)` 及实机 `dumpsys media.camera` 枚举。
- [ ] **LOFIC 双流实机采集与 Provider 链路验证**：尚未验证 CamX / 原生 Provider 实际交付 `VC[0,1] RAW14 + VC[2,3] RAW10` 双缓冲、时间戳对齐与高光溢出融合效果。
- [ ] **私有静态寄存器实机定性**：`v1` 隔离出的 260 个 LOFIC 共变地址（如 `0x3250`、`0x32BA/BB`、`0x4F7F` 等）中，具体溢出电容使能位、片上合成权重与独立黑电平需实机逐位测试验证。
- [ ] **实时调参模块（绕过 `.text → .plt` 4 B 空洞）**：仅完成 Unicorn 原位定值补丁模拟；完整滑块热调（控制参数传递或 ELF 扩段）与可逆 KernelSU 模块打包尚未开始。
- [ ] **全镜头高像素 / ISZ / 视频流与超频压测**：主摄/长焦/超广/前摄的 200MP/50MP RAW 解锁、行频超频物理墙与实机拍片验证均尚未开始。
