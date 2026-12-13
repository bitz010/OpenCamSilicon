> **Language**: [English](thought-chain.md) | **简体中文**

# OnePlus Pad 3 Pro — 逆向思维链与排障日志

## 1. 现象与基线诊断（Phenomenon & Baseline）
- 原厂 ColorOS 16（Android 16，高通 SM8850P `canoe`，`PLK110 / OP611FL1 / OPD2513`）状态下，后摄 `SC1320CS (0xC658)` 与前摄 `SC820CS (0xD154)` 在 Camera2 中均被限制在 `30 fps`、单尺寸 RAW16、`16x` 模拟增益（ISO 1600）与短曝光上限（后摄 `260.4 ms` / 前摄 `333.3 ms`）。
- 实测前摄硬件有效像素为 `3264x2448`（长边 `< 3840`），确认前摄物理上不支持原生 4K（`not_applicable`），而非软件遗漏。

## 2. 逆向锚点与推理过程（Reverse-Engineering Anchors & Deduction）
- **RAW 尺寸锁定位**：在修改 `camera.qcom.core.so` 之前，先对高通 CamX 属性 `persist.vendor.camera.maxRAWSizes=55` 做单变量 A/B/A 实测；重启 `vendor.camera-provider` 后，`InitializeScalerStaticCaps` 直接对全部 `<= 60 fps` 模式开放 RAW16/RAW10/RAW_PRIVATE（含 v1.1 后摄 `4160x2336 @ 56fps` 与前摄 `3264x1840 @ 58.18fps`），而 `> 60 fps` 高帧模式（`84 / 120 / 87 fps`）按 CamX 设计仍仅用于视频，证明无需二进制补丁 `camera.qcom.core.so`。
- **VT/OP 解耦超频与曝光锚点**：通过 `qti_v6_inspect.py` 解码 CamX v6 `.sensormodule.*.bin`（CRC64 覆盖 `body + uint32_le(len(body))`）拿到原厂 `LLP=1250`（后摄）、PLL 分频与逐模式寄存器写序列；反汇编 `com.qti.sensor.icelandmain.so` 定位并解锁后摄 `32x` 模拟增益回调。
- **无头实机压测**：由于 ColorOS 锁屏状态下 `adb install` 触发确认弹窗，使用 NDK C++17 静态链接编译 `cam2_oc_bench` 并通过 `su 1000` 直接采集 7 个量产模式的 `HW_FPS`、时间戳、丢帧与像素纯净度指标。

## 3. 排除的路径与踩坑记录（Ruled-Out Paths & Pitfalls）
- **踩坑 1：CamX v6 共享 `symbolID` 就地修改污染其他模式**：不同模式的寄存器值常共享同一 `symbolID`（`refcount > 1`），就地覆盖会导致其他模式画面截断；凡 `refcount > 1` 一律尾部追加新符号并重指向。
- **踩坑 2：`FindBestSensorMode` 取整帧率碰撞**：相邻模式取整后碰撞会误选错误模式；在 `CameraHWConfiguration.config` 与 `ResolutionInformation` 同步配置独立整数档（后摄 `42/56/84/120`、前摄 `43/58/87`）。
- **踩坑 3：`dumpsys media.camera | head` 触发 `SIGPIPE`**：管道提前关闭会导致 `vendor.camera-provider` 异常重启，必须读至 EOF。
- **踩坑 4：`tmpfs` 默认 `noexec` 与 `chcon --reference`**：挂 `tmpfs` 必须显式加 `exec`，并用 `stat -c %C` + `chcon` 复制 SELinux 上下文。
- **踩坑 5：`maxRAWSizes` 三态回滚**：区分 `UNSET` 与 `EMPTY` 需同时核对 `getprop` 与 `resetprop -P`，不能只存 `getprop` 字符串。

## 4. 硬件物理墙与超频边界（Hardware Walls & OC Limits）
- **后摄 `SC1320CS`**：将 D-PHY 提至 `1843.2 Mbps/lane`、`VT` 从 `120` 提至 `168 MHz`（`LLP=1250 / FLL=3200`），实测达成像素纯净的 `42.00 fps`（4160×3120 RAW）、`56.00 fps`（4160×2336 RAW16 与 4K YUV）、`84.00 fps`（1600×1200 YUV）与 `120.00 fps`（1080p YUV），解锁 `32x` 模拟增益与 `4.000s` 验收长曝（`10s` 单帧通过、两帧超时）；继续上探 `VT` 会撞到暗底/PGA GBW 像素畸变墙。
- **前摄 `SC820CS`**：将 `VT` 从 `132` 提至 `192 MHz`、`D-PHY` 从 `660` 提至 `1320 Mbps/lane`，实测达成 `43.64 fps`（3264×2448 RAW）、`58.18 fps`（3264×1840 RAW16 与 3264×1836 YUV）与 `87.27 fps`（1440×1080 YUV），`240 ms` 长曝通过，模拟增益回调维持 `16x`。

## 5. 最小验证闭环（Minimal Verification Loop）
1. 跑 `rebuild_pad3pro_v10.py --self-test`（36/36 通过）并校验全部 CamX v6 `.bin` 尾部 CRC64。
2. 实机依次执行 `padcam.sh on`、`padcam.sh status`、`padcam.sh off`、`padcam.sh on`，确认 `mounts=4/4` 与 `0/4`、`maxRAWSizes=55` 与删除恢复，以及原厂相机 `com.oplus.camera` 热启动零崩溃。
3. 以 `su 1000` 运行无头 `cam2_oc_bench` 完成全 7 档量产验收（v1.0 `480` 帧：120 RAW + 360 YUV；v1.1 新增 `100` 帧 16:9 RAW16：后摄 50 + 前摄 50），确认 0 丢帧且 `PIXEL_INTEGRITY=PASS`。

## 6. 双帧伪 DCG HAL 融合架构与证据边界（`recovered_source_only`）
- **两条独立证据链**：`SC1320CS` 硬件超频与多尺寸 RAW 解锁回答传感器和 CamX 能否原生输出（`live_verified`）；而双帧伪 DCG 子项目（[05_伪DCG双帧HDR合成源码/](../../../06_OnePlus_Pad3Pro_高通平台/05_伪DCG双帧HDR合成源码/PAD3PRO_2FRAME_PSEUDO_DCG_AUDIT.md)）探索的是在不支持硬件 DCG 的传感器上，由 Camera HAL 把两帧不同曝光合并输出单个 RAW16 buffer（当前状态 `recovered_source_only`）。
- **旧版 Shim 与 `dcg_v3` 演进**：旧版 `hal_shim/dcg_shim.cpp` 依赖固定 vtable 偏移与全局帧奇偶性，丢帧、重排或多 session 会错配；`dcg_v3/native/`（`provider.cpp`、`capture.inc`、`gpu.cpp`、`gpu.comp`）改用真实每帧 metadata、timestamp、frame duration、fence 与 buffer lease 配对，在 RAW16 线性 CFA 域按 `M = (ISO_high / ISO_low) × (T_high / T_low)` 融合，高光接近饱和时平滑降低长帧权重，像素差异超阈值时回退至低帧。
- **诚实边界与后续顺序**：当前未实现光流、几何配准与卷帘快门运动补偿，输出仅覆盖 RAW16 buffer（不含 DNG/YUV/JPEG）；宿主机 23/23 测试通过只验证配对逻辑、融合公式与失败回滚，不能替代 OnePlus Pad 3 Pro 实机 Camera 9 出图证据。后续实机推进顺序为：先核实 donor stream 真实 format/stride/fence/handle → 验证双帧实机元数据与时延 → 静态线性比例与运动鬼影量化 → 补齐 DNG/YUV 与热关闭恢复。
