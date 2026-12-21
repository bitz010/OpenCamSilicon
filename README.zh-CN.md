> **Language**: [English](README.md) | **简体中文**

# OpenCamSilicon

[![CI](https://github.com/bitz010/OpenCamSilicon/actions/workflows/validate-hardware-db.yml/badge.svg)](https://github.com/bitz010/OpenCamSilicon/actions/workflows/validate-hardware-db.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/%E6%94%AF%E6%8C%81%E5%B9%B3%E5%8F%B0-%E9%AB%98%E9%80%9A%20CamX%20%7C%20%E8%81%94%E5%8F%91%E7%A7%91%20HAL3-green.svg)](#一仓库目录结构)
[![MCRAW 交流群](https://img.shields.io/badge/QQ%E7%BE%A4%20%7C%20MCRAW%E4%BA%A4%E6%B5%81%E7%BE%A4-785344874-12B7F5?logo=tencentqq&logoColor=white)](#五社区交流群)
[![相机硅基实验室](https://img.shields.io/badge/QQ%E7%BE%A4%20%7C%20%E7%9B%B8%E6%9C%BA%E7%A1%85%E5%9F%BA%E5%AE%9E%E9%AA%8C%E5%AE%A4-1139551172-12B7F5?logo=tencentqq&logoColor=white)](#五社区交流群)

**Android 相机传感器底层解锁、像素级超频知识库与自动化逆向 Agent Skills**

> *Cross-platform (Qualcomm CamX & MediaTek HAL3) Android camera sensor reverse-engineering knowledge base, pixel-pure overclocking toolkit, and fail-closed Codex / AI Agent skills.*

> **宝宝级极速入口（本地 35B 小模型 & 新手必看）**：直接打开 **[BABY_START_HERE.md](BABY_START_HERE.md)**（1 页任务路由）与 **[hardware-database/BABY_QUICK_INDEX.md](hardware-database/BABY_QUICK_INDEX.md)**（1 页全厂寄存器 + 6 大跨代陷阱速查表），禁止在仓库根目录盲跑全盘递归搜索！
>
> **开源内容总览**：`OpenCamSilicon` 同时开源 **跨平台 Android 相机传感器底层逆向知识库（联发科 MTK HAL3 + 高通 Qualcomm CamX/CHI 双平台实证）**、**可复现内核 LKM / NDK 压测工具源码**，以及 **三套面向本地/云端 AI 的宝宝级原生 Agent / Codex Skills（v8.0 4 卡片路由架构）**（覆盖纯离线 OTA 全镜头 14 列模式表生成，以及真机全镜头全分辨率/RAW16/DCG16/LOFIC/ISZ/高帧率像素级纯净超频与可逆 KernelSU 模块打包）。
>
> **合规说明**：本开源仓库仅包含**通用技术文档、逆向思维链、自研源码/脚本与 Agent Skills**；所有原厂私有 `.so`/`.bin` 二进制、`.mcraw`/`.raw` 原始样片、个人设备序列号与历史卡刷归档均已剥离。

---

## 一、仓库目录结构

| 目录 / 文件 | 定位 | 说明 |
|---|---|---|
| **[BABY_START_HERE.md](BABY_START_HERE.md)** | **宝宝级 1 页总路由卡（本地模型首选）** | 1 秒区分「纯离线 OTA 图谱 / 真机全镜头全能力解锁 / 寄存器防坑速查」，附开箱即用的本地 Qwen4 发令词模板 |
| **[hardware-database/](hardware-database/)** | **社区共建 SoC 与 CMOS 寄存器数据库** | **[一页宝宝级速查总表](hardware-database/BABY_QUICK_INDEX.md)**（含索尼 `0x3170` 陷阱等 6 大红线）+ 高通/联发科平台共性规律（`SM8850` / `SM8750` / `SM8650` / `SM8550` / `MT6985`）+ 四大 CMOS 跨代圣经：**[索尼 IMX/LYT](hardware-database/Sony/Common-Register-Map/README.md)**、**[豪威 OV](hardware-database/OmniVision/Common-Register-Map/README.md)**、**[思特威 SC](hardware-database/SmartSens/Common-Register-Map/README.md)** 与 **[三星 ISOCELL S5K](hardware-database/Samsung/Common-Register-Map/README.md)** |
| **[devices/](devices/)** | **社区共建机型硬件库（PR 标准格式）** | 每台机型包含 `device.json`、`capabilities.json`、`unlock-recipe.md`、**必填 `thought-chain.md`（逆向思维链日志）** 与 **必填 `progress.md`（已完成/未完成进度日志）** |
| **[scripts/validate_hardware_db.py](scripts/validate_hardware_db.py)** | **本地与 GitHub Actions 自动校验门禁** | 自动核查 Schema、验证分级（禁未验证标 `live_verified`）、零原厂二进制与思维链日志完整性 |
| **[01_通用移植教程/](01_通用移植教程/README.md)** | **跨机型通用逆向方法论（00–12 章 + 案例索引）** | 覆盖联发科 + 高通双平台的 20+ 核心思维链、传感器寄存器/PLL/CSI/HAL3/CamX、50MP/ISZ/DCG16/高帧率超频、SMVR、编码器、排障与**三大厂商私有会话逆向原理** |
| **[02_X90_Pro_项目文档与参考资料/](02_X90_Pro_项目文档与参考资料/README_项目进度.md)** | **联发科天玑 9200 案例文档（vivo X90 Pro）** | IMX989 + IMX758 + IMX663 + S5KGD2 全镜头高像素/DCG16/4K120 迭代记录、问题闭环日志（ISSUES）与 Sony 传感器移植参考资料 |
| **[03_KSU模块与发布包/](03_KSU模块与发布包/)** | **可逆 KernelSU 模块脚本模板（源码）** | `dcg.sh` / `customize.sh` / `hot-install.sh` / `rebuild_v40_oc.py` / WebUI 模板（零分区刷写，仅保留纯脚本文本源码，无原厂二进制） |
| **[04_内核驱动源码/](04_内核驱动源码/)** | **可逆 LKM 与 NDK Camera2 压测源码** | `x90_dcg_helper_v4.c`（kprobe 运行时寄存器注入）与跨机型通用无头压测源码 `oc_work/cam2_oc_bench.cpp`（`libcamera2ndk` + `libmediandk`） |
| **[05_实验数据与备份/](05_实验数据与备份/)** | **专题实验复核文档** | Camera2 50MP 副摄机制分析、DCG 暗部噪声复核报告、低 ISO 相位对焦光学复核记录 |
| **[06_OnePlus_Pad3Pro_高通平台/](06_OnePlus_Pad3Pro_高通平台/README_项目进度.md)** | **高通 SM8850（骁龙 8 至尊版 Gen 5）案例文档** | 思特威 SC1320CS / SC820CS CamX v6 `.sensormodule.*.bin` 逆向报告、CRC64 重算/补丁脚本、实机超频物理墙（PGA GBW / 行时序）、**2 帧伪 DCG HAL 融合参考源码**（`recovered_source_only`）与进度日志 |
| **[08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/](08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/README_项目进度.md)** | **高通 SM8850 旗舰案例 #3（Xiaomi 17 Ultra）** | OV50X 14+12 LOFIC+DCG16 @ 60.2fps 原生 Vulkan Provider、全 ISO HDR & DCG16 底噪匹配纯线性、全镜头 50MP + 原厂双 IFE 200MP 保护、苹果圆角悬浮窗源码与 120+ 传感器图谱 |
| **[09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/](09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/README_项目进度.md)** | **高通 SM8850 案例 #4（Xiaomi 17 Pro / Pro Max · 早期进度）** | **当前仅完成**：主摄 STX9500U 实时 DCG 比率（`1×–16×`）与 LOFIC 增益倍率底限（`1×–4×`）零重启代码空洞 + 悬浮窗（`v2.2`，17 Pro Max MotionCam 已实测）；**LOFIC 融合、50MP/ISZ/超频、视频流与 Max 副摄均未开始**（见 [TODO_ROADMAP](09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/TODO_ROADMAP.md)） |
| **[10_Xiaomi_13_Series_SM8550_IMX989_DCG16/](10_Xiaomi_13_Series_SM8550_IMX989_DCG16/README.md)** | **高通 SM8550 案例（Xiaomi 13 Pro / 13 Ultra · 纯源码）** | 通用 `v1.8` IMX989 `M01` 14-bit DCG16 `50fps`/`30fps` 热切换 KernelSU 模块源码（HyperOS + MIUI 14 `DT_NEEDED` 自动识别、零 `ro.product.*` 机型检测、WebUI、诊断导出与 `30pda`/`30pdb` PDAF A/B 测试档，待实机 A/B 反馈） |
| **[07_Codex_Skills/](07_Codex_Skills/)** | **四套自动化逆向 Skills（小模型版 + 1M 商业 Pro 版）+ 回归测试** | `android-cam-offline-atlas`（本地 35B 小模型极简版）、`android-cam-offline-atlas-pro`（1M 商业大模型深度 ARM64 `.so` 反汇编 Pro 版）、`android-cam-unlock-kb`（v8.0 真机联动解锁）与 `android-cam-unlock-standalone`（零依赖真机版）+ 30 项自动回归测试 |

---

## 二、四套 Codex / AI Agent Skills 快速使用（v8.0 宝宝级 4 卡片架构）

`07_Codex_Skills/` 提供面向**本地 35B 量化模型（如 Qwen4-35B-A3B）与 1M 商业大模型**的四大自动化技能，统一采用 **短路由卡 + 确定性二进制解码/验收 CLI + 3 轮熔断防死循环** 设计：

| Skill 名称 | 适用场景 | 特点 |
|---|---|---|
| **[`android-cam-offline-atlas`](07_Codex_Skills/android-cam-offline-atlas/SKILL.md)** | **纯离线全自动 OTA 模式表（本地 35B 小模型版）** | 47 行极简路由 + 0 Token 代码侦探（`RAW12/14 DETECTIVE` / `GAIN_AUDIT` / `FLAT_GAIN_SUSPECT` / `DCG_GAIN_ISO_AUDIT` / `COMPANION_ISP_CHANNEL`）+ `Card 0` 流式拆 `vendor+odm+vendor_dlkm` + **高通 Chromatix v3.4/v3.5/v5(含小米/vivo/欧加偏移)/v6 + 联发科天玑 `imgsensor.ko`（ELF64 重定位）双平台原生解码** + OPlus/QRD 诱饵过滤 + **2×/4× ISZ & DCG LCG/HCG 拆分 ISO** + 中英双语 2160px 长图一键渲染 |
| **[`android-cam-offline-atlas-pro`](07_Codex_Skills/android-cam-offline-atlas-pro/SKILL.md)** | **纯离线深度硅片取证（1M 商业大模型 Pro 版）** | 专供 **DeepSeek V4.1F / Claude / Gemini Pro / GPT** 等 1M 上下文商业模型：内置 **`ocs_so_audit.py` 自动 ARM64 `.so` 曝光/增益/DCG 反汇编与 `.rodata` 查表** + 全库跨代寄存器对照 + OEM HAL JSON/XML 用例反查 + **99 分对抗自审清单**（零双触发冲突：小模型装基础版，1M 模型装 Pro 版） |
| **[`android-cam-unlock-kb`](07_Codex_Skills/android-cam-unlock-kb/SKILL.md)** | **真机全镜头全能力解锁（联动本知识库）** | v8.0 宝宝级 4 卡片路由（Card A 侦察 → Card B 全分辨率/高帧率解锁 → Card C DCG/LOFIC 像素验真 → Card D 一键回滚与 3 轮熔断），联动 `BABY_QUICK_INDEX.md` + `audit_gate.py` 5 阶段门禁与 Stage 6 PR 五件套生成 |
| **[`android-cam-unlock-standalone`](07_Codex_Skills/android-cam-unlock-standalone/SKILL.md)** | **零依赖独立真机版（盲测/离线外带）** | 与 `kb` 版共享字节级一致的 4 个核心脚本，不依赖外部知识库目录，内置全套英文手册与双轮对抗审计 |

### 安装方式

1. **安装到 Codex CLI（Windows / macOS / Linux）**：
   - 将 `07_Codex_Skills/android-cam-unlock-standalone` 和/或 `07_Codex_Skills/android-cam-unlock-kb` 复制到 `~/.codex/skills/`（Windows 为 `%USERPROFILE%\.codex\skills\`）。
   - 使用 `android-cam-unlock-kb` 时，可设置环境变量 `CAM_UNLOCK_KB_ROOT=<本仓库本地克隆路径>`（若直接从克隆仓库内部引用，会自动通过 `<SKILL_DIR>/../..` 发现知识库）。
2. **前置依赖**：
   - Python 3.10+（推荐安装 `capstone` 以启用 `elf_arm64_inspect.py` 原生反汇编）
   - `adb`（Android Platform Tools）与已 Root（KernelSU / Magisk）的测试设备
   - 可选：Android NDK（用于编译无头 C++17 `camera2ndk` 实机压测工具，直接 `su 1000` 运行，绕过锁屏 USB 安装弹窗）
3. **运行 Skill 工具回归测试**：
   ```bash
   python 07_Codex_Skills/tests/test_skill_tools.py
   ```

### Skill 核心防漏机制（来自 X90 Pro、Pad 3 Pro 与 Xiaomi 17 Ultra 实机踩坑沉淀）

- **全镜头 × 全挡位 × RAW/Video 双轨覆盖**：直接重解析原始 `dumpsys_media_camera.txt`（防删除副摄、防截断 `dumpsys`），强制每颗前置评估 `4k`（且校验真实 `>=3840` 维度，防拿 1080p 冒充）、每颗后置覆盖 `full_res` + `4k`/`16x9`/`isz` + `1080p_hfr`（`>=60fps`），且保留 RAW 与 Video 高帧率双轨。
- **官方零售规格与原厂底线（Retail/Stock Floor）**：`achievedFps` 与实测 `measuredFps` 均不得低于 `max(retailSpecFps, stockFps)`（彻底杜绝 4K48 低于官方 4K60 却标成超频交付的低级错误）。
- **同传感器跨模式行频守恒定律（`L = FLL × fps`）**：同镜头同读出组内，任何模式行频落后 `L_max` 超过 **10%** 且无硬件墙实测证据直接打回（专门捕获如沿用 8K 慢行时序导致 1.4× ISZ / 4K 未推满的问题）。
- **像素级纯净超频与硬件墙强制门禁**：必须实测撞到真实物理墙（PGA GBW、CSI 带宽、帧错位、坏行等），合包后若帧率相对单变量极限跌落超过 **15%** 必须二分定位根因（含 CamX v6 共享 `symbolID` 就地修改污染与 `FindBestSensorMode` 取整误选排查）。
- **高通 `persist.vendor.camera.maxRAWSizes=55` 优先红线**：必须先用可逆 `resetprop` 做单变量 A/B/A 实测，禁止未经证明直接二进制补丁 `camera.qcom.core.so`。
- **真机实测强哈希绑定**：`06-verification.json` 强制绑定 `artifactSha256`、`capabilitiesSha256`、`experimentsSha256` 与逐模式实测捕获，修改任意阶段文件都会自动使旧验收失效。

---

## 三、双平台实机标杆案例导航

- **通用总纲（新机入门必读）**：[00 · 逆向思维链与跨机型排障方法论](01_通用移植教程/00_逆向思维链与跨机型排障方法论.md)
- **案例索引**：[跨平台实机案例索引](01_通用移植教程/案例索引.md)
- **联发科天玑 9200 完整蓝本**：[09 · vivo X90 Pro 全镜头高像素、DCG16 14-bit 与 4K120 解锁](01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)
- **高通 SM8850 完整蓝本（案例 #2）**：[10 · OnePlus Pad 3 Pro 高通 CamX v6 与思特威双摄全解锁超频](01_通用移植教程/10_实机完整案例_OnePlus_Pad3Pro_高通SM8850与思特威超频.md)
- **高通 SM8850 LOFIC 旗舰蓝本（案例 #3）**：[11 · Xiaomi 17 Ultra OV50X 14+12 60fps LOFIC+DCG16 与全镜头解锁](01_通用移植教程/11_实机完整案例_Xiaomi_17_Ultra_SM8850_OV50X_LOFIC与全镜头解锁.md)
- **社区实机硬件库（PR #1 · `live_verified`）**：**Redmi K70 Pro（高通 SM8650 · OVX8000 / OV50D40 / OV13B10 / OV16A1Q）** — [device.json](devices/Redmi/K70-Pro/device.json) · [capabilities.json](devices/Redmi/K70-Pro/capabilities.json) · [thought-chain.md](devices/Redmi/K70-Pro/thought-chain.md) · [progress.md](devices/Redmi/K70-Pro/progress.md) · [SM8650 平台笔记](hardware-database/Qualcomm/SM8650/README.md)
- **离线 OTA 逆向候选（`offline_candidate`）**：**Xiaomi 17 Pro（`pandora` · 高通 SM8850 · 思特威 STX9500U 实时 DCG/LOFIC）** — [device.json](devices/Xiaomi/17-Pro/device.json) · [capabilities.json](devices/Xiaomi/17-Pro/capabilities.json) · [中文思维链](devices/Xiaomi/17-Pro/thought-chain.zh-CN.md) · [progress.md](devices/Xiaomi/17-Pro/progress.md) · [STX9500U 寄存器档案](hardware-database/SmartSens/STX9500U/README.md)
- **实时 DCG16 首测实证（`offline_candidate`）**：**Xiaomi 17 Pro Max（`popsicle` · 高通 SM8850 · STX9500U 零重启滑块实拍验证）** — [案例 #4 源码与图谱](09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/README_项目进度.md) · [device.json](devices/Xiaomi/17-Pro-Max/device.json) · [中文思维链](devices/Xiaomi/17-Pro-Max/thought-chain.zh-CN.md) · [progress.md](devices/Xiaomi/17-Pro-Max/progress.md)

---

## 四、社区共建：通过 Fork + Pull Request 提交新机型（含思维链日志）

`OpenCamSilicon` 采用 **上游统一维护 + 社区 Fork & PR 协作模式**：每新增一台经过验证的机型与逆向思维链，所有用户和 AI Agent（`android-cam-unlock-kb`）都会自动获得新的跨机型逆向经验。

- **贡献指南**：[CONTRIBUTING.md](CONTRIBUTING.md)
- **数据格式与校验标准**：[HARDWARE_DATABASE_SCHEMA.md](HARDWARE_DATABASE_SCHEMA.md)
- **三类可提交内容 + 强制思维链**：
  1. `device.json`：设备资料（传感器型号、Chip ID、Camera ID、HAL 信息、固件版本、测试环境）
  2. `capabilities.json`：实测成果（实际帧率、分辨率、原生位深、DCG/ISZ、行频、硬件墙与验证等级，未验证数据不可标为 `live_verified`）
  3. `unlock-recipe.md`：解锁与超频方案（寄存器差异、补丁思路与可逆方案，**严禁原厂二进制**）
  4. `thought-chain.md`：**必填的逆向思维链与排障坑点日志**（现象 → 锚点推理 → 排除路径 → 硬件墙 → 最小验证闭环）
  5. `progress.md`：**必填的诚实进度日志**（必须同时列明**已完成项**与**未完成 / 未开始项**，缺此文件 CI 将自动拦截）
- **自动 CI 校验**：每个 PR 自动触发 GitHub Actions 运行 `python scripts/validate_hardware_db.py` 与 `python 07_Codex_Skills/tests/test_skill_tools.py`。

---

## 五、社区交流群

- **MCRAW 交流群**：QQ 群号 `785344874`
- **相机硅基实验室**：QQ 群号 `1139551172`
- **提交新机型硬件数据与思维链**：请见 [CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md)

---

## 六、开源协议

- 文档、脚本、用户态压测工具与 Codex Skills 采用 **[MIT License](LICENSE)** 开源。
- `04_内核驱动源码/` 下的 Linux 内核可加载模块（LKM）源码额外兼容 **GPL-2.0-only**。

---

## 七、离线逆向模式表（纯固件离线分析专区 · 统一双语 `v2_unified`）

> **与主项目严格分离**：本专区位于 [offline-mode-atlases/](offline-mode-atlases/README.md)，专门收录**无真机条件下的纯原厂 OTA 固件离线逆向模式表**。所有条目状态均为 `offline_only`，**绝不混入上方已实机解锁的 `devices/` 主矩阵**；待拿到真机跑通实拍与可逆模块后再按 PR 规范晋升至主硬件库。

### 离线逆向模式表基本要求（`v2_unified` 硬性准入规范，CI 强制零豁免）

1. **原件校验与零私有二进制**：基于官方 OTA 完整提取全部 `sensormodule`、`sensor.so`、`tuned.bin`、`camera.qcom.core.so` 并校验 SHA-256 / CRC64；**仓库严禁提交任何原厂 `.so` / `.bin` / `.img` / `.raw` / `.zip` 文件**及本机绝对路径。
2. **全镜头、全模组、全 Selector、全双供覆盖**：严禁漏掉次级 `sensorVersion` / `selector` 或多供应商差异；2160px 长图仅允许合并 14 列逐格 100% 完全相同的行，凡有任何差异（如 `ADC` 标志、静态载荷、槽位变更）必须分表保留。
3. **统一 14 列全字段 + 第 13 列直读 ISO 区间**：逐档给出「模式/能力、输出/比例、FPS、LLP/FLL、行频（`FLL×FPS`）/行周期/有效读出时间（`H/fline`）、OP MHz/PHY、主图像流、短图像流、PDAF 流、META 流、模拟增益/实写寄存器与码、片上 DG、**实写 ISO 区间 / DCG16**（直接标出主路/LOFIC/VS/HCG 起止 ISO 与满血 16× 上限，含 `FCVTAS` 整数路径，一眼看懂免心算）、静态写数/标志」。
4. **必须原厂 ARM64 指令级回放实证（禁止静态猜表）**：必须串联回放 `CalculateExposure → FillExposureSettings`，严格区分“回调回报值”与“I²C 实写值”；**硬件 LOFIC 判定红线**要求模式枚举 + 真实增益底码/控制寄存器 + 单曝光不写独立短快门三重实锤，严禁把 DCG+VS 或软件别名冒充硬件 LOFIC。
5. **双语六件套完整交付（纯离线也必须带双语图、进度日志与思维链）**：每个机型目录下必须齐备——① **纯离线中英双语 14 列交互网页（HTML，0 外部请求、0 死链，支持 `中文 / EN` 一键切换、`?lang=en` 与点击模式号直看 Fill I²C 写列）**、② **中英双版 2160px 超清长图（中文 PNG + 英文 PNG，双 Chrome 进程像素级一致、0 字形裁切溢出）**、③ **独立深度分析报告（MD，含 LOFIC 实写寄存器与倍率分析；旗舰新平台可单列对标实机成品的双流控制寄存器专表，如 18 Pro Max）**、④ **`verification.json`**（声明 `v2_unified` + `bilingual: true` + 全量 SHA-256）、⑤ **必填进度日志（`progress.md`）**、⑥ **必填排坑思维链（`thought-chain.md`）**。

### 已收录离线逆向模式表（全 21 机统一双语 `v2_unified`）

| 机型（代号 / SoC） | 硬件 LOFIC 核验结论与核心发现 | 双语交互网页（14 列 + Fill 抽屉） | 2160px 超清图（中 / 英） | 深度报告 / 寄存器专表 | 进度日志 & 思维链 |
|---|---|---|---|---|---|
| **iQOO Neo9 Pro** (`PD2339` · Dimensity 9300 `MT6989`) | **首个联发科天玑离线图谱 · `mtk-imgsensor-ko` ELF64 重定位直解**（无 DCG / 无 LOFIC，全 3 颗 60 档 10-bit；23mm 主摄 `IMX920` 28 档实证 4 档 2 曝光 `STAGGER2_DOL2` `M15/16/19/23` + 5 档 `2× ISZ` + 50MP/8K30 Quad，Binning 起步增益 `1.43–64.0×`；15mm 超广角 50MP `S5KJN1` 4K60/`64×`；前置 16MP `S5K3P9SP` `16×`） | [Neo9 Pro 双语 HTML](offline-mode-atlases/iQOO-Neo9-Pro/iQOONeo9Pro_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/iQOO-Neo9-Pro/iQOONeo9Pro_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/iQOO-Neo9-Pro/iQOONeo9Pro_Sensor_Mode_Atlas_EN.png) | [Neo9 Pro 报告](offline-mode-atlases/iQOO-Neo9-Pro/PD2339_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/iQOO-Neo9-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/iQOO-Neo9-Pro/thought-chain.md) |
| **Huawei Mate 90 Pro Max** (`CMM-AL00` · Kirin 9050) | 首个鸿蒙机型 · HarmonyOS 7 / ANCO 117 键；主摄 `TCG_2EXP`（`Loficbypass` 注释非开关铁证）；长焦 200MP RAW10 ≠ DNG | [双语 HTML](offline-mode-atlases/Huawei-Mate-90-Pro-Max/HuaweiMate90ProMax_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Huawei-Mate-90-Pro-Max/HuaweiMate90ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Huawei-Mate-90-Pro-Max/HuaweiMate90ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [CMM-AL00 报告](offline-mode-atlases/Huawei-Mate-90-Pro-Max/CMM-AL00_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Huawei-Mate-90-Pro-Max/progress.md) · [thought-chain.md](offline-mode-atlases/Huawei-Mate-90-Pro-Max/thought-chain.md) |
| **vivo X200 Ultra** (`PD2454` · SM8750) | **首个 vivo 高通旗舰 · 双 LYT-818 + 2 亿 HP9 三摄全开 4K60 14-bit 片上 DCG14**（双 35mm/14mm `LYT-818` `256×` 实证索尼 `+0x10` 平移 `0x3180-82=01/00/10`；85mm 潜望 `S5KHP9` `128×` 实证 `M12/M23` 片上 DCG14 `0x0B30=0x010F` + 2×/4× ISZ + 200MP 7.5fps + 720p480；前置 50MP `S5KJN1` 4K60） | [X200U 双语 HTML](offline-mode-atlases/vivo-X200-Ultra/vivoX200Ultra_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/vivo-X200-Ultra/vivoX200Ultra_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/vivo-X200-Ultra/vivoX200Ultra_Sensor_Mode_Atlas_EN.png) | [X200 Ultra 报告](offline-mode-atlases/vivo-X200-Ultra/PD2454_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/vivo-X200-Ultra/progress.md) · [thought-chain.md](offline-mode-atlases/vivo-X200-Ultra/thought-chain.md) |
| **OnePlus 13** (`PJZ110` · SM8750) | **首个一加/ColorOS 16 旗舰 · 主摄 LYT-808 4K60 + 超广角 S5KJN5 双开 12-bit 片上 DCG12**（23mm `LYT-808` `0x9186` `64×` 实证 `M33/34/40/42` 4K60 12-bit DCG12 `4×` 比 `LCG 1–16× / HCG 4–64×` + `2× ISZ`；15mm `S5KJN5` 双供 `S+L` 合并，ARM64 `.so` 实锤 `M03/09` DCG12 `4×` 比 `LCG 1–20× / HCG 4–80×`；73mm 3× 潜望 `LYT-600/IMX882` `64×` + `2× ISZ`；前置 `IMX615` 32MP） | [OP13 双语 HTML](offline-mode-atlases/OnePlus-13/OnePlus13_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/OnePlus-13/OnePlus13_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/OnePlus-13/OnePlus13_Sensor_Mode_Atlas_EN.png) | [OnePlus 13 报告](offline-mode-atlases/OnePlus-13/PJZ110_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/OnePlus-13/progress.md) · [thought-chain.md](offline-mode-atlases/OnePlus-13/thought-chain.md) |
| **Xiaomi 18 Pro Max** (`madrid` · SM8950) | **18 系列唯一有硬件 LOFIC**（`0xBFA1 wide_c/d` M06/M12 `LOFIC ISO 58–800`、M17 `58–400`，动态 `hdrDeclineRatio` 上限 `V/1.17f`） | [18PM 双语 HTML](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [主摄 LOFIC](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_madrid_主摄LOFIC深度分析.md) · [副摄](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_madrid_副摄与调优分析.md) · [LOFIC 寄存器与倍率专表（对标 17U）](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_LOFIC双流控制寄存器与增益倍率专表_对标17U.md) | [progress.md](offline-mode-atlases/Xiaomi-18-Pro-Max/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-18-Pro-Max/thought-chain.md) |
| **Xiaomi 18 Pro** (`hongkong` · SM8950) | **无硬件 LOFIC**（`0xBF89` M05/M08 仅 DCG+VS，底码 `0x0080`；HP5 `1×=ISO 20`） | [18P 双语 HTML](offline-mode-atlases/Xiaomi-18-Pro/Xiaomi18Pro_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-18-Pro/Xiaomi18Pro_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-18-Pro/Xiaomi18Pro_Sensor_Mode_Atlas_EN_Astra.png) | [18 Pro 分析报告](offline-mode-atlases/Xiaomi-18-Pro/hongkong_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-18-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-18-Pro/thought-chain.md) |
| **Xiaomi 18** (`venice` · SM8950 `art`) | **无硬件 LOFIC**（`0xBF89` M05/M08 仅 DCG+VS，主摄双供 `v0 M05` 有 `ADC 0/1` 差异） | [18 双语 HTML](offline-mode-atlases/Xiaomi-18/Xiaomi18_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-18/Xiaomi18_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-18/Xiaomi18_Sensor_Mode_Atlas_EN_Astra.png) | [18 分析报告](offline-mode-atlases/Xiaomi-18/venice_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-18/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-18/thought-chain.md) |
| **Xiaomi 17 Pro Max** (`popsicle` · SM8850) | **主摄 `STX9500U` 有硬件 LOFIC**（4 档双流 LOFIC `ISO 70–797` + `M38` 单路；`M29` 起步 `ISO 125`；全 OTA 补齐潜望长焦 **`S5KGN8`** 含 4K120/240/480fps） | [17PM 双语 HTML](offline-mode-atlases/Xiaomi-17-Pro-Max/Xiaomi17ProMax_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-17-Pro-Max/Xiaomi17ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-17-Pro-Max/Xiaomi17ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [17 Pro Max 分析报告](offline-mode-atlases/Xiaomi-17-Pro-Max/popsicle_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-17-Pro-Max/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-17-Pro-Max/thought-chain.md) |
| **Xiaomi 17 Pro** (`pandora` · SM8850) | **主摄 `STX9500U` 有硬件 LOFIC**（4 档双流 LOFIC `ISO 70–797` + `M38` 单路；长焦 `S5KJN5` 实锤 **`M07` RAW12 DSG** `ISO 25–500`、`M06` 为 RAW10） | [17P 双语 HTML](offline-mode-atlases/Xiaomi-17-Pro/Xiaomi17Pro_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-17-Pro/Xiaomi17Pro_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-17-Pro/Xiaomi17Pro_Sensor_Mode_Atlas_EN_Astra.png) | [17 Pro 分析报告](offline-mode-atlases/Xiaomi-17-Pro/pandora_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-17-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-17-Pro/thought-chain.md) |
| **Xiaomi 17** (`pudding` · SM8850) | **无实证硬件 LOFIC**（`OVX9500` 5 档 RAW14 DCG，`1×=ISO 64`，8K `M17` `ISO 44–1020`，满血 16× `≤1471`） | [17 双语 HTML](offline-mode-atlases/Xiaomi-17/Xiaomi17_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-17/Xiaomi17_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-17/Xiaomi17_Sensor_Mode_Atlas_EN_Astra.png) | [17 分析报告](offline-mode-atlases/Xiaomi-17/pudding_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-17/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-17/thought-chain.md) |
| **Xiaomi 15 Ultra** (`xuanyuan` · SM8750) | **无硬件 LOFIC**（本地 Qwen4-SC117 盲测 + 硅级复核；主摄 23mm `LYT-900` 3 档 `ON_CHIP_DCG14` `M04/M12/M24` + 5 档 Split-DXG + 10 档 DOL/LBMF + 4K120/480fps；4.3× 2 亿潜望 100mm `S5KHP9` `128×` 含 4 档 Split-DXG + 8K30/4K120/240fps；3× 浮动长焦 70mm `IMX858`；超广角 14mm `S5KJN5`；前置 `OV32B40`） | [15U 双语 HTML](offline-mode-atlases/Xiaomi-15-Ultra/Xiaomi15Ultra_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/Xiaomi-15-Ultra/Xiaomi15Ultra_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-15-Ultra/Xiaomi15Ultra_Sensor_Mode_Atlas_EN.png) | [15 Ultra 报告](offline-mode-atlases/Xiaomi-15-Ultra/xuanyuan_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-15-Ultra/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-15-Ultra/thought-chain.md) |
| **Xiaomi 15 Pro** (`haotian` · SM8750) | **无实证硬件 LOFIC**（`OVX9100` `M04/11/16/22` 为 DXG Timing 分离双流 2×10b，`M20` 为唯一片上合成 RAW14 DCG，R16 / Q10 5908 下 E0 首次限幅对应请求 `ISO 1150`；`IMX858` 5× 潜望 `0x03DF` = `ISO 1552` 与 `1–15×` 非 Capture DG；全系 `1×=ISO 50`） | [15P 双语 HTML](offline-mode-atlases/Xiaomi-15-Pro/Xiaomi15Pro_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-15-Pro/Xiaomi15Pro_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-15-Pro/Xiaomi15Pro_Sensor_Mode_Atlas_EN_Astra.png) | [15 Pro 分析报告](offline-mode-atlases/Xiaomi-15-Pro/haotian_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-15-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-15-Pro/thought-chain.md) |
| **Xiaomi 15** (`dada` · SM8750) | **无实证硬件 LOFIC**（首个本地 Qwen4 闭环；主摄 23mm `OVX9100` 唯一片上 DCG14 `M20` + 4 档 Split-DXG；2.6× 浮动长焦 60mm `S5KJN5` `160×` 实证双供 `M05` PDAF `VC1/VC2` 差异；参考 `1×=ISO 50`） | [15 双语 HTML](offline-mode-atlases/Xiaomi-15/Xiaomi15_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/Xiaomi-15/Xiaomi15_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-15/Xiaomi15_Sensor_Mode_Atlas_EN.png) | [15 报告](offline-mode-atlases/Xiaomi-15/dada_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-15/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-15/thought-chain.md) |
| **Xiaomi 14** (`houji` · SM8650) | **无实证硬件 LOFIC**（本地 Qwen4 单会话闭环；主摄 23mm `OVX9000` 精准识别 8 档真片上 `ON_CHIP_DCG14` 含 4K60 + 4 档 `STAGGER3_DOL3` `255×`，排除 16 档线性 RAW14；中文焦段 `23/14/75mm`） | [14 双语 HTML](offline-mode-atlases/Xiaomi-14/Xiaomi14_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/Xiaomi-14/Xiaomi14_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-14/Xiaomi14_Sensor_Mode_Atlas_EN.png) | [14 报告](offline-mode-atlases/Xiaomi-14/houji_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-14/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-14/thought-chain.md) |
| **Xiaomi 14 Ultra** (`aurora` · SM8650) | **无硬件 LOFIC · 首个 HyperOS 4（`v3.6.0`）+ 三段防失忆接力器 19 分钟全自动盲测闭环**（主摄 23mm `LYT-900` 55 档：8 档 `4×` + 3 档 `16×` `ON_CHIP_DCG14` 含 **4K60 `M23`** + 4 档 3 曝 RAW14 `DOL3` + 4 档 `0x3144=0x01` LN2 + 12 档 `2× ISZ`；12/75/120mm 三颗 `IMX858` 含 5× 潜望 8 档 `2× ISZ`；前置 `OV32B40` 含 `M07` `DOL2`） | [14U 双语 HTML](offline-mode-atlases/Xiaomi-14-Ultra/Xiaomi14Ultra_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/Xiaomi-14-Ultra/Xiaomi14Ultra_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-14-Ultra/Xiaomi14Ultra_Sensor_Mode_Atlas_EN.png) | [14 Ultra 报告](offline-mode-atlases/Xiaomi-14-Ultra/aurora_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-14-Ultra/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-14-Ultra/thought-chain.md) |
| **Xiaomi 13 Ultra** (`ishtar` · SM8550) | **无片上 DCG14 / 无硬件 LOFIC**（主摄 23mm `IMX989` 23 档 `64×` 含 4 档 `DOL3` + 1 档 `DOL2`、预载 `0x3172=0x04` 未开启、`M10` 为 SHDR 线性搭档档、`0x31A4=0x00` 无 LN2；12/75/120mm 三颗 `IMX858` `.so` 实锤硬钳 `22.26×` / Quad & 5× `2× ISZ` `8×`、`0x3144=0x00` 无 LN2；前置 `OV32C` 含 `M04` RAW8 AON） | [13U 双语 HTML](offline-mode-atlases/Xiaomi-13-Ultra/Xiaomi13Ultra_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/Xiaomi-13-Ultra/Xiaomi13Ultra_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-13-Ultra/Xiaomi13Ultra_Sensor_Mode_Atlas_EN.png) | [13 Ultra 报告](offline-mode-atlases/Xiaomi-13-Ultra/ishtar_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-13-Ultra/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-13-Ultra/thought-chain.md) |
| **Xiaomi 13 Pro** (`nuwa` · SM8550) | **无片上 DCG14 / 无硬件 LOFIC**（主摄 23mm `IMX989` 19 档 `64×` 含 4 档 `DOL3` + 1 档 `DOL2` + 480/960fps、`M11` 为 SHDR 线性搭档档、`0x31A4=0x00` 无 LN2；14mm 超广角 `S5KJN1`；75mm 3.2× 长焦 `S5KJN1` 实证 `M07/M09` `2560×1920` 为 **`3.2× ISZ`** `16×`；前置 `OV32C` 含 `M04` RAW8 AON） | [13P 双语 HTML](offline-mode-atlases/Xiaomi-13-Pro/Xiaomi13Pro_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/Xiaomi-13-Pro/Xiaomi13Pro_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-13-Pro/Xiaomi13Pro_Sensor_Mode_Atlas_EN.png) | [13 Pro 报告](offline-mode-atlases/Xiaomi-13-Pro/nuwa_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-13-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-13-Pro/thought-chain.md) |
| **Xiaomi 13** (`fuxi` · SM8550) | **无硬件 LOFIC / 无片上 DCG14**（本地 Qwen4 2 分 57 秒闭环；主摄 23mm `IMX800` `M08–M11` 实锤 2/3 曝 DOL-HDR 非 DCG，含 480/960fps；超广角 15mm `OV13B10`；3.2× 长焦 75mm `S5K3K1`；前置 `OV32C`） | [13 双语 HTML](offline-mode-atlases/Xiaomi-13/Xiaomi13_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/Xiaomi-13/Xiaomi13_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-13/Xiaomi13_Sensor_Mode_Atlas_EN.png) | [13 报告](offline-mode-atlases/Xiaomi-13/fuxi_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-13/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-13/thought-chain.md) |
| **Xiaomi 12S Ultra** (`thor` · SM8475) | **无片上 DCG14 / 无硬件 LOFIC**（本地 Qwen4-SC117 零干预全自动找包+只拉 `vendor+odm`+自解 SM8475 v3.4 56B 符号表交付；主摄 23mm `IMX989` 含 4 档 DOL3 + 1 档 DOL2 + 480/960fps，`M11` 诚实标待实测；超广角 12mm + 5× 潜望 120mm 双 `IMX586`；前置 `OV32C`） | [12SU 双语 HTML](offline-mode-atlases/Xiaomi-12S-Ultra/Xiaomi12SUltra_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/Xiaomi-12S-Ultra/Xiaomi12SUltra_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-12S-Ultra/Xiaomi12SUltra_Sensor_Mode_Atlas_EN.png) | [12S Ultra 报告](offline-mode-atlases/Xiaomi-12S-Ultra/thor_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-12S-Ultra/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-12S-Ultra/thought-chain.md) |
| **Xiaomi 11 Ultra** (`star` · SM8350) | **无硬件 LOFIC · 主摄三星 `S5KGN2` 实锤 3 档 Smart-ISO Pro（`ON_CHIP_DCG12`）+ 三摄全 8K24p**（内置 SM8350 `v3.0.1` 原生解码，剔除 3 个 `mars` 混入模块；24mm `S5KGN2` 实证 `M05/M06/M17` 片上 12-bit DCG、`M07/M08` DOL2/3、`M01` 100MP 双核超分、`M03` `2× ISZ`、`1080p480` 与 `.so` `16×/64×` 分模式钳位；12mm + 120mm 双 `IMX586` 含 5× 潜望 `2× ISZ`；前置 `S5K3T2`） | [11U 双语 HTML](offline-mode-atlases/Xiaomi-11-Ultra/Xiaomi11Ultra_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/Xiaomi-11-Ultra/Xiaomi11Ultra_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-11-Ultra/Xiaomi11Ultra_Sensor_Mode_Atlas_EN.png) | [11 Ultra 报告](offline-mode-atlases/Xiaomi-11-Ultra/star_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-11-Ultra/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-11-Ultra/thought-chain.md) |
| **Xiaomi 10 Ultra** (`cas` · SM8250) | **无硬件 LOFIC · 首个 SM8250 `v2.0.0` 图谱 · 主摄豪威 `OV48C` 实锤单帧 DCG12（`4.4×` 黄金比）+ 2/3 曝 Stagger + 片上 12/14-bit SHDR**（24mm `OV48C` `M01` 单帧双原生 ISO `HCG 62× / LCG 15.5×`、`M07/08` 2/3 曝 Stagger、`M09/10` 片上合成 2 曝 SHDR 12/14-bit、`M06` 8K24p；12mm `IMX350`；48mm `S5K2L7`；120mm `IMX586` 含 8K24p；前置 `S5K3T2`） | [10U 双语 HTML](offline-mode-atlases/Xiaomi-10-Ultra/Xiaomi10Ultra_全镜头模式表.html) | [中文 PNG](offline-mode-atlases/Xiaomi-10-Ultra/Xiaomi10Ultra_传感器模式介绍图.png) · [EN PNG](offline-mode-atlases/Xiaomi-10-Ultra/Xiaomi10Ultra_Sensor_Mode_Atlas_EN.png) | [10 Ultra 报告](offline-mode-atlases/Xiaomi-10-Ultra/cas_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-10-Ultra/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-10-Ultra/thought-chain.md) |

> 完整规范细则见 [offline-mode-atlases/README.md](offline-mode-atlases/README.md)。
