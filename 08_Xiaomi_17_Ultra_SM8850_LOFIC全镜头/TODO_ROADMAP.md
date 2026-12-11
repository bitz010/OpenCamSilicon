# Xiaomi 17 Ultra (`nezha`, SM8850) 未完成项、已知限制与社区接力清单 (TODO Roadmap)

> **原则：实事求是，严格区分「RAW 流」与「视频流（YUV / 录像流）」，绝不夸大。**

---

## 一、现状总览：RAW 流 vs 视频流（一目了然）

| 类别 | 具体能力 | 当前状态 | 真实说明 |
|---|---|---|---|
| **RAW 流** | Camera 9 OV50X `14+12 / 14+10` LOFIC 16-bit RAW 静态抓拍与 30fps 取景 | ✅ 实机可用 | 全 ISO 50~800 真 HDR 曲线 + 避坑 1.50 纯线性 + ISO 50~800 限幅 |
| **RAW 流** | **32-bit IEEE 浮点纯无损线性 DNG 直出** | ✅ 实机可用 | 悬浮窗一键 `◉ 32-bit 无损抓拍` + WebUI 立即/5 秒延时抓拍，暗部 0 损 + 吃满 100% LOFIC 高光，自动存 `/sdcard/DCIM/X17-FloatDNG/` |
| **RAW 流** | 原厂相机全焦段 / 徕卡一瞬 / 2 亿共存 + 100GB 日志防膨胀 | ✅ 实机可用 | 13 个传感器 `.bin` `+0x130` 能力对全归原厂，原厂 2 亿 (`16320×12288`) 正常出图 |
| **RAW 流** | **片门全开 60fps (`4096×3072 @ 60fps`) RAW 流** | ❌ **打开卡死** | 菜单虽有 `60fps` 选项，但实机在 MotionCam 等软件中开启会卡死/冻结（请用 `30fps` 稳态档） |
| **RAW 流** | 高像素/高帧率 DCG 或 LOFIC RAW 流（50MP / 8K 连续流） | ❌ **未完成** | 尚未实现高像素高帧率 DCG/LOFIC 连续 RAW 流 |
| **RAW 流** | 低分辨率高帧率 RAW 流（`1080p 240/480fps`、`720p 480fps`、`4K 120fps`） | ❌ **未完成** | 尚未解锁并实机跑通 |
| **视频流 (YUV/录像)** | **所有自定义视频流（高分高帧 / DCG / LOFIC / 50MP 超采样 12.5MP）** | ❌ **全部未做** | **目前视频流一个都没有改，完全与原厂一模一样！** |

---

## 二、社区接力 TODO 清单（欢迎 Issue / PR！）

### 1. 视频流（YUV / 10-bit P010 / 硬件编码录像流）—— 目前 0 落地
- **现状**：目前模块**没有修改或新增任何视频流管线**，录像视频流与原厂完全一致。
- **待攻关方向**：
  - 高像素/高帧率 DCG 或 LOFIC 视频流输出；
  - **50MP / 8K 实时 GPU 超采样 12.5MP / 4K 真全彩视频流**：绕开传感器 2×2 Binning 的模糊与摩尔纹，用 Adreno 840 Vulkan Compute 完成「Quad-Bayer 去马赛克 + 抗混叠 2:1 超采样 → 10-bit 4:2:2/4:4:4 YUV 视频流」：
    * 超采样/缩放参考：`haasn/libplacebo`（EWA Lanczos / Ginseng / Mitchell 原生 Vulkan GLSL Compute）；
    * Quad-Bayer 重排去马赛克参考：`bjzhou/PhotonCamera`（含 `PhotonVidCam` 分支）、RawTherapee/darktable 的 **RCD** 算法、`andrey-konovalov/debayer-ssbo-demo`；
    * 实时锐化/轻量 AI 上采样参考：`GPUOpen-Effects/FidelityFX-FSR`（CAS）、`Artoriuz/ArtCNN` / `FSRCNNX`（GLSL 版）、`Jamy-L/Handheld-Multi-Frame-Super-Resolution`。

### 2. 片门全开 60fps (`4096×3072 @ 60fps`) RAW 流实机卡死修复
- **现状**：`v84-opengate-60` 与 `exp-*-60` 虽有菜单选项，但实机在 MotionCam 中切换开启会卡死。
- **排查方向**：`wide_i_14_*_60.bin` 的 VTS / 帧时长与 CamX Pipeline 缓冲队列背压、16.6ms 预算下 `provider_exp.so` 融合/预览拷贝队列与 Fence 同步。

### 3. 高像素高帧率 DCG / LOFIC RAW 流（50MP / 8K）
- **现状**：`exp-50mp-dag-*` / `exp-8k-dag-*` 仍为实验占位，尚未打通真正稳定的高像素高帧率 DCG 或 LOFIC 连续 RAW 流。

### 4. 低分辨率高帧率模式（RAW 流 & 视频流）
- **主摄 OV50X**：Mode 33 (`1920×1080 @ 480fps`)、Mode 34 (`1280×720 @ 480fps`)、`1080p @ 120/240fps`、`4K @ 120fps`；
- **副摄（超广角 `S5KJN5` / 长焦 `S5KHPE` / 前摄 `OV50M`）**：各自 `1080p / 720p` 高帧率模式；
- 可参考同仓库社区 PR #1（Redmi K70 Pro `manet` 高帧率解锁）及 `qti_v6_inspect.py`。

### 5. 传感器超频（VTS / HTS / MIPI PLL 超频探索）
- **现状**：仅保留离线寄存器分析思路，未做长期稳定压测（“超频也就玩玩而已”，欢迎极客折腾），包括主摄 50MP/8K 提帧、长焦 `S5KHPE` M06 (`30fps -> 39.4fps`) 等，需注意 MIPI C-PHY 带宽、IFE 时钟与温控限制。

### 6. 免 Root 厂商私有会话配置 / `rawr` 操作码
- **现状**：已完成静态逆向分析，见 [sol_xiaomi_vendor_private_session_nonroot.md](02_逆向分析与思维链/sol_xiaomi_vendor_private_session_nonroot.md)，尚未落地客户端。
- **目标**：在不 Root 下通过小米/高通私有 `OperationMode` 与 `SessionParameters` 访问 2 亿、DCG、ISZ 等隐藏能力（可结合开源 `utalpt/rawr`）。

### 7. 第三方 Camera2 双 IFE 2 亿像素 (`S5KHPE 16320×12288`) 共存方案
- **现状**：为 100% 保住原厂相机 2 亿模式，已撤除 `camera.qcom.sm8850.200mp.so`；普通第三方 Camera2 仍受单 IFE `8192` 门控限制。

### 8. OV50X 物理 DCG 增益比例与 LOFIC 底层链路深挖
- **现状**：实测物理 DCG 增益上限并非任意 16× 全区间扩展，LOFIC 溢出电容增益极低；底层是否还能通过寄存器组合挖掘更高原生 DCG 比率，待后续社区进一步逆向。
