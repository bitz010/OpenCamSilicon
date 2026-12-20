# vivo X200 Ultra（`PD2454`，SM8750）完整厂商私有会话与无 Root 调起总表

> **定位**：这是 OpenCamSilicon 知识库**首份全栈穷举版「厂商私有会话总表」**（100% 原始固件二进制反汇编 + 明文 XML/JSON 实锤，**不局限于 DCG**，完整覆盖普通拍照、夜景、LN2、人像/电影人像、运动、微距、美食、文档、月亮、风光、舞台、专业拍照/ProRAW、50MP/200MP/4×4 Remosaic、2×/4× ISZ、LOG RAW14 DCG、Split DCG、HDR10+、杜比视界、8K、4K60/120/240/480 HFR、4:3 Open-Gate 60fps、3D 空间、水下、外挂 2.35× 蔡司增距镜、蓝图双芯通道、工程产线与 31 款第三方 App 规则）。  
> **核心证据来源（零猜测）**：
> - **VCF/VCH 层**：`libvcf_camera_aidl_device.so`、`libvcf_configure.so`、`libvcf_session.so`、`libvchinterface.so`（含 `@0xA4A00` 官方注册的全部 **68 个 Session Keys**、`VchInterface::GetConfigParameters`、`SetMultiCameraTypeMapSessionId`）
> - **ODM 明文拓扑**：`/odm/etc/camera/StreamConfigInfo.xml` + `StreamConfigInfo_base.xml`（65 个 `SceneMode`）、`CameraConfig.xml`、`RealTimeReqConfigInfo.xml`、`VivoTuningmodeFeature.json`、`StaticProjectConfig.json`
> - **高通 CHI + vivo 选模层**：`com.qti.chi.override.so`（`ExtensionModule::InitializeOverrideSession`、`UsecaseSelector::GetMatchingUsecase / IsMatchingUsecase / SetHDRExposureCount`、`VChxSensorModeSelectHelper::FindBestSensorMode`）、`camera.qcom.so`、`libVivoModeSelector.so`（45 项 `app_types[]`）、`/vendor/etc/camera/sensormode-selector/PD2454.json`（**320 条决策规则 + 133 项 `SensorModeSelector`**）、`camera_config.xml`
> - **全传感器二进制**：`pd2454_imx06c.bin`（25 档）、`pd2454_imx06c_wide.bin`（31 档）、`pd2454_s5khp9sp.bin`（39 档）、`pd2454_s5kjn1.bin`（7 档）、蓝图双芯 `pd2454_gc1.bin`（3 档）与 `pd2454_nova327.bin`（5 档），合计 **110 档物理模式**。
>
> **关联文档**：[PD2454 全镜头 14 列传感器图谱](PD2454_传感器模式与增益分析报告.md) · [LYT-818 深度逆向档案](../../hardware-database/Sony/LYT-818/README.md) · [全厂宝宝级速查总表](../../hardware-database/BABY_QUICK_INDEX.md)

---

## 一、vivo 私有会话三层全栈架构（与小米 / 欧加的本质区别）

很多开发者习惯按小米/欧加的经验只搜 `operation_mode = 0x8001..0x80FF`，但在 **vivo OriginOS（VCF/VCH 架构）** 上如果只搜 `0x80xx` 会漏掉 95% 的私有会话！二进制反汇编实证了 vivo 的真实分层：

```text
任意 App（原相机 AppType=1 "vivo" / 第三方 AppType=2 "DEFAULT" / 微信=8 / 快手=9 / 抖音=35 / ProTake=23 等）
  │  Camera2 createCaptureSession(SessionConfiguration { operationMode, sessionParameters, streams })
  ▼
[Layer 1] VCF 相机框架（libvcf_camera_aidl_device.so -> libvcf_configure.so -> libvcf_session.so）
  │  • convertFromAidl() 将 operationMode 原样透传至下层（不在 VCF 层展开 0x80xx 私有码）
  │  • 按 CameraID + SessionParameters 匹配 StreamConfigInfo.xml 中 65 个 SceneMode（决定 RAW/YUV/P010/Gainmap/QCFA 流拓扑）
  ▼
[Layer 2] VCH 适配层（libvchinterface.so）
  │  • SetVivoCustomAvailableSessionKeys (@0xA4A00)：向 Camera2 暴露官方全部 68 个私有 Session Keys
  │  • GetConfigParameters：解析 current_ui_module / EnableDCGHDR / seamlessMode / ultra_highresolution / is_ProRaw_on / 3dhdr_enable 等
  │  • [关键门控差异] 第三方视频 DCG 自动注入仅对位掩码 0x0000_0008_0000_0300（微信=8 / 快手=9 / 抖音=35）生效；
  │    普通 DEFAULT App 须自己显式传 org.codeaurora.qcamera3.sessionParameters.EnableHDRDCGMode 等管线参数！
  ▼
[Layer 3] 高通 CHI + vivo 选模引擎（com.qti.chi.override.so + libVivoModeSelector.so + PD2454.json）
  │  • InitializeOverrideSession：处理 8 项 operation_mode 控制码 + 高 16 位 ((modeIdx+1) << 16) 直选位域
  │  • ChxSensorModeSelect::FindBestSensorMode (0x47FED0) 无条件跳转 (b) 进入 vivo 选模器（不分原相机/第三方！）
  │  └─► VChxSensorModeSelectHelper::FindBestSensorMode (0x491330)
  │        ├─ [直通后门 @ 0x4919E8] 读取 SessionParameters["vivo.control.forceSensorMode"] (INT32)
  │        │     • 零 AppType / 零 Root / 零工程模式校验！0 <= val < numSensorModes 直接锁定对应物理模式！
  │        └─ [常规决策树] 跑 PD2454.json 全部 320 条规则 -> 命中 101 种 Result -> 经 SensorModeSelector 133 项属性匹配物理模式
```

> **跨厂架构对照一句话结论**：
> - **小米 / 欧加**：核心私有会话码大量集中在 `operation_mode`（`0x8001..0x80FF` / `0x9001..0x90FF`）。
> - **vivo（PD2454）**：`operation_mode` 仅保留标准 `0x0000/0x0001` + **6 项 `0xF0xx` 控制码** + **高 16 位传感器模式直选位域**；真正决定所有拍照/录像/人像/高像素/ISZ/DCG/LN2/3D/增距镜的完整私有会话表由 **「68 个官方 Session Keys + `PD2454.json` 320 条规则 + `StreamConfigInfo.xml` 65 个 SceneMode」** 共同构成。

---

## 二、完整 `operation_mode`（`opMode`）总表（全栈 100% 穷举）

以下为扫描 `libvcf_camera_aidl_device.so`、`libvcf_configure.so`、`libvcf_session.so`、`libvchinterface.so`、`com.qti.chi.override.so` 与 `camera.qcom.so` 得到的**全部有效 `operation_mode`**（其余 `0x8002`/`0x8003` 等经反汇编证实分别为元数据常量或色域位掩码，非 `opMode`）：

| `operation_mode`（Hex / Dec） | 处理位置（精确偏移） | 功能与管线行为 | 无 Root 第三方可用性 |
|---|---|---|---|
| **`0x0000`** (`0`) | 标准 Android Camera2 | `CAMERA3_STREAM_CONFIGURATION_NORMAL_MODE`（常规拍照/录像/绝大多数私有 Session Key 均在此模式下生效） | **完全可用** |
| **`0x0001`** (`1`) | `InitializeOverrideSession` (`0x3d9480`, `0x3deb0c`) | `CONSTRAINED_HIGH_SPEED`（高帧率慢动作 HFR；若 `fps <= 30` 时自动抬升至 `120fps`） | **完全可用** |
| **`0xF001`** (`61441`) | `InitializeOverrideSession` (`0x3d70e4`, `0x3d9470`) | 触发 `VivoHidlInterface::ClearAppType()` + 重新 `GetAppType()`，并置内部标志 `[+0x2e48] = 1`（用于动态刷新客户端类型/特殊会话重配） | 可传入（但仍按实际包名取 `AppType`） |
| **`0xF002`** (`61442`) | `InitializeOverrideSession` (`0x3d946c`) | 置内部会话标志 `[+0x1b68] = 1`（QTI/vivo 专用扩展会话模式） | 可传入 |
| **`0xF010`** (`61456`) | `InitializeOverrideSession` (`0x3decb4`, `bics` 掩码判定) | 高通 CHI 位掩码功能开关（当 `config[+0x5d4] == 1` 时按 `(opMode & 0xF010) == 0xF010` 置位内部控制项） | 可传入 |
| **`0xF040`** (`61504`) | `InitializeOverrideSession` (`0x3dd550`) & `SetFastShutterModeEnable` (`0x3e6858`) | **`FSR / FastShutterMode`（快速快门模式）**；仅当选中 `UsecaseId == 3` 或 `6` 时保持有效，其他 Usecase 自动打印 `"Disabling FSR mode for UsecaseId"` 并清零 `opMode` | 可传入（需匹配支持 `isFastShutterModeSupported` 的流） |
| **`0xF080`** (`61568`) | `UsecaseSelector::GetMatchingUsecase` (`0x587ca8`) & `InitializeOverrideSession` (`0x3deb00`) | **强制路由至 `UsecaseId = 13 (0xD)`**（高帧率/SMVR 批处理流模式，在 `InitializeOverrideSession` 中与 `0x0001` 共享高速分支） | 可传入（需配置合规的高帧率输出流） |
| **`0xF120`** (`61728`) | `UsecaseSelector::GetMatchingUsecase` (`0x587cb4`) & `chxnisusecaseinterface.cpp` (`0x569a5c`) | **强制路由至 `UsecaseId = 17 (0x11)`**（NIS — Non-Interactive / 内部触发服务会话） | 仅限内部 NIS 流程，第三方一般不建议直调 |
| **`((M + 1) << 16)`**<br>(`0x00010000`..`0x000F0000`) | `InitializeOverrideSession` (`0x3d927c` 保存原 32 位到 `[sp,#0x70]` 并截低 16 位；`0x3da264` 执行 `ubfx w21, w3, #16, #4`) | **高通原生高 16 位传感器模式直选位域**：当 `bits[19:16]` 非零（`1..15`）时，直接取 `sensorModeIdx = ((opMode >> 16) & 0xF) - 1`（即 **`0x00010000`→`M00` … `0x000F0000`→`M14`**），越界时报错 `"operation_mode: %d, numSensorModes: %d"` | **无 Root 可用（高通原生备选口）**；但因 4-bit 上限仅覆盖 `M00–M14`，覆盖范围不如 `vivo.control.forceSensorMode`（全 `M00–M38`） |

---

## 三、全摄像头物理槽位与全 110 档物理模式完整索引（`forceSensorMode` 直接查表）

### 3.1 物理镜头槽位与 `SatBaseRatio`（`camera_config.xml` 实证）

| 物理 `Camera ID` | 位置 / `ModuleType` | 传感器型号（`.bin`） | 模式总数 | `SatBaseRatio` | 特殊说明 |
|---|---|---|---|---|---|
| **`0`** | 后置 `main`（35mm 主摄） | **Sony `LYT-818`** (`pd2454_imx06c.bin`) | **25 档** (`M00–M24`) | `1.5×` | `seamlessMode[4] = 3`；支持 RAW14 DCG / Split DCG / LN2 / 2× ISZ / DOL2 / 3D / 4K120 / 480fps |
| **`2`** | 后置 `wide`（14mm 超广角） | **Sony `LYT-818`** (`pd2454_imx06c_wide.bin`) | **31 档** (`M00–M30`) | `0.6×` | `seamlessMode[4] = 4`；与主摄完全镜像的 DCG14/Split/LN2/ISZ，另含 8K30 `M20` 与 3D 空间 60fps |
| **`3`** | 后置 `tele3p5x`（85mm 潜望） | **Samsung `S5KHP9`** (`pd2454_s5khp9sp.bin`) | **39 档** (`M00–M38`) | `3.7×` | `seamlessMode[4] = 5`；`PreviewRoiQuadSensorMode=5`；含 200MP / 2×&4× ISZ / RAW14 DCG / 4K120 / `M27–M38` 外挂增距镜全套镜像 |
| **`1`** | 前置 `main`（50MP 自拍） | **Samsung `S5KJN1`** (`pd2454_s5kjn1.bin`) | **7 档** (`M00–M06`) | `1.0×` | 含 50MP `M00`、4K60 `M04`、人脸解锁 `M05` |
| **`6`** | 蓝图外挂 ISP 通道 | **`gc1`** (`pd2454_gc1.bin`) | **3 档** (`M00–M02`) | — | `GC1_NORMAL` (`12288×4096` 3×RAW16) / `GC1_MIPITEST` (`4096×3072`) |
| 辅助通道 | 蓝图外挂 ISP 虚化通道 | **`nova327`** (`pd2454_nova327.bin`) | **5 档** (`M00–M04`) | — | `ICRTBFHD`/`ICRTBUHD`/`ICRTBMOVIE`/`ICRTBUHDMOVIE`（3×RAW8，45/90fps 电影人像） |

> **双摄虚化逻辑组合**（`camera_config.xml <BokehCombinations>`）：`Bokeh`、`BokehTele2`、`BokehMoon`、`BokehFood2`、`BokehTele3`、`BokehTele2L`、`BokehTele3L`（`VchStaticInfo::SetMultiCameraTypeMapSessionId` 将其映射为 `MultiCameraBokehSelectSessionId` / `MultiCameraSATSelectSessionId`）。

### 3.2 主摄 `CamID=0`（35mm `LYT-818`，全部 25 档 `M00–M24`）

| `Mode` | 分辨率 × FPS | 位深 / 流 / Bin | AG 上限 | `caps` 码 | 对应 `PD2454.json` 场景 / 硬件用途 |
|---|---|---|---|---|---|
| `M00` | `8192×6144@30` | RAW10 / 1流 / 1×1 | `64×` | `[4]` | `SATREMOSAIC` / `REMOSAIC`（50MP 全像素 Remosaic） |
| `M01` | `4096×3072@30` | RAW10 / 1流 / 2×2 | `256×` | `[0,8,33]` | `PHOTO` / `PROTRAIT1X` / `SKYLINEEIS`（默认 4:3 拍照与人像主档） |
| `M02` | `4096×3072@30` | RAW10 / **2流** / 2×2 | `256×` | `[8]` | `SHDR2` / `SPORT`（双曝光 DOL2 拍照/运动抓拍） |
| `M03` | `4096×3072@30` | RAW10 / **2流** / 1×1 | `64×` | `[21,4]` | `ROISHDR2`（**2× ISZ + 双曝光 DOL2**） |
| `M04` | `8192×6144@30` | RAW10 / 1流 / 1×1 | `64×` | `[4]` | `FULLSATREMOSAIC` / `PREVIEW_REMOSAIC`（50MP 全像素变体） |
| **`M05`** | `4096×2304@60` | **RAW14** / 1流 / 2×2 | `256×` | `[19]` | **`DCGHDR60_LOG`**（**4K60 16:9 片上融合 RAW14 DCG 16:1**） |
| **`M06`** | `4096×3072@30` | RAW10 / 1流 / 2×2 | `256×` | `[0,50]` | **`PHOTOLN2`**（**`0x3144=01` 暗光低噪 LN2**，单流 RAW10 极易无 Root 直通） |
| **`M07`** | `4096×3072@30` | RAW10 / 1流 / 1×1 | `64×` | `[10,4]` | **`ROIREMOSAIC` / `ROIHWREMOSAIC` / `SPORTROI`**（**2× ISZ 光学裁切**） |
| `M08` | `4096×2632@30` | RAW10 / 1流 / 2×2 | `256×` | `[0]` | `VIDEO1610`（默认 16:10 30fps 视频） |
| **`M09`** | `4096×2632@30` | RAW10 / **2流** / 2×2 | `256×` | `[19]` | **`DCGHDR1_4`**（**30fps 2×RAW10 Split DCG 16:1**；官方 `DEFAULT` 白名单可触发） |
| `M10` | `4096×2632@60` | RAW10 / 1流 / 2×2 | `256×` | `[0,47]` | `VIDEO161060` / `3DVIDEO6016_10`（16:10 60fps 视频 & 3D 空间 16:10 60fps） |
| **`M11`** | `4096×2632@60` | RAW10 / **2流** / 2×2 | `256×` | `[19]` | **`DCGHDR60_1_4`**（**60fps 2×RAW10 Split DCG 16:1**） |
| **`M12`** | `4096×2632@30` | **RAW14** / 1流 / 2×2 | `256×` | `[19]` | **`DCGHDR30_LOG`**（**30fps 16:10 片上融合 RAW14 DCG 16:1**） |
| **`M13`** | `8192×6144@30` | RAW10 / 1流 / 1×1 | `64×` | `[4,48]` | **`DNGSATREMOSAIC` / `DNGHWREMOSAIC`**（**50MP 专业模式全像素 DNG**） |
| `M14` | `3456×1944@120` | RAW10 / 1流 / 2×2 | `256×` | `[0]` | `DOWNSCALE_4KHFR`（裁切 120fps 高帧率视频） |
| `M15` | `1920×1080@240` | RAW10 / 1流 / 4×4 | `256×` | `[1]` | `HFR`（1080p 240fps 慢动作） |
| **`M16`** | `3840×2160@120` | RAW10 / 1流 / 2×2 | `256×` | `[0]` | **`4KHFR` / `HFR`**（**真 4K 120fps**） |
| `M17` | `2048×1536@30` | RAW10 / 1流 / 4×4 | `256×` | `[49]` | `LowPowerUse`（低功耗预览/扫描） |
| `M18` | `2432×1824@30` | RAW10 / 1流 / 2×2 | `256×` | `[0,36]` | `PROTRAIT3X`（双摄虚化辅助流） |
| `M19` | `4096×3072@30` | RAW10 / 1流 / 2×2 | `256×` | `[26]` | `VIDEO4330`（4:3 30fps 超级防抖 / Open-Gate） |
| **`M20`** | `4096×3072@60` | RAW10 / 1流 / 2×2 | `256×` | `[26]` | **`VIDEO4360`**（**4:3 60fps Open-Gate 超级防抖**；`!vivo` 第三方可直接触发） |
| `M21` | `2048×1536@120` | RAW10 / 1流 / 4×4 | `256×` | `[37]` | `FUNMOTION`（120fps 趣味运动抓拍） |
| `M22` | `3072×3072@60` | RAW10 / 1流 / 2×2 | `256×` | `[47]` | `3DVIDEO60`（1:1 3D 空间视频 60fps） |
| `M23` | `1280×768@481` | RAW10 / 1流 / 4×4 | `256×` | `[1]` | `HFR`（720p 480fps 超慢动作） |
| `M24` | `4096×3072@30` | RAW10 / 1流 / 2×2 | `256×` | `[47]` | `3DCAMERA2X`（4:3 3D 空间拍照 30fps） |

### 3.3 超广角 `CamID=2`（14mm `LYT-818`，全部 31 档 `M00–M30`）

| `Mode` | 分辨率 × FPS | 位深 / 流 / Bin | AG 上限 | `caps` 码 | 对应 `PD2454.json` 场景 / 硬件用途 |
|---|---|---|---|---|---|
| `M00` / `M04` | `8192×6144@30` / `@20` | RAW10 / 1流 / 1×1 | `64×` | `[4]` | `SATREMOSAIC` / `REMOSAIC`（超广 50MP 全像素） |
| `M01` | `4096×3072@30` | RAW10 / 1流 / 2×2 | `256×` | `[0,8,33]` | `PHOTO` / `PROTRAIT1X` / `SKYLINEEIS`（默认 4:3 拍照） |
| `M02` / `M03` | `4096×3072@30` | RAW10 / **2流** / 2×2 & 1×1 | `256×`/`64×` | `[8]`/`[21,4]` | `SHDR2`（DOL2）/ `ROISHDR2`（2× ISZ + DOL2） |
| **`M05`** | `4096×2304@60` | **RAW14** / 1流 / 2×2 | `256×` | `[19]` | **`DCGHDR60_LOG`**（**14mm 4K60 片上融合 RAW14 DCG 16:1**） |
| `M06` / `M08` | `4096×2632@30` / `@60` | RAW10 / 1流 / 2×2 | `256×` | `[0]` | `VIDEO1610` / `VIDEO161060`（16:10 30/60fps 视频） |
| **`M07`** / **`M09`** | `4096×2632@30` / `@60` | RAW10 / **2流** / 2×2 | `256×` | `[19]` | **`DCGHDR1_4`** / **`DCGHDR60_1_4`**（**14mm Split DCG 30/60fps**；`M07` `DEFAULT` 可触发） |
| **`M10`** | `4096×2632@30` | **RAW14** / 1流 / 2×2 | `256×` | `[19]` | **`DCGHDR30_LOG`**（**14mm 30fps 片上融合 RAW14 DCG 16:1**） |
| **`M11`** | `8192×6144@30` | RAW10 / 1流 / 1×1 | `64×` | `[4,48]` | **`DNGSATREMOSAIC` / `DNGHWREMOSAIC`**（超广 50MP DNG） |
| `M12` / `M13` / **`M14`** / `M30` | `3456×1944@120` / `1080p@240` / **`4K@120`** / `768p@481` | RAW10 / 1流 | `256×` | `[0]`/`[1]` | `DOWNSCALE_4KHFR` / `HFR` / **`4KHFR`**（14mm 4K120 / 240 / 480fps） |
| `M15` / `M16` | `2048×1536@30` | RAW10 / 1流 / 4×4 & 2×2 | `256×` | `[0]`/`[0,22]` | 低分辨率辅助 / `PROTRAIT1X/2X` 双摄虚化辅摄 |
| **`M17`** | `4096×3072@30` | RAW10 / 1流 / 2×2 | `256×` | `[0,50]` | **`PHOTOLN2`**（**14mm `0x3144=01` 暗光低噪 LN2**） |
| `M18` / **`M19`** | `4096×3072@30` / `@60` | RAW10 / 1流 / 2×2 | `256×` | `[26]` | `VIDEO4330` / **`VIDEO4360`**（**14mm 4:3 Open-Gate 30/60fps**） |
| **`M20`** | `8192×4608@30` | RAW10 / 1流 / 1×1 | `64×` | `[3]` | **`REAL_8K` / `8K`**（**超广角原生 8K 30fps**） |
| **`M21`** | `4096×3072@30` | RAW10 / 1流 / 1×1 | `64×` | `[10,4]` | **`ROIREMOSAIC` / `ROIHWREMOSAIC`**（**14mm 2× ISZ**） |
| `M22–M29` | `1344²@60` / `1792×1152@60` / `2688²@60` / `3584×2304@60` / `3584×2688@30` / `1792×1344@30` | RAW10 / 1流 | `256×`/`64×` | `[0]`/`[35]`/`[47]` | `3DVIDEO60` / `3DVIDEO6016_10` / `3DCAMERA2X`（与主摄双目对齐的 3D 空间拍照/录像裁切档） |

### 3.4 潜望长焦 `CamID=3`（85mm 200MP `S5KHP9`，全部 39 档 `M00–M38`）

| `Mode` | 分辨率 × FPS | 位深 / 流 / Bin | AG 上限 | `caps` 码 | 对应 `PD2454.json` 场景 / 硬件用途 |
|---|---|---|---|---|---|
| **`M00`** | `16320×12288@7.5` | RAW10 / 1流 / 1×1 | `128×` | `[17]` | **`FULLSATREMOSAIC`**（**真 2 亿像素全幅读出**） |
| `M01` / `M14` / `M20` | `8160×6144@24` | RAW10 / 1流 / 2×2 | `64×` | `[17,4]` | `SATREMOSAIC` / `SWREMOSAIC` / `PREVIEW_REMOSAIC`（50MP 2×2 Remosaic） |
| `M02` / `M03` | `4080×3072@30` | RAW10 / 1流 / 4×4 | `128×` | `[0,35,36,45,8,26]` / `[0]` | `PHOTO_V2H2` / `PROTRAIT` / `RAWVIDEONR` / `VIDEO4330`（默认 4:3 拍照主档） |
| `M04` | `4080×3072@30` | RAW10 / **2流** / 4×4 | `128×` | `[8]` | `SHDR2_V2H2`（4×4 Binning 双曝光 DOL2） |
| **`M05`** | `4080×3072@30` | RAW10 / 1流 / 2×2 | `64×` | `[10,17]` | **`ROIREMOSAIC` / `22HWREMOSAIC` / `22SWREMOSAIC`**（**2× ISZ ≈ 170mm 拍照**，`PreviewRoiQuadSensorMode=5`） |
| **`M06`** / **`M07`** | `4080×3072@30` | RAW10 / 1流 / 1×1 | `16×` | `[0]` / `[10,17]` | **`44SATREMOSAIC_SNAPSHOT` / `44HW/44SWREMOSAIC`**（**4× ISZ ≈ 340mm 原生 1×1 裁切**；`M06` 为线性 `[0]` 极易直通！） |
| **`M08`** | `4080×3072@60` | RAW10 / 1流 / 4×4 | `128×` | `[26]` | **`VIDEO4360`**（**85mm 4:3 Open-Gate 60fps**） |
| `M09` / **`M10`** | `4080×2616@30` | RAW10 / 1流 / 4×4 & 2×2 | `128×`/`64×` | `[0]` / `[10,4]` | `VIDEO1610_V2H2` / **`VIDEO161030_V2H2_ROIHWREMOSAIC`**（30fps 普通 / **2× ISZ 视频**） |
| **`M11`** / `M15` / `M25` | **`4K@120`** / `1080p@240` / `720p@480` | RAW10 / 1流 | `128×` | `[1]` | **`4KHFR`** / `HFR`（85mm 4K120 / 240 / 480fps） |
| **`M12`** | `4080×2296@60` | **RAW14** / 1流 / 4×4 | `128×` | `[19]` | **`DCGHDR60_V2H2_LOG`**（**85mm 4K60 片上融合 RAW14 DCG**，`0x0B30=0x010F`） |
| `M13` | `2560×1920@30` | RAW10 / 1流 / 2×2 | `128×` | `[0]` | 辅摄/缩略低分辨率档 |
| `M16` / **`M17`** | `4080×2296@60` | RAW10 / 1流 / 4×4 & 2×2 | `128×`/`64×` | `[0]` / `[10,4]` | `VIDEO16960_V2H2` / **`VIDEO16960_V2H2_ROIHWREMOSAIC`**（60fps 普通 / **2× ISZ 视频**） |
| **`M18`** | `8160×6144@24` | RAW10 / 1流 / 2×2 | `64×` | `[17,4,48]` | **`DNGSATREMOSAIC` / `DNGHWREMOSAIC`**（**85mm 50MP 专业 DNG**） |
| `M19` | `2040×1536@120` | RAW10 / 1流 / 8×8 | `128×` | `[37]` | `FUNMOTION`（120fps 趣味运动） |
| **`M21`** / **`M22`** | `4080×2616@30` / `4080×2296@60` | RAW10 / **2流** / 4×4 | `128×` | `[19]` | **`DCGHDR1_4`** / **`DCGHDR16960_1_4`**（**85mm 30/60fps Split DCG**，`0x0B30=0x0109`） |
| **`M23`** | `4080×2616@30` | **RAW14** / 1流 / 4×4 | `128×` | `[19]` | **`DCGHDR30_V2H2_LOG`**（**85mm 30fps 片上融合 RAW14 DCG**，`0x0B30=0x010F`） |
| `M24` / `M26` | `3472×2600@55` / `@27` | RAW10 / 2流 & 1流 | `64×`/`128×` | `[21,4]`/`[0,8]` | `SPORT_V2H2_CROP_SHDR`（2× ISZ 运动裁切 DOL2 55fps）/ `SPORT_V2H2_CROP` |
| **`M27–M38`** | 对应 `M02/04/05/01/07/08/09/10/16/17/21/22` | 与内摄镜像（开启外挂增距镜翻转/标定参数） | 同左 | 同左 | **`*_ExternalTele` 全套 12 档**（外挂 2.35× 蔡司增距镜：`M27` 拍照、`M28` DOL2、`M29` 2× ISZ、`M30` 50M、`M31` 4× ISZ、`M32` 4:3 60fps、`M33/35` 30/60 视频、`M34/36` 2× ISZ 视频、**`M37/38` 外挂 Split DCG 30/60fps**） |

### 3.5 前置 `CamID=1`（50MP `S5KJN1`，全部 7 档 `M00–M06`）

| `Mode` | 分辨率 × FPS | 位深 / Bin | AG 上限 | `caps` 码 | 对应场景 |
|---|---|---|---|---|---|
| `M00` | `8160×6144@10` | RAW10 / 1×1 | `64×` | `[4]` | `REMOSAIC`（前置 50MP 全像素） |
| `M01` | `4080×3072@30` | RAW10 / 2×2 | `64×` | `[0]` | `PHOTO`（前置默认 4:3 拍照） |
| `M02` / `M03` | `4080×2616@30` / `4080×2296@30` | RAW10 / 2×2 | `64×` | `[0]` | `VIDEO1610` / `VIDEO169`（前置 30fps 视频） |
| **`M04`** | `3840×2160@60` | RAW10 / 2×2 | `64×` | `[0,32]` | `VIDEO161060` / `4K60`（前置 4K60 视频） |
| `M05` | `2040×1536@30` | RAW10 / 4×4 | `64×` | `[23]` | `FD`（人脸解锁 `FACEUNLOCK` 专用档） |
| `M06` | `2040×1136@30` | RAW10 / 4×4 | `64×` | `[0]` | 低分辨率 16:9 辅流 |

---

## 四、`PD2454.json` 完整 320 条规则与全场景私有会话总表

### 4.1 全部 7 大 `AppType` 路由分组（`libVivoModeSelector.so app_types[] @ 0x1C1C8` 45 项实证）

| `PD2454.json` 分组 | 规则条数 | 命中条件（`VivoHidlInterface::GetAppType()`） | 涵盖 `Result` 范围 |
|---|---|---|---|
| **Group 0 (`vivo`)** | **257 条** | `AppType = 1 ("vivo")`（原厂相机） | 91 种 `Result`（覆盖全拍照/录像/人像/运动/高像素/ISZ/DCG/LN2/3D/增距镜/蓝图双芯 `CamID=6`） |
| **Group 1 (`ENGINEER`)** | **40 条** | `AppType = 5 ("ENGINEER")`（工程模式） | 22 种 `Result`（含 `22/44 SW/HW REMOSAIC`、`GC1_MIPITEST`、`ICRTB`、`ROISHDR2` 等） |
| **Group 2 (`FACEUNLOCK`)** | 1 条 | `AppType = 17/22` | `FD`（前置 `M05`） |
| **Group 3 (`VOLTE`)** | 1 条 | `AppType = 64` | `VIDEO1610` |
| **Group 4（31 项第三方 + `DEFAULT`）** | **13 条** | **`DEFAULT`(2)**、`WEIXIN`(8)、`QQ`(4)、`KUAISHOU`(9)、`DOUYIN`(35)、`PROTAKE`(23)、`TIKTOK`(25)、`TAOBAO`(128)、`WHATSAPP`(18)、`INSTAGRAM`/`FACEBOOK`/`LINE`/`MEIYAN`/`DINGDING`/`PINDUODUO` 等共 31 项 | `PHOTO`/`PHOTO_V2H2`/`VIDEO1610`/`VIDEO169`/`SupportedThirdParty`/`SupportedThirdParty_V2H2`/**`DCGHDR1_4`**（`seamlessMode=4` 触发！） |
| **Group 5 (`QQ`)** | 3 条 | `AppType = 4 ("QQ")` | 前置 4:3→`PHOTO`，16:10/16:9→`VIDEO1610` |
| **Group 6 (`!vivo`)** | **3 条** | **任意非原厂相机 App**（含所有第三方 `DEFAULT`） | `fps=50/60 & Ratio<=1400` → **`VIDEO4360`**（4:3 60fps Open-Gate）；`fps=50/60 & Ratio>1400` → `VIDEO161060`；`fps>=120` → **`HFR`**（4K120/240/480） |

### 4.2 全部 `UIMode`（`com.vivo.current_ui_module`）完整字典（`PD2454.json` + `VivoTuningmodeFeature.json` 实证）

| `UIMode` 值 | 对应相机模式 | `UIMode` 值 | 对应相机模式 | `UIMode` 值 | 对应相机模式 |
|---|---|---|---|---|---|
| `0` | 前置人像 / 自拍 | `25` | 工程/特殊拍照测试模式 | `59` | 移轴摄影 (`TSPhoto`) |
| **`1`** | **普通拍照** | **`29`** | **高像素模式（50M/200M）** | **`64`** | **电影人像（2.39:1 / 蓝图双芯）** |
| **`3`** | **普通录像（含 LOG / Auto-HDR / 8K）** | **`31`** | **人像模式（含运动人像 / LivePhoto）** | `66` | 水下录像 |
| **`7`** | **夜景模式** | `32` | 超级月亮模式 | **`67, 68`** | **3D 空间拍照 / 空间视频** |
| `11` | 慢动作 (`SlowMotion`) | `34` | 超微距模式 | **`69, 70`** | **舞台录像 / 舞台拍照** |
| `12` | 延时摄影 (`TimeLapse`) | **`35`** | **运动抓拍（DOL2 / 趣味运动）** | **`71`** | **人文街拍 (`Humanistic`)** |
| `13` | 超清文档 | `39` | 慢门摄影 (`Slowshutter`) | `74` | 风光模式 (`Scenery`) |
| **`16`** | **专业拍照（含 ProRAW / DNG）** | **`51`** | **专业录像（含 LOG RAW14）** | **`77`** | **外挂 2.35× 蔡司增距镜 · 拍照** |
| `24` | AR 萌拍 | `53` | 双视野录像 | **`78`** | **外挂 2.35× 蔡司增距镜 · 录像** |
| — | — | `57` | 美食模式 | — | — |

### 4.3 关键辅助控制 Tag 值域字典（`PD2454.json` 全量实证）

- **`vcf.parameter.seamlessMode`（单值或数组：`[0]`/`[12]`/`[24]` 模式码，`[4]`/`[16]`/`[28]` 镜头槽 `3=主摄 4=超广 5=潜望`）**：
  - `1` = 常规 Binning；`2` = 高像素/Remosaic；`3` = `ROI`（2× ISZ 拍照/视频）；**`4`** = **双流 HDR**（`EnableDCGHDR=1` → 2×RAW10 Split DCG，`EnableDCGHDR=0` → DOL2）；`5, 6` = `SHDR2`（双曝运动）；**`13`** = **`PHOTOLN2`**（LN2 低噪）；`258` = `MARCOTELE_SAMLL`；`259` = `DNG` 全像素；**`769`** = **`44SATREMOSAIC_SNAPSHOT`**（潜望 4×4 十六合一）；**`1280` (`0x500`)** = **`ROISHDR2`**（ISZ + DOL2）。
- **`vivo.control.eis.config.enable` (`EISMode`)**：`0/1/4/9/12/14/16/18/19` = 常规视频/标准防抖；`2, 3` = 超级防抖 (`SuperEis` → 4:3 `VIDEO4330/4360`)；`6, 7, 15` = 超级防抖/运动防抖扩展；`10` = 地平线防抖 (`HorizonIS` → `SKYLINEEIS`)；`24` = 人像希区柯克变焦。
- **`com.vivo.MultiCameraBokehSelectSessionId`**：`11` = `FOODMODE2X` / `PROTRAIT2XL/2XM`；`15` = `PROTRAIT3X` / `SHDR2_V2H2`；`18` = `PROTRAIT2X`。
- **`vivo.control.motionCaptureMode`**：`2` = 运动抓拍 (`SPORT_V2H2_CROP_SHDR` / `PHOTO`)；`3` = `FUNMOTION`（120fps 趣味运动）；`4` = `SPORT_V2H2_CROP`（55fps 裁切运动）。
- **`vivo.control.EngineerRemosaicMode`**（仅 `ENGINEER`）：`1` = `22SWREMOSAIC`；`2` = `22HWREMOSAIC`；`3` = `44SWREMOSAIC`；`4` = `44HWREMOSAIC`。

### 4.4 全场景私有会话路由总表（按功能大类完整覆盖全部 320 条规则）

| 功能大类 | 具体场景 | 适用镜头 (`ID`) | 触发条件（`UIMode` + 关键 Vendor Tags + 流条件） | `PD2454.json` Result | 物理模式号 (`ID0 / ID2 / ID3 / ID1`) |
|---|---|---|---|---|---|
| **常规拍照 & 暗光** | 标准拍照 / 夜景 / 文档 / 舞台 / 风光 | `0 / 2 / 3 / 1` | `UIMode=1/7/13/70/74`（`fps<=30`, `4:3`） | `PHOTO` / `PHOTO_V2H2` | `M01` / `M01` / `M02` / `M01` |
| **常规拍照 & 暗光** | **`LN2` 暗光低噪** | `0 / 2` | `UIMode=1/7/13/70/74/77/31/71` + `seamlessMode[4]=3/4, [0]=13` | `PHOTOLN2` | **`M06`** / **`M17`** / — / — |
| **常规拍照 & 暗光** | 拍照双曝光 DOL2 | `0 / 2 / 3` | `UIMode=1/7/31/35/71` + `seamlessMode=4/5/6` (`EnableDCGHDR=0`) | `SHDR2` / `SHDR2_V2H2` | `M02` / `M02` / `M04` / — |
| **高像素 & 专业 RAW** | 50MP 普通高像素 / 变焦 Remosaic | `0 / 2 / 3 / 1` | `UIMode=29` 或 `ai_highresolution=1` / `satAppControlInfo[4]=1,2` / `seamless.remosaic.enable=1` | `SATREMOSAIC` / `REMOSAIC` | `M00/04` / `M00/04` / `M01/14/20` / `M00` |
| **高像素 & 专业 RAW** | **200MP 真全像素 / 超高像素** | `3` (`HP9`) | `UIMode=29` + `SCENARIO=12` + `16320×12288`（或 `ultra_highresolution=1` → `SWREMOSAIC` 50M） | `FULLSATREMOSAIC` / `SWREMOSAIC` | — / — / **`M00`** (200M) / `M01` (50M) |
| **高像素 & 专业 RAW** | **专业模式全像素 DNG / ProRAW** | `0 / 2 / 3` | `UIMode=16` + `seamlessMode=259` 或 `is_ProRaw_on=1` | `DNGSATREMOSAIC` / `DNGHWREMOSAIC` | **`M13`** / **`M11`** / **`M18`** / — |
| **光学裁切 ISZ** | **2× ISZ 拍照（主摄 70mm / 潜望 170mm）** | `0 / 2 / 3` | `seamlessMode=3`（主/广 `1×1`；潜望 `2×2`） | `ROIREMOSAIC` / `ROIHWREMOSAIC` | **`M07`** / **`M21`** / **`M05`** / — |
| **光学裁切 ISZ** | **4× ISZ 拍照（潜望 340mm 原生 1×1）** | `3` (`HP9`) | `seamlessMode=769`（或 `ENGINEER` `EngineerRemosaicMode=3/4`） | `44SATREMOSAIC_SNAPSHOT` | — / — / **`M06 / M07`** / — |
| **光学裁切 ISZ** | **2× ISZ + DOL2** | `0 / 2` | `seamlessMode[0]=1280` (`0x500`) | `ROISHDR2` | **`M03`** / **`M03`** / — / — |
| **光学裁切 ISZ** | **潜望 2× ISZ 30 / 60fps 视频** | `3` (`HP9`) | `UIMode=3/51` + `EnableAutoHDR=1` + `seamlessMode[4]=5, [0]=3` | `VIDEO161030_V2H2_ROIHWREMOSAIC` / `VIDEO16960_V2H2_ROIHWREMOSAIC` | — / — / **`M10`** (30f) / **`M17`** (60f) |
| **DCG / HDR 视频** | **LOG 录像 30 / 60fps（片上 RAW14 DCG）** | `0 / 2 / 3` | `UIMode=3/51` + `EnableAutoHDR=0` + **`EnableSHDR=1`** + **`EnableHDRDCGMode=2`** | `DCGHDR30_LOG` / `DCGHDR60_LOG` / `DCGHDR30/60_V2H2_LOG` | **`M12/M05`** / **`M10/M05`** / **`M23/M12`** / — |
| **DCG / HDR 视频** | **Auto-HDR 录像 30 / 60fps（2×RAW10 Split DCG）** | `0 / 2 / 3` | `UIMode=3/51` + `EnableAutoHDR=1` + `SCENARIO=4/9` + `EnableDCGHDR=1` + `seamlessMode=4` | `DCGHDR1_4` / `DCGHDR60_1_4` / `DCGHDR16960_1_4` | **`M09/M11`** / **`M07/M09`** / **`M21/M22`** / — |
| **DCG / HDR 视频** | **HDR10+ / 杜比视界录像** | `0 / 2 / 3` | `vivo.control.hdr10_plus_enable=1` 或 `HDRVideoMode=1` | `HDR10+` / `DolbyVision`（走 **DOL2** 非 DCG） | `M02` / `M02` / `M04` / — |
| **DCG / HDR 视频** | 3D HDR 视频 / 夜景 RAW 视频降噪 | `0 / 2 / 3` | `vivo.control.3dhdr_enable > 0`；`vivo.control.videoNight = 1/11` | `3DHDR` / `RAWVIDEONR` | `M08` / `M06` / `M02` / — |
| **常规 / 防抖 / 高速视频** | 16:10 30 / 60fps 普通视频 | `0 / 2 / 3 / 1` | `UIMode=3/51/12/66` + `EISMode ∈ {0,1,4,9,12,14,16,18,19}` | `VIDEO1610` / `VIDEO161060` / `VIDEO16960_V2H2` | `M08/M10` / `M06/M08` / `M09/M16` / `M02/M04` |
| **常规 / 防抖 / 高速视频** | **4:3 Open-Gate 30 / 60fps（超级防抖）** | `0 / 2 / 3` | `EISMode ∈ {2,3}`（或第三方 `!vivo` `fps=50/60 & Ratio<=1400`） | `VIDEO4330` / **`VIDEO4360`** | `M19/`**`M20`** / `M18/`**`M19`** / `M02/`**`M08`** / — |
| **常规 / 防抖 / 高速视频** | 地平线防抖 (`HorizonIS`) | `0 / 2 / 3` | `EISMode == 10` | `SKYLINEEIS` | `M01` / `M01` / `M02` / — |
| **常规 / 防抖 / 高速视频** | **原生 8K 30fps 视频** | `2 / 3` | `UIMode=3/51` + `EnableAutoHDR=0` + `7680×4320` / `8192×4608` | `REAL_8K` / `8K` | — / **`M20`** (`8192×4608`) / `M01` / — |
| **常规 / 防抖 / 高速视频** | **4K 120fps / 1080p 240fps / 720p 480fps** | `0 / 2 / 3` | `UIMode=3/11/51`（或 `!vivo`）`fps >= 120` | `4KHFR` / `HFR` | **`M16`**/`M15`/`M23` / **`M14`**/`M13`/`M30` / **`M11`**/`M15`/`M25` / — |
| **人像 / 电影 / 蓝图双芯** | 1×/2×/3× 人像 & 美食 & 人文 | `0 / 2 / 3` | `UIMode=31/71/57` + `MultiCameraBokehSelectSessionId=11/15/18`（高像素加 `portrait_high_resolution=1`） | `PROTRAIT1X/2X/2XL/2XM/3X` / `FOODMODE2X` | `M01/M18` / `M01/M16` / `M02/M05` / — |
| **人像 / 电影 / 蓝图双芯** | **电影人像 & 蓝图双芯 V3+/VS1 虚化** | `0 / 2` + `nova327` | `UIMode=64` + `ic.effect > 0` / `reprocessMode=2` | `ICRTBFHD` / `ICRTBUHD` / `ICRTBMOVIE` / `ICRTBUHDMOVIE` / `ICRTBROIREMOSAIC` | `nova327 M01–M04`（3×RAW8 45/90fps） |
| **运动 / 微距 / 空间 / 特种** | 运动抓拍 / 120fps 趣味运动 | `0 / 2 / 3` | `UIMode=35` + `motionCaptureMode=2/3/4` 或 `seamlesscontrol=3` | `SPORT` / `SPORTROI` / `SPORT_V2H2_CROP(_SHDR)` / `FUNMOTION` | `M02/M07/M21` / `M02/M21` / `M24/M26/M19` / — |
| **运动 / 微距 / 空间 / 特种** | 长焦/超广微距 | `0 / 2 / 3` | `UIMode=34` 或 `capture.microMode=2` + `seamlessMode=258/3` | `MARCOTELE` / `MARCOTELE_SAMLL` / `ROIHWREMOSAIC_MAROTELE` | `M01/M07` / `M01` / `M02/M05` |
| **运动 / 微距 / 空间 / 特种** | **3D 空间拍照 / 空间视频 60fps** | `0 + 2` | `UIMode=67 / 68` | `3DCAMERA2X` / `3DVIDEO60` / `3DVIDEO6016_10` | `M24/M22/M10` + `UW M24–M26` |
| **运动 / 微距 / 空间 / 特种** | **外挂 2.35× 蔡司增距镜（拍照/录像）** | `3` (`HP9`) | **`UIMode=77`**（拍）/ **`78`**（录）+ 对应 `EnableSHDR/EnableAutoHDR/seamlessMode` | `*_ExternalTele` 全套 22 种 Result | **`M27–M38`**（含 `M37/M38` 外挂 Split DCG） |
| **运动 / 微距 / 空间 / 特种** | 低功耗 / 人脸解锁 / 蓝图外挂 ISP | `0 / 1 / 6` | `LowPowerUse`；`AppType=FACEUNLOCK`；`CamID=6` | `LowPowerUse` / `FD` / `GC1_NORMAL` | `ID0: M17` / `ID1: M05` / `ID6: M00/M02` |
| **第三方官方白名单** | **普通第三方 `DEFAULT` Split DCG** | `0 / 2` | `AppType=DEFAULT` + `fps<=30` + **`vcf.parameter.seamlessMode=4`** | **`DCGHDR1_4`** (`L2766`) | **`M09`** / **`M07`** / — / — |
| **第三方官方白名单** | 微信 / 快手 / 抖音视频 DCG 自动注入 | `0 / 2` | `AppType ∈ {8,9,35}` + `EnableDCGHDR=1` + `seamlessMode=4`（VCH 自动写 `EnableHDRDCGMode=4` + `2exp`） | **`DCGHDR1_4`** | **`M09`** / **`M07`** / — / — |
| **第三方官方白名单** | **任意非原厂 `!vivo` 4:3 60fps & 4K120** | `0 / 2 / 3` | `fps=50/60 & Ratio<=1400` → `VIDEO4360`；`fps>=120` → `HFR` | `VIDEO4360` / `HFR` | **`M20/M16`** / **`M19/M14`** / **`M08/M11`** / — |

---

## 五、VCF 完整 65 个 `SceneMode` 流拓扑总览（`StreamConfigInfo.xml` + `StreamConfigInfo_base.xml`）

在进入高通 CHI 之前，vivo VCF 层会按请求自动归类到以下 **65 个 `SceneMode`**，决定内部同时开辟哪些 RAW10 / RAW16 / P010 Gainmap / QCFA / HCFA(200M) / YUV / 蓝图双芯 HWC 流：

- **常规拍照与多摄 SAT（10 个）**：`SCENE_SAT`（52 流：含 `REAL_RAW_*` + `REAL_SHORTEX_RAW_*` 长短曝 + `QCFA` + `OFF_PREISP_RAW_16B` + `P010 Gainmap`）、`SCENE_EXTENSION_SAT`（34 流）、`SCENE_NORMAL`、`SCENE_NORMAL_AIGC`、`SCENE_NORMAL_SINGLE_NILEIS`、`SCENE_FRONT`（23 流）、`SCENE_SHDR_SNAPSHOT`、`SCENE_MULTIEXP`、`SCENE_SAT_SLOWSHUTTER`、`SCENE_SLOWSHUTTER`
- **高像素 / 专业 / SuperRAW（5 个）**：`SCENE_HIGHRES`（含 `REAL_RAW_TELE_QCFA_OUT` 50M + **`REAL_RAW_TELE_HCFA_OUT` 200M**）、`SCENE_QCFA`、`SCENE_PROFESSION`（27 流）、`SCENE_SUPER_RAW`（27 流）、`SCENE_SUPERMOON`
- **人像 / 虚化 / 蓝图双芯 IC（12 个）**：`SCENE_BOKEH`、`SCENE_BOKEH_ZOOM`（49 流）、`SCENE_BOKEH_HIGH_RES`（22 流）、`SCENE_BOKEH_MOON`、`SCENE_SAT_BOKEH`、`SCENE_IC_V_OL`（10-bit `P010` 蓝图双芯在线）、`SCENE_IC_PORTRAIT_OL`、`SCENE_IC_PORTRAIT_OL_4K`、`SCENE_IC_PORTRAIT3_OL`、`SCENE_IC_REPROCESS_OL`、`SCENE_IC_REPROCESS_BEAUTY_OL`、`SCENE_SAT_PORTRAIT3_BEAUTY` / `SCENE_SINGLE_PORTRAIT3_BEAUTY`
- **视频 / 专业录像 / RAW 视频 / 插帧超分（15 个）**：`SCENE_SINGLE_VIDEO`、`SCENE_SINGLE_VIDEO_INPLACE`、`SCENE_SINGLE_VIDEO_NORTYP`、`SCENE_VSS_SINGLE_VIDEO_NORTYP`、`SCENE_VSS_SINGLE_VIDEO_INPLACE`、`SCENE_SINGLE_VIDEO_BLUR`、`SCENE_VIDEO_DIMENSION`、`SCENE_SAT_VIDEO`、`SCENE_SAT_VIDEO_INPLACE`、`SCENE_SAT_VIDEO_NORTYP`、`SCENE_SAT_VIDEO_AISEGMENT`、`SCENE_SAT_VIDEO_ALGO_MEMC`、`SCENE_RAW_VIDEO_ALGO_MEMC`、`SCENE_RAW_VIDEO`、`SCENE_ADVANCED_VIDEO` / `SCENE_SAT_ADV_VIDEO` / `SCENE_VIDEO_FAST` / `SCENE_SAT_VIDEO_FAST` / `SCENE_SAT_VIDEO_AI_SUPER_HD`
- **3D 空间 / 水下 / 全景（6 个）**：`SCENE_SPATIAL_CAPTURE`、`SCENE_SPATIAL_VIDEO`、`SCENE_SPATIAL_VIDEO2_0`、`SCENE_UNDERWATER_PHOTO`、`SCENE_VIDEO_UNDERWATER_PHOTO`、`SCENE_PANORAMA_STICKER`
- **第三方 App 专用（5 个）**：`SCENE_3RD_APP_BEAUTY`、`SCENE_3RD_APP_BEAUTY_2`、`SCENE_3RD_APP_BEAUTY_VIDEO`、`SCENE_3RD_APP_SINGLE_HDR`、`SCENE_3RD_ENG_SAT`
- **工程产线（4 个）**：`SCENE_FRONT_ENGINEER`、`SCENE_BOKEH_ENGINEER`、`SCENE_IC_ENGINEER`、`SCENE_PREISPTX2_ENG`

---

## 六、官方注册的全部 68 个 vivo Session Keys + 高通 QTI Session Parameters 清单

### 6.1 `libvchinterface.so @ 0xA4A00` 官方注册的 68 个 vivo Session Keys（100% 穷举）

> `VchStaticInfo::SetVivoCustomAvailableSessionKeys` 在开机枚举静态元数据时，将以下 **68 个键**逐一写入 `ANDROID_REQUEST_AVAILABLE_SESSION_KEYS`：

| 分类 | 官方注册的完整 Session Key（`[索引]` + `section.tag`） | 核心用途 |
|---|---|---|
| **传感器模式 / DCG / LN2 / HDR** | `[39] vivo.control.forceSensorMode` · `[52] vivo.control.EnableDCGHDR` · `[53] vivo.control.enableln2` · `[19] vivo.control.3dhdr_enable` · `[26] vivo.control.SportStagger` · `[35] vivo.control.MultiSportStagger` · `[51] vivo.control.session.seamlesscontrol` | **直锁物理模式 `M00–M38`**、DCG HDR、LN2 低噪、3D HDR、运动双曝光 DOL2、无缝切模控制 |
| **高像素 / ProRAW / 工程 Remosaic** | `[16] vivo.control.is_ProRaw_on` · `[47] vivo.control.ultra_highresolution` · `[48] vivo.control.ai_highresolution` · `[49] vivo.control.advance_fullsize` · `[50] vivo.control.portrait_high_resolution` · `[67] vivo.control.EngineerRemosaicMode` · `[13] vivo.control.engineer` · `[60] vivo.control.is_engmode_multicam_sat` | 50M/200M 高像素、ProRAW、人像高像素、工程 2×2/4×4 SW/HW Remosaic |
| **UI 场景 / 拍摄模式** | `[02] com.vivo.current_ui_module` · `[33] vivo.capability.capture.microMode` · `[36] vivo.control.motionCaptureMode` · `[38] vivo.control.supermoon_preview_mode` · `[54] vivo.control.scenery.subfunction` · `[55] vivo.control.session.uiSwitch_state` · `[63] vivo.control.aigcOn` · `[64] vivo.control.is_support_livephoto` | 26 种 `UIMode`、微距、运动/趣味运动、月亮、风光、舞台开关、AIGC、实况照片 |
| **视频 / 防抖 / 电影人像 / 蓝图双芯** | `[01] vivo.control.eis.config.enable` · `[62] vivo.control.eis.enhance` · `[03] vivo.control.videoalgotype` · `[11] vivo.control.videoNight` · `[18] vivo.control.videoFrameRate` · `[23] vivo.control.videoNrFrame` · `[61] vivo.control.videoMode` · `[28] vcf.parameter.videoDimension` · `[56] vivo.control.movie_portrait_version` · `[57] vivo.control.movie_videoeditor4K` · `[24] vivo.control.ic.scene` · `[41] vivo.control.ic.effect` · `[42] vivo.control.ic.effectParams` · `[37] vivo.control.session.vlogEffect` · `[43] vivo.control.videorecord.rotation` · `[44] vivo.control.video.mirror` | EIS 档位、夜景视频、4K 电影人像、蓝图双芯场景/特效参数、Vlog |
| **多摄 SAT / 虚化 / 流映射 / VCF 控制** | `[08] com.vivo.MultiCameraBokehSelectSessionId` · `[09] com.vivo.MultiCameraSATSelectSessionId` · `[00] vivo.control.snapshotYuvStreamMap` · `[15] vcf.parameter.SnapshotJpegStreamMap` · `[06] vivo.control.streamsUsage` · `[12] vivo.control.isSingleCamDuoOut` · `[20] vcf.parameter.vcfBypassFlag` · `[34] vcf.parameter.lastNode` · `[29] vivo.control.enableQcomSolution` · `[45] vivo.control.HalBufferManagerMode` · `[40] vivo.control.reprocessMode` · `[58] vivo.control.reprocess.lens.facing` · `[65] vivo.control.reprocess_cameratype` · `[66] vivo.parameter.colorAndDataSpace` | 多摄虚化/SAT 会话 ID、**VCF 旁路标志**、高通方案直通、流映射、后处理重处理与色域空间 |
| **其他控制与调优参数** | `[04] vivo.control.autozoomswitch` · `[05] vivo.control.coverdetect` · `[07] vivo.control.filmSize` · `[10] vivo.control.widthRatioForSpecialInputFormat` · `[14] vivo.control.lotAlgo.enable` · `[17] vivo.control.is_motion_autofocus` · `[21] vivo.control.aiae.enable` · `[22] vivo.control.shot2shotCaptureStrategy` · `[25] vivo.control.twoPassNRSupport` · `[27] vivo.control.enableSingleBlurJPEGPack` · `[30] vivo.control.echo.mode` · `[31] vivo.parameter.aeLuxIndexValue` · `[32] vivo.parameter.init_fallbackMask` · `[46] vivo.control.watermark.enable` · `[59] vivo.control.beauty.processMode` | 追焦、画幅、防遮挡、美颜、水印、两阶段降噪、初始回退掩码 |

### 6.2 配套的高通 QTI & VCF 关键 Session Parameters（必须与上表联动）

| 完整 Tag 名称（`section.tag`） | 类型 | 核心作用 |
|---|---|---|
| **`org.codeaurora.qcamera3.sessionParameters.EnableHDRDCGMode`** | `INT32` | 高通原生 DCG 模式：`0`=关、`1`=12b、**`2`=14b 片上融合**、**`3`=10b Split DCG**（普通第三方开 DCG 必传！） |
| **`org.codeaurora.qcamera3.sessionParameters.EnableSHDR`** | `INT32` | 开启 SHDR / LOG RAW14 / DOL2 管线（`1`=开） |
| **`org.codeaurora.qcamera3.sessionParameters.EnableAutoHDR`** | `INT32` | 开启无缝 Auto-HDR（`1`=开，配 Split DCG / 2× ISZ 视频） |
| **`org.codeaurora.qcamera3.sessionParameters.HDRVideoMode`** | `INT32` | 杜比视界视频（`1`=开） |
| **`org.codeaurora.qcamera3.sessionParameters.EnableMFHDR`** | `INT32` | 多帧 HDR 使能（`>0` 触发 `4k60` 分支） |
| **`org.codeaurora.qcamera3.sessionParameters.dynamicFPSConfig`** | `INT32` | 无缝 SHDR 动态帧率配置 |
| **`vcf.parameter.seamlessMode`** | `INT32` / `INT32[]` | 无缝模式码（`1`=Bin、`2`=高像素、`3`=2×ISZ、**`4`=Split DCG/DOL2**、**`13`=LN2**、`259`=DNG、**`769`=4×4**、`1280`=ISZ+DOL2） |
| **`vivo.control.hdr10_plus_enable`** | `INT32` | HDR10+ 视频开关（`1`=开，走 DOL2） |
| **`vivo.control.satAppControlInfo`** | `INT32[]` | 多摄 SAT 控制数组（`[4]=1/2` 触发 `SATREMOSAIC`） |
| **`vivo.control.seamless.remosaic.enable`** | `INT32` | 无缝 Remosaic 开关（`1`=开） |
| **`org.quic.camera.inSensorZoom.InSensorZoomState`** | `INT32` | 高通 ISZ 状态切换 |
| **`org.quic.camera.customsensormode.CustomizedSensorModeInfo`** | `BYTE[]` | 高通自定义传感器模式覆写结构 |

---

## 七、无 Root 第三方 App 调起实战速查与避坑指南（含 MotionCam RAW16 实证）

普通第三方 Camera2 App 在不 Root、不改系统分区的前提下，共有 **3 条经二进制证实的调起通道**；**务必区分「RAW16 直出 App（如 MotionCam）」与「YUV/ISP 视频 App」，两者的管线参数截然相反！**

### 7.1 MotionCam 等 RAW16 直出 App 实战与避坑（含 X200U vs X300U 真机实证 + 机器码死锁剖析）

- **全链路透传实锤（`vivo.control.forceSensorMode` 本身无任何前置白名单限制）**：
  1. **VendorTag 公开白名单**：`camera.qcom.so @ 0x505398 / 0x92e6a0`（`FilterVendorTagSectionData`）已将 `("vivo.control", "forceSensorMode")` 显式列入公开白名单，`libvchinterface.so @ 0xA4A00`（`[39]`）已注册为官方 Session Key；
  2. **VCF 完整透传**：`libvcf_camera_aidl_device.so::convertFromAidl` → `libvcf_configure.so::StreamHandlerBase::generateConfigInfo`（`@ 0x350d8`）→ `StreamHandlerQcomBase::getSessionParams` → `libvcf_platform.so::DataConverter::convertToLegacy`（`@ 0x24e8a4`）→ `OfflineInterfaceHelper_V2::createAndroidMetadata` 原样拷贝全部 `sessionParams` 至 `camera3_stream_configuration->session_parameters`；
  3. **CHI 最高优先级直通**：`ExtensionModule::InitializeOverrideSession`（`@ 0x3de4b8`）建管线前完整克隆 `session_parameters`；随后 `Pipeline::CreateDescriptor` → `FindBestSensorModeForVivoCamera`（`@ 0x485650`）→ `VChxSensorModeSelectHelper::FindBestSensorMode`（`@ 0x4919e8`）**在进入第三方选模 `FindBestSensorModeForThirdPartyApp` 之前**即无条件优先读取 `vivo.control.forceSensorMode`（`INT32`）并直接返回 `&pSensorModes[val]`，**不校验 `AppType`、`UIMode`、`EnableSHDR` 或 `EnableHDRDCGMode`**。
  4. **❌ 严禁在 RAW16 App 里同时叠加 `EnableSHDR = 1` 或 `EnableHDRDCGMode = 2`**：强行叠加 `EnableSHDR = 1` 会把 CHI 拉进多曝光 SHDR/YUV 视频 FeatureGraph（与 `RAW_SENSOR` 冲突），且 `ExtensionModule::SetDeviceHDRDCGMode @ 0x401570` 还会因缺少 `numHDRexposure = 2` 直接拒掉。
  5. **Camera ID 注意事项**：必须开启「搜索隐藏镜头」并选择**独立物理单摄 ID**（避开逻辑多摄 SAT ID `0`，否则多颗传感器同时强切同一序号会互相冲突），且在 MotionCam 中必须勾选 **`isSessionKey = true`**、`valueType = "i32[]"`、`sessionOpMode = 0`。

- **🚨 【重大实战案例】为什么 vivo X300 Ultra 无 Root 能开 MotionCam RAW16 DCG，而 X200 Ultra (`PD2454`) 无 Root 却撞死锁？**
  - **真机反馈 + 机器码实锤根因（`camera.qcom.sm8750.so @ 0x478a60..0x478a70`）**：
    ```asm
    ; camera.qcom.sm8750.so @ 0x478a60..0x478a70
    478a60: adds w3, w1, #0x1     ; w3 = 传感器模式实际高度 (lastLine - firstLine + 1)
    478a68: cmp  w3, w24          ; 与 App 请求的 RAW 输入高度做【严格相等】比较！
    478a6c: b.eq 0x478bd4         ; 仅当完全相等时放行，否则直接报错：
                                  ; [ERROR] Mismatch between input [4096 * 3072] and sensor dimensions[4096 * 2632]
    ```
  - **两代机型硬件模式表 × HAL 能力表对照**：

| 对比维度 | vivo X300 Ultra (`V2547A`，真机可用) | vivo X200 Ultra (`PD2454`，无 Root 死锁) |
|---|---|---|
| **HAL 对第三方开放的 `RAW_SENSOR` 尺寸** | 仅 4:3（主 `4080×3064`、超广 `4096×3072`、长焦 `4080×3072`、前摄 `4096×3072`） | 仅 4:3（主/超广 `4096×3072`、长焦 `4080×3072`；**不向第三方开放 `4096×2632` / `4096×2304` 的 RAW 流**） |
| **驱动内片上融合 DCG 模式宽高比** | **4 颗镜头全部具备 4:3 满画幅 DCG 模式**（与 `RAW_SENSOR` 尺寸 1:1 严丝合缝） | **全机 110 档无一档 4:3 RAW14 DCG**——主/超广/长焦 6 档全部是 **16:10（`2632`/`2616`）或 16:9（`2304`/`2296`）** |
| **CamX IFE 校验结果（`@ 0x478a68`）** | `sensorHeight == inputHeight` → **通过！直接吐 13/14-bit RAW16 DCG** | `2632/2304 != 3072` → **硬报错 `Mismatch between input and sensor dimensions`，无 Root 无解** |

  - **X200 Ultra 实战可行边界总结**：
    - **✅ 无 Root 可直接用 `vivo.control.forceSensorMode`（`rawOutput.bits = 10`, `isSessionKey = true`）**：所有 **4:3 同尺寸单流 RAW10 模式**（主摄 `M07` 2× ISZ `4096×3072`、超广 `M06` 2× ISZ `4096×3072`、长焦 `M05` 2× ISZ `4080×3060`、主摄 `M06` LN2 `4096×3072`、4:3 60fps Open-Gate `M20/M19/M08` 等，高度均与 `RAW_SENSOR` 匹配）。
    - **✅ 无 Root 吃 14-bit DCG 的合法路径**：不挂 `RAW_SENSOR`，改走 **YUV / 10-bit 视频流**（IFE/IPE 允许裁切缩放，不受 `4096×3072` RAW 强相等死锁），配置见 `§7.2`。
    - **🔧 想在 X200U 上用 MotionCam 出 RAW16 14-bit DCG（必须 Root 二选一）**：
      1. **改传感器驱动 `.bin`（最干净，效仿 X300U）**：把 `M12`/`M10`/`M23` 的垂直读出窗口（`Y_ADDR_START/END` & `Y_OUTPUT_SIZE`）从 `2632`/`2616` 扩回 **4:3 `4096×3072` / `4080×3072` 满画幅 DCG**（HAL 与 MotionCam 均无需修改）；
      2. **改 HAL 静态能力表**：在 `ANDROID_SCALER_STREAM_CONFIGURATION_MAP` 中为 `RAW_SENSOR` 额外暴露 `4096×2632` / `4096×2304`（长焦 `4080×2616` / `4080×2296`）尺寸。
  - **❌ 双流 2×RAW10 Split DCG（主 `M09/M11`、超广 `M07/M09`、潜望 `M21/M22/M37/M38`）**：传感器分两路 VC 输出 10-bit 需 ISP/HAL 融合，不适用于 MotionCam 单路 RAW 直出。

### 7.2 YUV / ISP 视频管线 App（非 RAW 直出）的完整条件

若自研 App 走标准 **YUV / MediaCodec 视频流**（不挂 `RAW_SENSOR`）且希望 ISP 正确按 HDR14 / Split DCG 管线处理，则必须一次性凑齐 `PopulateHDRSessionParameters` + `SetDeviceHDRDCGMode`（`@0x401538..0x401580`）的全部前置条件：
- **片上 RAW14 DCG（YUV 录像）**：`vivo.control.forceSensorMode = 12/5/10/23` + `EnableSHDR = 1` + `EnableHDRDCGMode = 2` + **`org.codeaurora.qcamera3.sessionParameters.numHDRexposure = 2`**（缺 `numHDRexposure` 会被 `SetDeviceHDRDCGMode` 拒掉！）。
- **双流 Split DCG（官方 `DEFAULT` 白名单，YUV 录像）**：`fps <= 30` + `vcf.parameter.seamlessMode = 4` + `EnableAutoHDR = 1` + `EnableHDRDCGMode = 3` + **`numHDRexposure = 2`** + `vivo.control.EnableDCGHDR = 1`（因普通 `DEFAULT` App 不在微信/快手/抖音自动注入掩码 `0x8_0000_0300` 内）。

### 7.3 其他无 Root 备选通道

- **通道 2（高通原生 opMode 位域 · 覆盖 `M00–M14`，仅视频流生效）**：`operation_mode = ((ModeID + 1) << 16)`（`0x00010000`→`M00` … `0x000F0000`→`M14`）。经反汇编 `com.qti.chi.override.so @ 0x3d9d88 & 0x3da258` 核验，该位域仅在会话中存在带 `GRALLOC_USAGE_HW_VIDEO_ENCODER (0x10000)` 标志的视频流（`[x20, #0x198] == 1`）时才会触发。
- **通道 3（`!vivo` 通用高速分支）**：全后置三摄设 `fps=50/60` + `4:3` 自动命中 `VIDEO4360`（`M20 / M19 / M08` 4:3 Open-Gate 60fps）；`fps >= 120` 自动命中 `HFR`（`M16 / M14 / M11` 4K120）。

> **诚实边界说明**：本文全部结论为 **100% 原始固件静态反汇编与配置文件实锤**，其中 `§7.1` 的 `RAW_SENSOR` 尺寸严格相等死锁（`camera.qcom.sm8750.so @ 0x478a68`）已同时获 **vivo X200 Ultra 与 vivo X300 Ultra 双机 MotionCam 实机互证**。
