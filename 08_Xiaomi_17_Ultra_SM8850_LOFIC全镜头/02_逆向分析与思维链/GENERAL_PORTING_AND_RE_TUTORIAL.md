# 高通 SM8x50 / HyperOS 全镜头硬件解锁与 OV50X DCG+LOFIC 16-bit 融合通用逆向工程教程

> 本文档面向希望在 **高通 SM8x50（如 SM8850 / Snapdragon 8 Elite Gen 5）+ HyperOS / Android Camera2 HAL** 平台上进行多摄硬件全能力解锁、双流 LOFIC 实时融合、以及科学 16-bit RAW 量化的开发者。传感器与管线行为基于 Xiaomi 17 Ultra（`nezha`，`OS4.0.4.0.XPACNXM`，测试设备 `nezha-test-unit`）实测。读噪模型和动态范围估计在文中注明。

---

## 一、核心架构全景：为什么不能只改一个 `.so`？

在现代高通 CamX + CHI 相机架构中，一颗物理传感器（如 OV50X / S5KHPE / S5KJN5 / OV50M）从芯片吐出 MIPI 数据到第三方 App（如 MotionCam / OpenCamera）拿到 `RAW16` / `RAW10`，要经过 6 道关卡：

```
[1] Sensor Mode Table (*.sensormodule.*.bin)
        │  定义物理模式(分辨率/帧率/CSI速率/DT位深/cap掩码)
        ▼
[2] Sensor Driver (com.qti.sensor.*.so)
        │  下发 I2C 曝光/增益/DCG 1:16 比例寄存器
        ▼
[3] CamX Core (camera.qcom.core.so + camera.qcom.sm8850.so)
        │  静态流表注册(>60fps 过滤、MinFrameDuration、IFE/TFE 宽度上限)
        ▼
[4] CHI Override (com.qti.chi.override.so)
        │  选模策略(FindBestSensorMode 30fps 误匹配、XCFA 断言保护)
        ▼
[5] AIDL Provider 注入层 (libmicamera_aidl_provider.so)
        │  虚拟化 Camera ID 9：内部配对 DCG RAW14 + LOFIC RAW10/12/14
        │  → Vulkan Compute Shader 实时融合输出 16-bit RAW16 + 紧凑预览
        ▼
[6] KernelSU / APatch 事务挂载与回滚守护 (profile-transaction.sh + daemon.sh)
           原子 bind-mount + 跨重启/OTA 恢复 + 零污染还原原厂
```

**铁律**：只改其中 1 层极易出现“能看到分辨率但出 0 帧”、“高像素变成两个不同颜色小画面”、“原相机闪退”或“切换失败导致 CCI 总线锁死”。必须按层逐一验证。

---

## 二、实战关卡 1：彻底根治“非主摄高像素变成两个不同色彩小画面”

### 1. 现象与根因
在第三方 Camera2 App 中，默认请求帧率通常为 `AE_TARGET_FPS_RANGE = [30, 30]`。
- 主摄 50MP 硬件支持 30fps，因此正常满画幅；
- 但长焦 50MP（24fps）、超广 50MP（12fps 为早期档位，后续实测 24fps）、前摄 50MP（11.5fps）帧率均 `< 30fps`。
- 高通 CHI 选模函数 `ChxSensorModeSelect::FindBestSensorMode` 中内置了 `fabs(effectiveModeFPS - desiredFPS) < 0.5f` 的硬条件（且该判断被内联进主循环，单改导出的 `IsMatchingFrameRate` 无法拦截！）。
- 结果：当 App 请求 `8160×6144 @ 30fps` 时，CHI 直接淘汰 24fps 的 50MP 模式，退而选中 `4080×3072 @ 30fps` 的 12MP 模式，把 12MP 线性写进 50MP 缓冲区，导致奇偶行错位成左上/右上“两个颜色怪异的小画面”（`quad = 128/128/0/0`）。

### 2. 通用逆向与修补方法
1. 用 `llvm-objdump` 定位 `ChxSensorModeSelect::FindBestSensorMode` 内联帧率比较块。
2. 原地替换为分支判定（无需外挂代码洞）：
   - `desired.optimalWidth <= 4096`：继续调用 `IsMatchingFrameRate`，**完全不破坏 30/60/120/240fps 低分模式**；
   - `desired.optimalWidth > 4096`：强制按 `(width, height)` 精确匹配传感器模式，宁可用真实原生帧率（例如 24 / 11.5fps）也绝不降级成 12MP。
3. **验证方法**：用原生 Camera2 NDK 探针强制以 `fps=30` 请求四颗镜头 50MP，校验四象限非零像素均达到 `quad = 256/256/256/256`。

---

## 三、实战关卡 2：解锁 `>60fps` 高帧率与绕开高通隐藏硬件红线

### 1. 静态流表解除 `>60fps` 过滤
在 `camera.qcom.core.so` 的 `InitializeScalerStaticCaps` 中：
- 厂商常硬编码跳过 `fps > 60` 的普通 RAW/YUV 流注册；
- 移除该跳转过滤后，还必须在遇到同 `(format, width, height)` 更高帧率模式时，**严格校对位深一致（RAW10/12/14 互不覆盖）**并取 `min(old_duration, 1e9 / fps)` 写入 `availableMinFrameDurations`，否则第三方 App 的帧率列表仍只显示 30/60fps。

### 2. 必须避开的 3 条 SM8850 物理红线
1. **720p 普通流红线**：SM8850 `FrontEndAECBE` 硬件强制 IPP 高度 `>= 768`，强行把 720p 模式从 HFR (`caps=[1]`) 暴露到普通流会导致绑定崩溃。
2. **200MP (`16320×12288`) 单路 IPP 行缓存红线**：
   - SM8850 单路 IPP 行宽上限为 `14016`；即便在 `camera.qcom.sm8850.so` 的 `MCIFENode::FetchSensorInfo` 与 `MCTFENode::FetchSensorInfo` 中将宽度上限改为 `16384`，普通 Camera2 `OpMode 0x0` 仍会路由到单路 `IPP_0` 并在首帧 EOF 前触发 `CSID OVERFLOW_RECOVERY`。
   - 固件私有会话配置记录了 `OpMode 0x9004`、`stream_use_case = 0x80106` 和 `com.xiaomi.control.qcfa.isSuperRemosaic=1` 的 RDI 路径。v85 Round 7 移除了实验版 SM8850 挂载，原厂 200MP 双 IFE 路径完整保留。
3. **Mode 5 四象限黑半边陷阱**：`camxoverridesettings.txt` 中若开启 `enableFullsizeQuadRaw=1`，会导致 OV50X Mode 5 下半幅（`y >= 1536`）全部归零；务必设为 `enableFullsizeQuadRaw=0`（经实测不影响 4 镜头 50MP/200MP 正常出图）。

---

## 四、实战关卡 3：Adreno 840 Vulkan Compute Shader 避坑指南

我们在 SM8850（Adreno 840）上实测遇到极其隐蔽的 **SPIR-V 编译器奇偶 Lane 误编译 Bug**：
- 当 GLSL Compute Shader 在发散分支（如 `if (weight > 0.0)`）内部调用非内联函数（`OpFunctionCall`）或使用 `bitfieldExtract`（`OpBitFieldUExtract`）解包 MIPI RAW10/12/14 时，Adreno 840 驱动会在超过百万像素上产生奇偶列错位误差（`1,597,891` 个像素出错！）。
- **彻底根治方案**：
  1. 将整个解包（RAW14 DCG + RAW10/12/14 LOFIC）、对齐融合、曲线映射全部**扁平内联**写进 `main()`，用纯位移掩码 `>>` / `&` 替代 `bitfieldExtract`；
  2. 编译后强制使用 `spirv-val` 校验，并用 `spirv-dis` 断言 **`OpFunctionCall` 与 `OpBitFieldUExtract` 计数为 0**；
  3. 对齐验证：抓取同一帧的未合成 `.raw14` + `.raw12` + GPU 输出 `.raw16`，在主机端用 Python/C++ 按浮点逐像素重放，**全帧 12,582,912 像素误差必须满足 `max_err <= 1, err > 1 == 0`**。

---

## 五、实战关卡 4：硬件级逐帧 DCG/LOFIC 标定与 16-bit 科学量化

### 1. 绝不用写死倍率！从 `xiaomi.hdr.stg.exposureInfo` 读实时硬件倍率
OV50X 的 DCG 与 LOFIC 增益比随 ISO 与曝光行数实时变化（写死常数会偏 3×~15×，高光衔接直接撕裂）。
- 在每帧 `CaptureResult` 元数据中解析 80 字节私有标签 `xiaomi.hdr.stg.exposureInfo`：
  - 单曝光 LOFIC 架构下，DCG 与 LOFIC 共用主曝光时间 `[+0x10] main_exp_ns`，换算曝光行数 `lines = max(1, round(main_exp_ns / 30681.42))`；
  - 读取 4 通道精确标定比例，并按 LOFIC 位深缩放（10-bit `×1`、12-bit `×1/4`、14-bit `×1/16`），黑电平对应 `64 / 256 / 1024`。
- **真机实测精度**：`exp-10-60` 与原厂标定对齐到 **6 位有效数字（0.0000% 误差）**，`exp-12-60` 精确为 10-bit 的 `1/4`。

### 2. 16-bit 容量的核心矛盾与双曲线体系设计

16-bit RAW16 的黑电平为 `1024`、白电平为 `65535`，有效码值跨度为 `64,511`。以 ISO 50 的 LOFIC 白点 `192,482 ADU` 和未合成 DCG14 读噪 `1.228 ADU` 估算，量化前的线性 DR 为 `log2(192482 / 1.228) ≈ 17.26 档`。

因此我们提供两套经过数学推导与暗场实测验证的量化曲线，覆盖所有专业需求：

#### (A) 默认曲线：全 ISO 自适应非线性 HDR（“暗部不压、只压亮部”）
- **拐点以下（暗部 → 中间调）**：完全无压缩线性映射！1 个原生 DCG14 ADU 展开为 **`4.20` 个 16-bit 码值**，**暗部量化损失实测为 `0.00 bit`**（`1/2000s ISO 50` 暗块 `uniq 28 → 28`，`SNR 1.85 → 1.86`）。
- **拐点以上（仅高光 / LOFIC 区域）**：使用色相守恒的 2×2 Bayer Cell 共同引导 $C^1$ 对数滚降：
  $$g_{\text{cell}} = \frac{K + W \ln\left(1 + \frac{G - K}{W}\right)}{G}, \quad \text{sig}' = \text{sig} \cdot g_{\text{cell}}$$
  其中 $G = \max(\text{sig}_{0..3})$，保证 4 通道同比例缩放、高光绝不偏色。
- **全 ISO 自适应防发灰**：随 `dr_raw` 增长，平滑上移拐点占比（`50% → 70.1%`）并推迟 LOFIC 融合起止阈值（`12000..15000 → 14739..16096`），同时在预览管线中通过 `expm1` 做精确共同引导逆映射还原高光色彩。

#### (B) 纯线性 16-bit 曲线：按 DCG16 读噪匹配量化步长

原生未合成 DCG14 在 `10 µs` 暗场中只有三个硅片实测读噪点（ISO 50、100、200）。线性模型 `σ_read(g) ≈ 0.45 + 0.78*g`（ADU）外推得到 ISO 400 和 ISO 797 的读噪。`g` 为量化增益的近似值。DCG16 模拟增益封顶为 ISO 797（`main_gain = 15.9375`）。

量化增益估计为 `g = clamp(high / 192448, 1, 16)`，实际步长取 `step = min(raw_step, step_cap)`。下表的步长与白点来自 `exp-12-60` 真机输出，动态范围由读噪和量化噪声共同建模。

均匀量化噪声 `σ_q = step / √12`，暗部 DR 损失 `= 0.5 * log2(1 + (σ_q / σ_read)^2)`，含量化噪声的建模线性 DR `= log2(signalWhite / √(σ_read² + σ_q²))`。例如 ISO 50 的暗部损失为 `0.5 * log2(1 + 0.435²) ≈ 0.125 档`，ISO 797 的线性 DR 为 `log2(774132 / √(12.88² + 3.464²)) ≈ 15.82 档`。

| ISO (`g`) | `σ_read` (ADU) | `step` (ADU/码值) | `σ_q` (ADU) | `σ_q / σ_read` | 暗部 DR 损失（档） | `signalWhite` (ADU) | 含量化噪声的建模 DR（档） |
|---|---:|---:|---:|---:|---:|---:|---:|
| 50 (1.0) | 1.228（实测） | 1.850 | 0.534 | 0.435 | 0.125 | 119,359 | 16.44 |
| 100 (2.0) | 2.007（实测） | 3.020 | 0.872 | 0.434 | 0.125 | 194,850 | 16.44 |
| 200 (4.0) | 3.560（实测） | 5.361 | 1.548 | 0.435 | 0.125 | 345,833 | 16.44 |
| 400 (8.0) | ≈6.69（模型外推） | 10.042 | 2.899 | ≈0.433 | ≈0.124 | 647,798 | ≈16.44 |
| 797 (15.94) | ≈12.88（模型外推） | 12.000（封顶） | 3.464 | ≈0.269 | ≈0.050 | 774,132 | ≈15.82 |

步长上限 `step_cap = min(0.68 + 1.17*g, 12.0)` 在实测点和读噪模型下将整个 DCG16 范围（ISO 50–797）的暗部 DR 损失控制在 **≤ 0.13 档**。达到上限时，纯线性的白点为 `signalWhite = 64511 * step_cap`，超过白点的极亮镜面高光会裁切。全 ISO 自适应非线性 HDR 仅在拐点以上做对数压缩，保留完整的 LOFIC 高光余量。拐点以下维持 `4.20` RAW16 码值/ADU 的线性映射，ISO 50 暗场实测损失为 **`0.00 bit`**。

---

## 六、实战关卡 5：跨系统版本安全挂载、防砖与防污染工程准则

1. **移除死板的 ROM SHA 版本门禁，但保留强完整性校验**：
   - 不锁死某一个 HyperOS 小版本，但每个 `.plan` 在激活前强制校验模块自带 payload 的 SHA-256，并在同启动回滚时核对原始文件 inode 与哈希。
2. **跨重启 / OTA 安全恢复**：
   - 若用户带模块升级系统 OTA，重启后内核已清除旧 bind-mount；恢复逻辑必须区分“同启动（严格比对旧哈希）”与“跨启动（仅校验无残留挂载、原厂文件为普通文件即可拉起原厂服务）”，避免 OTA 后相机服务被永久卡停。
3. **`libcamera2ndk.so` 卸载防占用**：
   - 若前台 WebUI 或系统进程仍映射着被挂载的 `libcamera2ndk.so`，普通 `umount` 会报 `Device or resource busy`；核实精确 mount-id、inode 与 SHA-256 后执行 `umount -l` 可安全热切档位零报错。
4. **全新安装目录自举与权限防穿越**：
   - 在 `customize.sh` 与 `boot-start.sh` 中对 `/data/vendor/camera/x17-camera9/{telemetry,observations,control}` 先逐一校验 `[ -d ] && [ ! -L ]`（防符号链接提权），再赋予 `1047:1000`（`cameraserver:system`）`0750` 与 `u:object_r:vendor_camera_data_file:s0` SELinux 标签；**绝不预创建 `sample/`**（避免破坏抓样脚本的独占前置条件）。
5. **WebUI JSON 通道洁净度**：
   - 所有控制脚本（如 `runtime-control.sh stock`）的诊断/恢复输出一律重定向到 `stderr`，`stdout` 永远只保留唯一一行合法 JSON，防止前端 `JSON.parse()` 误报失败。
