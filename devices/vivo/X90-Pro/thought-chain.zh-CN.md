> **Language**: [English](thought-chain.md) | **简体中文**

# vivo X90 Pro — Reverse-Engineering Thought Chain & Pitfalls Log

## 1. 现象与基线诊断（Phenomenon & Baseline）
- 原厂 vivo X90 Pro（天玑 9200 `MT6985`）虽搭载 1 英寸 Sony IMX989、IMX758 50MP 长焦、IMX663 超广角与 S5KGD2 32MP 前置，但第三方 Camera2 应用默认仅能访问主摄 12.5MP 10-bit RAW，副摄（ID 2/3）在 `CameraService` 层被拦截为 `system only device`，且 50MP 全像素、ISZ、原生 14-bit DCG16、4K+ 120fps 与 300 Mbps HEVC 均被屏蔽。

## 2. 逆向锚点与推理过程（Reverse-Engineering Anchors & Deduction）
- **静态流表与权限锚点**：定位 `libmtkcam_metastore.so`、`libmtkcam.logicalmodule.so` 与 `libmtkcam_hal_core_featurepolicy.so`，确认副摄隐藏与 50MP TG 裁剪源自 vendor 层元数据与 `PlatformEnvironImpl::isPublicDevice` 过滤，而非物理硬件限制。
- **DCG16 14-bit 全链路锚点**：不仅在传感器内核 `mode 20` 注入 IMX989 DCG16 寄存器，更通过实测直方图与暗部偏色/紫色同心环现象一路追查至 `libccd.so` 位宽放行、`OBC=-256`、`LSC` 旁路、`AAO pregain1>>4`、`LTM/GGM` Möbius 压扩与 `TNC_TGGM_END_VAR` 竞态，彻底打通原生 14-bit 录像与 RAW。
- **纯 VTS 超频与 `adaptor_ctx` 同步**：通过 `kprobe` 在内核运行时改写 `mode 7`/`mode 18` 行长/帧长并同步 `adaptor_ctx`，在不刷写任何物理分区的前提下实测达成 `4096x2304 @ 119.42 fps`（0 丢帧、1 µs 抖动、275.5 Mbps）。

## 3. 排除的路径与踩坑记录（Ruled-Out Paths & Pitfalls）
- **排除直接改原厂相机 APK**：任何对 `com.android.camera` 的魔改都会在商店更新后失效；全部在 vendor 层隔离 `ID 0` 与新增 ID，实现 23 路全开热共存。
- **踩坑 1：RAW16 容器 ≠ 真 14-bit**：Android Camera2 `RAW_SENSOR (RAW16)` 本身只是 16-bit 容器，普通 10-bit 传感器也走它；必须用直方图有效码阶、寄存器实证与 ISP `LBIT` 链路证明真 14-bit DCG。
- **踩坑 2：项目复盘发现的系统性盲区（已沉淀为 OpenCamSilicon v7.2 门禁规则）**：
  1. **零售规格底线遗漏**：后期复盘发现，副摄长焦与超广角曾停在 `4K48`，低于官方零售规格 `4K60`（4K48 恰好是 8K24 的两倍，说明沿用了 8K 慢行时序而未释放 4K 余量）。
  2. **同传感器行频守恒未推满**：主摄 50MP 30fps 与 2× ISZ 60fps 行频均卡在 `~18.4 万行/秒`，而 1.4× ISZ 50fps 只有 `~16.2 万行/秒`（落后 >10%，理论上仍有推至 ~56fps 的余量）。
  3. **低分辨率与前置挡位遗漏**：前期聚焦最高分辨率，未补全前置 4K30 与主摄/长焦 1080p 高帧率表项。这些真实踩坑已全部固化为 `audit_gate.py v7.2` 与 `validate_hardware_db.py` 的硬门禁，防止后续新机型重犯。

## 4. 硬件物理墙与超频边界（Hardware Walls & OC Limits）
- IMX989 1×1 全像素行频实测天花板约 `184k lines/s`；2×2 binning 4K+ 模式在纯 VTS 压缩下稳定于 `120 fps`（119.42 fps 零丢帧），4:3 片门全开视频稳定 `60 fps`（RAW 最高测至 `80 fps`）。
- 硬件 HEVC 编码器解锁上限为 `300 Mbps / 4,608,000 blocks/s`，实录 `275.5–288.25 Mbps` 无编码器丢帧。

## 5. 最小验证闭环（Minimal Verification Loop）
1. 执行 `/data/adb/modules/dcg16_50mp/dcg.sh on | status | off` 确认秒级热切换与原厂恢复。
2. 在开启状态下同时测试原厂相机（`0.6x/1x/2x` 拍照录像 + 前置）、MotionCam Pro（17 路 RAW）与 `mcpro24fps`（`4096x2304@120` 与 `ID 9` DCG16 Log 录像）。
3. 核对录制统计（帧率、丢帧数、帧间抖动、高光 `max_f2f` 波动与 14-bit 直方图码阶）。
