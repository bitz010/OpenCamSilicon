# 案例 #4：小米 17 Pro（`pandora`）& 小米 17 Pro Max（`popsicle`）· SM8850 + 思特威 STX9500U 实时 DCG/LOFIC 控制

> **平台**：高通 `SM8850`（Qualcomm CamX v6 `884 B / 472 B` 新布局）· 主摄思特威 `STX9500U`（光影猎人 950L）
> **覆盖驱动（四供合一，无机型/版本强校验）**：
> - 小米 17 Pro（`pandora`）：欧菲 `pandora_ofilm_stx9500u_wide_i` + 舜宇 `pandora_sunny_stx9500u_wide_ii`
> - 小米 17 Pro Max（`popsicle`）：欧菲 `popsicle_ofilm_stx9500u_wide_i` + 三星电机 `popsicle_semco_stx9500u_wide_ii`
> **实机首测里程碑（2026-12-12）**：在 **小米 17 Pro Max（`popsicle`）真机 MotionCam Pro（`4096×3072 @ 29.89fps MCRAW`，`ISO 50 · 1/30s`）** 上实测跑通免重启逐帧滑块调节：苹果圆角悬浮窗拖动 `DCG 比率 1.00× ↔ 16.00×` 下一帧即刻生效，MotionCam 实时 `低于 SNR 1` 像素占比从 **`34%–35%` 暴跌至 `5%–7%`**，同 ISO 50 强拉 133% 暗部紫绿彩噪彻底消失。
> **开源合规**：本目录仅包含纯开源源码（ARM64 汇编代码空洞、C 控制器、WebUI、悬浮窗 Java 源码、KSU 脚本模板）、思维链文档、超清模式图谱 PNG 与离线交互网页；**零原厂 `.so`/`.bin`/`.zip`/`.apk` 二进制**。

---

## 一、目录导航

| 路径 | 内容说明 |
|---|---|
| **[docs/Xiaomi17Pro_Series_完整逆向思维链日志.md](docs/Xiaomi17Pro_Series_完整逆向思维链日志.md)** | **端到端完整逆向思维链日志**（CamX v6 `884/472 B` → 纠正三大离线误区 → 481 B 零重启 ARM64 代码空洞 → 11,716 项 Unicorn 仿真 → 与 6.3 Astra 联合排障 v2.2 → 17 Pro Max 真机 MotionCam 实拍验证） |
| **[assets/Xiaomi17Pro_传感器模式介绍图.png](assets/Xiaomi17Pro_传感器模式介绍图.png)** | 小米 17 Pro（`pandora`）四摄 128 档超清模式介绍长图（`2160 × 4778 px`） |
| **[assets/Xiaomi17ProMax_传感器模式介绍图.png](assets/Xiaomi17ProMax_传感器模式介绍图.png)** | 小米 17 Pro Max（`popsicle`）主摄 39 档 + 增益寄存器 + 四摄 AISP 槽位超清长图（`2160 × 4942 px`） |
| **[assets/Xiaomi17ProMax_模式表_Antigravity版.html](assets/Xiaomi17ProMax_模式表_Antigravity版.html)** | 离线交互网页（深色光学仪表盘版：内置 `1×–16×` DCG 滑块 × ISO 衰减 SVG 曲线仪） |
| **[assets/Xiaomi17ProMax_模式表_Astra版.html](assets/Xiaomi17ProMax_模式表_Astra版.html)** | 离线交互网页（6.3 Astra 版：首屏 39 格彩色模式索引矩阵 + 响应式表格/卡片） |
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
