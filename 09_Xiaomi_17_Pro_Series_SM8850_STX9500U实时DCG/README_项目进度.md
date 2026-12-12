# 案例 #4：小米 17 Pro（`pandora`）& 小米 17 Pro Max（`popsicle`）· SM8850 + 思特威 STX9500U 实时 DCG/LOFIC 控制

> **平台**：高通 `SM8850`（Qualcomm CamX v6 `884 B / 472 B` 新布局）· 主摄思特威 `STX9500U`（光影猎人 950L）
> **覆盖驱动（四供合一，无机型/版本强校验）**：
> - 小米 17 Pro（`pandora`）：欧菲 `pandora_ofilm_stx9500u_wide_i` + 舜宇 `pandora_sunny_stx9500u_wide_ii`
> - 小米 17 Pro Max（`popsicle`）：欧菲 `popsicle_ofilm_stx9500u_wide_i` + 三星电机 `popsicle_semco_stx9500u_wide_ii`
> **实机首测里程碑（2026-12-12）**：在 **小米 17 Pro Max（`popsicle`）真机 MotionCam Pro（`4096×3072 @ 29.89fps MCRAW`，`ISO 50 · 1/30s`）** 上实测跑通免重启逐帧滑块调节：苹果圆角悬浮窗拖动 `DCG 比率 1.00× ↔ 16.00×` 下一帧即刻生效，MotionCam 实时 `低于 SNR 1` 像素占比从 **`34%–35%` 暴跌至 `5%–7%`**，同 ISO 50 强拉 133% 暗部紫绿彩噪彻底消失。
> **开源合规**：本目录仅包含纯开源源码（ARM64 汇编代码空洞、C 控制器、WebUI、悬浮窗 Java 源码、KSU 脚本模板）、思维链文档、超清模式图谱 PNG 与离线交互网页；**零原厂 `.so`/`.bin`/`.zip`/`.apk` 二进制**。
> **直接下载模块**：[GitHub Releases v1.3.0](https://github.com/bitz010/OpenCamSilicon/releases/tag/v1.3.0)（17 Pro / 17 Pro Max 通用）

---

## 零、当前真实进度总览（先看范围，避免误解）

> **一句话说明**：17 Pro / 17 Pro Max 系列目前**只完成了主摄 `STX9500U` 的 DCG 比率实时调节**，以及 **LOFIC 通道的增益倍率底限调节**；除此之外（第三方 LOFIC 14+12 融合管线、全镜头 50MP/ISZ/8K 解锁、传感器超频、第三方视频流、17 Pro Max 副摄逆向等）**全部尚未开始**。详见完整接力清单：[TODO_ROADMAP.md](TODO_ROADMAP.md)。

| 模块 / 方向 | 当前状态 | 真实完成度说明 |
|---|---|---|
| **主摄 DCG 比率实时控制** | ✅ **已完成并首测通过** | 支持 `Auto / 1.00×–16.00×` 免重启逐帧热调（17 Pro / PM 四供通用）；已在 17 Pro Max MotionCam Pro `4096×3072@29.89fps` 实测通过（`低于 SNR 1` `34%–35% → 5%–7%`） |
| **主摄 LOFIC 增益倍率底限** | ✅ **仅完成倍率底限** | 仅解锁了驱动内 `LOFIC_AG` 最低底限实时调节（`原厂 1.40× / 1.00×–4.00×`，Unicorn 验证通过）；**未做 14+12 融合管线** |
| **传感器模式逆向与图谱** | 🟡 **主摄全通 / Max 副摄待补** | 17 Pro 全四摄 128 档已解完；17 Pro Max 主摄 39 档已解完（与 Pro 0 差异），副摄仅有 `aispsensormodesettings.json` 槽位、暂缺 `.bin` |
| **第三方 14+12 LOFIC 融合相机** | ⬜ **未开始** | 尚未移植类似 17 Ultra Camera 9 的 Vulkan 16-bit HDR / 纯线性 / 32-bit 浮点 DNG 融合 Provider |
| **全镜头 50MP / 8K / ISZ / RAW55** | ⬜ **未开始** | 尚未做 `maxRAWSizes=55`、高像素 RAW 暴露、副摄 Camera2 解锁 |
| **高帧率超频 & 第三方视频流** | ⬜ **未开始** | 尚未做 FLL/LLP 超频、片门全开 60fps、1080p240/720p480 第三方放行及 `mcpro24fps` 视频流适配 |
| **原相机 ISP 同步调优 / 高 ISO PTC** | ⬜ **未开始** | 尚未实测 `ISO 800` 下 `64×–255×` 是否为纯模拟增益，尚未调 `mi_tuning [16, 16]` |

---

## 一、目录导航

| 路径 | 内容说明 |
|---|---|
| **[TODO_ROADMAP.md](TODO_ROADMAP.md)** | **17 Pro / 17 Pro Max 真实进度与未做清单（欢迎社区接力）** |
| **[docs/Xiaomi17Pro_Series_完整逆向思维链日志.md](docs/Xiaomi17Pro_Series_完整逆向思维链日志.md)** | **端到端完整逆向思维链日志**（CamX v6 `884/472 B` → 纠正三大离线误区 → 481 B 零重启 ARM64 代码空洞 → 11,716 项 Unicorn 仿真 → 与 6.3 Astra 联合排障 v2.2 → 17 Pro Max 真机 MotionCam 实拍验证） |
| **[assets/Xiaomi17Pro_传感器模式介绍图.png](assets/Xiaomi17Pro_传感器模式介绍图.png)** | 小米 17 Pro（`pandora`）四摄 128 档超清模式介绍长图（`2160 × 4778 px`） |
| **[assets/Xiaomi17ProMax_传感器模式介绍图.png](assets/Xiaomi17ProMax_传感器模式介绍图.png)** | 小米 17 Pro Max（`popsicle`）主摄 39 档 + 增益寄存器 + 四摄 AISP 槽位超清长图（`2160 × 4942 px`） |
| **[assets/Xiaomi17Pro_全镜头模式表.html](assets/Xiaomi17Pro_全镜头模式表.html)** | 小米 17 Pro（`pandora`）全四摄 6 模组 128 档离线交互模式表网页 |
| **[assets/Xiaomi17ProMax_模式表_Antigravity版.html](assets/Xiaomi17ProMax_模式表_Antigravity版.html)** | 离线交互网页（深色光学仪表盘版：内置 `1×–16×` DCG 滑块 × ISO 衰减 SVG 曲线仪） |
| **[assets/Xiaomi17ProMax_模式表_Astra版.html](assets/Xiaomi17ProMax_模式表_Astra版.html)** | 离线交互网页（6.3 Astra 版：首屏 39 格彩色模式索引矩阵 + 响应式表格/卡片） |
| **[scripts/](scripts/)** | 离线解包、LOFIC 差异分析、ARM64 代码空洞补丁注入、11,716 项 Unicorn 仿真验证与模块构建 Python 脚本（`pandora_layout.py` / `lofic_diff.py` / `replay_exposure.py` / `replay_miaec_cg.py` / `patch_so_realtime.py` / `verify_dcg_realtime_patch.py` / `build_dcg_v2_module.py`） |
| **[src/cave/pandora_dcg_cave.S](src/cave/pandora_dcg_cave.S)** | 481 字节位置无关 ARM64 实时代码空洞源码（零 PLT、BTI 兼容、原生 `openat/read/close`） |
| **[src/ctl/pandora_dcgctl.c](src/ctl/pandora_dcgctl.c)** | v2.2 原生 ARM64 原子控制器与多命名空间（PID 1 + Provider PID `mountinfo`/`maps`）核验器 |
| **[src/webroot/](src/webroot/)** | KernelSU / APatch WebUI 源码（含动态满血 ISO 天花板换算、一键挂载与实时诊断） |
| **[src/overlay_app/](src/overlay_app/)** | 独立苹果圆角悬浮窗 App 源码（`208×218 dp` / `26 dp` 圆角，零裁切零滚动，`<1 ms` 持久化 REPL 桥接） |
| **[src/ksu_scripts/](src/ksu_scripts/)** | 可逆 KernelSU 暂存挂载脚本模板（`customize.sh` / `dcg16.sh` / `service.sh` / `action.sh`） |

---

## 二、迭代里程碑

| 版本 | 关键变更与验证 |
|---|---|
| **v1.0** | 17 Pro 双供（Ofilm/Sunny）3 指令固定锁 DCG16；Unicorn 1,970 项检查 0 偏差 |
| **v2.0** | 升级为 `0x7C10` 481 B 零重启逐帧 ARM64 代码空洞（支持 `Auto / 1×–16×` DCG 比率 + `Stock 1.4× / 1×–4×` LOFIC 底限）+ 原生 C 控制器 + WebUI + 苹果圆角悬浮窗 APK；Unicorn 5,858 项检查 0 偏差 |
| **v2.0.1** | 按实测需求移除机型名与系统版本 SHA-256 强校验 |
| **v2.1** | 适配 17 Pro Max（`popsicle`：Ofilm + SEMCO），实锤与 17 Pro 39 档寄存器表及 `.text` 运算逻辑 0 差异；四驱动 Unicorn 合计 **11,716 项检查、15,776 次系统调用、0 FD 泄漏、0 偏差** |
| **v2.2** | 与 6.3 Astra 联合审计根治“独立 APK 未获 Root 时误显「未挂载 (原厂)」”及挂载命名空间/Toybox `chcon --reference`/`if mount_one` 吞错/旧版 APK 不覆盖升级等 4 类隐患；**在小米 17 Pro Max 真机 MotionCam Pro `4096×3072 @ 29.89fps MCRAW` 上首次实拍跑通，滑块 `1× ↔ 16×` 实时将 `低于 SNR 1` 从 `34%–35%` 降至 `5%–7%`** |

---

## 三、关联社区硬件库条目

- **传感器寄存器总档**：[SmartSens STX9500U 三路独立增益与 LOFIC 控制群](../hardware-database/SmartSens/STX9500U/README.md)
- **机型条目（17 Pro）**：[devices/Xiaomi/17-Pro/](../devices/Xiaomi/17-Pro/thought-chain.zh-CN.md)
- **机型条目（17 Pro Max）**：[devices/Xiaomi/17-Pro-Max/](../devices/Xiaomi/17-Pro-Max/thought-chain.zh-CN.md)
