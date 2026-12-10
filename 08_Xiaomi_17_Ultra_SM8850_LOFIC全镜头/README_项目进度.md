# Xiaomi 17 Ultra (`nezha`, SM8850 / HyperOS OS4) 项目进度与 X17U CamUnlock v1.0 发布说明

> **设备四件套与思维链**：[device.json](../devices/Xiaomi/17-Ultra/device.json) · [capabilities.json](../devices/Xiaomi/17-Ultra/capabilities.json) · [unlock-recipe.md](../devices/Xiaomi/17-Ultra/unlock-recipe.md) · [thought-chain.md](../devices/Xiaomi/17-Ultra/thought-chain.md) · [中文思维链](../devices/Xiaomi/17-Ultra/thought-chain.zh-CN.md)  
> **通用教程完整案例章**：[11 · Xiaomi 17 Ultra SM8850 OV50X LOFIC+DCG16 与全镜头解锁](../01_通用移植教程/11_实机完整案例_Xiaomi_17_Ultra_SM8850_OV50X_LOFIC与全镜头解锁.md)

## 当前定版（X17U CamUnlock v1.0 · 2026-12-10）

- **默认档位**：`exp-12-60`（14-bit DCG16 + 12-bit LOFIC @ `60.2 fps` + 全镜头高像素解锁 + 全 ISO HDR / DCG16 底噪匹配纯线性双曲线）。
- **离线刷机包（GitHub Release 附件，本地暂存于 `.gitignore` 忽略目录 `03_KSU模块与发布包/staged_module/`）**：
  - 文件：`x17u-camunlock-v1.0.zip`
  - 大小：`29,310,420` bytes
  - SHA-256：`f6d11f8341ece6184e42f1ae481f6e123f4bd60e7b4873e54350549b85629baa`
- **核心里程碑与真机验收（Round 1–10 全闭环）**：
  1. **Camera 9 60fps 全四象限 16-bit RAW**：定位并修复 `enableFullsizeQuadRaw=1` 导致下半幅清零与 Adreno 840 SPIR-V 奇数通道错编（展平内联后 1258 万像素 `err>1 = 0`），实测 `OK_FULL` 四象限满幅（`256/256/256/256`、`err=0`）。
  2. **双曲线统一**：全 ISO 非线性 HDR（ISO 50 暗部损失 `0.00 bit`，只压缩高光）+ DCG16 底噪匹配纯线性 16-bit（`step_cap = min(0.68 + 1.17 * g, 12.0)`，ISO 50–797 暗部损失 `<= 0.125 stops`）。
  3. **全部 13 个传感器 `.bin` `+0x130` 能力对 100% 回归原厂 OS4 + 彻底撤除 200MP 魔改**：移除 `camera.qcom.sm8850.200mp.so`，13 个传感器 `.bin` 全部保留原厂能力对（Wide 43 / Tele 37 / Ultra 19 / Front 8；长焦 `tele_i_m24_dt45_fix.bin` 精确 `1,202,878 B` 仅留 M24 2 字节 DT 修复），所有第三方高分/高帧静态暴露改由 `camera.qcom.core.highres_hfr.so` 无侵入代码洞完成。
  4. **原厂相机全焦段 / `徕卡一瞬` / `2亿` (`16320×12288`) 与第三方 50MP/8K 同进程零故障共存（Round 10 突破）**：
     - 同步补丁孪生库 `com.qti.chi.override.isz.so` + `libchifeature2.isz.so`，加装 `.bss [0x7c2878] bit 2` 门控代码洞与 Core `w28 <= 8192` 门控洞，根治 `徕卡一瞬` 卡死与 SMMU Page Fault；
     - 破案 `exposeXiaomiFullSizeForQCFA=1` 导致原厂 `2亿` 退化 50MP 的根因（同时吞掉后置 `quadra_cfa 82200002` 与 `xiaomi.scaler 81ba0000` 中的 `16320×12288`），在 `camera.qcom.core.highres_hfr.so` 放行 **`0x568ee0`（前摄）与 `0x5690a8`（后摄）-> NOP**；
     - **单进程真机验收（`PID=27479`, `TB=64->64`, 0 SMMU Fault）**：原厂相机 `0.6x~8.6x` 流畅、`2亿` 实拍 JPEG SOF **`16320×12288` (`47,604,124 B`)**、`徕卡一瞬` **`4096×3072` (`23,121,125 B`)**；同进程第三方 `Cam 9 (60/30fps)`、`Cam 0 (60/120fps)`、`Cam 1/2/3/4 (50MP/8K/60–240fps)`、`Cam 5 (ISZ 60fps)` 全部 `OK_FULL err=0`。
  5. **100GB+ 日志膨胀根治与真机复检**：关闭 `enableTxtLogging=0` / `offlineLogNumber=0` / `enableXiaomiBinLogging=0` 等全部开关，配合 `cleanup-logs.sh` 原地截断裁剪，实机复检 `offlinelog=7.5 KB`、`aftersalelog=7.5 KB`、`IPEDumps=86 KB`、`cleanup-logs.sh` 汇总仅 `498 KB`（`preflightCount=0`）。
  6. **WebUI + 苹果圆角悬浮窗 + 通用原厂相机 ID-9 过滤**：离线徕卡暗黑 WebUI（切档 `59s -> 34s`），`X17-Control.apk` 重构为 `198×224dp` 苹果比例 `26dp` 连续圆角零滚动零裁切，内置版本无关 `Camera9FilterHook` 兼容原版 6.7 相机。
  7. **Astra 跨模型多轮终审全清零**：涵盖 Round 8 P0/P1/P2 全关闭及 Round 10 双轮只读终审（二进制/13 `.bin`/13 `.plan`/ZIP 与 OpenCamSilicon 仓库文档/脱敏/CI）。

## 目录索引

| 目录 | 内容说明 |
|---|---|
| [02_逆向分析与思维链/](02_逆向分析与思维链/VERIFICATION_AND_COT_LOG.md) | 完整 Round 1–10 研发/排障思维链与真机验证日志、通用移植与逆向教程、单进程全镜头实机矩阵、非 Root 厂商私有会话分析与逆向脚本 |
| [03_KSU模块与发布包/](03_KSU模块与发布包/module_src/README.md) | 纯文本开源 KernelSU 模块脚本、13 档 `.plan` 模板、WebUI 源码与打包脚本（零原厂二进制） |
| [04_原生Provider与悬浮窗源码/](04_原生Provider与悬浮窗源码/controller-app/README.md) | `provider_exp.so` C++17 / Vulkan / GLSL 源码与苹果圆角悬浮窗 `X17-Control` Java 源码（零私有密钥） |
