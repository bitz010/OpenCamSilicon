> **Language**: [English](thought-chain.md) | **简体中文**

# vivo X90 Pro — 逆向思维链与排障日志

## 1. 现象与基线诊断（Phenomenon & Baseline）
- 原厂 vivo X90 Pro（天玑 9200 `MT6985`，实测 Android 16 / SDK 36）搭载 1 英寸 `Sony IMX989` 主摄（3-trio C-PHY）、`IMX758` 50MP 长焦（4-lane D-PHY）、`IMX663` 超广角（4-lane D-PHY）与 `S5KGD2` 32MP 前置（4-lane D-PHY），但第三方 Camera2 应用默认仅能访问主摄 12.5MP 10-bit RAW，副摄（ID 2/3）在 `CameraService` 层被拦截为 `system only device`，且 50MP 全像素、ISZ、14-bit DCG16、4K+ 120fps、片门全开 90fps 与 300 Mbps HEVC 均被屏蔽。

## 2. 逆向锚点与推理过程（Reverse-Engineering Anchors & Deduction）
- **静态流表与权限锚点**：定位 `libmtkcam_metastore.so`、`libmtkcam.logicalmodule.so` 与 `libmtkcam_hal_core_featurepolicy.so`，确认副摄隐藏与 50MP TG 裁剪源自 vendor 层元数据与 `PlatformEnvironImpl::isPublicDevice` 过滤，而非物理硬件限制。
- **DCG16 14-bit 全链路锚点**：不仅在传感器内核 `mode 20` 注入 IMX989 DCG16 寄存器，更通过直方图码阶与暗部偏蓝/紫色同心环现象一路追查至 `libccd.so` 14/16-bit LBIT 位宽放行、`OBC=-256`、`LSC_R1/R1W/T1` 旁路、`AAO pregain1>>4`、`LTM/GGM` Möbius 压扩与 `TNC_TGGM_END_VAR` 竞态，在独立 Camera2 端点 `ID 9` 打通 14-bit 有效输出（v4.0 实测最高 `49.96 fps` 中位帧率）。
- **纯 VTS 超频与 `adaptor_ctx` 同步**：通过可逆 `kprobe` LKM（`x90_dcg_helper_v4.c`）在内核运行时改写多模式消隐/时钟并同步 `adaptor_ctx`，在不刷写任何物理分区的前提下实测达成 `4096x2304 @ 119.90 fps`（HEVC 实录 `119.42 fps / 275.5 Mbps / 0 丢帧`）、4:3 片门全开 `90.02 fps`、8K `43.99 fps`、长焦 4× ISZ `45.00 fps`、超广角 1080p `119.91 fps` 与前置 3.2K `90.18 fps`。

## 3. 排除的路径与踩坑记录（Ruled-Out Paths & Pitfalls）
- **排除直接改原厂相机 APK**：任何对 `com.android.camera` 的魔改都会在商店更新后失效；全部在 vendor 层隔离 `ID 0` 与新增 ID，实现 23 路全开与 `VivoCamera 13.0.51.35` 热共存（热启动 `680 ms`、0 崩溃）。
- **排除 `IMX758` 强切 C-PHY**：实测长焦 `IMX758` 切换 C-PHY 失败，长焦与超广角均保持 4-lane D-PHY。
- **踩坑 1：RAW16 容器 ≠ 真 14-bit**：Android Camera2 `RAW_SENSOR (RAW16)` 本身只是 16-bit 容器，普通 10-bit 传感器也走它；必须用直方图有效码阶、寄存器实证与 ISP `LBIT` 链路证明真 14-bit DCG 输出。
- **踩坑 2：项目复盘发现的系统性盲区（已沉淀为 OpenCamSilicon v7.2 门禁规则）**：
  1. **副摄 4K60 余量**：长焦（`IMX758 m5`）与超广角（`IMX663 m5`）4K 视频停在 `4K48`（沿用 8K24 两倍行时序），`55/60fps` 未完成压测汇总；现由 `audit_gate.py v7.2` 强制核查每颗镜头的零售/原厂帧率底线。
  2. **同传感器行频守恒（`L = FLL × fps`）**：主摄 50MP 30fps 与 2× ISZ 60fps 均达 `~18.4 万行/秒`，而 1.4× ISZ 量产稳定在 `49.99 fps`（`~16.2 万行/秒`；`55 fps` 请求最快帧等效 `54.969 fps`，但中位帧率掉到 `27.484 fps`）。现由 `audit_gate.py v7.2` 强制检查同读出组 >10% 行频落差并要求附硬件墙证据。
  3. **低分辨率与前置挡位覆盖**：前期聚焦最高分辨率，未补全前置 4K30 与主摄/长焦 1080p 高帧率表项；现已由 `audit_gate.py v7.2` 机械锁死逐镜头全挡位检查。

## 4. 硬件物理墙与超频边界（Hardware Walls & OC Limits）
- IMX989 1×1 全像素行频实测天花板约 `184k lines/s`（50MP 从原厂 `15 fps` 推至 `29.99 fps`、2× ISZ `60.00 fps`、8K `43.99 fps`）；2×2 binning 4K+ 稳居 `119.90 fps`，4:3 片门全开稳居 `90.02 fps`，DCG16 14-bit 稳居 `49.96 fps`。
- 硬件 HEVC 编码器在 v4.0 中解锁上限为 `300 Mbps / 6,000,000 blocks/s`（覆盖 8K44 与 4:3 片门全开 90fps），实录 `275.5–288.25 Mbps` 零丢帧。

## 5. 最小验证闭环（Minimal Verification Loop）
1. 依次单独执行 `/data/adb/modules/dcg16_50mp/dcg.sh on`、`/data/adb/modules/dcg16_50mp/dcg.sh status` 与 `/data/adb/modules/dcg16_50mp/dcg.sh off`（勿用管道符 `|` 连接），确认秒级热切换与关闭后 `DRIVERS=none`。
2. 在 `STATE=on`（23 路 Camera2 端点）下同时验证原厂相机（热启动与 `ID 0` 4K60 0 丢帧）、MotionCam Pro（`ID 9/11/12/14/15/18/19/20/21/22`）与 `mcpro24fps`（`4096x2304@120` 与 `ID 9` DCG16 Log）。
3. 核对录制统计（`HW_FPS`、`DT_P50`、丢帧数、高光 `max_f2f` 波动与 14-bit 直方图有效码阶）。
