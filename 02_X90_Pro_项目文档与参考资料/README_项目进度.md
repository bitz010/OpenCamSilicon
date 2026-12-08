# vivo X90 Pro (V2242A / MT6985) IMX989 DCG16 + 50MP RAW 项目进度文档

更新日期：2026-12-08（UTC+8）  
设备型号：`V2242A` (`PD2242`，联发科天玑 9200 / `MT6985`，主摄 `imx989pd2242_mipi_raw`，I2C `2-0010`，ADB 序列号 `10AD1B16F30010T`)  
当前系统环境：Android 16（SDK 36） / 永久解锁 Bootloader / 永久 KernelSU GKI 内核  
内核版本：`Linux localhost 5.15.197-@Coolpak@Kugouzei_NB_LKM #1 SMP PREEMPT Thu Mar 5 04:20:00 UTC 2026 aarch64`

移植到一台新 Android 手机，请先读 [00 · 逆向思维链与跨机型排障方法论](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md)（讲“怎么想到的”，不依赖任何具体地址）与 [Sony 传感器通用移植手册](../01_通用移植教程/README.md)。当前机型的完整 100% 端到端实机工程案例见 [09 · vivo X90 Pro 全镜头高像素与 DCG16 案例](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)，历史证据目录见 [X90 案例入口](../01_通用移植教程/案例索引.md)。

本机 DCG 与 ISZ 寄存器查询见 [IMX989 DCG16 与 2× ISZ 移植手册](IMX989_DCG_ISZ_移植手册.md)。

当前量产发布为 [dcg16_50mp v4.0（versionCode=400）](#v40-release)，经 Astra 审计并完成全四摄 RAW + 视频超频的 14 模式实机验收。阅读路线见 [v4.0 跨机型阅读路线](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md#v40-reading-route)。

主摄 IMX989、长焦 IMX758、超广角 IMX663 的全像素、读出模式、逐地址证据与移植验收见 [Sony 传感器全功能移植手册](Sony传感器_全功能移植手册.md)。

---

## 1. 目标与安全红线

1. **核心目标**
   - **阶段一（Phase 1）**：在第三方 Camera2 应用（**仅限 `com.motioncam.pro`**）下验证主摄 IMX989 DCG16 配置、RAW14 数据和暗部噪声收益。v2.4 的 DCG 状态、RAW14 数据链路和明显暗部 SNR 提升均已确认。后续未完成项是 ISO 50–800 映射、AE 行为、各增益支路的独立噪声表征和 DCG 档 AF。
   - **阶段二（Phase 2）**：保留并支持 **50MP 全像素 RAW（`8192x6144`，`mode[13]`）**，实现 12.5MP DCG16 与 50MP 动态无缝切换。
2. **环境与安全红线**
   - **严禁刷写任何物理分区**（`boot`、`init_boot`、`vendor`、`vbmeta` 等），严禁块设备底层直写。
   - 用户态改动统一采用 **KernelSU 模块的内存 OverlayFS**（内存 `tmpfs` 挂载，100% 可撤销、不损坏原厂文件）。
   - 内核态修改仅通过 **内存动态加载 `.ko`（`insmod` + `kprobe` + 动态段修补）**。
   - **原厂相机兼容性**：`v3.7` 起已通过 vendor 层修复实现 23 路摄像头全开状态与 vivo 原厂相机（`com.android.camera`）100% 热共存（不改原相机 APK，且仍支持 `dcg.sh off` 一键回退纯原厂）。

---

## 2. 已完成工作与实机结果

### 2.1 Root 持久化与 KernelSU LKM 环境（已完成）
- 设备已永久解锁 Bootloader 并运行支持 LKM 的 KernelSU GKI 内核（`5.15.197-@Coolpak@Kugouzei_NB_LKM`，`uid=0`, `context=u:r:ksu:s0`）。
- 早期版本通过 `dcg16_meta` 将两份相机库叠加到 `/vendor/lib64`。v2.0 将挂载逻辑并入 DCG 主模块，覆盖范围收窄到 `/vendor/lib64/mt6985`，沿用原始 SELinux 上下文。

### 2.2 内核 LKM（`x90_dcg_helper1.ko`）编译与稳定性验证（已完成）
- 修复 `modmeta.S` CRC（`0x0222dd63`）与 vermagic 后缀，并对齐 `.bss` kprobe 结构（`__attribute__((aligned(16)))`），彻底消除 `insmod`/`rmmod` 对齐 Fault / Panic。
- 已打通 IMX989 `mode[0]`/`mode[1]` 寄存器表动态替换与 `seninf` `dt=0x2d` / mbus 拦截能力（当前基线测试保持未加载状态，按需 `insmod` 加载）。

### 2.3 用户态白电平注入、高分辨率属性与 `fpipe.g_me` 崩溃根治（已实测恢复 30fps）
1. **主摄 WhiteLevel 16383 元数据与 RAW14 枚举兼容补丁**
   - `patched_so/phase1/mt6985/libcam.halsensor.so`（SHA256: `571bc247...`）：
     - `0x2886c`: 放行 `sensorFormatOrder` 跳转表枚举 `20..23`（`RAW14` -> `0..3`）。
     - `0x4abb4`: 修补 `ImgSensorDrv::getType_by_Scenario`，放行 `20..40` 为 Bayer。
     - `0x5dc78, 0x94d7c, 0xa6d08, 0xb0d9c, 0xce43c`: 精确修改 `IMX989PD2242` `whiteLevel` `1023 -> 16383`。
   - `patched_so/phase1/mt6985/libmtkcam.logicalmodule.so`（SHA256: `a6e58b74...`）：
     - `0xeabec, 0x11eef0, 0x130b7c, 0x13a4b0, 0x155900`: 同步修改 `IMX989PD2242` `whiteLevel` `1023 -> 16383`。
   - `libmtkcam_camcoordinator.so` 在设备上保持原厂版本（`527aa6f1...`），避免了不匹配的静态偏移影响；原带 `'RG14'` 试验补丁版留档于 `patched_so/phase1/mt6985/libmtkcam_camcoordinator.so`（`7d88bdd5...`）。
2. **根治 MotionCam 加载崩溃（"镜头无法加载" / `fpipe.g_me` `__stack_chk_fail`）**
   - **定位过程**：即使完全卸载 OverlayFS 与 `.ko`（100% 原厂 `.so`），启动 MotionCam Pro 仍会在 `camerahalserver` 的 `fpipe.g_me` 线程触发 `-fstack-protector` abort。通过静态 `aarch64` `ptrace` 调试器（`trace_abort`）捕获准确调用栈：
     - `libc.so:abort` <- `libc.so:__stack_chk_fail` <- `libcam.isptuning.v4l2.so + 0x289dc` <- `0x27540` (`GgmMgr::setTonemapCurve_Red` `0x274f0` -> `GgmMgr::array_to_GMA` `0x275a0`)。
   - **物理根因**：原厂静态元数据声明 `android.tonemap.maxCurvePoints = 101`（`0x65`），但 `libcam.isptuning.v4l2.so` 中 `GgmMgr::array_to_GMA` 的栈数组仅分配了 100 个元素（紧邻栈金丝雀 `[x29, #-0x8]`）。当 MotionCam 配置文件启用后下发 101 点 `CONTRAST_CURVE` 时，直接越界 1 个槽位写穿栈金丝雀。
   - **修复与实测验证**：将 `libcam.halsensor.so`（`0xf894c, 0x109a78, 0x139a18`）与 `libmtkcam.logicalmodule.so`（`0x6a290, 0x7c45c, 0xaed9c`）中的 `maxCurvePoints` 由 `101` (`a80c8052`) 修补为 `64` (`08088052`)。重启 Camera HAL 后 `dumpsys media.camera` 确认主摄 `whiteLevel=[16383]`、`maxCurvePoints=[64]`，MotionCam Pro 恢复稳定 **~30 fps** 预览流（`29.85~30.08 fps`，`mc_fixed_tonemap.png`，零崩溃）。
3. **新增系统属性**
   - 在 `/data/adb/modules/dcg16_50mp/system.prop` 及本地打包模块中写入：
     `persist.vendor.camera.maxRAWSizes=55`

### 2.4 HAL 的 RAW14 枚举分类
HAL 的特性策略与传感器枚举分类涉及以下函数。P1 出帧与位深实证见第 2.6 和 2.7 节。
1. `FeatureSettingPolicy::evaluateDeviceRawBitDepth`（`libmtkcam_hal_core_featurepolicy.so + 0xf8830`）先读取 `persist.vendor.camera3.sensor.bitdepth.device`（默认 0），否则调用 `SensorInfoHelper::getSensorRawFmtType` 读取 `SensorStaticInfo.rawFmtType`（按 `bitdepth = 8 + 2 * rawFmtType` 计算，需 `rawFmtType = 3` 才得 14-bit）。
2. `HalSensorList::querySensorInfo`（`libcam.halsensor.so + 0x3b730`）通过 `0x28858` 跳转表设置 `sensorFormatOrder`（0~3），而 **rawFmtType 与 rawSensorBit** 来自两张查表（索引为 `ImgSensorDrv::getType()` / `getType_by_Scenario()` 返回值 `0..8`）：
   - `0x28f00` (`rawFmtType`): `[1, 2, 2, 3, 0, 4, 1, 1, 1]`
   - `0x28f24` (`rawSensorBit`): `[1, 255, 255, 255, 255, 255, 0, 2, 3]`（其中索引 `8` 明确对应 `RAW_SENSOR_14BIT = 3`！）
3. 原厂 `ImgSensorDrv::getType()`（`0x4a7a0`）与 `getType_by_Scenario()`（`0x4a9e0`）此前均缺少 `outputFormat 20..23 (0x14..0x17, RAW14)` -> 返回类型 **`8`** 的分支，被我们早先放行到类型 `0`（10-bit），导致 `SensorStaticInfo` 中 `rawSensorBit` 始终为 `1`（10-bit）、`rawFmtType` 始终为 `1`。

### 2.5 MotionCam 15:44:05 录制的 Bayer 码值

`analysis/261128_154405_VIDEO_24mm.mcraw` 于 2026-11-28 15:44:05（UTC+8）在 MotionCam Pro 录制。56 帧均为 `4096×3072`，帧格式为 `raw16`。文件头和每帧动态元数据均记录白电平 `16383`、四通道黑电平 `1024`。

- 对 56 帧、704,643,072 个 Bayer 采样点逐点统计，最低四位全部为零。R、G1、G2、B 各有 961 个不同码值，范围均为 `1008–16368`，步长为 16。有 1,816,298 个采样点达到 `16368`，零采样点达到 `16383`。
- 整段素材的码值可无损地右移 4 位还原到 `63–1023`，黑电平 `1024` 对应原刻度 `64`，高光上限 `16368` 对应 `1023`。这段录制仅保留 10-bit 码值精度。按 `16383/1024` 渲染画面与文件中使用的数字刻度一致。
- 使用本地 `../../x17uleica/references/motioncam-decoder` 的 `b931ec0e2466c8217c49f13df925531b78f76e33` 解码。压缩类型 7 的解码路径解包并把块差值加回基准值，直接输出 `uint16_t` Bayer。黑白电平元数据不参与该计算。全帧结果见 [码值统计](../05_实验数据与备份/analysis/261128_154405_mcraw_codes.json)，复核程序见 [inspect_mcraw_codes.cpp](../05_实验数据与备份/analysis/inspect_mcraw_codes.cpp)。原录制 SHA-256 为 `0c39659b35a3caf5cc6d3b62e5bbbf0eb047326e7f25a095fe77bfa8328b89e4`。
- 后续独立的实机对照同时观察到白电平 `16383`及 `seninf DT=0x2b`。该对照在这段录制之后进行。仅凭录制文件无法确定链路在哪一步将码值左移。[基线日志](../05_实验数据与备份/analysis/live_raw14_A.txt)

### 2.6 P1 实机对照与 PDAF 修正

2026-11-28 16:54–16:56，使用 TraceFS 临时跟踪 MT6985 ISP 驱动的 S_FMT 入参和 V4L2 DQBUF。每次仅启动 MotionCam Pro 主摄。主 RAW 队列由实机 sysfs 绑定到 video8 / minor 2。

| 条件 | 主图 SENINF DT | PDAF 设置 | 主 RAW DQBUF |
| --- | --- | --- | --- |
| 原 DCG16 候选 | 0x2d | 传感器寄存器 0x3087 写 0x32，接收仍配置 0x30 | 0 次。仅辅助 minor 11 取到 1 次 |
| 修正后的 DCG16 候选 | 0x2d | 0x3087 保持 0x30，与接收描述一致 | 107 次，持续到序号 110 |
| 卸载候选后的基线 | 0x2b | 0x30 | 108 次，持续到序号 111 |

- 更换 PDAF 值的对照只改 preview / capture 表中 0x3087 的值，主图 RAW14、DCG 相关寄存器及现有 HAL 设置一致。原候选的 PDAF cam_mux_37 记录 RES=0，期望值为 4096×768。修正写回 lkm/x90_dcg_helper.c。用同一工具链重新构建，产物与[实测模块](../05_实验数据与备份/analysis/dcg14_pdaf30_test.ko)逐字节一致，SHA-256 为 682377dd8bc7b6002f1d76879acfa82619b9d24228ee66b1e2ac0830c07c3745。[A/B 日志](../05_实验数据与备份/analysis/live_dcg14_pdaf_ab_20261128.txt)
- 三组初始 S_FMT 都请求 MBRA、5120 B/行。成功出帧的两组还观察到后续 RG14 请求、8192 B/行、25,165,824 B/plane。S_FMT 是请求侧观测，最终帧内路径和缓冲布局以实际 Bayer 解码及成对的驱动证据为准。[P1 基线/旧候选/恢复](../05_实验数据与备份/analysis/live_dcg14_p1_ab_20261128.txt)
- 驱动日志 State:8 对应 MTK_CAMSYS_STATE_IDX.E_STATE_DONE_NORMAL。ISP 模块 BTF 的请求内嵌 state.estate 与打印偏移吻合。sensor:…/300/10 的后两项是 v4l2_fract 的 denominator/numerator，对应 10/300 秒。依据为 mtk-cam-isp7s.ko 的 mtk_raw_try_ctrl 在 .text+0x25910、0x2596c–0x25970 的取值/传参和 mtk_cam_resource_sensor.interval 的 BTF 布局。两条日志原先的故障/位深解读已撤回。
- 实机 V4L2 查询 0x00981be7 提供场景几何和时序参数。主摄场景 0、1 返回 4096×3072，场景 13 返回 8192×6144。[查询结果](../05_实验数据与备份/analysis/live_sensor_static_info.txt)

### 2.7 修正后 MotionCam 的 RAW14 样片

2026-11-28 17:00:24（UTC+8），在 PDAF 修正候选下实拍，MotionCam 报告源帧率 29.877 fps，并正常完成录制。SENINF 主图配置记录为 DT=0x2d / mbus=0x301c。试验后卸载临时模块，并恢复 MotionCam 基线。样片 SHA-256 为 2aa931eefb0b9d5ffb863fc30919082d8d6e23c6ede1030fe40373aadb5a8fba。[采集日志](../05_实验数据与备份/analysis/live_dcg14_recording_final_20261128.txt) · [MCRAW](../05_实验数据与备份/analysis/dcg14_pdaf30_sample_20261128.mcraw)

- 57 帧 4096×3072，共 717,225,984 个 Bayer 采样点。每帧都有低四位非零采样，合计 187,120,241 个。四个 CFA 通道的码值步长最大公约数均为 1，各有 1,361 至 1,805 个不同码值，最大采样值均为 15408。已用同一个解码器复跑 15:44 文件，旧报告逐字节一致。[新样片统计](../05_实验数据与备份/analysis/dcg14_pdaf30_sample_codes_20261128.json)
- 新片保留了超出旧片 10-bit 左移刻度的低位信息。四个通道合计有 9,738,810 个样本堆积在 15408。15408 也是公开 IMX989 RAW14 16× 方案的饱和值。文件头与逐帧黑白电平仍是 0/16383，新片的有效黑电平需要暗帧标定。公开参考方案的黑电平是 64，实际硬件增益比、噪声和可用动态范围需受控曝光对照测量。[IMX989 参考驱动](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c)

### 2.8 50MP 与副摄限制

主摄和长焦的 8192×6144 已见于 vivo 私有模式表，标准 Camera2 RAW 尺寸的首个已定位限制位于 vendor HAL 的 capture TG 裁剪及 metastore 归一化。副摄 ID 2、3 已注册并公布 RAW 能力，UID 10301 的 MotionCam 实测在 characteristics 阶段被 vivo CameraService 拒绝。50MP 会话实际选模、全尺寸 Bayer 到帧以及副摄放行后的打开和出帧仍待实测。[逐层调查](../05_实验数据与备份/analysis/camera2-50mp-aux-20261128.md)

### 2.9 24mm 主摄暗部对照与黑白电平

2026-11-28 用 MotionCam 录制关 → 开 → 关三段同场景素材，随后分别录制关、开两段遮光素材。五段逐帧均为 ISO 50、20.133305 ms（界面 1/50 秒）、4096×3072。两段原厂档的传感器链路为 CSI DT 0x2b、ISP RG10，解码最高 1023。开启档为 CSI DT 0x2d、mbus 0x301c、ISP RG14，解码包含真实低位码值，实测最高 15408。MotionCam 的 raw16 字段描述容器宽度。[开档驱动记录](../05_实验数据与备份/analysis/dcg-ab-on.trace) · [关档驱动记录](../05_实验数据与备份/analysis/dcg-ab-off2.trace) · [开档码值](../05_实验数据与备份/analysis/dcg-ab-on.codes.json)

| 素材 | 本地时间 | 帧数 | 逐帧检查 |
| --- | --- | ---: | --- |
| 关闭 1 | 17:56:58 | 75 | [码值](../05_实验数据与备份/analysis/dcg-ab-off1.codes.json) · [噪声](../05_实验数据与备份/analysis/dcg-ab-off1.noise.json) |
| 开启 | 18:03:58 | 74 | [码值](../05_实验数据与备份/analysis/dcg-ab-on.codes.json) · [噪声](../05_实验数据与备份/analysis/dcg-ab-on.noise.json) |
| 关闭 2 | 18:04:37 | 250 | [码值](../05_实验数据与备份/analysis/dcg-ab-off2.codes.json) · [噪声](../05_实验数据与备份/analysis/dcg-ab-off2.noise.json) |
| 遮光关闭 | 18:08:59 | 74 | [码值](../05_实验数据与备份/analysis/dcg-ab-darkoff.codes.json) · [噪声](../05_实验数据与备份/analysis/dcg-ab-darkoff.noise.json) |
| 遮光开启 | 18:09:37 | 74 | [码值](../05_实验数据与备份/analysis/dcg-ab-darkon.codes.json) · [噪声](../05_实验数据与备份/analysis/dcg-ab-darkon.noise.json) |

每段取居中的 12 对相邻帧，按 256×256 Bayer 图块和四个通道计算帧差标准差除以 √2，估算时域噪声。以相应遮光档同通道各图块均值的中位数扣除黑电平。筛选平均关档信号高于黑电平 0.5–8 DN、前后关档信号差不超过两者均值的 10%、三段裁切比例不超过 0.1% 的图块。分通道取配对信噪比差值的中位数，信噪比按 20 log10(信号 / 时域噪声) 计算。[测量程序](../05_实验数据与备份/analysis/measure_mcraw_noise.cpp)

| Bayer 通道 | 图块数 | 开启对关闭 1 | 开启对关闭 2 | 开启对两次关闭的平均值 |
| --- | ---: | ---: | ---: | ---: |
| R | 24 | +0.81 dB | +1.06 dB | +1.09 dB |
| G1 | 30 | −0.06 dB | −0.05 dB | −0.06 dB |
| G2 | 30 | −0.04 dB | −0.02 dB | −0.05 dB |
| B | 27 | +0.50 dB | +0.73 dB | +0.70 dB |

把最低信号限制提高到 1 DN 后，R 和两路 G 的结果分别为 +1.16、−0.04、−0.05 dB，B 降到 +0.18 dB，对第一次关闭为 −0.11 dB。红通道在这组素材中有约 1 dB 收益，两路绿基本持平，蓝通道的结果对图块筛选敏感。场景有局部亮度漂移，结果适用于本次取样。遮光档的实测黑电平为关 63.96–63.97、开 64.08–64.12 DN，时域噪声为关 0.53–0.62、开 5.25 DN。两档数字增益有差异，换算到输入端读噪需要各档的转换增益标定。

在开档同一帧固定 AsShotNeutral、ForwardMatrix1 和 +5 EV 做离线渲染。原元数据白／黑为 16383／0，选中暗部的平均 sRGB 为 (162, 87, 136)，遮光帧平均为 (161, 84, 134)。白／黑改为 15408／64 后，分别变为 (21, 20, 19) 和 (10, 4, 8)。单独把黑电平改成 64 也能消除大面积紫雾，说明主要来源是黑电平缺失。遮光图仍有微弱彩噪。图中上排为拍摄场景、下排为遮光帧，左列为原元数据、右列为校正值。每张图做了 8×8 Bayer 区域平均，适合比较色偏。数值噪声以原尺寸 Bayer 统计为准。[+5 EV 对照图](../05_实验数据与备份/analysis/dcg-ab-plus5-compare.png)

本节开关与遮光样片属于 v2.1 实验，不能代表后续正式 v2.4 配置。v2.4 的暗部 SNR 改善已由其样片和用户实拍确认，复算数据见 §3.4 与 [噪声复核报告](../05_实验数据与备份/analysis/noise_case_review/REPORT.md)。

### 2.10 16× 模式的实机总线验证

v2.2 热开档时，I²C bus 2、地址 0x1a 实际收到 0x0112/0x0113=0x0e、0x321c=0x02、0x3170=0x01、0x3171=0x00、0x3172=0x10。这组值与本地 IMX989 参考表的 RAW14 16× 配置一致。含 0x317x 的批次返回 8/8，之后 0x0100=0x01 返回 1/1，主 RAW 队列持续出帧。该次跟踪窗口内未见这些模式寄存器被覆盖。证据确认传感器收到了 16× 模式配置。实际模拟转换增益比需要稳定光源下的曝光阶梯测量。[实机 I²C 与出帧跟踪](../05_实验数据与备份/analysis/dcg-v22-register-write.trace)

---

### 2.11 小米 13 Ultra mode14 与 X90 传感器模式核对

实机 `/vendor_dlkm/lib/modules/imgsensor.ko` 与离线解析样本的 SHA-256 均为 `ca0c770784ece2e76354a7d4333edf71a86500d115f3f0134bbd93de74750c64`。X90 IMX989 的 21 个预置场景中，主图 CSI DT 都是 `0x2b`（RAW10）。索引 14 对应 `custom10`，HDR 字段为 0。索引 15、16、19 的 HDR 字段为 11，对应双曝光 stagger。实机 MotionCam 开档仍走索引 0（preview）。LKM 替换该场景的传感器寄存器表，并更新时序、帧描述和位深，沿用原有场景的 HDR 声明。[X90 驱动解析](../../analysis-20261117/pd2242-imx989-driver-contract.json) · [开档实机场景](../05_实验数据与备份/analysis/dcg-ab-on.sensor)

13U 的 QuickTile 同时设置 `overrideForceSensorMode=14` 和替换 CAMX IMX989 传感器配置。两份配置中，第 14 个零基索引的图像流描述是节点 `0x1d15`，对应寄存器表 `0x1d23`。关闭版为 4096×3072、DT `0x2b`、RAW10。开启版同尺寸，改为 DT `0x2d`、RAW14。其模式表还改写 `0x3170`、`0x321c`、`0x32f0/1`、三组 `B8xx` 和时序。两版的 `0x3172` 都是 `0x04`，主增益和第二组增益均从 `0x0000` 初始化。13U 包名无法作为它在实机工作于 16× 的测量依据。对照中 `B805/B83D/B875=93/9D/A7` 与 MediaTek/Motorola 参考 `custom17` 一致。[13U 模块](../../analysis-20261117/reference/13u/13U-FullRes+989DCG16+LN2+LN4-Switcher.zip) · [13U 开关表差异](../../analysis-20261117/13u-dcg-ab-register-diff.tsv)

X90 在现有 RAW14 模式上单独追加 `B8xx` 六个寄存器及其 `0x7533` 包围写入。实机总线批次返回 16/16，之后正常出 RG14。最早一段 `261128_194123_VIDEO_24mm.mcraw` 的元数据白电平为 1023，解码最高码值却为 15408，因此撤回用该段得出的开关差值。补录 `261128_195525_VIDEO_24mm.mcraw` 时，MotionCam 冷启动后 ISP 为 RG10，45 帧解码最高 1023，逐帧白／黑为 1023／64。[补录关档码值](../05_实验数据与备份/analysis/dcg16-b8-raw10.codes.json) · [候选 I²C](../05_实验数据与备份/analysis/dcg16-b8-companion.trace) · [候选差异](../05_实验数据与备份/analysis/dcg16-b8-candidate.patch)

补录关档、B8xx 候选、恢复 v2.3 三段均为 4096×3072，参与计算的 24 帧均为 ISO 50、20.063756 ms。每段用 12 对相邻帧估算时域噪声，按 256×256 Bayer 图块扣黑电平 64。比较关档信号为 1–8 DN、各段裁切不超过 0.1%、开档两段信号相差不超过其均值 10% 的同位置图块。候选相对关档的 R/G1/G2/B 中位信噪比变化为 +0.93/+0.02/+0.07/+1.06 dB，v2.3 相对关档为 +1.01/+0.03/+0.06/+1.07 dB。两路绿色未测得可辨认的改善。候选相对 v2.3 各通道相差最多 0.11 dB，追加 B8xx 未测得收益。关档晚于两段开档，红蓝结果可能受光照漂移影响。[关档统计](../05_实验数据与备份/analysis/dcg16-b8-raw10.noise.json) · [候选统计](../05_实验数据与备份/analysis/dcg16-b8-companion.noise.json) · [v2.3 统计](../05_实验数据与备份/analysis/dcg16-b8-restored.noise.json)

参考 `custom17` 声明 `HDR_RAW_DCG_COMPOSE`、双转换增益、单路 RAW、固定倍率 16×。它可以走一个模拟增益写入入口，但该入口按场景增益边界钳位，参考模式的 LE 最小值声明为 `16×BASEGAIN`，其模式表中的主增益初始值为 `0x3000`。X90 实机在 ISO 50 出帧后连续 98 次写主增益 `0x0000`，第二组寄存器只在开流前初始化到 `0x0000`。v2.4 的 DCG 状态和暗部噪声明显改善已确认。这里仍待受控测量的是各转换增益支路的独立响应及其等效 ISO，不影响 v2.4 的 DCG 验收。旧 X90 驱动的 BTF HDR 枚举未定义 `HDR_RAW_DCG_COMPOSE`，模式结构也没有参考版本的 `dcg_info` 字段，不能直接套用参考场景结构。[参考驱动](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c) · [X90 BTF](../../analysis-20261117/pd2242-camera-btf-types.json) · [X90 实机 AE 写入](../05_实验数据与备份/analysis/dcg-v22-register-write.trace)

### 2.12 开流后的模拟增益实验

X90 的 `set_gain` 从子驱动全局配置读取增益上下限。v2.3 开档预览期间，2 秒共跟踪到 59 次 `scenario=0, requested=1024, minimum=1024, maximum=65536`，同一窗口的 59 组 `0x0204/05` 都为 `0x0000`。按参考 `get_gain2reg` 公式，`0x3000` 初始寄存器值对应 4× 的模拟增益输入，参考模式开流后的 `16×BASEGAIN` 下限对应 `0x3c00`。寄存器的模拟增益输入和 `0x3172` 配置的合成倍率是两个变量。[实机入口与总线跟踪](../05_实验数据与备份/analysis/dcg16-runtime-gain.trace) · [X90 增益反汇编](../../analysis-20261117/pd2242-gain-writers.disasm.txt) · [参考增益实现](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c)

两档实验只修改 IMX989 `scenario 0` 中原本为 1× 的模拟增益请求，保持 MotionCam ISO 50、20.063756 ms 与 4096×3072，实录均为 ISP RG14、逐帧白／黑 15408／64。总线分别出现 366 组 `0x3000` 和 377 组 `0x3c00`。用 12 对帧、关档信号为黑电平以上 1–8 DN 的未饱和同位置 Bayer 图块，相对 v2.3 的 R/G1/G2/B 中位时域信噪比分别为 +6.53/+6.70/+6.60/+6.15 dB 和 +8.60/+8.86/+8.82/+8.91 dB。两段样本在同一固定机位先后拍摄，尚需均匀光源曝光阶梯核对响应和亮部余量。实验完毕后恢复 v2.3 的模块载荷及原开档状态。[4× 总线](../05_实验数据与备份/analysis/dcg16-gain4.trace) · [4× 统计](../05_实验数据与备份/analysis/dcg16-gain4.noise.json) · [16× 总线](../05_实验数据与备份/analysis/dcg16-gain16.trace) · [16× 统计](../05_实验数据与备份/analysis/dcg16-gain16.noise.json)


第三组把模拟增益固定在 `0x3c00`，只将 preview 的 `0x3172` 从 `0x10` 改成 `0x04`。ISP 一直为 RG14，录制元数据仍为 15408／64。解码后，实测最高码值从 15408 降到 3900，与参考 16× 和 4× 模式的饱和值一致。扣除黑电平后，两个上限之比正好是 4。关档信号为 1–8 DN 时，两档在四个 Bayer 通道的信噪比差值均在 0.02 dB 内。倍率设置改变了实际亮端码值上限，暗部可测的响应与噪声保持一致。[4× 倍率总线](../05_实验数据与备份/analysis/dcg16-ratio4.trace) · [4× 倍率码值](../05_实验数据与备份/analysis/dcg16-ratio4.codes.json) · [16× 倍率码值](../05_实验数据与备份/analysis/dcg16-gain16.codes.json)


第四组保持模拟增益 `0x3c00`、倍率 `0x3172=0x10`、RAW14 接收及 MotionCam 设置，只把 preview 的 `0x3170` 从 1 改成 0。关闭后 ISP 仍为 RG14，但 47 帧所有 Bayer 码值均为 16 的倍数，最高为 16368，即 1023 左移 4 位。开档的码值最小步长为 1，亮端最高 15408。以关使能时普通 RAW10 的 64 左移为 1024 作为黑电平估计，暗部两路绿信噪比差约 0.01 dB。亮端按各档解码饱和值统计，同位置 (2048, 1792) 图块中，关使能时 G1/G2 的帧对饱和比例为 12.54%／12.40%，开使能时均为 0。该样本支持传感器配置同时保留高增益暗部响应和额外高光余量。片内两路单独的转换增益及精确比值待稳定光源曝光阶梯和匹配暗帧测量。实验后复核手机已恢复 v2.3、开档 RG14 和 30000 ms 屏幕超时。[使能差异](../05_实验数据与备份/analysis/dcg16-gateoff-candidate.patch) · [关使能总线](../05_实验数据与备份/analysis/dcg16-gateoff.trace) · [关使能码值](../05_实验数据与备份/analysis/dcg16-gateoff.codes.json) · [关使能统计](../05_实验数据与备份/analysis/dcg16-gateoff.noise.json)


### 2.13 IMX989 参考模式表与实机写入逐项核对

以 `dcg16-gain16.trace` 中同一传感器工作线程的 85＋85＋8 次写入为 X90 开流模式表，过滤穿插的 binder 曝光写入。按寄存器地址及重复出现次数对照 MediaTek/Motorola 的 `custom17` 和 `custom25`，保留原索引和行号。X90 有 178 次模式写入，两份参考表各 279 次。X90 与 `custom17` 有 145 项同值、23 项不同、111 项仅见于参考表、10 项仅见于 X90。111 项中 103 项属于 EAE bracketing，8 项为 DCGHDR 段的 `0x7533` 开关及六个 B8xx 写入。X90 把 `0x3170–0x3172` 放在表尾，参考表在 PDAF、DOL 和 EAE 设置之前写整组。v2.4 的 DCG 和暗部改善已经确认。静态模式表差异无法单独量化各增益支路对输出的贡献。[实机与参考表逐项对照](../05_实验数据与备份/analysis/imx989-live-preview-vs-reference.tsv)

参考 `custom17` 是 4096×3072、16× 设置的单路 RAW14 合成模式。参考 `custom25` 是同分辨率的 4× 分路模式，在 VC0/VC1 各给一路 RAW10。X90 的 `scenario 19 / custom15` 已有相同双 RAW10 主图传输描述，但原模式为双曝光 stagger，时钟、行长、MIPI 速率及第二路 PDAF 描述与参考不同。实机枚举到了 RAW 主节点和 sv-imgo 节点，双路实际路由与同步出帧仍待验证。优先用 `custom25` 作为分路对照，先获取同帧两路 RAW，固定曝光并记录两路响应斜率、遮光读噪和饱和曝光，用于量化两路转换增益的独立贡献。X90 v2.4 单路 RG14 的 DCG 状态和暗部改善已经确认，分路测量是增益支路表征，不是 DCG 是否生效的前置验收。[参考模式表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h) · [双路接收描述比对](../../analysis-20261117/imx989-dualraw-transport.json)


### 2.14 原厂表、无缝表与开流写入复审

从原厂 `imgsensor.ko` 的 ELF 符号重新解码 1 张初始化表、21 张全量场景表和 6 张无缝表。另从 MediaTek/Motorola 参考头文件解析 58 张表，从 13U 开关 CAMX blob 各解码初始化和第 14 档对应的模式表。原厂 21 张全量表均为 RAW10，28 张表都没有写 `0x3170–0x3172`。四份实验 I²C 记录中的 306 条初始化写入与原厂 ELF 完全相同。与参考初始化相比有 292 项同值、3 项不同、X90 多 11 项。原厂 init 中 `0x7533` 有四对开关写入。`0x0136/37=0x1a00` 是记录到的时钟编码，X90 静态 `mclk` 字段是 24，物理输入频率未测。[审计脚本](../05_实验数据与备份/analysis/audit_imx989_registers.py) · [逐项表及位置](../05_实验数据与备份/analysis/imx989-register-audit.tsv) · [汇总](../05_实验数据与备份/analysis/imx989-register-audit.json)

- **开流写入。** `gain16` 实录中，模式表写完后，控制线程在 `0x0100=0x01` 之前写帧长 `0x0340/41=0x1958`、快门 `0x0202/03=0x1928`、主模拟增益 `0x0204/05=0x3f00`。开流后再次写入，稳态才成为 `0x0c94`、`0x0790`、`0x3c00`。四份日志均未见开流后重写 `0x3170–0x3172`、B8xx 或 `0x38b8/b9`。`0x0b8e/90/92/94` 另有运行时写入，比较色偏时需要检查四路值。[开流日志](../05_实验数据与备份/analysis/dcg16-gain16.trace#L574)
- **无缝入口。** 原厂 `imx989pd2242_seamless_switch` 检查切换组，从目标场景的独立表指针及长度取表并下发 I²C。原厂 `seamless_preview` 把 `0x38b8/b9` 从 `0x0144` 覆盖为 `0x00f4`。参考 `seamless_custom17` 写入 `0x0118`、`0x3170=1`、`0x3172=0x10` 和 B8xx。当前 helper 替换的是场景 0/1 的全量表，原厂无缝表仍独立。现有四份日志捕捉的是全量启动，MotionCam 实际触发无缝入口及退回普通档时的传感器复位仍待实机跟踪。[原厂函数反汇编](../../analysis-20261117/camera-seamless-output-followup/imx989pd2242_seamless_switch.asm#L304) · [无缝表逐项写入](../05_实验数据与备份/analysis/imx989-register-audit.tsv#L501)
- **v2.4 当前配置。** `x90_dcg_helper.c` 已在 preview/capture 补入 B8xx、`0x3805` 和 `0x3890–0x38c1` 的参考值，preview 两次 `0x38b8/b9` 都写 `0x0118`。v2.4 正式包的启动总线、RAW14 样片和明显暗部 SNR 改善均有记录，DCG 与噪声验收已通过。参考 `custom17` 还声明了 MIPI 像素速率、曝光步长、fine integration、margin 及双增益合成能力。后续只需按目标明确的问题验证时序边界、ISO/AE 映射、AF 和增益支路的独立量化，不再把 DCG 是否开启列为待验收项。[当前 helper](../04_内核驱动源码/x90_dcg_helper.c#L246) · [v2.4 样片和复算](../05_实验数据与备份/analysis/noise_case_review/REPORT.md) · [时序候选差异](../05_实验数据与备份/analysis/dcg16-readout-timing-candidate.patch)
- **倍率与增益解释。** 参考 `custom16` 和 `custom17` 各 279 次写入，只有 `0x0112/13`、`0x3172`、`0x321c`、`0x3087` 五处不同。分路 `custom25` 也有相同的 B8xx 与读出时序。13U 开启表是 RAW14、`0x3170/71/72=01/00/04`、`0x321c=01`、`0x3805=32`，并有 `0x32f0/1=03/00`。这些可用于对照模式组合，单个寄存器的片内作用仍缺少 Sony 原始寄存器手册。增益槽位按参考源码是 `0x0204/05`、`0x3164/65`、`0x0216/17`，固定倍率合成路径可走单一 `set_gain()`。`0x3c00` 是主模拟增益输入，`0x3172=0x10` 是请求的合成倍率。B8xx 和 `0x3170` 固定增益单变量数据属于 v2.3 临时载荷，其中 B8xx 比较最多相差 0.11 dB。该结果不覆盖 v2.4 正式配置的暗部改善。直接量出两路及 16× 比值还需要受控光源的响应数据。[参考模式表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L6647) · [参考增益路径](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L3045)
- **接收链路与 PDAF。** 历史实验已实际接到 DT `0x2d`，ISP 输出 RG14。参考 `custom17` 的 PDAF 为 DT `0x32`、RAW14 remap、`valid_bit=10`。X90 现行配置沿用 DT `0x30` 和原有重映射。历史只把 `0x3087` 改成 `0x30` 的 A/B 已让 X90 主图恢复出帧，对焦是否能由当前 PDAF 流正常驱动仍待跟踪。对焦和减噪各需独立观察。[PDAF A/B 日志](../05_实验数据与备份/analysis/live_dcg14_pdaf_ab_20261128.txt) · [参考 PDAF 描述](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L632)

## 3. KernelSU 单模块

### 3.1 v2.0 历史验收

安装包为 [dcg16_50mp_v2.0.zip](../03_KSU模块与发布包/archive/dcg16_50mp_v2.0.zip)。它沿用 `dcg16_50mp` ID，包含两份经实测的 HAL 库、PDAF 保持 0x30 的内核模块、启动脚本和 WebUI。安装时校验固件、内核和载荷。旧版的独立挂载模块 `dcg16_meta` 在热安装成功后由 KernelSU 标记移除，并在下次开机清理。

在 KernelSU 的 **模块 → vivo X90 Pro IMX989 DCG16 → 打开** 可进入 WebUI。

- **开启 DCG / 关闭 DCG** 会切换内核驱动状态，重启两个相机 HAL 服务，确认框架已重新识别主摄后打开 MotionCam Pro。实机约 20 秒，整个切换过程保持同一开机 ID。
- **热启动 MotionCam** 使用当前 DCG 状态重新启动相机会话。开机时 DCG 默认关闭，两种状态均保留 MotionCam 所需的 HAL 元数据修正。操作前请先停止录制。

在 KernelSU Manager 实测关闭、开启、保持开启热启动、再次关闭，MotionCam 主摄 RAW 队列分别出帧 151、140、127、130 次。启用时主图 MIPI DT 为 0x2d，关闭时为 0x2b，尺寸均为 4096×3072。重复关闭未重启服务，并发切换被锁拒绝。[安装日志](../05_实验数据与备份/analysis/ksu-dcg-v2-install-20261128.txt) · [实机切换记录](../05_实验数据与备份/analysis/ksu-dcg-v2-hot-switch-20261128.txt)

随后单独重启一次以完成旧模块迁移。开机后仅剩 v2.0，独立挂载的两份 HAL 库哈希正确，DCG 默认关闭，MotionCam 主摄 RAW 队列再次出帧 88 次。[开机验收](../05_实验数据与备份/analysis/ksu-dcg-v2-post-boot-20261128.txt)

v2.0 的验收覆盖驱动加载态、传感器 CSI 数据类型和主摄 RAW 队列出帧。MotionCam 实际保存的 Bayer 位深仍待在这版模块上进行开、关两段录制并解码。第 2.5 和 2.7 节的码值来自合并前的样片，两段白电平均标为 16383。

- `ksu_modules/dcg16_50mp/` 是 v2.0 的完整模块源码和载荷。
- `analysis/legacy-ksu/` 保留旧双模块源码及安装包，`device-backups/x90-dcg-legacy-20261128.tar.gz` 保存实机迁移前的模块文件。
- `lkm/` 保留内核驱动源码及历史编译产物。v2.0 内置的 LKM 与 `analysis/dcg14_pdaf30_test.ko` 一致。
- `patched_so/phase1/mt6985/` 保留 Phase 1 的用户态库。

### 3.2 KernelSU 单模块 v2.2

当前安装包为 [dcg16_50mp_v2.2.zip](../03_KSU模块与发布包/archive/dcg16_50mp_v2.2.zip)，沿用 KernelSU 模块 ID dcg16_50mp。WebUI 提供开启 DCG、关闭 DCG、热启动 MotionCam。v2.2 开档加载内核模块并挂载两份 HAL 库，关档卸载内核模块和挂载，再重启相机服务。实机已复测 v2.2 的脚本入口和关档 HAL 原厂哈希。v2.2 的 WebUI 按钮回调尚未独立实机复测。[安装日志](../05_实验数据与备份/analysis/ksu-dcg-v22-install-20261128.txt) · [原厂档状态](../05_实验数据与备份/analysis/ksu-dcg-v22-final-device-20261128.txt)

原厂 HAL 保留了 101 个 tonemap 曲线点的兼容问题。MotionCam 24mm 配置使用 viewfinderTonemapping=true 后，原厂档主摄恢复预览和录制。独立模块 scene_systemless 提供的 maxRAWSizes=55 仍可从系统属性读取。

v2.2 的 HAL 白电平使用 16383。将 HAL 静态白电平改成 15408 的试验导致开档无帧，恢复 16383 后出帧恢复。MotionCam 独立 24mm DCG 配置已验证写入白／黑 15408／64。该配置与 WebUI 开关尚未联动，手机当前使用原厂 24mm 配置。[设置验证](../05_实验数据与备份/analysis/ksu-dcg-v22-calibration-20261128.txt) · [校准后文件元数据](../05_实验数据与备份/analysis/dcg-v22-calibrated.codes.json)

### 3.3 KernelSU 单模块 v2.3

[dcg16_50mp_v2.3.zip](../03_KSU模块与发布包/archive/dcg16_50mp_v2.3.zip) 已在同一开机周期热装。启动 DCG 时，模块给 MotionCam 主摄 24mm 的已有配置创建内存副本，并在其中设置白／黑电平 15408／64。关闭 DCG 时卸载副本，应用恢复读取原配置，驱动与两份 HAL 恢复原厂状态。原配置的哈希在开 → 关对照中逐一核对。MotionCam 进程的挂载命名空间中读到了开档副本，手动 ISO 和快门配置得以保留。开档实录的文件头和抽查的前三帧均为白／黑 15408／64、ISO 50、20.133305 ms。[模块安装](../05_实验数据与备份/analysis/ksu-dcg-v23-install-20261128.txt) · [开关验证](../05_实验数据与备份/analysis/ksu-dcg-v23-verify-20261128.txt) · [开档录制元数据](../05_实验数据与备份/analysis/dcg-v23-confirm.metadata.json)

18:45 的关档录像白电平为 1023，四路黑电平为 63、63、63、64，和旧关档素材一致。用同一帧与同一白平衡推 +5 EV，选中暗部的平均 sRGB 从约 (84, 79, 20) 变为 (36, 55, 38)。单独改黑电平即消除大部分黄色底雾，场景暗部仍有剩余色差。已单独将此手机 MotionCam 的 24mm 原厂档配置改为白／黑 1023／64，保留了原配置备份。v2.3 ZIP 在关闭时使用手机上已有的原厂档配置，关档校准是本机应用设置。实机核对两份原厂 HAL 库哈希以及 video8 的 RG10。[关档录像元数据](../05_实验数据与备份/analysis/dcg-v23-user-off.metadata.json) · [关档 +5 EV 对照](../05_实验数据与备份/analysis/dcg-v23-off-plus5.png)

开档的 video8 经 VIDIOC_G_FMT 读回 RG14，4096×3072、单 plane、8192 字节／行。原厂档曾读回相同布局的 RG10。三段开关对照另有 P1 主 RAW 队列日志。开档的 MCRAW 有实际低位码值，说明 RAW14 数据经过 ISP、HAL 并到达应用。尚未同步做 ISP 队列与 Android RAW 缓冲的逐像素校对。

LKM 以 vivo 的 preview/capture 模式为底，改了模式寄存器、时序、PDAF 和 RAW 格式，沿用 vivo 的场景描述。参考驱动对应的自定义场景声明 HDR_RAW_DCG_COMPOSE、exp_cnt=2、raw_cnt=1 和固定 16000 比值。其固定比值合成路径也可以使用单路增益命令。实机开档进入流后，连续 98 组曝光更新将 0x0204/0x0205 写为 0x0000，主模拟增益寄存器对应 1×；已跟踪的另外两组增益寄存器只在模式初始化时写入，16× 模式寄存器未被后续 AE 覆盖。现有总线记录无法直接看到片内两路转换响应。vivo 模式表与参考表还在 PLL、部分厂商寄存器和场景声明上有差异，实际生效环节需要受控光照下的响应测量判定。

### 3.4 KernelSU 单模块 v2.4

当前安装包为 [dcg16_50mp_v2.4.zip](../03_KSU模块与发布包/archive/dcg16_50mp_v2.4.zip)（SHA-256: `f671bf5188657ec50180cae3c755a6f8046478e8451203da992df3968c01b93e`，`versionCode=7`），实机 `/data/adb/modules/dcg16_50mp/` 已同步并保持 `STATE=on`（`x90_dcg_helper1.ko`、`module.prop`、`webroot/index.html` 与本地模块源码一致，`SHA256SUMS` 校验通过）。

- **内核模块更新（`lkm/x90_dcg_helper.c` -> `x90_dcg_helper1.ko`，`38,232 B`，SHA-256: `a13577c535ba238177ebdd1942aff3fabc2b64002dada270`）**：
  - 将 `gain16`（`imgsensor:set_gain` 对 `g_mode0` 场景 `0/1` 在 `ctx+0x5c0 >= 16384` 时钳位 `>= 16384 / 0x3c00`，即 16× 最低模拟增益）、`B8xx` 伴随寄存器写入（`0x7533=0x01, b804/05=00/93, b83c/3d=00/9d, b874/75=00/a7, 7533=0x00`）与 `0x3805/0x3890/0x38b8/0x38c0` 读出时序整合并入正式载荷。
  - 通过 `i2c-2` (`0x1a`) 实机总线跟踪验证完整启动序列：`0x0112/13=0x0e` (RAW14)、`0x0342/43=0xa5a0` (`42400`)、`0x0340/41=0x0c94` (`3220`)、`0x321c=0x02`、`0x38b8/b9=0x0118`、`0x0204/05=0x3c00`（16× 初值）、`0x3087=0x30`、`0x3170/71/72=0x01/0x00/0x10` 及 `B8xx` 伴随组。
- **v2.4 实机样片与 AE/增益实测**：
  - **手动 `1/50, ISO 50`（[码值](../05_实验数据与备份/analysis/v24-iso50-on.codes.json) · [噪声](../05_实验数据与备份/analysis/v24-iso50-on.noise.json)）**：原始样片共 39 帧 `4096×3072 RAW16`（`exposure_ns=20,063,756`，`iso=50`，黑/白电平 `64/15408`）；噪声复算选取其中 24 帧、12 对。总线记录 `0x3170=1`、`0x3172=0x10`，`0x0204/05` 稳态为 `0x3c00`。首帧 94.86% 码值低四位非零，四通道步长最大公约数为 1，码值范围 `48..15408`。相对较早 v2.3 RAW10 关档基线 `dcg16-b8-raw10`，配对图块中位 SNR 提高 R/G1/G2/B `+8.74/+7.81/+7.84/+8.92 dB`（有效图块 `72/111/109/78`，改善图块比例 `100/98.2/99.1/96.2%`）；分别取两状态 SNR 中位数后相减为 `+9.80/+8.12/+8.09/+9.55 dB`。这确认留存 v2.4 样片有明显暗部 SNR 改善。旧记录 `+10.58/+8.73/+8.78/+10.83 dB` 无法按现存图块统计复现，当前统一采用复算值。该跨时点、跨模拟增益比较量化的是两组实际输出差异，不能独立拆分 HCG 支路贡献。[复算报告](../05_实验数据与备份/analysis/noise_case_review/REPORT.md)
  - **自动曝光（[自动码值](../05_实验数据与备份/analysis/v24-auto-iso29750.codes.json) · [自动噪声](../05_实验数据与备份/analysis/v24-auto-iso29750.noise.json)）**：MotionCam 元数据显示 `ISO 29750`、曝光 `33.23 ms`，传感器模拟增益码达到 `0x3f00`（64×），另有 ISP 数字增益，时域噪声中位数 `R/G1/G2/B=10.61/15.71/15.49/11.15 DN`。AE 统计点如何映射 DCG 输出尚未闭环，因此“AE 按常规统计评价 1/16 缩放数据”仍是待验证解释。当前手动 `ISO 50–800` 均由内核钳到 `0x3c00`，这是现行 16× 模拟增益工作点，不代表已标定为噪声最优值。
  - **原始总线记录归档**：项目进度保留了当时 v2.4 启动序列和寄存器值的记录，但工作区没有找到对应的逐笔 I²C trace 文件。该归档缺口限制之后逐笔重放和审计，不改变 v2.4 DCG 已生效及暗部噪声明显改善的已确认结论。后续设备测试将同时保存原始 trace 和解码样片。
- **状态切换与干净卸载验收**：在实机上连续验证 `dcg.sh status` (`off`) -> `dcg.sh on` (`STATE=on`, MotionCam 打开正常取流) -> `dcg.sh restart` (`STATE=on`, MotionCam 热重启取流) -> `dcg.sh off` (`STATE=off`, `lsmod` 无残留内核模块、`/vendor/lib64/mt6985` OverlayFS 与 MotionCam profile 绑定均完全卸载还原) -> `dcg.sh on`（当前保持开启供继续实拍使用）。

### 2.15 AF 诊断记录与证据边界

2026-11-28 的诊断尝试在 MotionCam Pro CONTINUOUS_AF 下，以 TraceFS 汇总 VCM 执行器 I²C 写入次数。结果表是历史汇总，当前目录没有逐组 TraceFS 原始记录、完整 AF 状态/镜头位置日志和每轮载荷哈希，因此无法重放各组测试。VCM 写入数表示执行器命令活动，不表示成功合焦。2026-11-29 已从当前固件提取 `libcam.afmgr.so` 与 `libcam.hal3a.pdstatmgr.so`，设备端和本地文件哈希匹配；`AfMgr::preparePDData` 反汇编保存在 `analysis/af-vendor-snapshot-20261129/`。

| 测试记录 | 配置 | VCM 写入 | 这项观察能支持的结论 |
|---|---|---:|---|
| v2.4 ISO 50 | `0x3170=1, 0x3087=0x30, 0x0204=0x3c00` | 3 | 该测试窗口内执行器命令少 |
| v2.4 自动曝光 | 同一模式，AUTO ISO 约 29750 | 49 | 高 ISO 测试窗口内命令更多，不能单独证明合焦恢复 |
| diag_e1 | `0x3170=0`，RAW14 主图配置 | 64 | DCG 关闭配置下执行器命令较多 |
| diag_e2 | `0x3170=0, 0x320b=0` | 64 | 此组合下执行器命令较多 |
| diag_f1 ISO 50 / 1600 | `0x3170=1, 0x3087=0x32` | 0 / 0 | 两个测试窗口未见 VCM 写入 |
| diag_g1 | `0x3170=1, 0x0204=0x3f00, 0x020e=0x04` | 8 | 提亮组合下命令仍少 |
| diag_g2 | diag_g1 加 `0x3087=0x32` | 13 | 该组合下命令数变化，不能据此判定 PDAF 是否有效 |

**2026-12-03 更新。** 主图和 PDAF 都使用 VC 0，PDAF 是第二项描述 `vc[1]`，路由到 cam 37。旧记录的 `RES=0` 仅见于 DT 配置不匹配的失败候选。ISO 50、1/50 秒开→关→开的三点测试分别锁焦 0/3、3/3、0/3，开档仍可读取逐帧厂商相位与置信度。[实测及采集文件](../05_实验数据与备份/analysis/af-iso50-20261203/README.md)

**下一步。** 核对传感器与接收侧的 PDAF 数据格式、位对齐和算法输入，最后用同机两档的目标清晰度、AF 状态及主 RAW 出帧验收。[问题日志](问题日志_ISSUES.md)

### 2.16 2026-11-29 实机状态快照

ADB 序列号 `10AD1B16F30010T` 在线。设备已安装 `dcg16_50mp` v2.4，`dcg.sh status` 返回 `STATE=on`，`x90_dcg_helper1` 已加载，`/vendor/lib64/mt6985` 的 DCG OverlayFS 已挂载。本轮 `dumpsys media.camera` 显示 Camera 0 已关闭，没有活动相机客户端。保存的现场截图来自此前一次 MotionCam 会话，显示 24mm、4096×3072、1/50 秒、ISO 200、焦点读数 0.78m。[状态截图](../05_实验数据与备份/analysis/current_screen.png)

---

### 3.5 KernelSU 单模块 v2.5（2026-12-04：RAW14 PDAF 修复 + 增益倍率/ISO 标定）

当前安装包为 [dcg16_50mp_v2.5.zip](../03_KSU模块与发布包/archive/dcg16_50mp_v2.5.zip)（SHA-256: `536fc42a122758103d50a6e4bd98f1ee931a26309a08545aaf721bae1f7e5449`，`versionCode=8`），实机 `/data/adb/modules/dcg16_50mp/` 已同步并保持 `STATE=on`（`x90_dcg_helper1.ko` 38,232 B，SHA-256 `1eaf6e927b2c434ce580e2fdf0f78445a39e62ec4e989ab71534fdb39674e34`，`SHA256SUMS` 校验通过）。

- **AF / PDAF 根因修复（`lkm/x90_dcg_helper.c`）**：
  - 将 `preview`/`capture` 模式表 `0x3087` 从 `0x30` 改为 `0x32`，并在 `fdp`/`fdc` 同步修改 PDAF 帧描述 `vc[1]`：`[11]=0x32 (dt)`、`[12]=10`、`[13]=0x03 (RAW14 remap)`（卸载恢复 `0x30 / 0 / 0x01`），与参考 `custom17` 及 `mraw-0` 的 `0x1000301c` (RAW14) 对齐。
  - 实机 `dmesg` 验证：`vc[1] dt 0x32 remap to 3`、`mraw-0 pad:0 set format 4096/768/0x1000301c`；`logcat` 的 `Err: 267:` 从 33 降至 **`0`**；`AUTO` 近/远点按正常锁焦（`FOCUSED_LOCKED`），`ISO 50 / 1600 / AUTO` 下的 `vivo.camera.pdaf.*` 置信度与相位输出与原厂对齐。
- **DCG 倍率与 LCG/HCG 等效 ISO 定标（同场景定格 `1/30s = 33.23 ms`）**：
  - **合成倍率实测**：扣黑电平 `64` 后，`RAW10` 满阱 `1023 - 64 = 959`；`0x3172=0x04` 饱和值 `3900`（`3836 = 4.000×959`）；`0x3172=0x10` 饱和值 `15408`（`15344 = 16.000×959`），证实精确 16×（4 档）合成比。
  - **等效 ISO 与暗部读噪（`0x3c00` = `16×` 钳位工作点）**：同 `33.23ms` 下，**HCG 暗部输出等效 ~ISO 800**（`stk_iso800` 为 `0x3c01`，静态暗布面响应比 `1.09×`；暗场读噪 `0.878 DN` 折合 `0.055 DN_1x`，优于原厂 `ISO 50` `0.557 DN_1x` 约 10× 并略优于原厂 `ISO 800` `1.022 DN`）；**LCG 高光饱和等效 ~ISO 50**（`16× / 16 = 1×`，高光物理上限与原厂 `ISO 50` 一致）。
  - **维持 `gain >= 16384U (0x3c00)` 下限实证**：实测临时下探至 `4×`（`0x3000`）或 `8×`（`0x3800`）时，暗部随 HCG 降至 `1/4`、`1/2` 且输入等效读噪恶化为 `0.179 / 0.091 DN_1x`；而进入高光 LCG 段时，因 LCG 无法低于硬件最小增益 `1×` (`0x0000`) 且 `0x3172=0x10` 仍按 `16×` 叠加，导致亮部响应跳变抬升至与 `16×` 接近（严重非线性断层）。因此 `16×` 钳位必须保留。
  - **AUTO ISO 29750 原因验证**：同暗室场景下，原厂 AE（`whiteLevel=1023`）取 `20ms ISO 664`；DCG16（HAL `whiteLevel=16383`）下，AE 将 `DN / 16383` 视为按 14-bit 满刻度的低亮度响应，把模拟增益推满 `0x3f00` (`64×`) 并叠加 ISP 数字增益至 `ISO 29750`。
- **状态切换验收**：实机已复测 `dcg.sh status -> on -> restart -> off (lsmod=0) -> on (lsmod=1)` 全通过。

---

### 3.6 KernelSU 单模块 v2.7（2026-12-04 下午：ID 9 DCG16 独立隔离 + 双层 AF 根治 + ISO 50–200 钳位 + 全物理镜头 RAW 解锁）

- **Phase 1 独立通道架构定型（零污染原厂 ID 0）**：
  - 将 DCG16 14-bit 从主摄默认 `preview/capture (mode 0/1)` 彻底迁出至空闲 `mode 20 (custom16)`，并在 `libcameracustom.so` `DEFAULT_STEREO_SETTING` 原地替换 `[5]` 槽位注册独立单摄虚拟摄像头 **ID 9**；`libmtkcam_hal_core_featurepolicy.so`（`0xdff40` → cave `0x10b840`）将 `mOpenId == 9` 强制路由至 `sensorMode = 20`。
  - `libcam.hal3a.v3.dng.so`（`0x9e10` → cave `0xed70`）仅在 `w9 == 14` 时写入 DNG 黑电平 `[64,64,64,64]`；`libmtkcam_metastore.so` 仅对 `ID 9` 注入 `whiteLevel = 15408`、移除 `physicalIds (0x001a0000/0x001a0001)`，并将 `sensitivityRange (0x000f0001)` 钳位至 `[50, 200]`、`maxAnalogSensitivity (0x000e000d)` 钳位至 `200`。实录 `.mcraw` 文件头确认 `4096×3072 RAW16`、`cameraId: "9"`、`blackLevel: [64,64,64,64]`、`whiteLevel: 15408.0`，同时原厂 ID 0 保持 `63/1023`、`ISO 50–19200`、`FULL` 零改动。
- **ID 9 独立 `mode 20` 双层 AF 彻底根治**：
  - 根因 A：`libcam.hal3a.afassitmgr.so` `AfAssistFlowCus::Config (0x1ea20)` 原指令 `tst w26, #0xfffffffd` 仅对 `mode 0/2` 开启 vivo PDAF (`useVaipd=1`)。经 cave `0x236c0` 放行 `mode 20` 后，`vivo_pdlib_process` 从 `0` 恢复到 `134` 次命中。
  - 根因 B：`/vendor/lib64/tuning_IMX989PD2242_MIPI_RAW_thirdpartyapp_vivohaf.so` 的 `get_hybrid_tuning()` 指针表仅 20 项（`0..19`），`mode 20` 越界读到 `.fini_array (0x1020)` 全零区，把 `near_end/far_end` 清零导致 VCM 死锁在 `pos=966 (0.09m)`。在 `libcam.afmgr.so` `AfCPU::setCustomAFParam (0x25f1c)` → cave `0x28220` 调用 `vivo_af_set_param` 前将 `[sp+0x114]` 的 `20 → 0` 重映射，实机点按对焦 `ak7316cam0pd2242_set_ctrl` 连续步进 6 次，`focusDistance` 由 `1.3m → 1.0m → 0.55m` 锐利合焦。
- **Step 2A 全物理镜头 RAW 打通（主摄 / 前置 / 2× 长焦 / 超广角）**：
  - 通过 KSU bind mount 覆盖 `/product/camera/jsons/StaticProjectConfig.json`，将 `auxCameraPackageList` 扩展为 `com.android.nfc|com.motioncam.pro|com.motioncam.ultra`，无需改 `libcameraservice.so` 即可放行全部副摄与虚拟 ID。
  - 在 `libmtkcam_metastore.so` 开放 `stub_stream_raw16 (0x135620)` 放行 ID 1（前置 `S5KGD2`）自动生成 `RAW_SENSOR (3264×2448)`，并在 `stub_pre_rawcap (0x134304)` 为 ID 1 追加 `RAW (3)` 能力、为破损逻辑多摄 `{5, 6, 7, 8, 10}` 剥离 `RAW (3)` 能力（保留原厂虚化/变焦）。
  - 实机在 MotionCam Pro 验证：**ID 1 前置** `3264×2448 @ 29.92 fps`（`GRBG` 色彩正常）、**ID 2 长焦 2×** `4096×3072 @ 29.89 fps`（AF `3.6m → 0.72m`）、**ID 3 超广角满像素** `4032×3024 @ 29.87 fps`（AF `2.6m`）。

---

### 3.7 KernelSU 单模块 v2.8（2026-12-04 下午：全像素 50MP 主摄 / 50MP 长焦 / 32MP 前置硬件 Remosaic RAW 全通）

该版发布包为 [dcg16_50mp-v2.8.zip](../03_KSU模块与发布包/archive/dcg16_50mp-v2.8.zip)（`2,278,280 B`，`version=v2.8-alllens-fullres-dcg16`，`versionCode=28`），实机 `/data/adb/modules/dcg16_50mp/` 已热部署并保持 `STATE=on`，全部 13 项 `SHA256SUMS` 校验 `OK`。完整工程复现与汇编细节已同步写入通用手册 [09 · vivo X90 Pro 完整案例](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)。

- **新增 3 个独立全像素硬件 Remosaic RAW 虚拟通道（全部使用 `mode 9 / custom5`，`RAW_4CELL_HW_BAYER_*` 标准 Bayer，非 4-cell 马赛克）**：
  1. `libcameracustom.so`：原地等长替换 `DEFAULT_STEREO_SETTING` 中 PD2242 未使用的 `[8][9][10]` 槽位为单摄设备 `raw50m`（**ID 11**，`IMX989`）、`raw50t`（**ID 12**，`IMX758`）、`raw32f`（**ID 13**，`S5KGD2`），`SensorScenarioZSD/Recording = [9]`。
  2. `libmtkcam.logicalmodule.so`（`0x4fb5c` → cave `0x17f010`）：解决了初版因 `IMX758` / `S5KGD2` 缺少 `_tricam` 元数据构造符号触发 `MY_LOGA` 无限 `usleep(500000)` 假死的问题；对 `raw*` 前缀设备直接保留裸物理传感器符号名（`SENSOR_DRVNAME_<SENSOR>`），使 ID 11/12/13 完整继承物理传感器的 DNG 色彩矩阵、焦距、前后置方向与 `HARDWARE_LEVEL_FULL`。
  3. `libmtkcam_metastore.so`（cave `0x1956e0`，`1284 B`，符号化链接）：
     - 在 `stub_pre_rawcap (0x134304)` 按三标签各自的真实 MTK 内部类型写入全像素尺寸——`0x000f0006 pixelArraySize`（`MSize`）、`0x000f0000 activeArraySize`（`MRect`）、`0x000f000a preCorrectionActiveArraySize`（`4×int32_t`）——ID 11/12 写入 `8192×6144`，ID 13 写入 `6528×4896`，随后由 `updateDataRawCapability` 自动归一化 `RAW_SENSOR` 流表与时长表；
     - 在 `stub_stream_raw16` 和 `stub_pre_rawcap` 为 ID 11/12/13 补齐 RAW16 与 `RAW(3)` 能力，并在 `stub_clean_id9` 清除 `physicalIds`。
  4. `libmtkcam_hal_core_featurepolicy.so`（cave `0x10b840`）& `libcam.hal3a.afassitmgr.so`（cave `0x236c0`）：将 `ID 11/12/13` 路由至 `mode 9 (custom5)`，并同步为 `mode 9` 放行 PDAF。
- **实机 `dumpsys media.camera` + `raw_pipe` + MotionCam Pro 验收结果（共 14 设备、8 个干净可用 RAW 通道）**：
  - **ID 11（`24mm 50MP (11)`）**：`RAW_SENSOR 8192×6144`、`RGGB`、`14.88 fps`，`raw_pipe @0,0-8192x6144` 连续出帧 > 118 帧；点按对焦 `5.5m → 0.61m`（`ak7316` 扫焦 `243→359→310`），画面锐利、色彩准确。
  - **ID 12（`51mm 50MP (12)`）**：`RAW_SENSOR 8192×6144`、`BGGR`、`14.88–15.00 fps`，`raw_pipe @0,0-8192x6144` 连续出帧 > 112 帧；点按对焦 `3.6m → 0.52m`，色彩准确。
  - **ID 13（`26mm 32MP 前置 (13)`）**：`FRONT`、`RAW_SENSOR 6528×4896`、`GRBG`、`14.97 fps`，`raw_pipe @0,0-6528x4896` 连续出帧 > 115 帧，色彩自然。
  - **回归验证**：ID 9（DCG16 14-bit，`4096×3072`，`ISO 50–200`，`30 fps`，`renderedFrames=93`）与 ID 0（原厂 10-bit）无任何回归；MotionCam Pro 镜头配置已清理所有 `*/*` 逻辑多摄残余项并清晰命名。

---

### 3.8 KernelSU 单模块 v3.0 / v3.1（2026-12-04 下午：全镜头 ISZ 1.4×/2×/4× + 8K30 + 60/120fps 高帧率 RAW 全解锁 — 16 路满血 RAW 通道）

该版发布包为 [dcg16_50mp-v3.1.zip](../03_KSU模块与发布包/archive/dcg16_50mp-v3.1.zip)（`2,278,696 B`，`version=v3.1-fullpower-isz-highfps-dcg16`，`versionCode=31`），实机 `/data/adb/modules/dcg16_50mp/` 已热部署并保持 `STATE=on`，全部 `SHA256SUMS` 校验 `OK`。完整跨机型逆向思维链见 [00 · 思维链 8](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md) 与 [09 · 模块 6](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)。

- **表驱动全传感器实力解锁架构（零变动原厂 ID 0..13，安全扩展至 ID 14..21）**：
  1. `libcameracustom.so`：复用 `[11..15]` 非 `PD2242` 闲置大槽位注册 8 个新单摄虚拟通道（全部使用 `raw*` 前缀走 `libmtkcam.logicalmodule.so` 裸物理符号直通）。
  2. `libmtkcam_hal_core_featurepolicy.so`（cave `0x10b840`，`86 B` 表驱动）：将 `ID 9` 与 `ID 11..21` 共 12 路独立路由至对应 `sensorMode`（实查 `0xe0f48` 跳转表确认 `mode 0..29` 均自动拉取驱动真实 `sensorFps/sensorSize`）。
  3. `libmtkcam_metastore.so`（cave `0x1956e0`，`1984 B` 表驱动）：
     - 将 `patch_array_wh` 前移至 `updateDataStreamConfiguration (0x1341d4)` **之前**，使 `1920×1080` / `4096×2304` / `3264×1836` 等小于默认阵列的高帧率通道自动剔除超限 YUV/JPEG 流并生成 1∶1 匹配的 `RAW_SENSOR` 流；
     - 在 `stub_post_update (0x134360)` 按 10 字节配置表为 `max_fps > 30` 通道注入 `aeAvailableTargetFpsRanges (0x00010014)`（`[30,60],[60,60]` / `[60,120],[120,120]`），下调 `availableMinFrameDurations (0x000d000b)`（`16666666 / 8333333 ns`），清零 `RAW_SENSOR` `availableStallDurations (0x000d000c)`；
     - 对 ISZ 通道按裁切比等比缩放 `SENSOR_INFO_PHYSICAL_SIZE (0x000f0005)`（2×/4× 乘 `0.50`，1.4× 乘 `0.70`），MotionCam Pro 自动归类为 **`47mm (2X)`、`34mm (1.4X)`、`103mm (4.3X)`** 独立焦段。
  4. `libcam.hal3a.afassitmgr.so`（cave `0x236c0`，`32 B`）：单条位掩码 `0x121fdd` 一次性放行全部新 mode PDAF。
- **实机 `com.motioncam.pro` + `Stream[0] Frames produced` 硬件时间戳实测结果（16/16 路满血零卡死）**：
  - **ID 14（`47mm 2× ISZ` / `IMX989 mode 12`）**：`4096×3072 RAW_SENSOR`，HUD `30.00 FPS`，`PASSIVE_FOCUSED (0.91m)`，真 2× 中心 1∶1 硬件重排锐利无伪影；
  - **ID 15（`24mm 8K30` / `IMX989 mode 17`）**：`7680×4320 RAW_SENSOR`（33MP 16:9 1∶1），HUD `29.89 FPS`，`PASSIVE_FOCUSED (0.92m)`；
  - **ID 16（`24mm 4K+ 60fps` / `IMX989 mode 7`）**：`4096×2304 RAW_SENSOR`，实测 `122 帧 / 2.038s = 59.87 fps`（HUD `60.03 FPS`），`PASSIVE_FOCUSED (0.98m)`；
  - **ID 17（`24mm 1080p 120fps` / `IMX989 mode 3`）**：`1920×1080 RAW_SENSOR`，实测 `243 帧 / 2.069s = 117.47 fps`（HUD `119.88 FPS`），`PASSIVE_FOCUSED (1.1m)`；
  - **ID 18（`103mm 4× ISZ` / `IMX758 mode 12`）**：`4096×3072 RAW_SENSOR`，HUD `29.89 FPS`，`PASSIVE_FOCUSED (0.68m)`，真 4.3× 光学+ISZ 锐利；
  - **ID 19（`34mm 1.4× ISZ 5.7K` / `IMX989 mode 11`）**：`5760×3240 RAW_SENSOR`，实测 `61 帧 / 2.038s = 29.94 fps`（HUD `29.95 FPS`），`PASSIVE_FOCUSED (0.88m)`；
  - **ID 20（`17mm 超广角 1080p 60fps` / `IMX663 mode 6`）**：`1920×1080 RAW_SENSOR`，实测 `123 帧 / 2.055s = 59.84 fps`，`PASSIVE_FOCUSED (2.70m)`；
  - **ID 21（`前置 3.2K 60fps` / `S5KGD2 mode 10`）**：`3264×1836 RAW_SENSOR`，实测 `124 帧 / 2.070s = 59.90 fps`；
  - **实测证伪并剔除 >120fps 非 SMVR 通道**：`v3.0` 曾实测 `mode 4 (1080p@240fps)` 与 `mode 8 (720p@480fps)`，二者首 1–4 帧出图后在非 SMVR 普通 Camera2 RAW16 管线下触发 MTK `P1Node` 2s 超时卡死（`0.00 FPS`，`no buffers found`）；`v3.1` 果断剔除以保证全部 16 路通道 100% 稳定可用。

---

### 3.9 KernelSU 单模块 v3.2（2026-12-04 晚：超广角 60fps Direct Preview 崩溃根治 + 片门全开 4:3 60/80fps + 4K+ `+20 fps` 纯 VTS 超频 — 17 路满血 RAW 通道）

该版发布包为 [dcg16_50mp-v3.2.zip](../03_KSU模块与发布包/archive/dcg16_50mp-v3.2.zip)（`2,496,596 B`，`version=v3.2-opengate60-oc4k120-uw60fix`，`versionCode=32`），实机 `/data/adb/modules/dcg16_50mp/` 已热部署并保持 `STATE=on`，全部 14 项 `SHA256SUMS` 校验 `OK`，`dumpsys media.camera` 注册 23 个设备（**17 路可用 RAW 通道：ID 0/1/2/3/9/11..22**）。完整跨机型逆向思维链见 [00 · 思维链 9 & 10](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md)、[06 · §六](../01_通用移植教程/06_高速视频与曝光时序.md) 与 [09 · §5.7/5.8](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)。

- **1. 根治超广角 60fps（ID 20，`IMX663 mode 6 1920×1080`）在 `permanentDirectPreview: true` 下加载崩溃**：
  - 根因：Direct Preview 同时开 `Stream[0]=1920×1080 RAW16` 与 `Stream[1]=640×480 NV21`，`HwTransHelper(sensor 3)` 将 `1920×1080` 按物理 `4032×3024` 缩放一半得到 `crop=960×540`、`yuvo1=960×540`，`libccd.so::config_ccm_r1_branch` 再按 `yuvo1/TG=0.5` 二次缩放至 `480×270`，小于下游 `drzs4no3 (576×336)` 与 `rzh1n2to1 (640×360)`，命中 `raw_pipe_composer_branch.c:1574/1620` `assert(size_ge(&crop->s, dst))` `SIGABRT`。
  - 修复：在 `libccd.so`（`0x351dc` `config_drzs4n` & `0x3552c` `config_rzh1n2t` → cave `0x81140`，`104 B`，扩 `RX PT_LOAD` `0x5d140 → 0x5d200`）拦截 `crop->s < dst` 必死分支，将局部 `crop` 钳位回 `{0, 0, src->w, src->h}` 后继续走原版校验，并将 `libccd.so` 纳入 `dcg.sh` `LIBRARIES`。实测 Direct Preview 下 ID 20 稳定 **`59.84 fps`**（`PASSIVE_FOCUSED 3.04m`）。
- **2. 解锁主摄片门全开 4:3 `4096×3072 @ 60/80fps`（新增独立虚拟通道 ID 22）**：
  - 内核 `lkm/x90_dcg_helper.c`（`OG_FPS=80, OC4K_FPS=120`）：复用空闲单曝光 `IMX989 mode 18 (custom14)`（避开双曝光 DOL-HDR `mode 19`），运行时拷贝 `mode 0` 350 字寄存器表（读出仅 `10.23ms` → 物理上限 `97.8fps`，零改动原厂 `mode 0 / ID 0`），仅缩短 VTS `0x0340/41` 与 `0x0202/03`；并在 `imgsensor_open / imgsensor_enum_frame_interval / pad_*` 挂 kprobe 调用 `sync_adaptor_modes(ctx)`，实时同步开机缓存的 `adaptor_ctx->mode[i]`（`ctx + 0xfd8 + i * 0x60`，`+0x08 fll`、`+0x1c max_framerate`），`rmmod` 全字节还原。
  - 用户态同步更新：`libcameracustom.so` 注册 `ID 22 (rawogm)`，`featurepolicy` 路由 `ID 22 → mode 18`，`metastore` 配置 `ID 22 (4096×3072, max_fps=80)` 与 `+20 fps` 阶梯目标帧率表（`60/80/100/120`），`afassitmgr` 掩码扩至 `0x161fdd`（含 `mode 18`），`afmgr` 将 `mode 20 & 18 → 0` 重映射以复用正常 AF 调校表。
  - 实测：`ID 22 @ 60fps` HW `60.00` / ISP `59.98` / Stream0 **`59.82–59.85 fps`**（100% 满帧锁定，`PASSIVE_FOCUSED`）；`ID 22 @ 80fps` HW **`80.04`** / ISP **`79.92`** / Stream0 **`73.64–75.63 fps`**。
- **3. 主摄 4K+ `4096×2304`（ID 16，`IMX989 mode 7`）`+20 fps` 纯 VTS 阶梯超频 + 帧排序阻塞实证**：
  - `mode 7` 物理读出仅 `6.71ms`（理论上限 `149fps`），纯改 VTS 零碰 PLL 完成全阶梯实测：**`60fps = 59.87 fps`** → **`80fps = 80.01 fps`（100% 满帧锁定）** → **`100fps = 87.74 fps`（HW 92–100 / ISP 92.5）** → **`120fps = HW 119.3–120.0 / ISP7s 119.06 fps（0 CSI/ISP 错，1/121s 画面清晰）`** → **`140fps` 被非 SMVR MTK AE HAL 在 `set_max_framerate_by_scenario` 硬封顶 `1200` (`120.0 fps`)**。
  - **实证帧排序阻塞与旧缓存影响**：在 `permanentDirectPreview=false`（`Stream[1]=1080p SurfaceTexture`）下，120fps 触发 `imgsys_cmdq_sendtask_plat7s: [ERROR] cmdq_pkt_flush_async fail(-12)`，导致 Camera2 帧序回传阻塞（`sof_cnt` 连续回填 `req id -1` 哑帧），Stream0 跌至 `19.03 fps`；而热控 `soc_max=60.8°C`（`cpu7` `3.05→1.40 GHz`）下仅 `49.39 fps`。清理旧缓存 + 冷却至 `50°C` + 关闭 P2 `3DNR/HWMM`（`vendor.debug.camera.3dnr.enable=0`, `vendor.debug.mcnr.force.hwmm=0`）后，`imgsys` 零报错，4K+ 120fps `Stream[0]` 跃升至 **`92.11 fps`（HUD `83.58 FPS`）**。

---

### 3.10 KernelSU 单模块 v3.3（2026-12-04 晚：全镜头视频流 YUV / `P010` 10-bit 全解锁 — 8K30 / 5.7K30 / 片门全开 60fps / 4K+60 / 全焦段 ISZ / `mcpro24fps` 全通 + 9200 编码器核查）

该版发布包为 [dcg16_50mp-v3.3.zip](../03_KSU模块与发布包/archive/dcg16_50mp-v3.3.zip)（`2,496,950 B`，`version=v3.3-video-raw-fullpower`，`versionCode=33`），实机 `/data/adb/modules/dcg16_50mp/` 已热部署并保持 `STATE=on`，全部 14 项 `SHA256SUMS` 校验 `OK`，`dumpsys media.camera` 正常注册 23 个设备（17 路 RAW + 全镜头视频流）。完整逆向思维链见 [00 · 思维链 11](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md) 与 [09 · §5.9](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)。

- **1. 放行 `lv.mcprotector.mcpro24fps` 白名单 + 根治 `vivocameraserver` 启动竞态**：
  - 将 `StaticProjectConfig.json` `auxCameraPackageList` 扩展为 `com.android.nfc|com.motioncam.pro|com.motioncam.ultra|lv.mcprotector.mcpro24fps`。
  - 排障查明：`vivocameraserver` 才是解析 `/product/camera/jsons/StaticProjectConfig.json` 并经 Binder 喂给 `cameraserver` 的服务端；若先启 `cameraserver` 会报 `service is null / GetJsonConfigInfoSize 0` 导致 `expose Aux 0`。已修正 `dcg.sh` 启动顺序为先启 `vivocameraserver`（`sleep 1`）再启 `cameraserver`，实测 `expose Aux 1` 稳定生效。
- **2. 破除 `mcpro24fps` 镜头扫描上限与重复焦段隐藏（零改 APK）**：
  - 逆向 `classes.dex` (`c6.n7.Yc`) 查明两道 App 层限制：① 对 `vivo` SDK≥33 硬编码候选池 `0..6`（需在 `settings.xml` 写入 `<string name="cameras">`）；② 镜头列表按 `(35mm 等效焦距, LENS_INFO_AVAILABLE_APERTURES, LENS_FACING)` 三元组去重，导致与主摄同为 `23mm f/1.75` 的虚拟通道全被隐藏。
  - 在 `libmtkcam_metastore.so` 为虚拟通道写入差异化信息性光圈元数据 `0x00090000`（`ID 9=f/1.74, ID 11/12=f/1.50, ID 13=f/2.32, ID 15=f/1.80, ID 16=f/1.12, ID 17=f/1.20, ID 20=f/2.06, ID 21=f/2.60, ID 22=f/1.68`），不影响光学/AE/AF/RAW，使全部 17 颗镜头原生显示在 `mcpro24fps` 镜头菜单中。
- **3. `libmtkcam_metastore.so`（cave `2322 / 2336 B`）视频流全量元数据解锁**：
  - 同步向 `availableStreamConfigurations (0x000d000a)`、`availableMinFrameDurations (0x000d000b)`、`availableStallDurations (0x000d000c)` 三张表为 **`PRIV (34)` / `YUV (35)` / `P010 (54)` 10-bit** 注入 **`7680×4320` (8K)**（ID 15/12）、**`5760×3240` (5.7K)**（ID 19/15/11/12/13）与 **`4096×2160` (DCI 4K)**；
  - 修复 `v3.2` 遗漏的 **`P010 (54)` 10-bit 视频**高帧率时长钳位（60/80/120fps 全解锁）；
  - 解除 `ID 2 / 9 / 18` 等镜头 `4096×3072` 与 `4096×2304` 被原厂压死在 `20fps (50000000 ns)` 的限制，统一解锁为 **30fps**；
  - 在 `aeAvailableTargetFpsRanges (0x00010014)` 补全电影帧率 **`[25, 25]`** 及高帧 **`[48, 48], [50, 50]`**。
- **4. `mcpro24fps` 实机 `GraphicBufferSource` 视频流全量验收**：
  - **ID 15 主摄 8K30 (`7680×4320`)**：`GraphicBufferSource 7680×4320 = 31.78 fps`（实景截屏清晰）；
  - **ID 19 主摄 1.4× ISZ 5.7K (`5760×3240`)**：`GraphicBufferSource 5760×3240 = 29.95 fps`；
  - **ID 22 主摄片门全开 4:3 (`4096×3072@60`)**：`GraphicBufferSource 4096×3072 = 60.54 fps`；
  - **ID 16 主摄 4K+ (`4096×2304@60`)**：`GraphicBufferSource 4096×2304 = 60.25 fps`；
  - **ID 14 主摄 2× ISZ (`45mm 4096×3072@30`)**：`30.16 fps`；**ID 18 长焦 4× ISZ (`99mm 4096×3072@30`)**：`27.95 fps`；**ID 2 长焦 2× (`49mm 4096×3072@30`)**：`29.21 fps`；
  - **ID 17 主摄 1080p120**：`121.30 fps`；**ID 20 超广角 1080p60**：`56.97 fps`；**ID 21 前置 3.2K60**：`58.57 fps`。
- **5. 天玑 9200 (`MT6985`) 硬件编码器参数核查与视频流边界**：
  - 核对联发科天玑 9200 官方规格（8K30 / 4K60 HEVC & AVC）与本机 `/vendor/etc/media_codecs_c2.xml` + `dumpsys media.player`：`c2.mtk.hevc.encoder` 已完整给出 **`Main/High 6.1`**、**10-bit `Main10/High 6.1`**、`YUVP010 (0x36)`、`max="7680x4320"` 与 `blocks-per-second = 3,888,000`（吞吐等效 8K30 = 4K UHD 120 = Open-Gate 79fps）；仅 OEM XML 将码率上限写为 `100 Mbps`、`performance-point-3840x2160` 写为 `60`。
  - 实测边界：① 视频流下 `4K > 60fps`（`3840×2160@120` / `4096×2304@100`）会触发 `camerahalserver` 重启（MTK P2/SMVR 视频管线仅允许 `<=1080p` 跑 `>60fps`，4K 视频稳态上限为 `60fps`，如需 4K 80–120fps 需走 MotionCam RAW16）；② `ID 9` DCG16 14-bit 在 ISP7s YUV 视频管线下因 10-bit OB/缩放调校错配出现暗部死黑与偏绿（留待下一轮 DCG 专项处理）。

---

### 3.11 KernelSU 单模块 v3.4（2026-12-04 晚：HEVC `300 Mbps` 解锁 + ID 9 DCG16 ISP7s `OBC_R1/T1` 14-bit 根治与高光紫斑全闭环）

该版发布包为 [dcg16_50mp-v3.4.zip](../03_KSU模块与发布包/archive/dcg16_50mp-v3.4.zip)（`3,403,364 B`，`version=v3.4-dcg16-isp-codec300m`，`versionCode=34`），实机 `/data/adb/modules/dcg16_50mp/` 已热部署并完成 `dcg.sh off → on` 完整回环验证，`STATE=on`，全部 16 项 `SHA256SUMS` 校验 `OK`，`dumpsys media.camera` 注册 23 个设备。完整思维链见 [00 · 思维链 12](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md) 与 [09 · §5.10](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)。

- **1. 突破天玑 9200 编码器 `100 Mbps` OEM XML 软顶（实录 `288.25 Mbps`）**：
  - 核查 `/vendor/lib64/libcodec2_mtk_venc.so` 偏移 `0x19a00..0x19b68` 确认 MTK HEVC Level 表原生支持到 `240 Mbps`（Level 6.2 Main Tier）且无 `100 Mbps` 代码死锁。
  - 在模块载荷新增 `media_codecs_c2.xml`（`c2.mtk.hevc.encoder`: `1-300000000` + `performance-point-3840x2160=120`；`c2.mtk.avc.encoder`: `1-200000000`），由 `dcg.sh` / `motioncam.sh` 自动 bind mount 并按序重启 `android-hardware-media-c2-hal-1-2` 与 `media`（`dcg.sh off` 时 100% 恢复原厂 `100 Mbps`）。
  - 实机 `mcpro24fps` 在 **ID 22 片门全开 `4096×3072 @ 60fps`** 实录 2.304 秒（`83,018,334 B`），实测真实平均码率 **`288.25 Mbps`**，`C2MtkVenc` 零报错。
- **2. 根治 `ID 9` DCG16 14-bit ISP7s `OBC_R1/T1` 黑电平 16× 错配（一次性救活 `mcpro24fps` YUV 视频 + AWB + AE）**：
  - 实机抓取 ID 9 14-bit DNG 测出白窗帘真实原始像素 `(R=704, G=1296, B=640)`（`OB=64`），同时反汇编 `/vendor/lib64/mt6985/libcam.halisp.imp.v4l2.so` 证实 `HwBlockOBC<cam_obc_r1>::storeToLocal (0x170df0)` 仍按 RAW10 `6.25%` 满量程向 12-bit 硬件寄存器写 `-256`（相当于 14-bit 域硬减 `1024`），而 RAW14 真实 OB 仅 `64/16384 = 0.39%`（12-bit 域为 `-16`）——多扣 16 倍黑电平导致白墙变 `(0, +272, 0)` 纯荧光绿、暗部全死黑，并把 `AAO` 统计毒崩致 AWB 丢红、AE 狂拉增益。
  - 在 `libcam.halisp.imp.v4l2.so` 的 `HwBlockOBC<cam_obc_r1>::writeCtrl (0x17213c)` 与 `HwBlockOBC<img_obc_t1>::writeCtrl (0x191f7c)` 挂钩跳入代码洞 `0x319340`（`148 B`，37 条指令，扩 `RX PT_LOAD` `0x26a340 → 0x26a3e4`）：仅当 `m_sensor_idx ([this+0x30]) == 0 && eSensorMode ([ctrl->base+0xf4]) == 20` 时，按幂等守卫（`< -64` 才缩放）将 4 个整数与浮点偏移精确除以 16（`-256 → -16`），由原版 `writeCtrl` 自动同步至 `OBC_R1/T1`、`BPC_R1`、`RNR_R1/T1`、`OBCSYNC` 与 `AAO/AWB/AE`。
  - **实机验收**：`mcpro24fps` ID 9 (`4096×3072@30, 280Mbps`) 瞬间恢复全色调、自然色彩与正常 AE（`ISO 815, 1/33s`），`colorCorrection.gains` 恢复 `[2.352, 1.000, 1.000, 1.601]`；MotionCam Pro 实拍 14-bit DNG `AsShotNeutral` 从 `(0.9275, 1.0, 0.3954)` 精准恢复至 **`(0.4472, 1.0, 0.5511)`**（`R=2.236×, B=1.815×`）。
- **3. 实机 14-bit DNG 像素解剖 + 高光紫斑闭环**：
  - 实拍 14-bit DNG 证实四通道饱和均干净线性直达 `15408` 硬截断（无 Black Sun、无提前塌陷），无需压低 `whiteLevel`；确认紫斑源于 `G` 先撞顶 + 关闭高光重建 + `FM1` 负绿交叉项。在 MotionCam Pro 开启 `Highlight Reconstruction + ACES` 并结合 `v3.4` AWB 修复后，预览与 DNG 高光洋红紫斑彻底消除。

---

### 3.12 KernelSU 单模块 v3.5（2026-12-04 晚：攻破 MTK SMVR 4K 120fps 双闸 — `3840×2160 @ 120fps` 与 `4096×2304 @ 120fps` 满宽 4K+ 零丢帧 HEVC 实录）

该版发布包为 [dcg16_50mp-v3.5.zip](../03_KSU模块与发布包/archive/dcg16_50mp-v3.5.zip)（`3,414,825 B`，`version=v3.5-4k120-dcg16-codec300m`，`versionCode=35`），实机 `/data/adb/modules/dcg16_50mp/` 已热部署并完成 `dcg.sh off → on` 完整回环验证，`STATE=on`，全部 17 项 `SHA256SUMS` 校验 `OK`，`dumpsys media.camera` 注册 23 个设备。完整跨机型逆向思维链见 [00 · 思维链 13](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md) 与 [09 · §5.11](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)。

- **1. 根因查明（A/B 日志 Diff + 反汇编两道软件暗锁）**：
  - 实测 `mcpro24fps` 在 `ID 16` 开启 120fps 会走 Camera2 `CONSTRAINED_HIGH_SPEED (sessionMode=1)`，`C2MtkVencExt` 直接开启 `HFVR 120fps`，但 `camerahalserver` 在 3 ms 内因 `F MtkCam/P2G/P2GMgr: [init]P2GMgr init FAIL! (P2GMgr.cpp:194)` 崩溃。
  - **暗锁 A（高速配置元数据缺失）**：对比正常运行的 `ID 17 (1080p@120)` 与秒崩的 `ID 16 (4K@120)` 发现 `StreamingFeatureSetting.batch[0]` 分别为 `4` 与 `1`。反汇编 `libmtkcam_hal_core_featurepolicy.so::updateBatchSize (0x8ab10)` 与 `libmtkcam_pipelinepolicy-smvr.so::ConfigStreamInfoPolicy_SMVR (0x9690)` 证实二者均按视频分辨率检索 `0x00010023 (availableHighSpeedVideoConfigurations)`，原厂仅含 1080p/720p。
  - **暗锁 B（`MCNR::validate` 4K SMVR 硬编码宽度断言）**：补全 `0x00010023` 后 `batch[0]` 立刻变为 `4`，但 `libfeature.mcnr.so::NSCam::MCNR::validate (0x2080)` 在 `0x232c..0x2374` 存在硬编码断言：当 `isSMVR && p1f0.w >= 3840 (0xeff)` 时强制校验 `p1me.w == 576 (0x240)`，而 P1 SMVR 实际分配的 `drzs4no3` ME 流为 `288×176`（1080p@120 绕过该分支故通过，4K@120 必挂）。
- **2. 三点最小外科手术补丁**：
  - **`libmtkcam_metastore.so`**：将 `phdr[9] PT_NOTE` 转为 `PT_LOAD (R E, 0x199000, 4 KB)` 挂第二代码洞 `ext_patch_high_fps (328 B)`，为 `ID 16` 向 `0x00010023` 追加 `3840×2160 / 4096×2160 / 4096×2304 @ 30-120 & 120-120 (batch=4)`，向 `0x800f0001` 追加 `[w, h, 120, 4]`；
  - **`libfeature.mcnr.so`（仅 4 字节）**：将 `0x232c` 由 `713bfd1f (cmp w8, #0xeff)` 改为 `14000004 (b 0x233c)` 绕过 4K SMVR `p1me.w == 576` 断言（保留 480fps 检查），并加入 `dcg.sh` `LIBRARIES`（OverlayFS 同步覆盖软链 `/vendor/lib64/libfeature.mcnr.so`）；
  - **`media_codecs_c2.xml`**：将 `c2.mtk.hevc.encoder` `blocks-per-second` 由 `80-3888000` 放宽至 **`80-4608000`**（覆盖 `4096×2304@120 = 4,423,680`）。
- **3. 实机 `mcpro24fps` 实录 `.mov` `moov/stsz/stts` 原子验证**：
  - **`3840×2160 @ 120fps` HEVC (`275 Mbps` 目标)**：`4.2044s` 录得 `503` 帧 → **`119.64 fps`**，**0 丢帧**（max 帧间隔 `8.376 ms`），真实平均码率 **`251.88 Mbps`**；
  - **`4096×2304 @ 120fps` 4K+ 满宽 HEVC (`275 Mbps` 目标)**：`4.1458s` 录得 `496` 帧 → **`119.64 fps`**（精确锁死传感器 `8.3755 ms` 硬件周期），**0 丢帧**（全片 496 帧间隔全为 `8.375–8.376 ms`，抖动 ≤ 1 µs），真实平均码率 **`272.41 Mbps`**，`C2MtkVenc` 与内核 `dmesg` 零报错！

---

### 3.13 KernelSU 单模块 v3.6（2026-12-05 凌晨：视频流按焦段自动切换 Sensor Mode 8 镜头零冗余 + ID 9 DCG16 自动曝光 AE 严格 ISO 50–200 双锁）

该版发布包为 [dcg16_50mp-v3.6.zip](../03_KSU模块与发布包/archive/dcg16_50mp-v3.6.zip)（`3,644,076 B`，SHA-256 `20f72fec20423230d0048c1368dc43ea4342654dcf1194596815a27182fbe629`，`version=v3.6-focal-video-dcgiso200`，`versionCode=36`），实机 `/data/adb/modules/dcg16_50mp/` 已热部署并完成 `dcg.sh off → on` 完整回环验证，`STATE=on`，全部 **18 项 `SHA256SUMS` 校验 `OK`**。完整跨机型逆向思维链见 [00 · 思维链 14](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md) 与 [09 · §5.12](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)。

- **1. RAW 与视频架构分层（17 路 RAW 零改动，视频按焦段整合为 8 颗干净镜头）**：
  - **MotionCam Pro（RAW16 / RAW14）**：继续保留全部 **17 路**独立虚拟 RAW ID（`0, 1, 2, 3, 9, 11..22`），原厂 `ID 0` RAW16（`4096×3072@30, 64/1023`）100% 零改动。
  - **`mcpro24fps` 视频流**：收敛为 **8 颗无冗余焦段镜头 `0|1|2|3|9|14|18|19`**（`17mm 0.6× UW`、`24mm 1× 主摄全能`、`24mm 1× DCG16 独立`、`34mm 1.4× ISZ`、`47mm 2× ISZ`、`50mm 2× 光学长焦`、`103mm 4× 长焦 ISZ`、`前置`）。
- **2. `libmtkcam_metastore.so`（洞 2 `0x199000`，`1284 B`）+ `libmtkcam_hal_core_featurepolicy.so`（洞 `0x10b840`，`512 B`）自动切模**：
  - `metastore` 仅为 `ID 0 / 3 / 1` 的视频格式（`34/35/54`）合并高规分辨率/高帧率/SMVR `0x00010023 / 0x800f0001`，不碰 `RAW_SENSOR (32)`；
  - `featurepolicy` 在 `0xdff40` 保留全部虚拟 ID 静态表，对 `ID 0/1/3` 施加 RAW16 / 拍照 / `>120fps` 慢动作三道硬护栏后，按 `(openId, videoW, videoH, pParsedSMVRBatchInfo)` 自动切模（实证绕过第三方 App `sessionParams` 为空或填 `30` 的限制）：`ID 0` 自动切换 `mode 17 (8K30)` / `mode 18 (Open-Gate 4:3 24..60fps)` / `mode 7 (4K/4K+ 24..120fps)` / `mode 3 (1080p120)`；`ID 3` 自动切换 `mode 6 (1080p60)` ↔ 原厂 `4K30`；`ID 1` 自动切换 `mode 10 (3.2K60)` ↔ 原厂 `4:3 30fps`。
- **3. `libcam.hal3a.v3.ae.v4l2.so`（洞 `0x9b270`，`212 B`）前后双锁严格限制 ID 9 DCG16 Auto AE + 手动 ISO 50–200**：
  - 暗室实测验证：仅改 `metastore` 与 `checkAEPline` 仍会让 Auto AE 越过 P-line 外推到 **`ISO 7577`** 引发满屏青绿噪点。
  - 在 `AeMgr::checkAEPline (0x55a88)` 钳位 `ae_pline_anchor_tbl`（`iso_ratio_max/min <= 4000`）基础上，在 `AeMgr::UpdateSensorISPParams (0x67348)` 入口加第二道硬锁：对 `m_i4SensorIdx==0 && m_eSensorMode==20` 遍历 10 项 `ae_algo_main_out_exp`（`+0x08`, 步长 `0x50`），强制钳位 **`afe_gain (+0x14) <= 4096 (4.0×)`、`isp_gain (+0x18) <= 4096 (1.0×)`、`iso (+0x20) <= 200`**，纳入 `dcg.sh` `LIBRARIES`。
- **4. 实机全量验收**：
  - `ID 9` DCG16 暗室 Auto AE（`A↓M`）稳锁 **`ISO 200, 1/30`**，青绿噪点彻底消失；
  - `ID 0` 单镜头自动切模实录 **`4096×2304 @ 120fps`**：`336 帧 / 2.81s = 119.42 fps`、**0 丢帧**、帧间隔 `8.398–8.399 ms`（1 µs 抖动）、**`275.5 Mbps`**；`4096×3072@60` 自动切 `mode 18 (sen_fps=80, 中位 16.658 ms)`；`7680×4320@30` 自动切 `mode 17`；`1920×1080@120` 自动切 `mode 3 (batch=4)`；
  - `ID 3` 自动 `1080p60 (sen_fps=60) ↔ 4K30 (sen_fps=30)`；`ID 1` 自动 `3264×1836@60 (sen_fps=60) ↔ 3264×2448@30 (sen_fps=30)`；
  - MotionCam Pro `ID 0` RAW16 回归：`sen_fps=30, sen_size=12582912, video=0` 零回归。

---

### 3.14 KernelSU 单模块 v3.7（2026-12-05 中午：ID 9 DCG16 视频流暗部彻底修复 + 模拟增益≤4× 转 ISP 线性增益接力 + 23 路全开与 vivo 原厂相机 100% 热共存）

当前归档安装包为 [dcg16_50mp-v3.7.zip](../03_KSU模块与发布包/archive/dcg16_50mp-v3.7.zip)（`4,416,766 B`，SHA-256 `dcf53a262b295745061d0b6c035139e7b4963a0654491f814355d02209f7cd4`，`version=v3.7-dcg-video-shadow-fix-stock-cam-compat`，`versionCode=37`），实机 `/data/adb/modules/dcg16_50mp/` 已热部署并完成 `dcg.sh off → on` 完整回环验证，`STATE=on`，全部 **20 项 `SHA256SUMS` 校验 `OK`**，`dumpsys media.camera` 全部 23 设备与 17 路 RAW 就位。完整跨机型逆向思维链见 [00 · 思维链 15 / 16](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md) 与 [09 · §5.13](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)。

- **1. 根治 `ID 9` DCG16 视频流暗部压黑与暗光增益受限（零 debug 属性）**：
  - `payload/libcam.halisp.imp.v4l2.so`（SHA-256 `a0f10bf8...`）：在 `m_sensor_idx == 0 && eSensorMode == 20` 条件下，保持 `OBC_OFFSET >> 4`（`-256 → -16`），并精准旁路按 RAW10 标定的 **`OBC_DBS`** 与 **`RNR_R1 / RNR_T1`**，彻底消除 14-bit 低码值暗部被误裁死黑；同时记录 `GgmMgr / TNC_TGGM` 在极陡暗部 Log 曲线下可能触发 `HOMG ≤ 3.5 stops` 斜率溢出（推荐使用 `Rec.709` 或 `mS-Log3`）。
  - `payload/libcam.hal3a.v3.ae.v4l2.so`（SHA-256 `dd788912...`）：升级为**模拟增益封顶 + ISP 线性增益接力**——强制 IMX989 `afe_gain <= 4096 (4.0×)`，并将超出倍率无损乘入线性 `isp_gain`（最高 `131072 = 32×`，Auto AE 平滑覆盖 `ISO 50 – 6000+`），兼顾暗光可用亮度与零青绿彩噪。
- **2. 根治 23 路全开下 vivo 原厂相机（`com.android.camera`）闪退，实现零改动 APK 全功能热共存**：
  - `payload/libcameracustom.so`（SHA-256 `c2bc3fea...`）：将 `ID 9 (objs[5])` 由 `"tricam"` 改名为 **`"rawdcg"`**，完全恢复 `Camera 10 (SAT)` 原厂静态元数据（`zoomRatioRange=[0.6, 40.0]`、`multiCamZoomSteps=[0.6, 1.0, 2.0]`）。
  - `payload/libcam.halisp.v4l2.so`（SHA-256 `8d2b1a10...`，新增入 `dcg.sh` `LIBRARIES`）：在 `IHalISPAdapter::createInstance` 对 `sensor_idx >= 20` 做物理索引重映射（`20→3, 21→1, 22+→0`），根治 MTK ISP7s `SENSOR_IDX_MAX = 20` 死锁。
  - `payload/libmtkcam_metastore.so`（SHA-256 `224787e3...`，基于 `v3.6` 增补）：挂钩 `0x134360 → 0x199520`，为 `ID 9, 11..22` 写入 `com.vivo.chi.override.CameraType = "RawDummy\0"`，令原厂 `VivoCamera.apk` 自动跳过自定义虚拟镜头。
  - `payload/libvcf_platform.so`（SHA-256 `a8b5b5f9...`，新增入 `motioncam.sh` bind mount `/vendor/lib64/libvcf_platform.so`）：扩 `RX PT_LOAD` 至 `0x1a02f0`，植入 6 处钩子：① `getPhysicalIdByCameraType (0x7dba0)` 跳过 `9, 11..22`；② `HwDeviceManager::init (0xa0728)` 将 `9, 11..22` 路由至 `Cat 3`；③ `isPublicDevice (0x7d380)` 对 `9, 11..22` 返回 `true` 保障第三方 App 可见；④⑤⑥ **`SetTorchModeInternal (0x9c0c0)`、`turnOnTorchWithStrengthLevel (0x9ccfc)` 及 virtual thunk (`0x9cdc8`)** 为 `m_torchStatus[15]` 写入加 `cmp camId, #15; b.hs skip` 边界守卫——彻底根治 `camId=15/16/18` 越界踩坏 `m_zoomTag (+0x7c)`、`m_dropCallbacks (+0x80)` 与 `IPlatformOperation::getInstance()` `__cxa_guard (+0x88 = 0x1ade20)` 导致的二次构造与 `appRatio=0 / metadata.cpp:469 (type=0x5)` 崩溃。
- **3. 实机全链路验收**：
  - **vivo 原相机（`STATE=on` 23 路全开）**：`1×` 拍照（190 帧）、`0.6×` 超广角（1904 帧）、`2×` 长焦（2015 帧）、`1×` 录像（118 帧）、前置（`Device 1`, 123 帧）全通零崩溃，且可与 MotionCam Pro / `mcpro24fps` 无缝互切；
  - **`mcpro24fps`**：`ID 9` DCG16（`Device 9`, 134 帧, `4096×3072@30`, `ISO 109`）暗部层次完整平滑、`ID 0` 正常出流（154 帧）；
  - **MotionCam Pro**：全部 17 路 RAW（`0..3, 9, 11..22`）完整枚举，`Device 18 (4.3× ISZ RAW)` 实测 `504` 帧 `30.01 fps` Direct Preview 零回归；
  - **`dcg.sh off → on`**：`off` 干净归零回退 `11` 路原厂，`on` 秒切 `23` 路，20/20 `SHA256SUMS OK`。

---

### 3.15 KernelSU 单模块 v3.8（2026-12-05 傍晚：ID 9 DCG16 零属性 16-bit LBIT 双模压扩 + `LSC_R1/R1W/T1` 旁路根治高快门/强拉 Log 曲线紫绿同心环 + 全局 Log 硬件 HLR 解锁 + 根治 MTK 原厂 `TNC_TGGM_END_VAR` 高光闪烁竞态）

归档安装包为 [dcg16_50mp-v3.8.zip](../03_KSU模块与发布包/archive/dcg16_50mp-v3.8.zip)（`4,418,791 B`，SHA-256 `15cd34b4067ea5c4f79be8f73cd4f6605d522eec489f4964472407f90d70459e`，`version=v3.8-dcg16-16bit-isp-lscoff-hlr-tggm-fix`，`versionCode=38`）。完整跨机型思维链见 [00 · 思维链 17 / 18](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md) 与 [09 · §5.14](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)。

- **1. 根治 `ID 9` DCG16 视频流暗部偏蓝、色带与高快门/强拉 `S-Log3` 曲线紫绿同心环（零 debug 属性 16-bit LBIT + 双模压扩 + `LSC` 旁路）**：
  - **`payload/libccd.so`**（SHA-256 `fc0de509...`）：在 `0x35d58 → cave 0x811b0` 放行 `op_bit = 14 / 16` 进入 P1 LBIT 配置链路，自动开启 16-bit ISP7s 管线。
  - **`payload/libcam.halisp.imp.v4l2.so`**（SHA-256 `fe243e64...`，扩展 RX `PT_LOAD[2]` 至 `0x319ff0` 及 RW `.bss` `PT_LOAD[4]` 16 B 专用槽位 `0x33b7d0`）：
    - **`cave_opbit (0x3194c0)` & `cave_dgn (0x319540)`**：仅对 `ID 9`（`sensor_idx==0 && mode==20`）自动置 `op_bit_r1 = 16` 并锁死 `DGN_GAIN = 4096 (1.0×)`，无任何属性依赖。
    - **`cave_obc_rnr (0x319340)`**：16-bit LBIT 下精确写入 `OBC = -256 (0x3fff00)`、清零分数偏移 `[x8+0x10..0x14]` 与 `m_is_dynamic_obc`、同步浮点均值 `-256.0f` 并保留 `OBC_DBS / RNR_R1/T1` 旁路，彻底消除暗部偏蓝/偏青。
    - **`cave_lsc_r1 / cave_lsc_t1 (0x319e10)`**：实机 `1/7680s` 扫描线对比（`ring_0_base_12b` vs `ring_1_lscOFF_12b`）与 16-bit `k=8.0` 复测均证实：只要 `LSC` 开启，其径向增益网仍会在外圈保留 `R-G=+1.9, B-G=+1.8` 紫色边缘与内圈 `-0.8` 绿色环，一旦在 `mS-Log3` 下拉高曲线即显现“紫圈”。在 `HwBlockLSC<cam_lsc_r1/cam_lsc_r1w/img_lsc_t1>::decision`（`0x14220c / 0x144c5c / 0x147664`）仅对 `ID 9`（`m_sensor_idx==0 && mode==20`）置 `disable=1`，硬件层面彻底旁路镜头阴影矫正，其他镜头保持原厂 `LSC` 开启。
    - **`AAO pregain1 >> 4`（`cave_ltm 0x319580`）**：精准定位 `mtk_cam_uapi_awb_param::pregain1` 位于 `meta_cfg + 0x414c..0x4154`（`pregain2` 在 `+0x423c` 保持 `512` 串联不动），仅右移 `pregain1 >> 4`（带 `>=256` 幂等守卫），实现 `Rec.709`（`ISO 56 vs 57`, `0.02 EV`）与 `mS-Log3`（`ISO 57 vs 59`, `0.05 EV`）精确自动曝光与中性白平衡。
    - **P2 → P1 双模 Möbius 压扩（`cave_tnc_tm 0x319d90` + `cave_ltm_dec 0x319500` + `cave_ltm 0x319580` + `cave_ggm 0x319780`）**：由 `HwBlockTNC::getNvram (0x20af14)` 将 `ID 9` 的实时 `tone_map_mode` 写入 `.bss` 槽位 `0x33b7d0`，驱动 P1 `LTM_R1` 与 `GGM_R1/R2/R3` 同步切换压扩曲线 `C(t) = kt / (1 + (k-1)t)` 及逆映射 `C⁻¹(y)`——**`Rec.709` 自动使用 `k = 2.0`**（零饱和度偏移），**Log (`CONTRAST_CURVE`) 自动使用 `k = 8.0`**（暗部额外 `+3.0 bit` 精度）。
- **2. 全局解锁 Log 模式硬件 RGB 高光恢复（`HLR_R1 / HLR_R1W / HLR_T1`）+ `ID 9` 饱和天花板标定**：
  - 解除 `HwBlockHLR<cam_hlr_r1/r1w/img_hlr_t1>::decision`（`0x134424 / 0x1363e4 / 0x138354`）在 `TONEMAP_MODE_CONTRAST_CURVE` 下强制关闭 `HLR` 的限制（惠及全部镜头）；并在 `cave_ltm` 对 `ID 9` 乘以 `HLR_LINK * 272 / 256` 对齐 `15408/16383 = 94.05%` 实测满阱上限。
- **3. 根治联发科 MT6985 原厂 `GgmMgr / TNC_TGGM_END_VAR` 高光闪烁竞态（全局修复所有镜头，零截断真高光）**：
  - **真凶实证**：即使退回纯 `v3.7`，`ID 9`（`std=6.00`, `max_f2f=13.05`）与 `ID 0`（`std=3.89`, `max_f2f=8.37`）在 `mS-Log3` 下均逐帧在 `215 (857/1023)` 与 `255 (1018/1023)` 间二值暴跳。日志捕获到 `0x20b18c` 从共享 `GgmMgr->m_ggm_end_var` 读到的终值同毫秒内于 `858` 与 `1018` 间跳变，而 `TGGM_LUT[255]` 恒为 `857 (0x359)`（由 `mcpro24fps` `preset_toplimit = 210` 下发）；`1018` 只把 `[4064..4095]` 饱和末段虚假拉伸 `+40` 码值染白+绿晕。
  - **修复**：新增 18 指令 **`cave_tggm_fix (0x319dc0)`**（挂钩 `0x20b18c`），在 `tone_map_mode == 1` 时原子取 `max(LUT[255].R, G, B)` 写 `TNC_TGGM_END_VAR`，彻底消除假闪烁，同时不截断任何 `<4064` 真实高光且随用户 `toplimit`（若设为 `255` 则 `LUT[255]=1020`）自适应。
- **4. 实机全链路零属性验收**：
  - **`ID 9 mS-Log3` 实录 `.mov`（`8c0db44f` & `fe243e64` 热装验收）**：高光区域 **`std = [0.039, 0.045, 0.029]`、`max_f2f = 0.129`**，虚假 `[251..255]` 过曝尖峰像素从 `6,331 ↔ 0` 降为 **`0`**；`Device 9` 62 帧稳定出流；
  - **`ID 0 mS-Log3` 实录 `.mov`**：高光 **`std = [0.014, 0.035, 0.050]`、`max_f2f = 0.108`**；
  - **三端热共存**：vivo 原相机（`Device 10`, `53` 帧）、MotionCam Pro（23 设备 / 17 RAW IDs，`Device 18` `66` 帧）、`mcpro24fps`（`Device 9` `62` 帧）全通零崩溃；`dcg.sh off (11 设备) → on (23 设备)` 100% 可逆，20/20 `SHA256SUMS OK`。

---

### 3.16 KernelSU 单模块 v3.9（2026-12-06 定版：全局根治 MTK `GgmMgr` 陡峭 Log 黑屏 + 原相机 `4K 60fps` 路由劫持崩溃 + `mcpro24fps 4096×2304@120` 自动预览拦截 + 全栈加固）

该版发布包为 [dcg16_50mp-v3.9.zip](../03_KSU模块与发布包/dcg16_50mp-v3.9.zip)（`4,428,712 B`，SHA-256 `48f4caf5f4b35799ad57ef86e73e5133c9f1e9465a3bd54b5a2c4a68d0f295e9`，`version=v3.9-dcg16-16bit-isp-lscoff-hlr-tggm-tmfix`，`versionCode=39`），已通过 **`gpt-6.2-astra` 跨模型只读对抗审计（`POST_AUDIT_STATUS: APPROVED`）**、离线全量 `--self-test` 及真机 `10AD1B16F30010T` 热部署与 **`dcg.sh off (11 相机 / 3 normal) → on (23 相机 / 16 normal)`** 完整回环验收，`20/20 SHA256SUMS OK`，`OG4:3(m18 80fps fl=3756) + 4K+OC(m7 120fps fl=2864)`。完整跨机型思维链见 [00 · 思维链 19 / 20 / 21 / 22](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md)。

- **1. 根治 `GgmMgr::array_to_GMA` 斜率拒绝引发的 `mS-Log3 3800%` 及切换镜头后黑屏**：
  - 反编译 `mcpro24fps` DEX（`Lc6/n7;.C7 / o2`）与原厂 `/vendor/lib64/mt6985/libcam.isptuning.v4l2.so` 证实：`array_to_GMA (0x279f0)` 硬编码 `MAX_SLOPE_TABLE[4] = {32, 16, 8, 2}`，首段斜率 `>= 32` 时（`mS-Log3 3800%` 达 `37.73`）返回 `false`，而 `setTonemapCurve_Red/Green/Blue (0x2753c)` 不检返回值直接刷入全 `0` 缓冲 `this + 0x440c`，导致切换镜头重建后永久黑屏。
  - **`payload/libcam.halisp.imp.v4l2.so`**（SHA-256 `54c4331704b47ed0c90f4730a2e07d443d21deecb5cd957348f7d00b2fffc3b9`，cave `0x319340..0x319fc4`）在 `0x2d8bb0 / 0x2d8bd4 / 0x2d8bf8` 挂入 `TM_RED/GREEN/BLUE` + `cave_tm_san`，常规曲线 0% 修改，`mS-Log3 3800%` 保留黑位与 `x>=0.0215` 97.85% 曲线段比特一致。
- **2. 根治 vivo 原厂相机 `4K 60fps` 切模瞬间 `SIGABRT` 闪退（单 `.so` A/B 隔离定位）**：
  - 原厂相机选 `4K 60fps` 时退出 SAT `ID 10` 并开启物理 `ID 0 (3840×2160@60)`，恰好命中 `v3.6..v3.8` `featurepolicy` `0x10b9c4..0x10b9d8` 宽泛条件 `w23 >= 3840 && w24 <= 2304`，被误切进 `mode 7 (4096×2304@120)` 触发 `camerahalserver` `SIGABRT`。
  - **`payload/libmtkcam_hal_core_featurepolicy.so`**（SHA-256 `23b874c4b5dd291c325148ef8141685e3db3af751c42542985ff797b8da8cea0`）在 `0x10b9d4 → 0x10ba40..0x10ba5c` 写入 7 指令守卫并**显式扩展 ELF RX `PT_LOAD` (`0xd0/0xd8`) 由 `0xcda40 → 0xcda5c`（排他末尾 `0x3e000 + 0xcda5c = 0x10ba5c < 0x10c000`）**：先判 `cbnz w25, mode7`（保住 `mcpro24fps` `3840×2160` 空 `sessionParams` 的 SMVR 120fps），再将非 SMVR `w23 == 3840 && w26 <= 60` 放回原厂 `w0`（恢复 `scen: 6` `4K60`）。
- **3. 根治 `mcpro24fps` 默认自动预览下 `4096×2304@120fps` 报「传感器不可用」**：
  - `logcat` 捕获 `HAL SMVR/0` 已接纳 `4096×2304 + 2240×1260`，而 Android Framework `SurfaceUtils.checkConstrainedHighSpeedSurfaces` 因 `size_on_preview=0 (Auto)` 在本机上选出的 `2240×1260 (16:9)` 预览不在 `0x00010023` 列表中拒绝建会话。
  - **`payload/libmtkcam_metastore.so`**（SHA-256 `0e8b8ccb42f5d16234e950c289410cba5adda352e862fea061b00ec3c001083f`）在 `0x1995b0` 写入含 `(2240, 1260)` 的新表并**仅**重指 `0x1993c0`（`0x00010023`），保持 `0x19944c`（`0x800f0001` SMVR 主表）继续指回 `0x1994f0` 不变；同时确认 `0x199274` 已将 `<=4096×2304` 的 `0xd000b` 帧时长压至 `8333333 ns`。
- **4. 全栈 LKM / KSU 控制脚本 / Windows 原子打包器加固**：
  - **`payload/x90_dcg_helper1.ko`**（独立编译并验签 `41,376 B`，SHA-256 `ebb0fd4d0181f2e2bd9df9b3a385053414bef85610298be18de116efd846d571`，锁定默认宏 `OG_FPS=80`、`OC4K_FPS=120` 与 LLD 18 + Clang Cross-DSO CFI 构建绑定）：强制先注册后 `dmb ish` 发布、严格按 **`unregister_probes() → wait_rcu() → restore_tables() → restore_adaptors()`** 反序卸载、`copy_from_kernel_nofault()`（配 `no_sanitize("cfi")`）、4 槽自旋锁 `adaptor_snap`、`__atomic_compare_exchange_n` 原子恢复与 `TRY/ENUM` 零副作用；
  - **KSU 脚本**：`camera_dump` 直接将 `dumpsys` 写入私有文件并与 `Device Mappings` 校平（避免将大输出传给外置 `/system/bin/printf` 触发 `E2BIG`），匿名管道 `run_timed_cmd` 对生产者设 `timeout -k 2`、读端 `/system/bin/cat` 设 `timeout -s KILL`（解决 `device:s0` Binder FD 拒绝与 `SIG_IGN` 隐患），`camera_service_unlisted` 查 `/system/bin/service list` 交叉验证关停及 Android 16 `normal=16 / all=23` 拆分；
  - **打包器 `rebuild_v39_tmfix.py`**：新增四库 `BASELINE_LIBRARIES` 截断/篡改守卫、历史版本恢复的 `validate_journal` `os.path.lexists()` 悬空链接与 `verify_generation` 检查、4 库确定性修补与 13 路分支 + 元数据表 `--self-test` 全量自检。
- **5. 实机端到端全链路验收**：
  - **vivo 原相机 `4K 60fps`**：切入不崩溃，`dmesg` 稳锁 `scen: 6 (600/600 fps, fl: 6032)`，实录 `3840×2160` `avc1` `.mp4`（`23,620,004 B`, `121 帧 / 2.016s = 60.02 fps`），`HAL_PID=32189` 全程未重启；
  - **`mcpro24fps` `4096×2304@120` + `size_on_preview=0 (Auto)`**：UI 直接显示 `120fps, 4096x2304, 150Mbps;`，`dmesg` 锁 `scen: 7 (1200/1198 fps, fl: 2876)`，实录 `V261206-023544-120fps-auto_exp-tmc_mslog3_0.mov`（`815,013,591 B`, `4096×2304` `hvc1`, **`2605 帧 / 21.818s`、平均吞吐 `119.40 fps`**）；`mS-Log3 3800%` 切换镜头 `curveRed` 合法非零、零黑屏；
  - **MotionCam Pro**：冷启即入 `ID 9 (scen=20 dt=0x2d pdaf_dt=0x32)`，17 路 RAW 与 `ID 16` `4K+120fps` 稳定出流。

---

### 3.17 全四摄两级超频、C-PHY/D-PHY 带宽试验与长焦自造 8K 30fps 实机专项（2026-12-07，独立可逆实验模块，零改动 `v3.9` 生产包）

为系统验证全机 4 颗物理传感器的纯 VTS、`IVT` VCO、MIPI 带宽（C-PHY / D-PHY）及自造硬件裁剪窗口工作点与失败配置，在 `dcg16_50mp-v3.9` 生产载荷零改动的前提下，基于独立可逆实验模块 [x90_multi_oc_exp.c](../04_内核驱动源码/oc_work/x90_multi_oc_exp.c) 与原生 NDK API 35 基准工具 [cam2_oc_bench.cpp](../04_内核驱动源码/oc_work/cam2_oc_bench.cpp) 完成 7 大波次试验（含 Wave 7A–7F DCG16 专项；四摄均进行了 VTS、IVT 和 OP 试验，记录了各模式已测工作点及失败配置；口径：`HW_FPS`=已交付主图时间戳平均帧率，`1000/DT_P50`=中位节拍，“标记跳帧”=`DROPS_GT150PCT` 即超过实测中位间隔 `1.5×` 次数，无硬件 CSI SOF 直接丢帧计数；完整思维链见 [00 · 思维链 23 & 24](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md)、[06 · §6.2](../01_通用移植教程/06_高速视频与曝光时序.md) 与 [09 · §5.17](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)）：

- **1. IMX989 主摄（50MP, C-PHY 3-trio，LKM 按 `26 MHz` 计算基准，原厂 `static_ctx` 声明 `24 MHz`）**：
  - **单变量测试（`mode 0 @ 30fps`）**：`IVT=330 (4290M)` 与 **`IVT=331`（计算 `4303M`，描述符钳位 `4290M`）均 `0` 标记跳帧通过（`29.994 fps`, `PASS`）**，**`IVT=332 / 333 / 334` 均未完成压测**；**C-PHY 3-trio `OP` 干净通过至 `OP=530`（计算链路速率 `4.593 Gsps/trio = 3,149.7 Mpix/s`, +45.2% 超原厂最高 `m19`, `0` 标记跳帧, `PASS`）**，且 **`OP=520`（计算 `4.507 Gsps/trio = 3,090.3 Mpix/s`）在 `8K 44fps` 重载下亦 `0` 标记跳帧通过**；而 **`OP=540`（计算 `4.680 Gsps/trio`）** 虽 `0` 标记跳帧且自动判定 `PASS`，但出现显著 Bayer 像素统计异常（`bayer_01/11 ≈ 175`, `edge_energy_h=33691.68`）。
  - **8K `7680×4320` RAW+YUV（`ID 15`, `mode 17`, 原厂 `30 fps`）**：纯 VTS 达 `33.999 fps (0 标记跳帧)` 与 `36fps` 档（均速 `34.231 fps`, 1 标记跳帧）；上 `IVT=330 + C-PHY OP=425/460/520 + -RestartHal` 达 **`40.000 fps`（`0` 标记跳帧）** 与 **`43.993 fps`（`0` 标记跳帧, `DT=22.730–22.731 ms`, `PASS`）**，`45fps` 失败。
  - **Open-Gate 4:3 `4096×3072`（`ID 0`, `mode 0`；`v3.9 ID 22` 另复用原厂 `4096×2304 m18` 改 OG `80 fps`）**：上 `IVT=330 + OP=425 + -RestartHal` 达 **`90 fps` 档（`DT=11.108–22.218 ms`, 中位 `90.02 fps`, 均速 `88.517 fps`, 1 标记跳帧）** 与 **`96 fps` 档（`DT=10.422–20.845 ms`, 中位 `95.94 fps`, 均速 `89.854 fps`, 4 标记跳帧, `PASS`）**；**`100 fps` 明确 `TIMEOUT`（`0` 帧）**。
  - **50MP `8192×6144` 硬件重排 RAW+YUV（`ID 11`, `mode 9`, 原厂标称 `15 fps`）**：零 VCO 提频改为 **`0x0303: 4→2`（`4095M`）+ `OP=460` + `-RestartHal`** 至 **`29.991 fps` 中位（均速 `26.659 fps`, 2 标记跳帧, `1280×960` YUV 预览边缘 `78.3/82.4`、主 RAW 中间帧 `1.019/5.596`, `PASS`）**（`24fps` 档中位 `23.996 fps`；`0x0303=3` 为一次未成功配置）。
  - **DCG16 14-bit 片门全开 4:3 `4096×3072`（`ID 9`, `mode 20`, 原厂 `30 fps`, `LLP=42,400`, `FLL=3,220`）——重大突破！**：纯 VTS 测得 **`FLL=3,136`（`H+64`, 中位 `30.80 fps` / 均速 `30.027 fps`, 1 标记跳帧）通过 / `3,120 (H+48)` 未完成汇总**；行长 **`LLP=41,600` 通过**（`40,800` 抽样全零、`40,000` 仅 `0.6226%` 非零均 `BLANK_OR_FLAT`，`36,000` 虽 `98.6572%` 非零但 `FAIL`）；`0x0303=2` 下 `IVT` 冲至 **`511 (6,643 MHz, +62.2%)`**（超范围 `540/580/615/660` 最小间隔均为 `19.638 ms`，其中 `615` 中位 `19.639 ms` / 均速 `36.137 fps` / 18 跳帧，时序平台与有效 `IVT` 上限 `511` 一致；前置分频 `0x0305=3` 证 `383 / 6,639M` 通过、`420 / 7,280M` 未完成；`0x0303=1` 在 `4,368M` 即现像素异常），Wave 7E `-RestartHal` 60 帧实测（中/末帧 `16,384` 抽样 `PASS`）达 **`50.922 fps` 中位 / `49.251 fps` 均速（2 标记跳帧, `IVT=511, LLP=41,600, FLL=3,136, OP=425`）**，原厂 `LLP/OP` 加 `IVT=511 + FLL=3,136` 亦达 **`49.960 fps` 中位 / `49.127 fps` 均速（1 标记跳帧）**！Wave 7D 6 帧全分辨率 25 MB `.raw`（基线 & `460/500/540/580/615`，每帧 `12,582,912` 像素）全像素验真 **`zeros=0, min=48–56`, 5 帧峰值达 `15408 DN`（`oc615` 峰值 `8128 DN`）, 暗部 `64<=DN<=200` 保持 `92.053%–94.050%` 非 16 倍数 + 高光 `>1200` 保持 `99.6%–100.0%` 16 倍数**，Wave 7E 卸载后 40 帧实测 `ID 9` 回归 **中位 `29.994 fps` / 均速 `29.244 fps`（1 标记跳帧, `PASS`）**；**14-bit (`DT=0x2d`) C-PHY `OP` 测得 `520` 纯净 / `530` 花屏（`edge_h=1.82M`）/ `540` `TIMEOUT`**。
  - **2× ISZ（`ID 14`, `mode 12`）**：`IVT=330 + OP=460 + -RestartHal` 达 **`59.999 fps` 中位（均速 `56.539 fps`, `PASS`）**；**5.7K 1.4× ISZ（`ID 19`, `mode 11`）**：拉回 `IVT=315/330 + OP=329/365 div1` 达 **`50fps` 档中位 `49.985 fps`（均速 `39.505 fps`）** 与 **`55fps` 档最快单帧 `54.969 fps`（中位 `27.484 fps` / 均速 `26.667 fps`, `PASS`）**。
- **2. IMX758 长焦（50MP, D-PHY 4-lane）—— 双向消融破 `m9` 瓶颈实现 50MP 19/20fps 与自造 8K 30fps**：
  - **单变量点与消融结论**：`m12 @ 45fps`（配置 `OP=288/div1+FAST_DPHY`）测得 **`IVT=510 (1326 MHz, +56.9%)` 通过 / `525` 未完成压测汇总**，**`D-PHY OP=360/div1`（计算 `3120 Mbps/lane`）通过 / `385` 未完成**；裸切 C-PHY 3-trio 尝试（`0x0111=0x03, 0x0114=0x02, adaptor_ctx +0x1bdc=2 / +0x1b4c=2`）未成功；`m12 LLP=7800/8400` 虽 `0` 标记跳帧但输出全零黑帧（`BLANK_OR_FLAT`, `FAIL`），`6600` 无帧；实验模块对 `m9/m12/m13` 设软件底线 `VBLANK>=136`（原厂 `m9` 为 `H+133`）；**`m9 @ 19fps/IVT=407` 消融对照**：省略 `0x3093/0x3479`（`W6_03`）或关闭 `FAST_DPHY` 且 `OP` 降至 `288`（`W6_04`）均未完成压测汇总，两者联合配置（`W5B_14`）即击穿早期 `1001M` 瓶颈。
  - **50MP `8192×6144`（`ID 12`）**：**`19.001 fps`（`0` 标记跳帧, `DT=52.629–52.630 ms`, `IVT=407/1058.2M, OP=320/div1`）** & **`20.003 fps` 中位（`DT=49.992 ms`, 均速 `19.203 fps`, 1 标记跳帧, `IVT=428/1112.8M, OP=345/div1`, `PASS`）**，`21/23fps` 失败，`30fps` 载荷 `3775 Mbps/lane` 超出最高实证值 `3120 Mbps/lane`。
  - **自造硬件裁剪 `8K YUV` `7680×4320`（`ID 12`）**：`24.004 fps`（均速 `21.095 fps`, 4 标记跳帧）→ 破墙后达 **`30.002 fps` 中位（`DT_MIN=33.330 ms, DT_P50=33.331 ms`, 均速 `19.774 fps`, 13 标记跳帧, `IVT=465/1209M, OP=345/div1`, `PASS`）**；**`32fps` 明确超时且 `0` 有效帧**。
  - **4× ISZ（`ID 18`）**：**`45 fps`（`0` 标记跳帧, +50%）**（`IVT=490`: `45.004fps`; `IVT=510`: `45.006fps`）& `46.93fps` 中位（均速 `43.39fps`）；**4K（`ID 2`, `m5`）**：纯 VTS 中位 `48.02 / 49.74 fps`（均速 `35.86 / 40.76 fps`）。
- **3. IMX663 超广角（12MP, D-PHY 4-lane）**：纯 VTS **`1080p 90.009 fps`（`0` 标记跳帧）& `120fps`（Wave 4 复测 `119.908 fps`, `0` 标记跳帧）**、**`4K 40.004 fps`（`0` 标记跳帧）**；强选 `m5` 固定 `30fps` 单变量测得 **`IVT=284、295、320、360、400、450、500 (1300 MHz, +81.2%)` 7 个离散点均 `0` 标记跳帧通过**并另以 `IVT=340` 解锁 **`4K 48fps`（中位 `48.001 fps` / 均速 `47.041 fps`, 1 标记跳帧, `PASS`；`55/60fps` 未完成压测汇总）**；`m6 @ 60fps` 单变量 **`OP=160`（计算 `416M`, +11.9%）`0` 标记跳帧通过**、`180/250` 未完成。
- **4. S5KGD2 前置（32MP, Samsung 16-bit I²C）**：纯 VTS **`3.2K 80.110 / 90.185 fps`**（Wave 1 `0` 标记跳帧；Wave 4 复测 `88.682 fps`, 1 标记跳帧；Wave 6 `94fps` 钳位在 `11.088 ms / 90.19 fps`；**注：含原厂基线在内 RAW 检查报 `NOISE_OR_PATTERN`，仅作时序结论**）；`m9` 单变量 **`0x0310 OP` 稳过 `266 (0 标记跳帧)` / `295` 至 `325 (计算 845M = 2112.5 Mbps/lane, +39.5%, 均速 14.274 fps, 1 标记跳帧, PASS)`，`OP=360/400` 失败**；修复三星分支 `g_new_pclk_hw` 一致性后复测 **`0x0306 IVT (161→165)` 仍失败**。

---

<a name="v40-release"></a>

### 3.18 KernelSU 单模块 v4.0（全四摄 RAW + 视频传感器超频量产集成）

**当前发布 `dcg16_50mp v4.0`（`versionCode=400`）**。已通过 Astra 审计。实机验收仅载入量产 `x90_dcg_helper_v4`，实验 LKM 载入数为 0。构建暂存目录为 `dcg16_50mp_v4/`，`v3.9` 发布物保持原样。

| 发布物 | 大小或改动区间 | SHA-256 |
|---|---|---|
| [dcg16_50mp-v4.0.zip](../03_KSU模块与发布包/dcg16_50mp-v4.0.zip) | `4,435,398 B` | `8ee2a9f3b85f3f55e02e06866e4ef56956041d8a998dd027cc8418d23160eb1f` |
| [x90_dcg_helper_v4.ko](../04_内核驱动源码/x90_dcg_helper_v4.ko)（[源码](../04_内核驱动源码/x90_dcg_helper_v4.c)，内部模块名 `x90_dcg_helper_v4`，包内路径 `payload/x90_dcg_helper1.ko`） | `49,032 B` | `c53358eb060c31a394870d66e84efbbc151a2ece3a437f0daae2204d276b2de9` |
| `libmtkcam_metastore.so` | `0x1995d0..0x199c30`，`1,632 B` | `5bdea3809bfee7053cba4b025ab0918eb953aba8148f6272c092dc4dafb44961` |
| `libmtkcam_hal_core_featurepolicy.so` | `0x10ba5c..0x10bb34`，`216 B` | `87948b6999d18b286101a6e59bd1df29a990f786cb1914844bb564f1ae1b1c86` |

构建器 [rebuild_v40_oc.py](../03_KSU模块与发布包/rebuild_v40_oc.py) 的发布验收 `--self-test` 为 **`7/7 PASS`**。注册相机数保持 `23`。成对描述符缩放、长焦硬件裁剪、HAL 最小帧时长及缓存恢复的跨机型推导见 [06 · 量产集成](../01_通用移植教程/06_高速视频与曝光时序.md#v40-production-integration)。

#### 全 14 模式实机验收（RAW + 视频）

`HW_FPS` 为已交付主图的时间戳平均帧率，`DT_P50` 为帧间隔中位数。丢帧计数按各项记录填写。

| 传感器 / 模式 | Camera ID / 输出 | 尺寸 | v4.0 实机结果 |
|---|---|---|---|
| IMX989 `m20` | `ID 9` DCG16 14-bit Open Gate，RAW+YUV / Video YUV | `4096×3072` | 50 fps 档 `DT_P50=20.016 ms`（`49.96 fps`），两路 `PASS`；30 fps 档 `HW_FPS=30.0143`，0 丢帧，`PASS`；24 fps 档 `HW_FPS=24.0004`，0 丢帧，`PASS` |
| IMX989 `m18` | `ID 22` RAW / `ID 0` Video Open Gate 4:3 | `4096×3072` | `HW_FPS=90.0175`，两路 0 丢帧，均 `PASS` |
| IMX989 `m7` | `ID 0` Video 4K+ | `4096×2304` | `DT_P50=8.340 ms`（`119.90 fps`），`PASS` |
| IMX989 `m17` | `ID 15` RAW / `ID 0` Video 8K | `7680×4320` | `ID 0`：`HW_FPS=43.9933`，0 丢帧，`PASS`；`ID 15`：`DT_P50=22.731 ms`（`43.99 fps`），`PASS` |
| IMX989 `m9` | `ID 11` 50MP RAW | `8192×6144` | `DT_P50=33.343 ms`（`29.99 fps`），`PASS` |
| IMX989 `m12` | `ID 14` 2× ISZ RAW | `4096×3072` | `DT_P50=16.667 ms`（`60.00 fps`），`PASS` |
| IMX989 `m11` | `ID 19` 5.7K 1.4× ISZ RAW | `5760×3240` | `DT_P50=20.006 ms`（`49.99 fps`），`PASS` |
| IMX758 `m9` | `ID 12` 长焦 50MP RAW | `8192×6144` | `DT_P50=52.630 ms`（`19.00 fps`），`PASS` |
| IMX758 `m13` | `ID 2` 长焦 8K Video，新硬件裁剪模式 | `7680×4320` | `HW_FPS=24.0042`，`DT=41.659–41.660 ms`，0 丢帧，`PASS` |
| IMX758 `m12` | `ID 18` 长焦 4× ISZ RAW | `4096×3072` | `HW_FPS=45.0036`，0 丢帧，`PASS` |
| IMX758 `m5` | `ID 2` 长焦 4K48 Video | `3840×2160` | 48 fps 档 `HW_FPS=48.0171`；4K30 守卫 `HW_FPS=30.0096`。两档均 0 丢帧，`PASS` |
| IMX663 `m6` | `ID 20` RAW / `ID 3` Video 超广角 1080p | `1920×1080` | `HW_FPS=119.9080 / 119.9077`（按 ID 顺序），两路 0 丢帧，均 `PASS` |
| IMX663 `m5` | `ID 3` 超广角 4K48 Video | `3840×2160` | 48 fps 档 `HW_FPS=48.0011`；4K30 守卫 `HW_FPS=30.0050`。两档均 0 丢帧，`PASS` |
| S5KGD2 `m10` | `ID 21` RAW / `ID 1` Video 前置 3.2K | `3264×1836` | `HW_FPS=90.1846`，两路 0 丢帧。`ID 1` `PASS`；`ID 21` 为全黑房间采集，`mean=64.15` |

**原厂回归**（`VivoCamera 13.0.51.35`）：热启动 `680 ms`，0 崩溃、0 错误；`ID 0` 4K60 守卫 0 丢帧、`PASS`；`dcg.sh off → on` 回环中卸载干净，`off` 后 `DRIVERS=none`。

---

## 4. 项目完成状态与硬件边界总览

详细问题闭环记录见 [问题日志_ISSUES.md](问题日志_ISSUES.md)。

`v4.0` 的量产工作点和原厂回归结果见 [§3.18](#v40-release)。以下汇总历代版本与独立实验的实证记录。

1. （**已全量闭环**）**主摄 DCG16（ID 9）RAW14 + 16-bit LBIT 视频流全功能 & 全局 Log 高光零闪烁 / 陡峭 Log 防黑屏**：`v3.9` 在 `v3.8` 基础上进一步根治 MTK 原厂 `GgmMgr::array_to_GMA` 斜率拒绝黑屏，实现全镜头在 `Rec.709 / mS-Log3`（含拉满 `3800%` 曲线及反复切换镜头）下均无黑屏、无暗部偏蓝、无高快门/强拉曲线紫绿环、无高光闪烁。
2. （**已全量闭环**）**23 路全开与 vivo 原厂相机 100% 零改动热共存（含 `4K 60fps`）**：`v3.7` 根治 `libcameracustom.so` 命名冲突、`libcam.halisp.v4l2.so` `SENSOR_IDX_MAX=20` 死锁、`libmtkcam_metastore.so` `RawDummy` 与 `libvcf_platform.so` `m_torchStatus[15]` 越界写穿 `__cxa_guard` 四层故障；`v3.9` 再补 `featurepolicy` `3840×2160@<=60fps` 非 SMVR 回退原厂 `w0` 与 ELF `PT_LOAD` 扩展（`0xcda5c`），在已测原厂相机 APK 上实现（`SAT 0.6×–40×` / **`4K 60fps`** / 拍照 / 前置）、MotionCam Pro（17 路 RAW）与 `mcpro24fps`（8 焦段自动切模含 `4096×2304@120` 自动预览放行 + 独立 DCG16）零改 APK 同存互切。
3. （**已全量闭环**）**RAW 17 路满血 + 视频按焦段自动切模 + `4K/4K+ 120fps` & `300 Mbps` 编码器全实力解锁**：完整保留 MotionCam Pro **17 路独立 RAW 通道**，同时将第三方视频流按焦段自动切模（主摄 ID 0 自动 8K30/OG60/4K+120/1080p120、超广角 ID 3 自动 4K30/1080p60、前置 ID 1 自动 4:3-30/3.2K60、独立 DCG16 ID 9、1.4×/2×/4× ISZ & 2× 长焦），实录 **`4096×2304@120fps` (`119.42–119.64 fps`, 0 丢帧, `275.5 Mbps`)** 与 **`300 Mbps` / `4.6M blocks/s` HEVC** 全部零报错通过。
4. （**已精确实证定界**）**物理/管线边界**：非 SMVR RAW16 天花板为 `120 fps`（MTK AE HAL 硬封顶 `1200`）；视频流（YUV/HEVC）已实测满帧锁定 **`4096×2304 @ 120fps`**（`272–275 Mbps`、0 丢帧）与 **`3840×2160 @ 120fps`**（`251.88 Mbps`、0 丢帧），8K/5.7K 可达 `30 fps`，片门全开 `4096×3072` 可达 `60 fps`。
5. （**已完成四摄专项试验**）**全四摄两级超频、C-PHY/D-PHY 带宽试验、DCG16 片门全开 50–51fps 与自造裁剪窗口**：通过独立可逆实验 LKM，四摄均进行了 VTS、IVT 和 OP 试验，记录了各模式已测工作点及失败配置：**IMX989 主摄** **`ID 9 (m20)` DCG16 14-bit 片门全开时序平台与有效 `IVT=511 (6,643 MHz, +62.2%)` 上限一致**（`0x0305=3` 证 `6,639M` 通过 / `7,280M` 未完成），Wave 7E 实测 **`50.922 fps` 中位 / `49.251 fps` 均速（`LLP=41,600, FLL=3,136, OP=425`, 2 标记跳帧）** 与 **原厂 `LLP/OP` 加 `IVT=511 + FLL=3,136` 下 `49.960 fps` 中位 / `49.127 fps` 均速（1 标记跳帧）**，Wave 7D 6 帧全分辨率 14-bit `.raw` 验真真 DCG16（`zeros=0`, 5 帧峰值 `15408 DN`, `hi_mod16=99.6%–100.0%`），RAW14 `OP` `520` 纯净 / `530` 花屏 / `540` `TIMEOUT`；`m0 IVT` `331` 通过 / `332` 失败，`m0` 10-bit C-PHY `OP=530`（计算 `4.593 Gsps/trio = 3.150 Gpix/s`, +45.2%）`0` 标记跳帧纯净（`OP=520` 在 `8K 44fps` 下 `0` 标记跳帧通过，`OP=540` 现 Bayer 统计异常），实测 **`8K RAW+YUV 43.993 fps`（`0` 标记跳帧）**、**`OG 4:3 (m0) 90/96fps`（中位 `95.94 fps`, `100fps` 超时）**、**`50MP` 硬件重排 `0x0303: 4→2` 至 `29.991 fps` 中位**、**`2×ISZ 59.999 fps` 中位**、**`5.7K 50fps` 中位与 `55fps` 档最快单帧 `54.969 fps`（中位 `27.484 fps`）**；**IMX758 长焦**联合配置 `0x3093=0x01, 0x3479=0x00` + `m5` 选定 TX 值 + `OP>=320`（`19fps/IVT=407` 消融 `W5B_14` 通过、`W6_03/W6_04` 未完成）后达 **`50MP 19.001 fps`（`0` 标记跳帧）/ `20.003 fps` 中位**、**自造裁剪 `8K YUV 30.002 fps` 中位（均速 `19.774 fps`, 13 标记跳帧, `32fps` 明确 `TIMEOUT`）**、**`4×ISZ 45 fps`（`0` 标记跳帧）**（`m12 IVT` 在 `OP=288/div1+FAST_DPHY` 下 `510/525`、`m12 D-PHY OP` `360/385` = `3120 Mbps/lane`、`m12 LLP=7800/8400` 报全零黑帧、裸切 C-PHY 未成功）；**IMX663 超广角**纯 VTS 达 **`1080p 90/120fps`（Wave 4 复测 `119.908 fps`, `0` 标记跳帧）** 与 **`4K 40fps`**，`m5 IVT` 单变量 7 个离散点通过至 **`500 (1300M, +81.2%)`** 并另以 `IVT=340` 解锁 **`4K 48fps` 中位**（`m6 OP` `160/180`）；**S5KGD2 前置**纯 VTS 达 **`3.2K 80/90fps` 时序（RAW `NOISE_OR_PATTERN` 未隔离）**，`m9` `0x0310 OP` `325` 通过 / `360` 未完成、修复 FLL 后 `0x0306 IVT=165` 仍未完成。
