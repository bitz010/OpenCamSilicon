# vivo X200 Ultra（`PD2454`，SM8750）厂商私有会话与无 Root 调起总表

> **定位**：这是 OpenCamSilicon 知识库**首份完整的「厂商私有会话表」**（离线二进制逆向实锤，覆盖全 4 颗镜头 + 第三方无 Root 通道 + 原相机私有路由）。  
> **核心价值**：在 **不 Root、不刷机、不改系统分区** 的前提下，只要第三方 Camera2 App（如自研相机、MotionCam/GCam 修改版或 Camera2 调试器）在 `SessionConfiguration.setSessionParameters(...)` 与 `CaptureRequest` 中传入正确的 **Vendor Tag + 流配置（分辨率/帧率/比例）**，即可直接命中 HAL 内部隐藏物理模式（**片上 RAW14 DCG、双流 Split DCG、2×/4× ISZ、LN2 低噪、DOL2、50MP/200MP 全像素、8K、4K120**）。  
> **逆向证据来源（100% 原始固件反汇编实锤）**：
> - `com.qti.chi.override.so`（未剥离符号：`ChxSensorModeSelect::FindBestSensorMode`、`VivoChxSensorModeSelect::FindBestSensorModeForVivoCamera`、`VChxSensorModeSelectHelper::FindBestSensorMode / GetSensorModeProperties`、`ExtensionModule::PopulateHDRSessionParameters / SetDeviceHDRDCGMode / UpdateSensorDCGModeCapsAccordingNumberExp`、`UsecaseSelector::SetHDRExposureCount`）
> - `camera.qcom.so`（Android Camera2 Vendor Tag 注册表）
> - `libVivoModeSelector.so`（JSON 模式选择引擎 + 45 项 `app_types[]` 映射表 + `get_value_uimode / eismode / apptype / scenario`）
> - `PD2454.json`（2,964 行全镜头规则树）与 `camera_config.xml`
> - 全 4 颗传感器模块二进制：`pd2454_imx06c.bin`、`pd2454_imx06c_wide.bin`、`pd2454_s5khp9sp.bin`、`pd2454_s5kjn1.bin`
>
> **关联文档**：[PD2454 全镜头 14 列传感器图谱](PD2454_传感器模式与增益分析报告.md) · [LYT-818 深度逆向档案](../../hardware-database/Sony/LYT-818/README.md) · [全厂宝宝级速查总表](../../hardware-database/BABY_QUICK_INDEX.md)

---

## 一、底层调度链铁证（为什么无 Root 第三方 App 能直接调起？）

反汇编 `com.qti.chi.override.so` 证实了 vivo SM8750 CHI 的**统一路由架构**：

```text
任意 App (含无 Root 第三方 App, AppType=2 "DEFAULT")
  │  Camera2 createCaptureSession(SessionConfiguration + SessionParameters)
  ▼
ChxSensorModeSelect::FindBestSensorMode (0x47FED0)
  │  0x480138 无条件跳转 (b) — 不分原相机还是第三方！
  ▼
VivoChxSensorModeSelect::FindBestSensorModeForVivoCamera (0x485370)
  │  0x485650 调用
  ▼
VChxSensorModeSelectHelper::FindBestSensorMode (0x491330)
  ├─► [直通后门 @ 0x4919E8..0x491A24] 读取 SessionParameters["vivo.control.forceSensorMode"] (INT32)
  │     • 零 AppType 校验、零 Root 校验、零 ENGINEER 校验！
  │     • 只要 0 <= val < numSensorModes，直接返回 &pSensorModes[val]，完全绕过 PD2454.json！
  │
  └─► [常规路径] 若未传 forceSensorMode，则调用 libVivoModeSelector.so 按 PD2454.json 决策树匹配：
        • AppType = "vivo" (1)     → 原相机全功能树（含 LOG RAW14 / Auto-HDR Split DCG / LN2 / ISZ / 200MP）
        • AppType = "DEFAULT" (2)  → 第三方通用树（L2667–2774，已显式开放 vcf.parameter.seamlessMode=4 切 DCGHDR1_4！）
        • AppType = "!vivo"        → 第三方高速树（L2800–2823，50/60fps 切 VIDEO161060/VIDEO4360，>=120fps 切 HFR）
```

> **⚠️ 实机重要工程提醒**：
> 1. **`vivo.control.forceSensorMode` 已在 `camera.qcom.so @ 0x92E6A0` 注册为标准 Android Camera2 Vendor Tag**（命名空间 `vivo.control`），无 Root App 可经 `CaptureRequest.Key` 构造并写入 `SessionParameters`。
> 2. **但强切多流/高位深模式时，必须同时配置高通 IFE/CHI 管线参数**！仅靠 `forceSensorMode` 把传感器切成 `RAW14` 或 `2×RAW10` 而未同步告知 CHI 开启对应 HDR/DCG 管线，可能导致 IFE 帧格式不匹配或黑屏/掉流（下方表二已把每个模式**必须配对的 Session Parameters** 全部标明）。

---

## 二、无 Root 调起速查表（方案 A 直通模式号 + 方案 B 官方第三方规则）

### 2.1 物理镜头槽位表（`camera_config.xml` 实证）

| `Camera ID`（物理槽位） | 镜头焦段 / 角色 | 传感器型号（`.bin`） | 模式总数 | `SatBaseRatio` |
|---|---|---|---|---|
| **`0`** | 后置 35mm 主摄 | **Sony `LYT-818`** (`pd2454_imx06c.bin`) | 25 档 (`M00–M24`) | `1.5×` |
| **`2`** | 后置 14mm 超广角 | **Sony `LYT-818`** (`pd2454_imx06c_wide.bin`) | 31 档 (`M00–M30`) | `0.6×` |
| **`3`** | 后置 85mm 200MP 潜望长焦 | **Samsung `S5KHP9`** (`pd2454_s5khp9sp.bin`) | 39 档 (`M00–M38`) | `3.7×` |
| **`1`** | 前置 50MP 自拍 | **Samsung `S5KJN1`** (`pd2454_s5kjn1.bin`) | 7 档 (`M00–M06`) | `1.0×` |

### 2.2 方案 A：无 Root 直通后门 `vivo.control.forceSensorMode`（全 4 镜头高价值隐藏模式一键表）

> **用法**：在 Camera2 `SessionConfiguration.setSessionParameters(builder.build())` 中设置 `vivo.control.forceSensorMode = <ModeID>`（`INT32`），并按“必配 Session Parameters”列补充管线参数，流分辨率/帧率匹配该模式即可。

| 目标硬件能力 | 物理 `Camera ID` | `forceSensorMode` 值 | 物理分辨率 / 帧率 / 位深 / 增益 | **必配 Session Parameters（防管线错配）** | 备注 / 硬件本质 |
|---|---|---|---|---|---|
| **主摄 · 片上融合 RAW14 DCG（30fps）** | `0` (`LYT-818`) | **`12`** (`M12`) | `4096×2632@30` `1×RAW14` `1.43–256×` | `EnableHDRDCGMode = 2` (14b) + `EnableSHDR = 1` | 片上融合 `16:1` 单曝光 HDR（`320B=01, 320D=01, 32D8..DB=0F 00 FF C0`） |
| **主摄 · 片上融合 RAW14 DCG（60fps）** | `0` (`LYT-818`) | **`5`** (`M05`) | `4096×2304@60` `1×RAW14` `1.43–256×` | `EnableHDRDCGMode = 2` (14b) + `EnableSHDR = 1` | 60fps 16:9 片上融合 RAW14 |
| **主摄 · 双流 Split DCG（30 / 60fps）** | `0` (`LYT-818`) | **`9`** / **`11`** | `4096×2632@30/60` `2×RAW10` `1.43–256×` | `EnableHDRDCGMode = 3` (10b) + `EnableAutoHDR = 1` + `vivo.control.EnableDCGHDR = 1` + `vcf.parameter.seamlessMode = 4` | 双路 VC 10-bit Split DCG（实际 `16:1`），需 ISP/HAL 融合 |
| **主摄 · `LN2` 暗光低噪（4:3 30fps）** | `0` (`LYT-818`) | **`6`** (`M06`) | `4096×3072@30` `1×RAW10` `1.43–256×` | **无需多流 HDR 覆盖**（单流 RAW10 直通！） | `0x3144=01` 多重采样低噪，无 Root 最容易直接跑通！ |
| **主摄 · 2× ISZ 光学裁切（1×1）** | `0` (`LYT-818`) | **`7`** (`M07`) | `4096×3072@30` `1×RAW10` `1×1` `1–64×` | **无需多流 HDR 覆盖**（单流 RAW10，注意为非/硬 RMSC 核对色偏） | `Cap=[10, 4]`（`ISZ + QuadCFA`） |
| **主摄 · 50MP 全像素（普通 / DNG）** | `0` (`LYT-818`) | **`0`** / **`4`** / **`13`** | `8192×6144@30` `1×RAW10` `1×1` `1–64×` | **无需多流 HDR 覆盖**（`M13` 带 `Cap_48` DNG 标记） | 若静态表裁了 50MP 尺寸，需先看框架是否放行 8192×6144 |
| **主摄 · 双曝光 DOL2（1× / 2× ISZ）** | `0` (`LYT-818`) | **`2`** / **`3`** | `4096×3072@30` `2×RAW10` | `EnableSHDR = 1`（2-exp SHDR 管线） | `M02` 2×2 Binning DOL2；`M03` 1×1 ISZ+DOL2 |
| **主摄 · 4K 120fps / 4:3 60fps** | `0` (`LYT-818`) | **`16`** / **`20`** | `3840×2160@120` / `4096×3072@60` `1×RAW10` | **无需多流 HDR 覆盖**（匹配目标 FPS Range） | `M14` 为 `3456×1944@120`，`M15` 为 `1080p240`，`M23` 为 `480fps` |
| **超广 · 片上融合 RAW14 DCG（30 / 60fps）** | `2` (`LYT-818`) | **`10`** / **`5`** | `4096×2632@30` / `4096×2304@60` `1×RAW14` | `EnableHDRDCGMode = 2` + `EnableSHDR = 1` | 与主摄完全镜像的 14mm 超广片上 RAW14 DCG |
| **超广 · 双流 Split DCG（30 / 60fps）** | `2` (`LYT-818`) | **`7`** / **`9`** | `4096×2632@30/60` `2×RAW10` | 同主摄 Split DCG | 与主摄完全镜像的 14mm Split DCG |
| **超广 · `LN2` 低噪 / 2× ISZ / 8K30** | `2` (`LYT-818`) | **`17`** / **`21`** / **`20`** | `4096×3072@30` / `4096×3072@30` / `8192×4608@30` | **无需多流 HDR 覆盖**（单流 RAW10） | `M17` 为 `0x3144=01` LN2；`M20` 为 8K30；`M11` 为 50MP DNG |
| **潜望 · 片上融合 RAW14 DCG（30 / 60fps）** | `3` (`S5KHP9`) | **`23`** / **`12`** | `4080×2616@30` / `4080×2296@60` `1×RAW14` `1–128×` | `EnableHDRDCGMode = 2` + `EnableSHDR = 1` | 三星 `S5KHP9` `0x0B30=0x010F` 片上 DCG14！ |
| **潜望 · 双流 Split DCG（30 / 60fps）** | `3` (`S5KHP9`) | **`21`** / **`22`** | `4080×2616@30` / `4080×2296@60` `2×RAW10` | 同主摄 Split DCG（外挂增距镜对应 `M37 / M38`） | `0x0B30=0x0109` Split DCG |
| **潜望 · 2× ISZ（2×2 Bin，约 170mm）** | `3` (`S5KHP9`) | **`5`**（拍照） / **`10`**（30f视频） / **`17`**（60f视频） | `4080×3072@30` / `4080×2616@30` / `4080×2296@60` `1–64×` | **无需多流 HDR 覆盖**（单流 RAW10） | 200MP 2×2 Binning 光学裁切 2× ISZ |
| **潜望 · 4× ISZ（1×1，约 340mm）** | `3` (`S5KHP9`) | **`6`** / **`7`** | `4080×3072@30` `1×RAW10` `1×1` `1–16×` | **无需多流 HDR 覆盖**（单流 RAW10） | 200MP 1×1 原生像素裁切 4× ISZ（`M06` 为普通线性 `Cap=[0]`，极适合直通！） |
| **潜望 · 50MP（2×2） / 200MP（1×1）全像素** | `3` (`S5KHP9`) | **`1` / `18`**（50MP） / **`0`**（200MP） | `8160×6144@24` / `16320×12288@7.5` `1×RAW10` | **无需多流 HDR 覆盖**（`M18` 带 DNG 标记） | 真 2 亿像素 `M00`（`16320×12288@7.5fps`） |
| **潜望 · 4K 120fps / DOL2** | `3` (`S5KHP9`) | **`11`** / **`4`** | `3840×2160@120` / `4080×3072@30 2×RAW10` | `M11` 单流无需；`M04` 配 `EnableSHDR=1` | `M24` 为 `3472×2600@55fps` 2× ISZ+DOL2 |

### 2.3 方案 B：官方 `PD2454.json` 第三方无 Root 白名单通道（不走 `forceSensorMode`）

普通未签名的第三方 App 经 `VivoHidlInterface::GetAppType()` 返回 **`AppType = 2 ("DEFAULT")`**，直接命中 `PD2454.json` 第 4 条（`L2667–2774`）与第 6 条（`!vivo`, `L2800–2823`）：

| 第三方 App 传入条件 | `PD2454.json` 命中结果 | 落到的物理模式（`ID=0` 主摄 / `ID=2` 超广 / `ID=3` 潜望） | 实用价值 |
|---|---|---|---|
| `CamID != 3`、`fps <= 30`、**`vcf.parameter.seamlessMode = 4`**（配合 `EnableAutoHDR=1` + `vivo.control.EnableDCGHDR=1`） | **`DCGHDR1_4`** (`L2766`) | **`M09`** / **`M07`** (`4096×2632@30`, `2×RAW10` **16:1 Split DCG**) | **官方明确留给第三方/ProTake 的无 Root DCG 入口！** |
| `CamID != 3`、`fps <= 30`、`Ratio == 1559` (`16:10`) 或 `1777` (`16:9`) | `VIDEO1610` (`L2734`) | `M08` / `M06` (`4096×2632@30` 16:10 线性) | 视频宽画幅直出 |
| 任意后置镜头、`fps == 50/60`、`Ratio <= 1400` (`4:3`) | `VIDEO4360` (`L2815`) | **`M20`** / **`M19`** / **`M08`** (`4096×3072@60` / `4080×3072@60`) | **无 Root 4:3 Open-Gate 60fps！** |
| 任意后置镜头、`fps == 50/60`、`Ratio > 1400` | `VIDEO161060` (`L2809`) | `M10` / `M08` / `M16` (`60fps`) | 常规 4K60 |
| 任意后置镜头、`fps >= 120` | `HFR` (`L2821`) | `M16` (`4K120`) / `M14` / `M11` (`HP9 4K120`) | 4K120 / 240 / 480fps |

---

## 三、vivo 原相机完整私有会话字典（`AppType` / `UIMode` / `EISMode` / `seamlessMode`）

### 3.1 `AppType` 判定枚举（`libVivoModeSelector.so app_types[] @ 0x1C1C8`）

`AppType` 由系统服务 `libvivohidlinterface.so` (`VivoHidlInterface::GetAppType()`) 按调用方包名下发（第三方无法仅靠 Vendor Tag 篡改为 `"vivo"`，除非系统包名白名单匹配）：
- `0 = NONE` · **`1 = VIVO`（原相机）** · **`2 = DEFAULT`（普通第三方 App 默认落点）** · `4 = QQ` · **`5 = ENGINEER`（工程模式）** · `8 = WEIXIN` · `9 = KUAISHOU` · `17/22 = FACEUNLOCK/2` · **`23 = PROTAKE`** · `25 = TIKTOK` · `35 = DOUYIN` · `42 = ARCore` · `64 = VOLTE` · `128 = TAOBAO` · `305 = LIGHTROOM` 等共 45 项。

### 3.2 `UIMode`（由 Session Vendor Tag `com.vivo.current_ui_module` 传入）全对照

| `UIMode` 值 | 原相机模式（`PD2454.json` 源码注释实证） | `UIMode` 值 | 原相机模式 |
|---|---|---|---|
| `0` | 前置人像 | **`35`** | 运动模式（`SPORT` / `SHDR2`） |
| **`1`** | **普通拍照** | **`51`** | **专业录像（含 LOG RAW14）** |
| **`3`** | **普通录像（含 LOG RAW14 / Auto-HDR Split DCG）** | `53` | 双视野录像 |
| **`7`** | **夜景模式** | `57` | 美食模式 |
| `12` | 延时摄影 | `64` | 电影人像（2× ROI Remosaic / 2.39:1） |
| `13` | 超清文档 | `66` | 水下录像 |
| **`16`** | **专业拍照（含 DNG Remosaic / ProRAW）** | `67, 68` | 3D 相机（空间照片/视频） |
| **`29`** | **高像素模式（50MP / 200MP）** | `70` | 舞台拍照 |
| `31, 71` | 人像 / 人文模式（支持运动人像 `SHDR2` & `LN2`） | `74` | 风光模式 |
| `32` | 月亮模式 | **`77`** | **外挂蔡司增距镜 · 拍照 (`ExternalTele`)** |
| `34` | 微距模式 | **`78`** | **外挂蔡司增距镜 · 录像 (`ExternalTele`)** |

### 3.3 `vcf.parameter.seamlessMode` 数组语义（`PD2454.json` + `SetHDRExposureCount` 实证）

`vcf.parameter.seamlessMode` 支持单值（`count=1`）或多摄数组（`count>=5`，按字节/元素索引 `[0]` 模式码、`[4]` 镜头标识）：
- **镜头槽标识（`seamlessMode[4]`）**：`3` = 后置 35mm 主摄 (`ID=0`)、`4` = 后置 14mm 超广 (`ID=2`)、`5` = 后置 85mm 200MP 潜望 (`ID=3`)。
- **模式切换码（`seamlessMode[0]` 或单值）**：
  - `1` = 常规 Binning（`PHOTO` / `VIDEO1610`）
  - `2` = 高像素 / `SATREMOSAIC` / `DNGHWREMOSAIC`
  - `3` = `ROI` In-Sensor Zoom（主摄 2× ISZ / 潜望 2× ISZ 视频 `VIDEO161030_V2H2_ROIHWREMOSAIC`）
  - **`4`** = **双流 HDR 触发码**：当 `vivo.control.EnableDCGHDR == 1` 时，`SetVivoPhysicalCameraHDRDCGMode` 直接置 `CHIHDRDCGMODE = 4`（**2×RAW10 Split DCG**）；当 `EnableDCGHDR == 0` 时，切 **`SHDR2`（DOL2）**！
  - `5, 6` = `SHDR2`（DOL2 变体）
  - **`13`** = **`PHOTOLN2`**（主摄 `M06` / 超广 `M17`，`0x3144=01` 低噪模式）
  - `258` = `MARCOTELE_SAMLL`（微距小图）
  - `259` = `DNGSATREMOSAIC` / `DNGHWREMOSAIC`（全像素 DNG）
  - **`769`** = **`44SATREMOSAIC_SNAPSHOT`**（潜望 200MP 4×4 十六合一 Remosaic 抓拍！）
  - `1280` (`0x500`) = `ROISHDR2`（ISZ + DOL2，`M03`）

### 3.4 原相机全 4 镜头核心私有会话路由汇总

| 场景 | 镜头 (`ID`) | 核心 Session Parameters / Vendor Tags | `PD2454.json` Result | 物理模式号 |
|---|---|---|---|---|
| **LOG 录像 30 / 60fps（片上 RAW14）** | `0` / `2` / `3` | `current_ui_module=3/51` + `EnableAutoHDR=0` + **`EnableSHDR=1`** + **`EnableHDRDCGMode=2`** | `DCGHDR30_LOG` / `DCGHDR60_LOG` / `DCGHDR30_V2H2_LOG` / `DCGHDR60_V2H2_LOG` | `ID0: M12/M05`<br>`ID2: M10/M05`<br>`ID3: M23/M12` |
| **Auto-HDR 录像 30 / 60fps（Split DCG）** | `0` / `2` / `3` | `current_ui_module=3/51` + **`EnableAutoHDR=1`** + `SCENARIO=4/9` + **`vivo.control.EnableDCGHDR=1`** + **`seamlessMode=4`** | `DCGHDR1_4` / `DCGHDR60_1_4` / `DCGHDR16960_1_4` | `ID0: M09/M11`<br>`ID2: M07/M09`<br>`ID3: M21/M22` |
| **HDR10+ / 杜比视界录像** | `0` / `2` / `3` | `vivo.control.hdr10_plus_enable=1` 或 `sessionParameters.HDRVideoMode=1` | `HDR10+` / `DolbyVision` | 走 `SHDR2`（**DOL2，非 DCG**） |
| **拍照/夜景/舞台/运动人像 · LN2 低噪** | `0` / `2` | `current_ui_module=1/7/13/70/74/77/31/71` + `seamlessMode[4]=3(主)/4(广)` + **`seamlessMode[0]=13`** | `PHOTOLN2` | `ID0: M06` · `ID2: M17` |
| **潜望 200MP 全像素 / 4×4 Remosaic / 2× ISZ 视频** | `3` (`HP9`) | 200MP：`SCENARIO=12` + `16320×12288`；4×4：`seamlessMode=769`；2× ISZ 视频：`EnableAutoHDR=1` + `seamlessMode[4]=5, [0]=3` | `FULLSATREMOSAIC` / `44SATREMOSAIC_SNAPSHOT` / `VIDEO161030_V2H2_ROIHWREMOSAIC` | `M00` (200MP) / `M05,M10,M17` (2× ISZ) / `M06,M07` (4× ISZ) |
| **外挂 2.35× 蔡司增距镜（拍照/录像）** | `3` (`HP9`) | `current_ui_module=77`（拍照）/ `78`（录像）+ 对应 `EnableSHDR=1` / `EnableAutoHDR=1` | `*_ExternalTele`（按 `isExternalTele` 筛选） | `M27–M38`（含 `M37/M38` 外挂 Split DCG） |

---

## 四、Camera2 Vendor Tag 注册全清单（可直接用于代码构造 `CaptureRequest.Key`）

> 下列全部 Tag 均已在 `camera.qcom.so`（Android Camera2 VendorTag 注册表）与 `com.qti.chi.override.so` 中核实存在。

| 完整 Vendor Tag 名称（`section.tag`） | 推测/实证类型 | 传入位置 | 核心作用 |
|---|---|---|---|
| **`vivo.control.forceSensorMode`** | `INT32` | SessionParameters | **无 Root 直锁物理模式号 `M00..M38`（0 `AppType` 校验，最高优先级）** |
| **`org.codeaurora.qcamera3.sessionParameters.EnableHDRDCGMode`** | `INT32` | SessionParameters | 高通原生 DCG 开关与位深：`0`=关、`1`=12b、**`2`=14b 片上融合**、**`3`=10b Split** |
| **`org.codeaurora.qcamera3.sessionParameters.EnableSHDR`** | `INT32` | SessionParameters | 开启 SHDR / LOG RAW14（`1`=开） |
| **`org.codeaurora.qcamera3.sessionParameters.EnableAutoHDR`** | `INT32` | SessionParameters | 开启无缝 Auto-HDR（`1`=开，配合 Split DCG / 2× ISZ 视频） |
| **`org.codeaurora.qcamera3.sessionParameters.HDRVideoMode`** | `INT32` | SessionParameters | 杜比视界视频（`1`=开） |
| **`org.codeaurora.qcamera3.sessionParameters.EnableMFHDR`** | `INT32` | SessionParameters | 多帧 HDR 使能 |
| **`org.codeaurora.qcamera3.sessionParameters.dynamicFPSConfig`** | `INT32` | SessionParameters | 无缝 SHDR 动态帧率配置 |
| **`org.quic.camera.customsensormode.CustomizedSensorModeInfo`** | `INT32[]` | SessionParameters | 高通原生自定义传感器模式信息 |
| **`org.quic.camera.inSensorZoom.InSensorZoomState`** | `INT32` | Request / Result | 高通原生 ISZ 状态控制/回读 |
| **`org.quic.camera.hdrfeaturemode.HDRFeatureMode`** | `INT32` | Session / Request | 高通原生 HDR 特性模式 |
| **`vivo.control.EnableDCGHDR`** | `INT32` | Per-Frame Request | **运行时 DCG 总使能**（`1` 时 `seamlessMode=4` 切 Split DCG 而非 DOL2） |
| **`vcf.parameter.seamlessMode`** | `INT32` / `INT32[]` | Session / Request | 无缝切换模式码（`1/2/3/4/6/13/259/769/1280`；第三方 `DEFAULT` 也读 `==4`！） |
| **`com.vivo.current_ui_module`** | `INT32` | SessionParameters | `PD2454.json` 的 `UIMode` 来源（`1/3/7/16/29/31/35/51/77/78` 等） |
| **`vivo.control.eis.config.enable`** | `INT32` | SessionParameters | `PD2454.json` 的 `EISMode` 来源（`0`=无防抖、`1`=标准、`2/3`=超级防抖、`10`=地平线） |
| **`vivo.control.hdr10_plus_enable`** | `INT32` | SessionParameters | HDR10+ 录像（`1`=开） |
| **`vivo.control.3dhdr_enable`** | `INT32` | SessionParameters | 3DHDR (`TDHDR`) 开关（`imx06c` 未置位 `TDHDR`，不生效） |
| **`vivo.control.videoNight`** | `INT32` | SessionParameters | 视频夜景 RAW 降噪模式（`1` / `11` → `RAWVIDEONR`） |
| **`vivo.control.seamless.remosaic.enable`** | `INT32` | Session / Request | 无缝 Remosaic 使能（`1`=开） |
| **`vivo.control.ai_highresolution`** | `INT32` | SessionParameters | AI 高像素模式（`1`=开） |
| **`vivo.control.is_ProRaw_on`** | `INT32` | SessionParameters | 专业模式 ProRAW / SAT Remosaic（`1`=开） |
| **`vivo.control.video.seamless.roiRemosaic`** | `INT32` | Session / Request | 电影人像/视频 2× ROI Remosaic 开关（`1`=开） |
| **`vivo.control.motionCaptureMode`** | `INT32` | Session / Request | 运动抓拍模式（`2/3/4`） |
| **`com.vivo.MultiCameraBokehSelectSessionId`** | `INT32` | SessionParameters | 多摄人像/虚化/3D 会话 ID（`3/4/11/15/18/23`） |

---

## 五、实机无 Root 验证建议（最小闭环验证顺序）

1. **先测单流 RAW10（最容易 0 报错跑通）**：
   - 主摄 `CamID=0`：`4096×3072@30` RAW/YUV 流 + **`vivo.control.forceSensorMode = 6`**（验证是否切入 `M06 LN2`）和 **`= 7`**（验证是否切入 `M07 2× ISZ`）；
   - 潜望 `CamID=3`：`4080×3072@30` 流 + **`vivo.control.forceSensorMode = 6`**（验证是否切入 `M06 4× ISZ`）和 **`= 5`**（`2× ISZ`）。
2. **再测片上融合 RAW14 DCG（最强价值！）**：
   - 主摄 `CamID=0`：`4096×2632@30` 流 + **`vivo.control.forceSensorMode = 12`** + **`org.codeaurora.qcamera3.sessionParameters.EnableHDRDCGMode = 2`** + **`org.codeaurora.qcamera3.sessionParameters.EnableSHDR = 1`**（潜望 `CamID=3` 对应 `forceSensorMode = 23` + `4080×2616@30`）。
3. **再测官方第三方 `DEFAULT` 分支 Split DCG（连 `forceSensorMode` 都不用）**：
   - 主摄 `CamID=0`：`4096×2632@30` 流 + **`org.codeaurora.qcamera3.sessionParameters.EnableAutoHDR = 1`** + **`EnableHDRDCGMode = 3`** + **`vivo.control.EnableDCGHDR = 1`** + **`vcf.parameter.seamlessMode = 4`**。
4. **若某台固件的 `CameraService`（框架层）对非系统签名 App 过滤了 `vivo.*` 命名空间**：优先退回高通标准命名空间 **`org.codeaurora.qcamera3.sessionParameters.*`** 与 **`org.quic.camera.customsensormode.*`**（Android AOSP/QTI 框架默认放行给第三方 App）。
