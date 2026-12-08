> **Language**: [English](thought-chain.md) | **简体中文**

# OnePlus Pad 3 Pro — Reverse-Engineering Thought Chain & Pitfalls Log

## 1. 现象与基线诊断（Phenomenon & Baseline）
- 原厂状态下，OnePlus Pad 3 Pro（高通 SM8850）后摄 `SC1320CS (0xC658)` 与前摄 `SC080CS (0xD154)` 在 Camera2 中均被限制在 `30 fps`、极少数 RAW16 尺寸、保守模拟增益与短曝光上限。
- 实测前摄硬件有效像素为 `3264x2448`（长边 `< 3840`），确认前摄物理上不支持原生 4K，后续矩阵将其明确归为硬件物理边界而非遗漏。

## 2. 逆向锚点与推理过程（Reverse-Engineering Anchors & Deduction）
- **RAW 尺寸锁定位**：在直接反汇编 `camera.qcom.core.so` 之前，先对高通 CamX 常见属性 `persist.vendor.camera.maxRAWSizes=55` 做单变量 A/B/A 实测；重启 `vendor.camera-provider` 并等待全部 Camera ID 重新注册后，后摄直接多出 4 组 RAW16、前摄多出 3 组 RAW16，证明无需二进制补丁 `camera.qcom.core.so`。
- **传感器模式与增益锚点**：使用 `qti_v6_inspect.py` 解码 CamX v6 `*.sensormodule.*.bin`（校验尾部 CRC64），直接拿到每个分辨率模式的 `LLP/FLL`、`outputPixelClockHz`、`csiLaneCount`、I2C 寄存器写序列及 `exposureControlInfo`；配合 `elf_arm64_inspect.py` 反汇编 `com.qti.sensor.*.so` 确认曝光/增益回调限制。
- **无头实机压测**：由于 ColorOS 锁屏状态下 `adb install` 会触发交互确认弹窗阻塞自动化，改用 NDK C++17 静态链接 `libstdc++` 编译无头 `camera2ndk` CLI，通过 `su 1000`（`AID_SYSTEM` 自带 `CAMERA` 权限）直接采集 `SENSOR_TIMESTAMP` 与 RAW16 像素纯净度统计（暗底、标准差、Bayer 通道比、卡死行）。

## 3. 排除的路径与踩坑记录（Ruled-Out Paths & Pitfalls）
- **踩坑 1：CamX v6 共享 `symbolID` 就地修改污染其他模式**：在独立盲测合包阶段，最初就地覆盖某个模式的 `FLL/LLP` 值符号，导致共享该 `symbolID` 的另一个模式的输出尺寸/裁剪寄存器被静默改坏（画面截断为 1/4）。根治：在解码阶段统计 `sharedValueSymbolRefCounts`，凡 `refcount > 1` 严禁就地改写，一律在文件尾部追加新值符号并重指向。
- **踩坑 2：`FindBestSensorMode` 四舍五入帧率误选模式**：两个相邻模式若 `frameRate` 取整后碰撞，CamX 会选错低分辨率或慢模式，导致合包后帧率回退 >15%。根治：采用下取整/错开整数帧率，并建立“合包回退 >15% 强制二分排查”门禁。
- **踩坑 3：`dumpsys media.camera | head` 触发 `SIGPIPE`**：管道提前关闭会导致 `vendor.camera-provider` 异常重启；改为完整读至 EOF 后再离线解析。
- **踩坑 4：`tmpfs` 默认 `noexec` 与 `chcon --reference`**：Android Toybox 不支持 `chcon --reference`，且 `noexec` 导致 `dlopen` 加载 `com.qti.sensor.*.so` 失败；改为显式 `exec` 挂载 + `stat -c %C` 提取上下文。

## 4. 硬件物理墙与超频边界（Hardware Walls & OC Limits）
- **后摄 `SC1320CS`**：通过消隐压缩（保持像素级纯净）推至 `4160x3120 @ 41.01 fps`、`4160x2336 @ 55.02 fps`、`2104x1560 @ 59.02 fps`、`1920x1080 @ 58.02 fps`；继续收紧行时序会撞到思特威 PGA GBW（增益带宽积）物理墙，出现暗底畸变与行噪恶化。
- **前摄 `SC080CS`**：推至 `3264x2448 @ 43.29 fps`、`3264x1840 @ 58.03 fps`、`1632x1224 @ 59.48 fps`，模拟增益在 `16x` 处达到 GBW 最优天花板。

## 5. 最小验证闭环（Minimal Verification Loop）
1. 校验 ZIP 成员与模块内 CamX v6 `.bin` 尾部 CRC64 100% 合法。
2. 实机执行 `on -> status -> off -> status -> on`，核对 `/proc/<pid>/map_files` 映射 SHA-256 与关闭后 `persist.vendor.camera.maxRAWSizes` 还原为 `UNSET`。
3. 以 `su 1000` 运行无头 `camera2ndk` 探针对前后摄全部 7 个模式连续采集 2,160 帧 RAW16，确认 0 丢帧、实测 FPS 与声明一致且暗底/Bayer 通道统计纯净。
