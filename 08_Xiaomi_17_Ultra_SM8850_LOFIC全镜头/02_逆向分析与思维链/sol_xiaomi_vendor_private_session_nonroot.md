# 小米 17 Ultra 私有 Camera2 会话与 RAW 能力核查

适用设备 nezha / SM8850 / OS4.0.4.0.XPACNXM。2026-12-09 本地主机只读复核。报告仅用于本地开发归档。OTA 标识与基线见 `<WORK_ROOT>/docs/analysis/device-firmware-baseline.md`。本轮未连接手机、提交请求或部署更改。固件配置、调用方可见的 API、实际交付的 buffer、传感器读出是四个验收层次。

## 1. 可行性与证据等级

| 路径 | 结论 | 证据边界 |
|---|---|---|
| 普通第三方 Camera2 RAW_SENSOR | **已证实**，逻辑 ID `0`，4096×3072，format 32，stride 8192，两组各 30 图像/30 结果 | `docs/analysis/stock-raw-device-probe.md:3–29`。诊断 App 仅枚举 `0/1`。权限首次失败后以正常 CAMERA 权限通过。样本上限 1023，容器每像素两字节 |
| 普通 App 进程的私有 12.5MP 双输出 | **历史实机有条件通过**。自有包名、Java Camera2 + JNI、`0x9002`，4096×3072 私有 format 324 与 RAW10，三组同时间戳 | `docs/analysis/os4-private-dual-raw.md`，`records/private-raw-2026-10-21/stock-private-02/`、`stock-private-33ms/`。原厂 sensor SO，实验保留 SAT `forceModeSele=1`、`binningModeW=11`。无干净零特权基线，VC 对应及同周期曝光未验收 |
| S5KHPE 200MP | **传感器模式与 MIUI 内部 RAW10 流有静态证据，第三方交付未验证** | 16320×12288 只在本轮四组传感器表中的 S5KHPE 找到。MCTFE 有真实宽度检查。未取得该模式实际图拓扑、能力上限及没有特权时的运行结果 |
| OV50X/S5KHPE/S5KJN5/OV50M 50MP | **四个 sensor module 均有静态 50MP 图像模式，第三方原生/重排均未验收** | 表中角色覆盖和传感器模式应分别核对。CFA 和最终 App buffer 尺寸需测 |
| 2× 主摄 DCG ISZ、长焦 ISZ、SHDR、独立 LOFIC | **内部策略/消费者可定位，第三方功能未验收** | 单流、裁剪框、tag 回读、内部曝光数或配对时间戳各自只覆盖一层 |
| 系统专用相机 ID | **已见调用方可见性差异，存在系统权限边界** | 普通 App 0/1 与 shell/system context 0..8。MiuiCamera 位于 product priv-app，权限白名单含 SYSTEM_CAMERA。目标具体 ID 的 SYSTEM_CAMERA capability 或其其它过滤条件仍须逐 ID 绑定 |

在普通 App 可直接调用和已证实必须提权之间保留「待验证」。本轮没有得到任一目标高像素模式或 ISZ/SHDR 路径因特定签名、包名或 SELinux 分支而必须 Root 的闭环。系统权限边界与某个 OpMode 的 HAL 条件应分别判定。现有单个 `0x9002` 历史正例足以说明有私有路径接受自有包名，覆盖范围限于该会话和该设备状态。

## 2. 200MP 和 50MP 参数

以下行号均指 `extracted_os4/odm_unpacked/etc/camera/xiaomi/mivivendorstreamconfig.json`，简称 Mivi 表。格式 37 为 RAW10，32 为 RAW_SENSOR，35 为 YUV_420_888。表中 VendorOpMode 和 MialgoOpMode 在这几行数值相同。所有下列 SuperHD 组标为 `CameraUser=0`（MIUI），内部 RAW 行 `isPhysicalStream=false`，`usage=3`，`dataSpace=146931712`（`0x8c20000`）。`usage` 和 `dataSpace` 属于 HAL 记录，App 应记录框架实际创建的 Surface 属性。

| OpMode | RoleIds | 内部 RAW / StreamUseCase | 证据 |
|---|---|---|---|
| `0x9004 = 36868`，SuperHD，FeatureMask 1521 | 0、另一行 21/1 | RAW10 `524547 = 0x80103`，`isRemosaic=true`；另有 binning RAW10 | 719–769、775–825 |
| 同上 | 20/23 | 同上，另有标注 200M 的 RAW10 `524550 = 0x80106`，`isRemosaic=true`、`isSuperRemosaic=true` | 831–892 |
| `0x9007 = 36871`，ManualSuperHD，FeatureMask 1 | 0 | RAW10 `0x80103` + binning RAW10 | 897–946 |
| 同上 | 20/21/23/1 | RAW10 `0x80103` + 200M 类 RAW10 `0x80106` + binning RAW10 | 952–1014 |
| `0x900E = 36878`，ManualHdRaw，FeatureMask 2048 | 0/20/21/23 | RAW_SENSOR `0x80103`，ratio 1.33，`isRemosaic=true` | 1247–1287 |
| `0x9002 = 36866`，DualSAT（另见第 3 节历史用例） | 首组 60 | `524554 = 0x8010A` RAW 相关内部流，`524555 = 0x8010B` 下采样预览 | 5–38、101、149、193、202–203、276、298 |

Role 0 为 RearWide、20 为 RearTele，Mivi 表 489、734 等行有注释。其余 1/21/23 保留原值。一个角色集合共享 200M 类流模板，不能证明每个角色都拥有 200MP。以上 RAW10 类 `ratio=0.0`，表本身无 16320×12288 尺寸。核心库 `MiviSettings::parseAllStreamConfigInfo` 在 VA `0x1fc5fc`、`0x1fc690`、`0x1fc928` 引用字符串 `stream_use_case`（文件偏移 `0x8b702`）。policy 的 `DeviceSessionPolicy::buildVendorConfiguration` 在 `0x6e9a4` 等处引用包含 framework OpMode、roleId、video scene 和 CameraUser 的内部流表查询失败日志（`0x1a3b9`），core 提供 `MiviSettings::getStreamConfigInfo(unsigned,int,int,CameraUser) @ 0x207910`。开发时把内表当作路由证据，应用侧支持情况由特征、会话和原始帧分别判定。

### 当前传感器模块交叉核对

下表文件均位于 `extracted_os4/odm_unpacked/lib64/camera/`，名称前缀 `com.qti.sensormodule.nezha_`。解析基于 `tools/inspect_sensor_modes.py:48–104` 的 section/symbol 与 484 字节模式、89 字节 stream 结构，校验模式首字段 480、stream 首字段 85 及引用表长度。下列偏移为 stream 记录起始文件偏移，宽高位于 +0x19/+0x1d。所有列出的图像流 +0x0c/+0x21/+0x25 均为 `0x2b/10/1`。序列化索引是本文件索引，运行时 sensor mode ID 需另证。

| 镜头/模块 | BIN 静态模式及 stream 记录偏移 | AISP 配置交叉来源 |
|---|---|---|
| 主摄 OV50X，`semco_ovx10500u_wide_i.bin` | 模式 0/11 各 8192×6144，`0x10d045/0x133dd6`；22 为 8192×4608，`0x156083`；31 实际 BIN 7680×4320，`0x17f5a4` | `aispsensormodesettings.json:7–10,64–78`，内部 PhysicalId 1，quad AISP 枚举 4，列表 [11,22,31] |
| 长焦 S5KHPE，`semco_s5khpe_tele_i.bin` | 0 为 **16320×12288**，`0x8ef7a`；1/2 各 8160×6144，`0x90273/0x91514`；13 为 8160×4608，`0xaa59c` | AISP 83–95，内部 PhysicalId 2，quad 枚举 4，列表 [2,13]，AISP 宽度列表第二项 8192，与 BIN 第二尺寸宽度不同 |
| 超广 S5KJN5，`ofilm_s5kjn5_ultra_i.bin` | 0 为 8192×6144，`0x8ab59` | AISP 138–163，内部 PhysicalId 3，quad 枚举 4，列表 [0] |
| 前置 OV50M，`sunny_ov50m_front_i.bin` | 0 为 8192×6144，`0x39195` | AISP 206–216，内部 PhysicalId 17，此表前置只列 binning。170–194 标为 unused rear ultra tele 的 50M 行不能归给前置 |

主摄 AISP crop 报 5888×4166，BIN 序列化 37/42 为 5888×4416（stream `0x1e3088/0x1f29ec`）。长焦 AISP crop 报 5440×4096，BIN 3/14 一致（`0x92799/0xab87e`）。这些是 crop/配置候选，不自动绑定 2× DCG 或最终输出。此表 PhysicalId 是 AISP 局部标识。历史 Camera2 logical0 开 physical2 的记录见第 3 节，应用应使用运行时 `getPhysicalCameraIds()`，勿硬编码 AISP 数字。对原生 Quad、4×4 阵列与 remosaic 后 Bayer，应分别用受控彩色图/暗场确认 CFA 相位、像素网格、黑白位和有效分辨率。仅靠 `isRemosaic`、尺寸或 DNG 标记不足以分类。

### 200MP 的 QTI 宽度条件

当前 `lib64/hw/camera.qcom.sm8850.so` 导出 `CamX::MCTFENode::FetchSensorInfo(int) @ 0x26bd40`。该函数在 `0x26be68–0x26be8c` 有以下连续证据（本库这一段 VA 与文件偏移相同）：

```text
0x26be6c  b9400c88   ldr w8, [x4, #12]
0x26be70  34001a48   cbz w8, ...
0x26be80  4b0700cb   sub w11, w6, w7
0x26be84  11000574   add w20, w11, #1
0x26be88  6b08029f   cmp w20, w8
0x26be8c  54001969   b.ls ...
```

超限侧 `0x26bebc` 引用文件 `0x9559d` 的 IPP 宽度超限与 RDIONLY 日志，`0x26bf14` 再引用 `0x2d91b`；MCIFE 对同类日志的引用为 `0x25f2ec`。限值来源为运行时结构，`0x26be60–64` 还有前置比较/分支。尚未绑定实际 200MP 用例是否走此检查、结构值、最终错误行为或可用的 RDI-only 组合。S5KHPE 的 RAW10 理论紧凑行 20,400 字节，单帧约 239 MiB，实际 stride、可用帧率和 buffer 深度以运行时为准。

OPPO 本地 RAWR 说明 `<user_home>/.gemini/antigravity/brain/27f62072-82fb-4bbc-813c-c5cd9e17177e/scratch/rawr/rawr-main/docs/oppo-fullres.md` 的证据属于 CPH2841/PMA110/PMA120。当地实测的 50MP 使用两个 RAW10 输出、Java 会话键与 still-only 传感器选模，原生 Quad 和 remosaiced profile 分开，3× 的 remosaic 未通过。200MP 主 16320×12256、长 16384×12288，使用自动选模，测试还要求 Root 和 QTI 库改动。小米的可迁移核查是区分 viewfinder/still、区分 CFA、识别实际 MCTFE/RDI 拓扑；OPPO 包/扩展 tag、sensor mode、Camera ID、尺寸及实测结论均有 OEM 绑定。

## 3. 私有 metadata、HDR 和 ISZ

除另注外，地址为 ELF VA 或明确的文件偏移。已验证的类型优先来自登记表，其次来自保存的客户端源码和成功记录。

| 名称 | 类型 / 取值 / 作用域 | 当前固件证据 |
|---|---|---|
| `com.xiaomi.control.qcfa.isSuperRemosaic` | 类型、App 可写值和最终 scope 待运行时证实。至少存在配置与逐帧路径 | policy 字符串文件 `0x188a8`；构造 `0x664b4`、`isUltraHdrEnabled` `0x98698`、`remosaicTriggerV1` `0x1e2c94` 引用。adapter 文件 `0x1ce51`，`configureStreams` 在 `0x60310`、`processHalRequest` 在 `0x64944` 引用。override `UpdateXiaomiSessionParameters` 引用 `0x4f1c38`（字符串 `0x8c02a`）。原厂 classes4.dex 完整名始于 `0x7ba0fe` |
| `com.xiaomi.dng.isQuadRawRemosaic`、`com.xiaomi.ext.control.policy.sensorMode` | 保留为内部候选，无 App 写入合同 | policy 文件 `0x19933/0x213b9`；adapter `0x1de11/0x226e7` |
| `org.codeaurora.qcamera3.supportedHDRmodes.HDRDCGModes` | INT32 数组，静态能力 | override 登记 VA `0x771890`。历史 shell 读取 0/5/6 为 [658949,3588,3076]，2 为 [3588,658949]，1/4 为 [3588]，3 为 [3076]，7/8 无。出处 `docs/analysis/runtime-metadata-inventory.md` |
| `org.codeaurora.qcamera3.sessionParameters.EnableHDRDCGMode` | INT32；低三字节 mode/long BPP/short BPP。658949=`0x000a0e05` → 5/14/10，3588=`0x00000e04` → 4/14/0，3076=`0x00000c04` → 4/12/0 | QTI core `camera.qcom.core.so` 登记 VA `0x16d9f20`。override `PopulateHDRSessionParameters @ 0x54a1d0`，`SetDeviceHDRDCGMode @ 0x54d3d0`，`FindBestSensorMode @ 0x5fe0a0`。BPP=0 有匹配通配路径 |
| `org.codeaurora.qcamera3.sessionParameters.numHDRexposure` | INT32；历史请求 2 | QTI core 登记 VA `0x16d9f00`，override `SetDeviceHDRNumExposure @ 0x54cfe0`，mode 4/5 另有写设备字段 2 的路径。值 2 不保证两份同步 buffer |
| `com.xiaomi.sessionparams.enableLofic` | INT32，历史请求 1；内部名 loficCard | override 登记 VA `0x77c8f0`，`SensorCapabilityXiaomi::ForceSensorMode @ 0x662630`，按 OpMode、appModule、loficCard、宽高、FPS 匹配扩展行，无值 sentinel `0xffff`。adapter 文件 `0x2e354`；APK classes9.dex 完整名始于 `0x1ab448` |
| `org.codeaurora.qcamera3.sensor_meta_data.current_mode` | 历史诊断 `int[] {5}`，私有请求 | `tools/device_probe/PrivateRawProbeActivity.java:123`。override 字符串 `0xefe65` 在 `FillInputZoomMetadata` `0x30ede0` 引用。历史 shell 定向盘点未见普通列表中该 key |
| `org.quic.camera.hdrfeaturemode.HDRFeatureMode` | 目前仅证实内部 MFNR photographer 引用，未绑定用户请求值 | policy `0x30ba6`，`MihalMFNRPhotographer` `0x125a84/0x126360` |

完整登记表、VA 与指令链的存档来源为 `docs/analysis/os4-hdr-consumers.md:43–128` 与其链接的 `records/os4-hdr-consumers-2026-10-20/`。其中 core 指 QTI core，区别于 Xiaomi HAL core。检测实际 DCG/LOFIC 需串起 app 提交值、HDRInfo 与能力匹配、最终物理 sensor mode、CHI/RDI 端口、VC/DT、帧计数、实际位宽及同步性。OV50X BIN 的 4096×3072 模式 5 stream `0x11f55a` 为 `0x2d/14/1`，`0x11f5b3` 为 `0x2b/10/5`。模式 4 stream `0x11b4a7` 为 `0x2d/14/1`。AISP 同文件 28–39 行列 DXG combine + binning [4,15]、DXGLofic [5,16]。两条声明加历史双输出可作交叉线索，不能推出独立 LOFIC 积分控制或两路物理同周期。

历史 `0x9002` 私有采集参数用于复现证据，不混入默认生产设置。源码 `tools/device_probe/PrivateRawProbeActivity.java:123–170` 与记录中，Camera2 logical0 / physical2，session `clientName=自身包名+NUL`（byte[]），`processId=自身 PID`、`operation={0}`、`MiStreamUsecase={2}`（int[]），`customizeFunctionMask={4L}`、`trdCloudSwitch={120L}`（long[]），以上短名均在 `com.xiaomi.sessionparams`。HDR 捕获使用 `current_mode=5`、`xiaomi.app.module=163`、lofic=1、DCG packed word=658949、numHDRexposure=2。PRIVATE reader 经 JNI 建立 format 324、dataspace 146931712、usage 1048579；另有 RAW10 use case 524554、opaque 1440×1080、YUV 640×480 use case 524555。历史 repeating 只目标化两 RAW。实际 format 324 descriptor `[4096,3072,1,324,7168,1179651]`；RAW10 stride 5120。普通 format32+37 组合曾 configured 后首帧失败，另一次 physical2 组合发生 Provider SIGABRT，源 `docs/analysis/os4-hdr-consumers.md` 的失败段。两个历史正例 summary SHA 依次为 `79ee7f52433c4420715f0d5594b1fb9b2d700f538cc117f805f523a597d3f736`、`4436dab1eb07c452bbd685dbd712e995b5ef96c291c8fc05ed3ace29aa772d19`。现有实验不确立清库存系统上公开 NDK 可分配 format 324 的合同。

### ISZ 与 SHDR 的配置作用域

- `extracted_os4/odm_unpacked/etc/camera/xiaomi/satsettings.json:27–47` 启用 in-sensor zoom，角色位掩码 6 = Wide 0x02 | Tele3x 0x04，范围字符串 `2.0:19.9999:8.6:120.1:0:0`，条件串 `1:360:400|1:340:370`。这一掩码和 RoleId 0/20 属不同枚举。120–134、219–226 行还按 wide/tele capture case 切换；和值字段未经完整逆向，保留原串。
- 同文件 40–47 行独立列 wide SHDR/DXG 的阈值及倍率范围 `0:0|1.0:1.9999|0:0|0:0`。与从 2.0 开始的 ISZ 配置并列，只能分别证明两类策略。2× 主摄 DCG+ISZ 结合态没有闭环。长焦 8.6 是该配置的逻辑策略阈值，不能换算成物理长焦 8.6×。
- override 实际符号 `ChiMcxStaticPolicy::GetISZCropType @ 0x4b6870`、`UpdateDesiredInfoFor4x4ISZ @ 0x4b6f30`、`UpdateDesiredInfoForMultiLevelISZ @ 0x4b7160`、`GetSensorModeBySHDRState @ 0x4b5450`、`UpdateDesiredSensorModeForSeamlessSHDR @ 0x4b7db0`、`ExtensionModule::EnableSHDR @ 0x518230` 证明有内部消费者。policy `canDo4xISZE2E @ 0x92800`、`canDoISZQuadRawSr @ 0x93410`，`ISZModeEnable` 文件 `0x2d5d1` 由 dump 函数 `0x9db4c` 引用。它目前是诊断字符串。用标准 zoom 请求做 A/B 时，验收需明确物理镜头、最终 mode、active-array/crop、有效视场及细节；只是软件 crop 或镜头切换无法确认 sensor ISZ。

## 4. 调用方门禁

1. **已找到 MIUI/SDK 分流。** Mivi 表 1951–2044 的 SDK `CameraUser=1` 分别有 `36880`（SdkNormal）、`32778`（SdkSupernight）、`36864`（SdkBokeh），没有这三组 SuperHD OpMode 的 SDK 条目。core 在 `parseAllStreamConfigInfo` 的 VA `0x1f84ac` 引用 `CameraUser`，policy 有 `DeviceSessionPolicy::getCameraUser @ 0x6f920`。该函数开头读取策略对象字段并按位分支。字段赋值上游与真实 Binder UID/签名的关系未完整恢复。
2. **确有 clientName metadata 消费。** core 的 `com.xiaomi.sessionparams.clientName` 文件偏移 `0x95851`，由 `VendorCameraSession::extractSessionParams` 在 `0x52a168` 读取，`VendorCameraSession::isAlgoStreamConfigMode` 在 `0x53738c` 引用。另有 `CameraManager::isThirdCameraMode @ 0x190660`，符号和 32 字节函数体显示数值比较路径，未绑定到包名。用户态 clientName 与框架认证的调用方身份应分开记录。Mivi 表的 `Signature` 字段值为 SuperHD、ManualSuperHD、SdkNormal 等流配置名字。
3. **四库字面扫描与证据限度。** 对 core、policy、adapter、override 扫全文件 ASCII 字节，`com.android.camera`、`getCallingUid`、`checkSignatures`、`SYSTEM_CAMERA` 均无精确匹配。`xiaomi.camera.user` 仅在 override `0x78c5b` 得到 `xiaomi.camera.userZoomRatio` 子串，完整字符串自 `0x78c57` 开始。MiuiCamera classes4.dex 原始 `0x7b96dc` 为 `com.xiaomi.camera.userZoomRatio.userZoomRatio`。当前证据无法把它解释为权限字符串、包名或用户角色。同样，字面扫描覆盖不到动态字符串、上层 CameraService、其它库或数字条件。
4. **独立的框架权限边界。** `extracted_os4/product_unpacked/etc/permissions/privapp-permissions-product.xml:9–24` 明列 com.android.camera 与 SYSTEM_CAMERA；APK 位于 product/priv-app。Provider rc `extracted_os4/odm_unpacked/etc/init/vendor.qti.camera.provider-service_64.rc:5–15` 表明服务以 cameraserver 身份启动，并注册相机 provider 和厂商接口。现有样本未绑定具体 SELinux 单条规则、签名比较或 App UID 到特定高像素 Mode 的拒绝分支。标准 Camera2 访问普通 ID 与直接访问厂商 HAL 是不同对象。勿用系统相机 ID 枚举差异替代具体私有会话的拒绝证据。

## 5. 开发入口与验收

Android 文档 [SessionConfiguration](https://developer.android.com/reference/android/hardware/camera2/params/SessionConfiguration)、[OutputConfiguration](https://developer.android.com/reference/android/hardware/camera2/params/OutputConfiguration.html)、[NDK Camera](https://developer.android.com/ndk/reference/group/camera)。

### Java Camera2

先由普通应用声明并获取 CAMERA 权限，用自身 context 调用 `CameraManager.getCameraIdList()`。每个可用 ID 保留 `REQUEST_AVAILABLE_CAPABILITIES`、默认和最大分辨率 stream map、RAW10/RAW_SENSOR 的输出尺寸、public/physical ID、`SCALER_AVAILABLE_STREAM_USE_CASES` 与 request/session/result keys。根据实际公开能力，标准超高分辨率入口先验证 `SCALER_STREAM_CONFIGURATION_MAP_MAXIMUM_RESOLUTION` 与 `SENSOR_PIXEL_MODE_MAXIMUM_RESOLUTION`，为输出声明相应 sensor pixel mode。相机未宣告该标准入口时，私有实验仍需独立标记。优先以正常单 RAW 作为控制组。

```java
// 已在 worker 上打开 camera，已注册 reader 的有界回调。
OutputConfiguration raw = new OutputConfiguration(reader.getSurface());
// 仅在所选 profile 要求 physical 路由时设置，来源为运行时枚举。
if (physicalId != null) raw.setPhysicalCameraId(physicalId);
if (useCase != null) raw.setStreamUseCase(useCase);  // API 33+
SessionConfiguration sc = new SessionConfiguration(
        opMode, java.util.List.of(raw), executor, sessionCallback);
CaptureRequest.Builder session = camera.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE);
// keys 来自当前 camera.getAvailableSessionKeys()，先验证实际值类型。
// 例，已发现且验证为 Integer 的 key 可以设入对应的有界 HDR 诊断组。
if (verifiedDcgSessionKey != null) session.set(verifiedDcgSessionKey, 658949);
sc.setSessionParameters(session.build());
camera.createCaptureSession(sc);
// onConfigured 后另建 still 请求，addTarget(reader.getSurface())，再 capture。
```

该例只演示传参位置和失败边界。使用 `CaptureRequest.Key<Integer>` 的前提是运行时 Java key 合同匹配，名为同一键的原生 TYPE_INT32 不保证 Java 标量/数组映射相同。根据当前 ID 返回的 typed key 和实际 metadata 读回核对。Session 参数进入 `setSessionParameters`，still-only 参数进入独立 still request，preview 请求只带其必需参数。公共文档保证的是 regular/high-speed 与声明的键，历史 Xiaomi 探针提供私有数值 session type 的运行线索。框架允许对象构造、可提交、configured、输出交付以及传感器选模各自单独记录。若 key 未向普通应用发布，把它记录为该入口不可用，避免在生产代码中硬编码私有 metadata ID。

最小矩阵先测 `regular + 单标准RAW`，再对当前特征列出的高分辨率尺寸测标准 max-resolution。私有实验依次单独比较 `0x9004 + 0x80103 + format37`、`0x9007 + 0x80103 + format37`、`0x900E + 0x80103 + format32`。200MP 仅用当前已证实 16320×12288 静态模式的 S5KHPE 比较 `0x9004` 或 `0x9007` 配 `0x80106 + format37`。这些是证据绑定的实验组，缺少匹配的公开 ID、类型、Surface 或有效输出即记录失败点。首轮保持有限帧、低 buffer count。配置/结果通过后再单变量验证 remosaic key、可选预览与组合；历史 0x9002 HDR 多输出另作一组，勿和第一轮 200MP 共用拓扑。

### NDK

用 `ACameraManager_getCameraIdList`、`ACameraManager_getCameraCharacteristics`、`ACameraMetadata_getAllTags/getConstEntry` 建立公开能力矩阵。已有当前 provider 数字 tag 与类型的确切绑定时，用 `ACaptureRequest_setEntry_i32` 等真实类型 setter 及返回值，按 SDK/系统支持用 `ACameraDevice_createCaptureSessionWithSessionParameters`。NDK 这个公开入口的函数签名没有任意 operation mode 参数。需要验证私有 OpMode 和 stream use case 的实验，保留 Java 配置会话，JNI 负责获得 `Image` 或 AHardwareBuffer 及消费；标准 NDK 图像入口可用 `AImageReader`、`AImage_getPlaneData`、`AImage_getPlaneRowStride`、`AImage_getTimestamp`，按实际格式核对。RAW10 每 4 像素 5 字节，始终逐行按 stride 读取；校验 plane 长度、每帧释放 Image、停止 repeating 后关闭 session、reader 和 device。

每个实验记录真实命令起止、预算、入参、退出状态与原始文件 SHA256。采集结果按 frame number 与 SENSOR_TIMESTAMP 对齐，保留尺寸、格式、stride、plane 字节数、checksum、active physical camera、CFA 证据与 Provider 状态。将 `SecurityException`/可见性过滤、invalid-config、onConfigureFailed、capture failure、实际降级以及无图像超时单列。高像素成功须有实际 RAW、无插值/回退证据及受控 CFA 检查。ISZ 成功须区分真实 sensor crop 和软件 crop。同步 DCG/LOFIC 须验证两 buffer 的端口身份、帧计数、曝光时间及增益模型。后续设备测试按项目要求先查电量 ≥20%，至少每 30 秒重查，电量不足或读取失败时结束采集，由用户执行任何手机重启。

## 6. 输入身份与只读复核记录

基准目录 `<STOCK_ODM>`，除显式外均在其下。新读的关键输入 SHA256：

| 输入 | SHA256 |
|---|---|
| etc/camera/xiaomi/mivivendorstreamconfig.json | `4a0bf163c51fb7c1ab01405b30d4513ca423cb0aac9a1416d996c9e7d0cd1df2` |
| etc/camera/xiaomi/aispsensormodesettings.json | `79dc31095a5988dda9798e09020d3893acd033d9233ba4d926f871cd56690f69` |
| lib64/libmicamera_hal_core.so | `60a28db44f69f3d19f6b645185a8799a7c63e63c39dfed7e5052d73207f08400` |
| lib64/libmicamera_hal_policy.so | `4366ea8c6ab940ede76805b136995ef1b29297d08e7b02ef603e4185645129fb` |
| lib64/libmicamera_adapter.so | `4e83dcda82888227e437fbb35fe8c8075616ac34c203a948ae60237eb475a13d` |
| lib64/hw/com.qti.chi.override.so | `71f92c120b33330d77942ad66818d69a74b1ee12ceb5d339019a027c2b1f7112` |
| lib64/hw/camera.qcom.sm8850.so | `4facc59bdfa0659536e15c4ee6eb266b514854a2af630ff3aef3b96994f8c3e9` |
| lib64/camera/com.qti.sensormodule.nezha_semco_ovx10500u_wide_i.bin | `dd38771f4aa864fda6b80933da794c2097eef8ee12fc748f5189fd98a656e613` |
| lib64/camera/com.qti.sensormodule.nezha_semco_s5khpe_tele_i.bin | `563f1eda3f90cd5c808ecc9fc908bf4391ab84d9416ecb2edd591b77f754b504` |
| lib64/camera/com.qti.sensormodule.nezha_ofilm_s5kjn5_ultra_i.bin | `f2ab01334f9d95508c824d057598cf6f3dc884e27a126686a70de728548d001a` |
| lib64/camera/com.qti.sensormodule.nezha_sunny_ov50m_front_i.bin | `0a01f60273960511621471b8a3d316bb81aaee640499a3d4b0232f446145cb14` |
| product_unpacked/priv-app/MiuiCamera/MiuiCamera.apk（与 odm_unpacked 同级） | `4637b77d5b365260f8089318179206d42d0ba842fb08109f203f1ea9d3908f63` |
| product_unpacked/etc/permissions/privapp-permissions-product.xml（同上） | `d5d761657830147c60e77d0a6a248d76e16371b1fb89e275f43481694632c22c` |
| OPPO 本地说明 | `db5b924ada94131600a576c15f420ab3bc6f6baeec48fc6445c08881e1e76f0f` |

2026-12-09 本机记录的实际时段（UTC+08:00）：21:32:27.684080–21:32:29.947785，PowerShell 读取五 ELF、SHA256 与 ASCII 扫描；21:32:43.868592–21:32:44.179625，Mivi 表行号与文件枚举；21:34:02.186929–21:34:03.978030，`python.exe -B -` 从 stdin 读取内联脚本，解析五 ELF 的 .dynsym/.text/.rodata，匹配 AArch64 ADRP+ADD，查 APK ZIP 成员；21:34:41.429019–21:34:41.749103，`python.exe -B -` 复核 BIN 字节、DEX 字符串/哈希及指令字；21:35:23.127598–21:35:23.210517，`python.exe -B -` 解析四 BIN 的符号表/模式/stream 并复核四库精确字面。各批主要解析退出 0。环境未直接提供 rg 和 Python capstone 导入，分别以 PowerShell 枚举和 Python 标准库解析继续。ADRP+ADD 匹配只覆盖相邻窗口中精确字符串起始地址，是定向 xref 证据。现有报告中历史设备操作时间、完整参数和输出摘要沿原档引用。仅报告为写入目标，未运行会生成项目文档的工具，未更新参数台账。无设备或固件变更需回滚。
