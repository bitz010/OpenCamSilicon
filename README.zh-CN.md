> **Language**: [English](README.md) | **简体中文**

# OpenCamSilicon

[![CI](https://github.com/bitz010/OpenCamSilicon/actions/workflows/validate-hardware-db.yml/badge.svg)](https://github.com/bitz010/OpenCamSilicon/actions/workflows/validate-hardware-db.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/%E6%94%AF%E6%8C%81%E5%B9%B3%E5%8F%B0-%E9%AB%98%E9%80%9A%20CamX%20%7C%20%E8%81%94%E5%8F%91%E7%A7%91%20HAL3-green.svg)](#一仓库目录结构)
[![MCRAW 交流群](https://img.shields.io/badge/QQ%E7%BE%A4%20%7C%20MCRAW%E4%BA%A4%E6%B5%81%E7%BE%A4-785344874-12B7F5?logo=tencentqq&logoColor=white)](#五社区交流群)
[![相机硅基实验室](https://img.shields.io/badge/QQ%E7%BE%A4%20%7C%20%E7%9B%B8%E6%9C%BA%E7%A1%85%E5%9F%BA%E5%AE%9E%E9%AA%8C%E5%AE%A4-1139551172-12B7F5?logo=tencentqq&logoColor=white)](#五社区交流群)

**Android 相机传感器底层解锁、像素级超频知识库与自动化逆向 Agent Skills**

> *Cross-platform (Qualcomm CamX & MediaTek HAL3) Android camera sensor reverse-engineering knowledge base, pixel-pure overclocking toolkit, and fail-closed Codex / AI Agent skills.*

> **开源内容总览**：`OpenCamSilicon` 同时开源 **跨平台 Android 相机传感器底层逆向知识库（联发科 MTK HAL3 + 高通 Qualcomm CamX/CHI 双平台实证）**、**可复现内核 LKM / NDK 压测工具源码**，以及 **两套经过三轮对抗审查打磨至 v7.2 的原生 AI Agent / Codex Skills**（支持全自动完成相机基线侦察、官方 CMOS 数据手册与零售规格对齐、高像素/RAW16/DCG16/ISZ/高帧率像素级纯净超频与可逆 KernelSU 模块打包）。
>
> **合规说明**：本开源仓库仅包含**通用技术文档、逆向思维链、自研源码/脚本与 Agent Skills**；所有原厂私有 `.so`/`.bin` 二进制、`.mcraw`/`.raw` 原始样片、个人设备序列号与历史卡刷归档均已剥离。

---

## 一、仓库目录结构

| 目录 / 文件 | 定位 | 说明 |
|---|---|---|
| **[hardware-database/](hardware-database/)** | **社区共建 SoC 与 CMOS 寄存器数据库** | 高通/联发科平台共性规律（`SM8850` / `SM8650` / `SM8550` / `MT6985`）+ 手机四大 CMOS 跨代总表：**[索尼 IMX/LYT](hardware-database/Sony/Common-Register-Map/README.md)**（38 颗 + [IMX989](hardware-database/Sony/IMX989/README.md)）、**[豪威 OV](hardware-database/OmniVision/Common-Register-Map/README.md)**（45 份驱动 + [OV50X LOFIC+DCG](hardware-database/OmniVision/OV50X/README.md)）、**[思特威 SC](hardware-database/SmartSens/Common-Register-Map/README.md)**（47 颗型号 + [STX9500U 三路 DCG+LOFIC](hardware-database/SmartSens/STX9500U/README.md)）与 **[三星 ISOCELL S5K](hardware-database/Samsung/Common-Register-Map/README.md)**（20 颗型号，含 2 亿 `HP3SP`/`HPE`、`GN8` iDCG 与长焦 `3K1`/`3M5SX`） |
| **[devices/](devices/)** | **社区共建机型硬件库（PR 标准格式）** | 每台机型包含 `device.json`、`capabilities.json`、`unlock-recipe.md`、**必填 `thought-chain.md`（逆向思维链日志）** 与 **必填 `progress.md`（已完成/未完成进度日志）** |
| **[scripts/validate_hardware_db.py](scripts/validate_hardware_db.py)** | **本地与 GitHub Actions 自动校验门禁** | 自动核查 Schema、验证分级（禁未验证标 `live_verified`）、零原厂二进制与思维链日志完整性 |
| **[01_通用移植教程/](01_通用移植教程/README.md)** | **跨机型通用逆向方法论（00–11 章 + 案例索引）** | 覆盖联发科 + 高通双平台的 20+ 核心思维链、传感器寄存器/PLL/CSI/HAL3/CamX、50MP/ISZ/DCG16/高帧率超频、SMVR、编码器与排障方法 |
| **[02_X90_Pro_项目文档与参考资料/](02_X90_Pro_项目文档与参考资料/README_项目进度.md)** | **联发科天玑 9200 案例文档（vivo X90 Pro）** | IMX989 + IMX758 + IMX663 + S5KGD2 全镜头高像素/DCG16/4K120 迭代记录、问题闭环日志（ISSUES）与 Sony 传感器移植参考资料 |
| **[03_KSU模块与发布包/](03_KSU模块与发布包/)** | **可逆 KernelSU 模块脚本模板（源码）** | `dcg.sh` / `customize.sh` / `hot-install.sh` / `rebuild_v40_oc.py` / WebUI 模板（零分区刷写，仅保留纯脚本文本源码，无原厂二进制） |
| **[04_内核驱动源码/](04_内核驱动源码/)** | **可逆 LKM 与 NDK Camera2 压测源码** | `x90_dcg_helper_v4.c`（kprobe 运行时寄存器注入）与跨机型通用无头压测源码 `oc_work/cam2_oc_bench.cpp`（`libcamera2ndk` + `libmediandk`） |
| **[05_实验数据与备份/](05_实验数据与备份/)** | **专题实验复核文档** | Camera2 50MP 副摄机制分析、DCG 暗部噪声复核报告、低 ISO 相位对焦光学复核记录 |
| **[06_OnePlus_Pad3Pro_高通平台/](06_OnePlus_Pad3Pro_高通平台/README_项目进度.md)** | **高通 SM8850（骁龙 8 至尊版 Gen 5）案例文档** | 思特威 SC1320CS / SC820CS CamX v6 `.sensormodule.*.bin` 逆向报告、CRC64 重算/补丁脚本、实机超频物理墙（PGA GBW / 行时序）、**2 帧伪 DCG HAL 融合参考源码**（`recovered_source_only`）与进度日志 |
| **[08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/](08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/README_项目进度.md)** | **高通 SM8850 旗舰案例 #3（Xiaomi 17 Ultra）** | OV50X 14+12 LOFIC+DCG16 @ 60.2fps 原生 Vulkan Provider、全 ISO HDR & DCG16 底噪匹配纯线性、全镜头 50MP + 原厂双 IFE 200MP 保护、苹果圆角悬浮窗源码与 120+ 传感器图谱 |
| **[09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/](09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/README_项目进度.md)** | **高通 SM8850 案例 #4（Xiaomi 17 Pro / Pro Max · 早期进度）** | **当前仅完成**：主摄 STX9500U 实时 DCG 比率（`1×–16×`）与 LOFIC 增益倍率底限（`1×–4×`）零重启代码空洞 + 悬浮窗（`v2.2`，17 Pro Max MotionCam 已实测）；**LOFIC 融合、50MP/ISZ/超频、视频流与 Max 副摄均未开始**（见 [TODO_ROADMAP](09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/TODO_ROADMAP.md)） |
| **[07_Codex_Skills/](07_Codex_Skills/)** | **两套 v7.2 自动化逆向 Codex Skills + 回归测试** | `android-cam-unlock-standalone`（零知识库独立版）与 `android-cam-unlock-kb`（联动本知识库版）+ 30 项自动回归测试套件 |

---

## 二、两套 Codex / AI Agent Skills 快速使用（v7.2 Fail-Closed）

`07_Codex_Skills/` 提供两套脚本字节一致、内置 **5 阶段 Fail-Closed 状态机 + 100 分机器自审门禁（`audit_gate.py v7.2`）+ 双轮内置对抗审计（`ADVERSARIAL_PASS_1.json` / `ADVERSARIAL_PASS_2.json`）** 的 Skill，即使在较弱模型上也能逐步推进、杜绝漏镜头/漏分辨率挡位/低于零售规格/虚假自评：

| Skill 名称 | 适用场景 | 特点 |
|---|---|---|
| **`android-cam-unlock-standalone`** | **零依赖独立开箱即用** | 不依赖任何外部知识库目录，内置高通 CamX v6 解码器、ARM64 ELF 反汇编器、只读 ADB 侦察器与全套方法论手册 |
| **`android-cam-unlock-kb`** | **与本开源知识库联动** | 开局优先检索 `hardware-database/`、`devices/`、`thought-chain.md` 与历史案例复用先验经验（同时强制在目标机自身固件上核验具体偏移与哈希，绝不盲粘），并在 Stage 6 自动生成 PR 所需的设备五件套（含思维链与已完成/未完成进度日志） |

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

### 已收录离线逆向模式表（全 7 机统一双语 `v2_unified`）

| 机型（代号 / SoC） | 硬件 LOFIC 核验结论与核心发现 | 双语交互网页（14 列 + Fill 抽屉） | 2160px 超清图（中 / 英） | 深度报告 / 寄存器专表 | 进度日志 & 思维链 |
|---|---|---|---|---|---|
| **Xiaomi 18 Pro Max** (`madrid` · SM8950) | **18 系列唯一有硬件 LOFIC**（`0xBFA1 wide_c/d` M06/M12 `LOFIC ISO 58–800`、M17 `58–400`，动态 `hdrDeclineRatio` 上限 `V/1.17f`） | [18PM 双语 HTML](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [主摄 LOFIC](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_madrid_主摄LOFIC深度分析.md) · [副摄](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_madrid_副摄与调优分析.md) · [LOFIC 寄存器与倍率专表（对标 17U）](offline-mode-atlases/Xiaomi-18-Pro-Max/Xiaomi18ProMax_LOFIC双流控制寄存器与增益倍率专表_对标17U.md) | [progress.md](offline-mode-atlases/Xiaomi-18-Pro-Max/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-18-Pro-Max/thought-chain.md) |
| **Xiaomi 18 Pro** (`hongkong` · SM8950) | **无硬件 LOFIC**（`0xBF89` M05/M08 仅 DCG+VS，底码 `0x0080`；HP5 `1×=ISO 20`） | [18P 双语 HTML](offline-mode-atlases/Xiaomi-18-Pro/Xiaomi18Pro_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-18-Pro/Xiaomi18Pro_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-18-Pro/Xiaomi18Pro_Sensor_Mode_Atlas_EN_Astra.png) | [18 Pro 分析报告](offline-mode-atlases/Xiaomi-18-Pro/hongkong_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-18-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-18-Pro/thought-chain.md) |
| **Xiaomi 18** (`venice` · SM8950 `art`) | **无硬件 LOFIC**（`0xBF89` M05/M08 仅 DCG+VS，主摄双供 `v0 M05` 有 `ADC 0/1` 差异） | [18 双语 HTML](offline-mode-atlases/Xiaomi-18/Xiaomi18_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-18/Xiaomi18_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-18/Xiaomi18_Sensor_Mode_Atlas_EN_Astra.png) | [18 分析报告](offline-mode-atlases/Xiaomi-18/venice_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-18/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-18/thought-chain.md) |
| **Xiaomi 17 Pro Max** (`popsicle` · SM8850) | **主摄 `STX9500U` 有硬件 LOFIC**（4 档双流 LOFIC `ISO 70–797` + `M38` 单路；`M29` 起步 `ISO 125`；全 OTA 补齐潜望长焦 **`S5KGN8`** 含 4K120/240/480fps） | [17PM 双语 HTML](offline-mode-atlases/Xiaomi-17-Pro-Max/Xiaomi17ProMax_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-17-Pro-Max/Xiaomi17ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-17-Pro-Max/Xiaomi17ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [17 Pro Max 分析报告](offline-mode-atlases/Xiaomi-17-Pro-Max/popsicle_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-17-Pro-Max/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-17-Pro-Max/thought-chain.md) |
| **Xiaomi 17 Pro** (`pandora` · SM8850) | **主摄 `STX9500U` 有硬件 LOFIC**（4 档双流 LOFIC `ISO 70–797` + `M38` 单路；长焦 `S5KJN5` 实锤 **`M07` RAW12 DSG** `ISO 25–500`、`M06` 为 RAW10） | [17P 双语 HTML](offline-mode-atlases/Xiaomi-17-Pro/Xiaomi17Pro_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-17-Pro/Xiaomi17Pro_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-17-Pro/Xiaomi17Pro_Sensor_Mode_Atlas_EN_Astra.png) | [17 Pro 分析报告](offline-mode-atlases/Xiaomi-17-Pro/pandora_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-17-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-17-Pro/thought-chain.md) |
| **Xiaomi 17** (`pudding` · SM8850) | **无实证硬件 LOFIC**（`OVX9500` 5 档 RAW14 DCG，`1×=ISO 64`，8K `M17` `ISO 44–1020`，满血 16× `≤1471`） | [17 双语 HTML](offline-mode-atlases/Xiaomi-17/Xiaomi17_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-17/Xiaomi17_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-17/Xiaomi17_Sensor_Mode_Atlas_EN_Astra.png) | [17 分析报告](offline-mode-atlases/Xiaomi-17/pudding_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-17/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-17/thought-chain.md) |
| **Xiaomi 15 Pro** (`haotian` · SM8750) | **无实证硬件 LOFIC**（`OVX9100` `M04/11/16/22` 为 DXG Timing 分离双流 2×10b，`M20` 为唯一片上合成 RAW14 DCG，R16 / Q10 5908 下 E0 首次限幅对应请求 `ISO 1150`；`IMX858` 5× 潜望 `0x03DF` = `ISO 1552` 与 `1–15×` 非 Capture DG；全系 `1×=ISO 50`） | [15P 双语 HTML](offline-mode-atlases/Xiaomi-15-Pro/Xiaomi15Pro_全镜头模式表_Astra版.html) | [中文 PNG](offline-mode-atlases/Xiaomi-15-Pro/Xiaomi15Pro_传感器模式介绍图_Astra版.png) · [EN PNG](offline-mode-atlases/Xiaomi-15-Pro/Xiaomi15Pro_Sensor_Mode_Atlas_EN_Astra.png) | [15 Pro 分析报告](offline-mode-atlases/Xiaomi-15-Pro/haotian_传感器模式与增益分析报告.md) | [progress.md](offline-mode-atlases/Xiaomi-15-Pro/progress.md) · [thought-chain.md](offline-mode-atlases/Xiaomi-15-Pro/thought-chain.md) |

> 完整规范细则见 [offline-mode-atlases/README.md](offline-mode-atlases/README.md)。
