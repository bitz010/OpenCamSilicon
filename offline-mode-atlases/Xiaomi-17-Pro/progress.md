# Xiaomi 17 Pro (`pandora` · SM8850) 离线逆向进度日志 / Progress Log

> **Last Updated**: 2026-12-13  
> **Verification Status**: `offline_only`（纯离线四镜头模式图谱归档；主摄实时 DCG 模块早期源码见主项目 `09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/`）

---

## 1. Completed / 已完成（离线模式表与逆向分析）

- [x] **全 4 镜头离线解包与模式表整理**：完成主摄 `STX9500U`（双供各 39 档 `M00–M38`，含 4 档双流 LOFIC + M38 单路 RAW12 LOFIC + 6 档纯 DCG14）、潜望长焦 `S5KJN5`（双供各 15 档）、超广角 `OV50M`（12 档）与前摄 `OV50M`（8 档），合计 128 档全镜头模式表解码。
- [x] **主摄 `STX9500U` 三路 DCG / LOFIC 增益架构逆向**：解析 HCG / LCG / LOFIC 三路 Q7 模拟增益与原厂 `1.40×` LOFIC 底限，并定位 `.text` 尾部代码空洞用于实时 DCG 比率（`1×–16×`）与 LOFIC 增益底限（`1×–4×`）调节（实机验证由同主摄 17 Pro Max 完成，本机主摄尚未独立实机拍摄）。
- [x] **离线交互网页与 2160px 介绍图归档**：归档 [Xiaomi17Pro_全镜头模式表.html](Xiaomi17Pro_全镜头模式表.html) 与 `2160 × 4778 px` [Xiaomi17Pro_传感器模式介绍图.png](Xiaomi17Pro_传感器模式介绍图.png) 及 [Xiaomi17Pro_离线取证报告.md](Xiaomi17Pro_离线取证报告.md)。

---

## 2. Not Started / Uncompleted / 未开始与待补全项

- [ ] **真机全镜头实测验收**：尚无小米 17 Pro 真机运行 `dumpsys media.camera`、实拍 MotionCam 校验与可逆模块热开关日志。
- [ ] **LOFIC 双流融合链路与完整静态 LOFIC 寄存器审计**：当前仅完成 LOFIC 增益底限分析，主摄 LOFIC 静态控制寄存器尚未按 17 Ultra 成品口径做全量纯净隔离。
- [ ] **50MP / ISZ / 视频流与超频压测**：尚未开始任何全像素、ISZ、视频流或行频超频实机解锁。
- [ ] **升级至最新 14 列双重 Chrome 渲染规范**：本机 HTML/PNG 为早期 Astra/离线图谱版，后续可按 `18 Pro Max / 18 Pro / 18 / 17` 同款 14 列 + `exactSecondRender` 标准统一重制。
