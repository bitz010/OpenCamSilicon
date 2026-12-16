# Huawei Mate 90 Pro Max · CMM-AL00 传感器模式与增益分析报告

**CMM-AL00_7.0.0.111_SP12C00E111R6P4 · Kirin 9050 · HarmonyOS 7 · offline_only**

[双语模式表](HuaweiMate90ProMax_全镜头模式表_Astra版.html) · [中文长图](HuaweiMate90ProMax_传感器模式介绍图_Astra版.png) · [English poster](HuaweiMate90ProMax_Sensor_Mode_Atlas_EN_Astra.png) · [验收记录](verification.json) · [验证边界](progress.md) · [证据索引](thought-chain.md)

**OpenCamSilicon 首个鸿蒙机型 · Stage 2D**

**先区分三个问题。** 固件提供什么配置，看平台清单与 settings；某个配置走哪条写入路径，看 CFA 转换、描述表与原函数回放；普通应用能否拿到它，要看身份、设备发布和最终 profile。这三者的分母分别是模组、配置行和应用可见的流，不相等。主摄结论是 **TCG_2EXP（注释 Loficbypass，未见实机硬件 LOFIC 开关实锤）**。潜望 M11 的高分辨率配置不构成第三方 200MP RAW 交付承诺。

## 1. 来源、完整性与物理范围

3 个原始 ZIP 的 SHA-256 与包旁 `SHA256SUMS.txt` 一致。78/78 个组件通过 OTA 内嵌 SHA-256 和磁盘回读校验，其中 71 个 `.img`。9 个 EROFS 镜像直接可读，83,965 个普通文件逐个核对成功。`system` 提取了完整文件树，不只是相机子集。没有挂载镜像。

本报告整合 Stage 1 归档、Stage 2A 指令审计与 Stage 2C 体系分析。第 6–15 节为鸿蒙专项，第 16 节是原始 558 行技术表。`H` 代表 `chip_prod/etc/camera/hal_repository`。代码地址为所属 ELF 链接 VA；原表行号从 1 开始，idx 从 0 开始。全量表和回放按域、模组、序号关联，而非根据重复的 M 名称拼接。下表为构建输入指纹，不发布原始二进制。


|输入|字节|SHA-256|
|---|---|---|
|cmm_al00_deep_re.json|31761318|522257be64325eecf63f2bba88ee06516bf6331497e7c6490a29052d359a67f5|
|camera_inventory.json|32074203|fcceb931de8d04d344a4b72783e4115a5f750c4d457f943e7aec5db1105ba14b|
|stage1_inventory.md|25546|31b67529dc5c56c7ab16273cb671d92e09eb5672c75a2039d28f327120026171|
|stage2_re_summary.md|27482|4d60b6ca56f801c67fd8b0833c8cf99c2a3a1814331cb6a781c1753bc91450cc|
|stage2c_harmony_architecture.md|61994|b7c39273a2a88dd91d0478a3edf0fc0f6297348c65e6d9e7d6e5444bb246f479|
|stage2c_harmony_deep.json|16601799|81581aee1adf595a0996941dbc68bb07fdd759f1d2e94b8934116b77351840fe|

`sys_prod/variant/hw_oem/CMM-{AL00,AL10,AL10P}/etc/param/hw_defaults.para` 的处理器字段分别在 34、36、38 行：AL00 为 **Kirin 9050**，另两款为 **9050 Pro**。`sku.dtbo` 逐份保留 41 份 DTS 的源路径、节点行号、属性和 `target`；仅 `CMM_AL00_VA…VF` 六份为目标，均 `nanchang/Kirin9050`。另有 AL10 22、AL10UD 10、AL20 3；没有名为 AL10P 的 DTS，不把 UD 直接认作 AL10P。

`H/system/platform_device.json` 的 `ispCameraId`、`deviceId` 和 `H/system/media_control.json` 的顶层 ID 是三个命名空间。`iwc_platform_device.json` 单独定义外接模组。以下是**配置关系**，不是实机枚举结果：

|media ID|对象|sensor device ID / 关系|发布字段|
|---|---|---|---|
|0 / 1|后 / 前逻辑|0→2,4,5；1→3,6|无显式 flag|
|2|C135XSL 或 C135LPG|0x20000，ISP 0|无|
|3 / 4 / 5|C131YHD / C019MVP / C107MSJ|0x20001 / 2 / 3，ISP 1 / 2 / 3|无|
|6|ToF，平台列 CXW / MUF|0x20005，ISP 5|2，桥接过滤|
|7 / 9|MSC NQK / IWC MSC HPG|0x20004 / 0x2000a|0|
|8 / 13|IWC C035VRU / C107MSJTP|0x20009 / 0x20010；TP host=0x20003|无|
|10–12|前、广角、MSC swing FS|0x20006…0x20008|0|

`dtbo/00_00006019.dtb.dts`：C107MSJ:34151、C019MVP:34242、LPG:34281、XSL:34325。主摄两候选均是 **I3C**、index 9、PHY 1；MVP、VRU、HPG 也是 I3C，MSJ/TP、YHD、NQK、CXW 是 I²C。六份目标 DTS 的 ToF 节点名为 CXW，不能凭库中存在 MUF 就认定 AL00 安装 MUF。`golden_ids` 以二进制字节核对 XSL=`IX5065MY`、MSJ=`OV52AHY`、MVP=`C200`、NQK=`OV03A4P`、YHD=`C320`；不是所有供货版本的唯一料号。

### 1.1 平台表与 ELF 边界

两份平台文件分别为 `H/system/platform_device.json` 与 `H/system/iwc_platform_device.json`。R/F 计数只记同名 settings。间距为只读解析 ELF64 节头得到的 `.plt.sh_addr − (.text.sh_addr + .text.sh_size)`，单位字节，不将对齐区域当成可执行功能。

|模组|平台|驱动 / 总线|设备 ID / ISP|R / F|间距|归属|
|---|---|---|---|---|---|---|
|C135XSL|platform_device.json|cam.CMM.c135xsl.so / I3C|0x20000 / 0|29/30|48|main|
|C135LPG|platform_device.json|cam.CMM.c135lpg.so / I3C|0x20000 / 0|27/0|40|main|
|C131YHD|platform_device.json|cam.CMM.c131yhd.so / I2C|0x20001 / 1|28/28|52|main / igs|
|C019MVP|platform_device.json|cam.CMM.c019mvp.so / I3C|0x20002 / 2|25/23|44|wide|
|C107MSJ|platform_device.json|cam.CMM.c107msj.so / I2C|0x20003 / 3|33/33|40|tele|
|C071NQK|platform_device.json|cam.CMM.c071nqk.so / I2C|0x20004 / 4|4/4|48|msc|
|C806CXW|platform_device.json|cam.CMM.c806cxw.so / I2C|0x20005 / 5|33/33|44|ID 6 · OHOS 独占；EX1 为附表，无同名根|
|C806MUF|platform_device.json|cam.CMM.c806muf.so / —|0x20005 / 5|50/50|52|平台候选，AL00 六板均未激活|
|C131YHDFS|platform_device.json|cam.CMM.c131yhdfs.so / I2C|0x20006 / 0|0/0|52|swing / IGS · 仅驱动，无独立表|
|C019MVPFS|platform_device.json|cam.CMM.c019mvpfs.so / I2C|0x20007 / 65537|0/0|48|swing / IGS · 仅驱动，无独立表|
|C071NQKFS|platform_device.json|cam.CMM.c071nqkfs.so / I2C|0x20008 / 65540|0/0|48|swing / IGS · 仅驱动，无独立表|
|C035VRU|iwc_platform_device.json|cam.CMM.c035vru.so / I3C|0x20009 / 8|25/0|48|外接 · 专用块写|
|C071HPG|iwc_platform_device.json|cam.CMM.c071hpg.so / I3C|0x2000A / 4|3/0|48|IWC 光谱 · 独立驱动|
|C107MSJTP|platform_device.json|cam.CMM.c107msjtp.so / I2C|0x20010 / 7|34/0|44|host 0x20003 · 独立配置|

C806CXWEX1 是额外的 settings 表，不是第 15 个平台设备，也不引用 CXW 的动态写入作为自身证据。C071NQKFS 等 IGS 项有驱动没有同名表；C071HPG 有独立 IWC 驱动、描述表和常规表。C806MUF 虽然有两域配置和回调，VA–VF 无对应激活的 sensor_name，不能当作本机已装。

### 1.2 标定样本与型号边界

下表取 `chip_prod/etc/camera/golden_otp/<模块>/OTP_GOLDEN.bin` 中两段相距 `0x1e` 的 NUL 结尾 ASCII。偏移以每个文件的第 0 字节为起点。它们是随包标定样本的字面值，不是实机读取的模组序列或已确认的零售 CMOS 型号。

| 模块 | 字段 A @ 偏移 | 字段 B @ 偏移 | 字节 | SHA-256 |
|---|---|---|---|---|
| `C019MVP` | `C6PA15 @ 0x53ad` | `C200 @ 0x53cb` | 24576 | `caffad326557277447ec5ded0270befa3c3fd9be6e961d68c721eea5ba1f4826` |
| `C071NQK` | `C65F02 @ 0xb403` | `OV03A4P @ 0xb421` | 49152 | `3d91517f74fe3508716127acfb3d87b126b2123087e2adcea6b3db208acca4bb` |
| `C107MSJ` | `DBSR01P1D @ 0xeb2c` | `OV52AHY @ 0xeb4a` | 71680 | `188c0ea9cff83077b1a9a9d5b988c97b21fadedd26a3353a26a6e72ffcc97fa1` |
| `C131YHD` | `C6EA01 @ 0x709c` | `C320 @ 0x70ba` | 32768 | `4793c46c706505d1b950cd8e41ed3fd2d41730cb614b5ec27cd698b2022e8009` |
| `C135XSL` | `DBSR03P1DA @ 0x14550` | `IX5065MY @ 0x1456e` | 83968 | `e5d249757c501b1f778bf5d40e09df1731529b5736cd03d2d68d25636de3791c` |

- `C107MSJ` 和 `C107MSJTP` 模式注释均含 `OV52A`；`C071NQK` 注释含 `OV03A`。不把 XSL 的 `IX5065MY` 转填到 LPG，也不替 `C200`、`C320` 补厂商前缀。
- `H/sensor/matchid/{C019MVPFS,C071NQKFS,C131YHDFS}/SensorMatchIdConfig.json` 的 `chipIdVal` 依次为 `0x012191`、`0x6C204446`、`0x1091`。详见 JSON `modules[].matchid`。
- `chip_prod/etc/camera/MscOcclusionDetection/RedMapleObDet.xml:12` 同行出现 `mscLvConvergeThres` 与 `红枫收敛`。`C071NQK` 和 `C071HPG` 的 OTP 表均含 `mscAwbInfo`；后者角色为 `iwc_msc`。
- `chip_prod/etc/camera/ITOF/ITOFSensor_IC_Match.xml` 列出 `C806CXW`、`c806muf`，以及 `AW`、`ETEK` 和 `23060806-007`。`C806QUO` 有 ITOF 配置文件和库内引用，但不在两份平台 sensorList。

## 2. 能力如何到达应用

### 2.1 HarmonyOS 原生

1. `system/system/app/Camera/{Camera,CameraPicker}.hap` 同属 `com.huawei.hmos.camera`，版本 `7.0.1.187`，模块 `phone/picker`。解压后 `ets/modules.abc` 的 `multimedia.camera` 分别在 `0x3179c5/0x2e94a5`；两者还含 getSupportedModes、PROFESSIONAL_PHOTO、HIGH_RESOLUTION_PHOTO、enableRawDelivery 等字面量。它们证明引用，不能替代某次拍摄的调用跟踪。
2. `system/system/lib64/module/multimedia/libcamera_napi.z.so` 的 `RegisterCameraModule.cfi@0x51e4`，结合导入表和 `libcamera_napi_base.z.so` 的 `CameraManagerNapi` 入口。`platformsdk/libcamera_framework.z.so`：`GetSupportedCameras@0x181264`、列表 `0x18191c`、服务取回 `0x182184`、`FilterDeviceList@0x182ff8`、`SetProfile@0x184424`、`GetSupportedModes@0x1891a4`、输出能力 `0x1c2f34`；IPC proxy `GetCameras@0x2e4e70`、`GetCameraAbility@0x2e92fc`。
3. `libcamera_service.z.so`：`HCameraService::GetCameras@0x1b3840`、`ParseCamerasInfos@0x1e25f0`、`FillCameras@0x1e42e8`。`0x1e4440..60` 查调用 UID、系统应用 token，未通过者跳过 `0x1e4488 ChoosePhysicalCameras`；`CheckWhiteList@0x1c7b8c` 的特殊 UID 是 0、0x440、0x448，否则调用 `IsSystemAppByFullTokenID`。这是身份判断，不是已发现逐包名、逐镜头的通用白名单。
4. `HCameraHostManager::GetCameras/GetCameraAbility@0x19ca6c/0x19ccc8` 经 HDI；服务依赖 proxy 1.0…1.7。**不能画成内置相机必经 host 1.0 再调 daemon**：`vendor/lib64/libcamera_host_service_1.0.z.so@0x8f98/0x9844` 走 VDI，`vendor/etc/hdfconfig/camera_host_config.hcb+0x2f/+0x3e` 是 `vdiLibList` 和 `libcamera_external_usb_camera.so`。另一边 `vendor/lib64/libcamera_daemon.so` 自有 CameraHost 注册 `0xa45af4`、多版本 stub、取 ID `0xa49f54`、取能力 `0xa4a2f4`。单凭依赖表不指定协商版本。
5. daemon `MediaCtrlProvider::LoadConfigTable@0x1a8c9d8`，`0x1a8d770/0x1a8deec → ConvertXml2DataTable@0x1f0f4e4`，独立工厂加载 `0x1a8d77c → 0x1a97e90`。`CapabilityReport::Init@0xa3dfb8` 中 `0xa3e160 → ConvertDataTableManager2Meta@0x6ade20`，取回 `0xa3e5d8`。`H/sensor/capabilities/C135XSL/C135XSL.xml:3–14` 引用平台、位置、产品和传感器表；`C135XSL_LOGICAL/C135XSL_LOGICAL.xml:13–21` 又叠加实体、HighSpeed 和逻辑表。`capability_xml` 保留 228 份 XML 的键、值及按行排列的节点，不能只读 `tag/value` 而丢掉 `width/height/intent`。

|能力|原厂/系统路径|普通 `@ohos.multimedia.camera`|ANCO Camera2|
|---|---|---|---|
|模式|系统映射含专业拍照 JS 5、专业视频 6、慢动作 7、高分辨率 11|基础返回对 `1→1,2→2,15→12`，即普通拍照、视频、安全拍照；并非每台设备都返回三项|不是这套 JS 枚举；依赖转换后 characteristics|
|200MP / 50MP|MSJ Standard:259–271 高分辨率 capture 16384×12288 及 8192×6144；XSL Standard:232–238 有 8192×6144|高分辨率枚举受限，普通拍照是否也给同尺寸需看该 profile；不宣称全禁|未取得转换后的尺寸表|
|RAW|XSL Standard:13、MSJ Standard:9 的 RAW size 为 8192×6144|显式 RAW delivery 的查询和开启受系统身份检查，不能据此判定所有其他格式接口|不能把原生 RAW 表直接当 Android RAW capability|
|TCG / LOFIC|XSL `SensorHalCap.xml:189,422` 为 `HAL_PRIVATE_SENSOR_HDR_INFO_CONFIG`、`HAL_PRIVATE_TCG_INFO_CONFIG`；包含普通拍照 30、普通视频 60 等配置|无直接选择这些私有项的基础模式键；不排除自动管线使用|无从这些 XML 直接控制的证据|
|高帧率|`C135XSL/HighSpeedCap.xml:3–23` 列 1080p 30–120、30–240、120 固定及 240 固定|慢动作专用模式受限；框架 `RemoveExtendedVideoFrameRates@0x1c37a8` 的 `0x1c3818` 比较 50，不是普遍删除 120/240 的证据|实际 high-speed 列表未知|

原始映射见 `chain[libcamera_napi_base 完整路径].mode_maps`，基础/系统正向表 `0x71a70/0x71d1c`，反向 `0x71aa8/0x71ae8`；`GetSupportedModes` 身份调用 `0xd4284`，输出能力 `0xd48a8`（基础反向还含 0），创建会话 `0xd9ba0/0xda4a4`，RAW `0x10c478/0x10c63c`。**私有键、API 身份、NO_USE 是三件事**：`SENSOR_MODE_NO_USE` 的数值是 0，常规 10 行。XSL idx2 与 idx3/4/5 的 1753 条静态写入完全相同，后三者分别是 staggered binning、aperture、seamless。NO_USE 不能当作硬件禁用证明或应用黑名单。

### 2.2 Android 兼容容器

- `anco_hmos` 下没有 `Sensor*Cap.xml`。`system/priv-app/HwCamera2/base-master.apk` 的 `classes.dex` 中，`Ltb;->setUpCameraOutputs+调用点 0x10ed40` 调 `CameraManager.getCameraIdList`，`0x10e15c/0x10e694` 调 `getCameraCharacteristics`。这里是解压后 DEX 文件偏移。`system/framework/framework.jar!classes2.dex` 的 `0x1978c8 → CameraManagerGlobal.getCameraIdList`，`0x194bb2/0x194bb8` 连接服务并提取列表，`0x194af6` 调 `shouldHideCamera`，其 `code_item@0x1947cc` 读取 `DeviceCameraInfo.mDeviceId`，不是传感器分辨率判断；`0x196d54` 调 `ICameraService.getCameraCharacteristics`。
- 原生 daemon `GetPublishedDeviceMap@0x1e60b9c` 先检查发布状态；`0x1e60cd4` 比较 flag 2（日志字节 `0x8acf4`、`0x8ad05`：OHOS only），`0x1e60f24..2c` 另查标记 `0x80030023`。`SerializeDeviceMap@0x1e612a8` 与 `camera_bridge.sock` 对应兼容侧 `vendor/anco_spec/vendor/lib64/libcamera_daemon.so` 的 `DeserializeDeviceMap@0xf4424`、`AidlCameraProvider::getCameraIdList@0x10728c`、`AidlCameraDevice::getCameraCharacteristics@0xff19c`、`ConvertFromHal@0x155b94`。
- `anco_hmos/system/bin/cameraserver` 的 characteristics `0xe7658`、`LensDiscoveryManager::refreshDisguiseStateLocked@0x16652c`、`shouldHideCameraId@0x167ea8` 还有条件伪装/隐藏逻辑，对字符串 0、1 和列表有例外。ID 6 被上述桥接规则排除，不能进一步断言所有 Android 调用方永远只看到 0、1。`anco_dex` 保存 199 个筛选出的 invoke 点，`chain` 保留兼容层、启动 rc 和原生方法体。

## 3. 从模式名到固件寄存器

`SensorDevice::LoadSensorSpec@0xdba8ac` 中 `0xdbabdc` 调 dlopen，随后 `0xdbac04/38/68` 调 dlsym；`HispSensorDevice::LoadSettingsInfo@0xd44c40` 及 `0xd44f0c` 读配置。`SensorModeSelector@0xcad4c8` 有 CFA、曝光、FPS、PD、尺寸等匹配条件。下表为每个驱动的原始入口；`drivers` 另存导出、段地址、`.gnu_debugdata` 符号同址别名、只读区对齐候选指针和 vtable 槽；指针值相等不等于已执行。

|驱动|GetParam VA|GetSpec VA|vtable 数|代码块|ISP override VA|初始 lane|
|---|---|---|---|---|---|---|
|C019MVP|0xf158|0xf950|4|56|0x867110|3|
|C019MVPFS|0xf050|0xf600|4|55|—|—|
|C035VRU|0x12b10|0x14920|5|64|0x868a30|3|
|C071HPG|0xf0a8|0xf620|4|55|0x86d880|1|
|C071NQK|0xf0a8|0xf628|4|55|0x86ef40|1|
|C071NQKFS|0xf0a8|0xf628|4|55|—|—|
|C107MSJ|0x16324|0x184f0|5|69|0x870d70|3|
|C107MSJTP|0x162cc|0x1837c|5|69|0x870d70|3|
|C131YHD|0xf408|0x101bc|4|57|0x873ca0|3|
|C131YHDFS|0xf050|0xf5fc|4|55|—|—|
|C135LPG|0xf900|0x111cc|4|61|0x877400|3|
|C135XSL|0xf900|0x11184|4|61|0x878640|3|
|C806CXW|0xf9e8|0x126a0|4|76|0x879740|2|
|C806MUF|0xfdc8|0x139d4|4|80|0x87d8e0|2|

XSL 的 Param/Spec vtable 是 `0x3b4f8/0x3b540`；`IsSupportDcgVs` 与多个方法共用 `0xf9e8: mov w0,#1; ret`，是返回值，不是寄存器写入。FS 三库没有同名普通 setting 表；EX1 有表但没有同名独立 cam 库，保留空关联。

### 3.1 关键转换证据

1. daemon `AcquireCameraById@0xd5b6a4` 的 `0xd5becc` 调 `ConvertResolutionInfo2CisInfo@0xca73ec`，分别调 `ConvertBasicInfo@0xca4634`、`ConvertConstraintInfo@0xca656c` 和 `ConvertSensorResData@0xca6a60`。
2. `_GLOBAL__sub_I_HISPSensorResolutionInfoConverter.cpp@0xca9a64` 构造 26 个 CFA 映射对，`0xca9d40/50` 取 `0x2326e6 BINNING_TCG` 和 `0x2326ee TCG`，`0xca9e10..2c` 每对步长 0x30。`0xca4c8c` 查树，`0xca4d38..40` 把目标设为 `cis_info+0x1c` 并调 `0xca62a0`；`0xca6364..a8` 查 `0x23319a0` 的 15 个 24 字节条目。**TCG=9**。独立的 `AP_SENSOR_TCG_2EXP` 是 `0x2340150` 第 7 项（从 0 数），曝光类型另写 `+0x114`，不能用 7 选择写表。`chain.daemon.converter` 可逐条查地址。
3. `chip_prod/etc/firmware/isp_fw_es.elf`：`cis_set_settings@0x822f20` 用 0x6f8 步长，`cis_fill_set_aec_array_settings@0x80b9f0` 在 `0x80ba44` 读 `+0x1c`，5…10 或 13 走多路，否则正常路径 `+0x98`。通用 `0x80b870..ac`：5/6 → +0xa8，7/8 → +0xb0，9 → +0xb8，10 → +0xc0。MSJ 自定义 `0x870a30` 的跳表 `0x126f3d5 = 00 00 02 04 06 06 00` 令 13 也走 +0xb0。MSJ 与 TP 同一 ops `0x1049fd0`，`module_init_c107msj@0x871010` 注册表 6 个槽，TP 用自己的 config 回放。
4. `cis_fill_aec_array_multi_expo@0x8098a0` / 正常 `0x807370` → `cis_fill_aec_item@0x806c60` → `cis_write_aec_settings@0x80af70` → `0x80b058 BL sensor_cci_write@0x804870`。`isp.descriptors` 每项 0x134 字节，+0 为 kind、+0x130 为数量，+4 起的 `<HHhhHH>` 是地址、掩码或字面值、带符号位移、未命名字段、地址字节数、数据字节数。非字面项 `shift<0` 右移，否则左移，再 AND 掩码；不是器件读改写证明。39 个描述表中 2 空，200 个非空动态项各试 0、0x13579b、0xffffffff，逐项比对 600 次。

### 3.2 双主摄：按域复核 TCG、旁路注释和控制路径

|域 / 模组|模式 / 索引|原表行|流|fps|AG 约束|DG 约束|写数|描述表|
|---|---|---|---|---|---|---|---|---|
|regular-C135XSL|M03 / idx7|3386|14/14 bit|30|1–96×; 1–9.6×; 1.4–8×|1–15.99×; 1–15.99×; 1–15.99×|1753|0x1074bc8|
|regular-C135XSL|M16 / idx25|14223|14/14 bit|30|1–128×; 1–12.8×; 1.4–8×|1–15.99×; 1–15.99×; 1–15.99×|1753|0x1074bc8|
|regular-C135XSL|M17A / idx26|14880|14/14 bit|60|1–128×; 1–12.8×; 1.4–8×|1–15.99×; 1–15.99×; 1–15.99×|1753|0x1074bc8|
|regular-C135LPG|M02 / idx6|2570|14/14 bit|30|1–96×; 1–9.6×; 1.4–8×|1–15.99×; 1–15.99×; 1–15.99×|1653|0x1066d60|
|regular-C135LPG|M16 / idx24|12934|14/14 bit|30|1–255×; 1–25.5×; 1.4–8×|1–15.99×; 1–15.99×; 1–15.99×|1653|0x1066d60|
|factory-C135XSL|M03 / idx7|3261|14/14 bit|30|1–96×; 1–31.875×; 1.4–8×|1–15.99×; 1–15.99×; 1–15.99×|1715|0x1074bc8|
|factory-C135XSL|M16 / idx25|13773|14/14 bit|30|1–128×; 1–64×; 1.4–8×|1–15.99×; 1–15.99×; 1–15.99×|1715|0x1074bc8|
|factory-C135XSL|M17A / idx26|14415|14/14 bit|30|1–128×; 1–64×; 1.4–8×|1–15.99×; 1–15.99×; 1–15.99×|1715|0x1074bc8|

五条常规、三条产线的原始注释均含 `HcgLcgCombine_Loficbypass`。这里的“2EXP”是 AP 类型；流数量、积分时间组和增益寄存器组不能互换。尤其 XSL M17A 两域注释的 FPS 不同；下段 M17A 指常规域。

均为 `AP_SENSOR_TCG_2EXP`，VC0/1、DT 0x2d、[14,14]；三段 DG 各 1–15.99。XSL M03 另有 VC2 4096×768 FULL_PD 和 VC3 2048×384 SPARSE_PD，均 RAW14，不能误算成第三、第四曝光。M17A 注释写 CPHY_3072M，但结构 `mipiRate=[3456.0]`，两值并存。

- XSL `config 0x1074068 → [ +0xb8 ] 0x1074bc8 → 0x1076df4`（首项文件偏移 `0x7dddf4`）；LPG `0x1066270 → 0x1066d60 → 0x1068f58`。VTS `326d/320e`、CIT `3e00/3e01` 分别为高 8（>>16 & ff）及低 16（& ffff）。AG `3e08/3e82/3e12` 各 16 位。三组 DG `(3e06,3e07,3e2c)`、`(3e80,3e81,3e90)`、`(3e10,3e11,3e3c)` 均 `>>10 & f, >>2 & ff, & 3`。组保持 `3800=00/10/60`、预快门 `3230/31` 均有条件，不拼入每帧必写列表。
- 实际执行 kind 9 写请求：`320e=02b8, 3e01=0186, 3e08=01ec, 3e82=01fd, 3e12=020e` 等共 16 笔。对照 kind 10 多 `3e22=00,3e04=0197`，不是给 M03 补的第二组 CIT。模式静态表是另一批值：XSL M03 序号 989–994、LPG M02 序号 924–929 都是 `3e01=00,3e02=0c,3e04=01,3e05=f8,3e08=05,3e09=00`。模式初始化写过 3e04 不等于每帧调它。
- `c135xsl_get_custom_dcg_ratio@0x879280` 和 LPG `0x878000` 返回 10.0。`sensor_prepare@0x878ab0/0x877830` 中的校准读取与 `isp_metadata/es_metadata_sum` 的 `c135xsl_get_gain_calib_ratio` 日志对应（记录 `0xb0a66`，ID 0x15ee）。页 `6fff=0` 后读 XSL `96c8`、LPG `9708` 两字节；有效路径 `raw/1024−0.1` / `−0.6`。注入 0 均得 10.755，注入 0x3000 分别 11.9、11.4；getter `0x879210/0x877f90`。常数、校准比、寄存器码三者不同。
- `c135xsl_convert_multi_gain@0x878fb0` 的 kind 9 三通道路径：乘数为 `state[+160h]`、1 和 `(lines[1]+mode[+158h])/(lines[2]+mode[+348h]) × calib/state[+164h]`，有零值保护。原函数输入 `[100,100,100]`、行数 `[100,80,10]`、偏移 0、比值 10/8、校准 10.755，结果 `[1000,100,1075]`。这是换算结果，还不是 AG 地址上的数值。
- `chip_prod/etc/camera/seamless/SeamlessMgr.xml:3,34–35` 原文 `THIRD_PARTY_ENBLAE=1`、`TCG_FWC=10.755`、`IS_NEED_LOFIC_ISO_TCG_THRESHOLD=1`。`SeamlessConfig.xml:248/530` 是 **BackMain 场景 0=2200，场景 28=2700**，不是 XSL/LPG 各一值；`:264/541` 的 LcgLoficExpoRatio 均 8。`libips_core.so` 两条 `LoadTcgTH` 在 `0x1668a14/0x16bd6d4` 引用 `0x5331ae`，目标偏移 +0x20/+0x54；`UpdateIsoConditionInCapture/UpdateIsoCondition@0x170ce10/0x170ed64` 包含多重比较。daemon `GetAeLoficRatio@0x2117e3c`，ISP `AeAitmCalcLoficAtrCurve@0x8c4280`、`CalcVmLutTabForLofic@0xb50000` 是算法侧证据。没有确认把 2200/2700 直接转为特定地址某一位，不能宣称已解出物理 LOFIC 或 MCG。

### 3.3 长焦和其他镜头

|对象|常规模式与寄存器证据（地址十六进制）|
|---|---|
|C107MSJ M11|`settings.json:7340` idx13，HEX→HEX_MODE 12，`exposureMode=null`，注释 LIN、woRM、noPD，VC0/2B RAW10。304 笔静态写中序号 19、20、225–230 的 `3809=00,380b=00,3808=40,380a=30,380c=05,380d=91,380e=32,380f=9b` 与 16384×12288、HTS 1425、VTS 12955 对上。回放 kind 12 的 AG `3508/09`，只有 `3500–02` 一路 CIT。AG 1–15.9375、DG 1–31.99；请求 16× 的通用码被夹到 0xff0。|
|C107MSJ DCG / DAG|`SensorHalCap.xml:644 HAL_PRIVATE_DCG_SUPPORT_BIT_DEPTH=12`。M13/13A/15/15A/17/19 的 CFA→DCG_SENSOR_MERGE 8，RAW12；M22 `HEX_DAG`→13、RAW12，AP 曝光字段为空。`0x1046e80` 的两组 CIT `3500–02/3540–42`，AG `3508/09,3548/49`，DG `350a–0c,354a–4c`，对应 `>>10 & 1f, >>2 & ff, <<6 & c0`。`0x872f10` 写 `1ff=0` 读 `36cc`，注入 1000h 除 1024 得 4；`0x871a50` 自定义固定 4。`0x871bf0` 在 `871cd4` 区分 13，其他路径用 `871ce8 fdiv`，再乘增益并截断。证明软件对 DCG 和 DAG 作不同处理；没有 DSG、LOFIC 或具体像素电路证据。|
|C019MVP|M16/M16C/M17 3968×2232，30/30/60 fps，14 bit，合并注释含 `1_8`。`0x8662e4..f8` 对 7–10 输出整数 1，不能当实测倍率 8。kind 8 的 `5388=1…0` 包围 `826b..68`、`826f..6c`、`827f..7c`，AG `8271/70,8275/74`，DG `8273/72,8277/76`。|
|C071NQK / HPG|NQK C02/C05 1024×760 10/30 fps DCG 合并 12 bit，两个均 NO_USE。`86f420` 自定义比值 4；页 `fd=01`，`02/03/04`，AG `25/24,3c/3b`，DG `21/22,3d/3e`，`01=01`。HPG 另有 C05 30 fps NO_USE，不共用 NQK 描述表。|
|C131YHD|无显式 DCG。M02/04/07/09 为 kind 5，双 RAW10。合成回放 `1008=1…0`、`179d/9c,179f/9e`、`1c5d/5c,1c61/60`；零初始化状态产生的零地址项保留在 trace，不认作实际寄存器。M15 有两 VC 和 staggered 模式名，但 `BINNING_2X2` 映射 NORMAL，保留此差异。|
|C035VRU|IWC，M09 kind 8，`0x868a30` 安装专用回调。回放有 `0660/0658/0630/05cc/0808/0638` 块写，不按通用单字节写解释。|
|C806CXW / MUF|不套 Bayer 增益模型。CXW `87c480→87d650` 输入 `[7,0,100,50]` 时 `044b/0490/04b7` 各写 `92 08 00`；MUF `8805e0→881990` 以 `0102=1/0` 包住 `2124–212f`，三组 `00 00 2e e0`。EX1 未绑定同名固件根。|

## 4. 增益、ISO 与物理光圈

**增益到寄存器。** `cis_real_to_register_gain@0x80d500` 夹紧后算 `trunc((D·g−C)/(A−B·g))`。按 `isp.gain_models` 系数，XSL/LPG/HPG 为 ×128，NQK ×16，MSJ/TP ×256，MVP/VRU/YHD 为 `16384·(1−1/g)`。`cis_digital_gain_calc@0x805ab0` 的初始比例前两组及长焦 1024，其余 256。9 个配置各跑 8 个 AG 输入，72 次对照。`_cis_update_frame_data_by_cfgs@0x829100` 会更新范围，初始上下限不是最终限制。逐行 `generic_replay_declared_limits` 在 RAM 中把总范围暂设为 AG×DG，用该行约束测试通用函数，不能替代专用回调或实测 ISO。

**16× 是条件分支。** XSL `0x8793f8..410`、MSJ `0x872da8..dc0` 的 normal 路径比较曝光输入首个 uint32 与 `0x7a1201 = 8,000,001`；达到时写 16.0f 到 `[config+0x90 指针]+0xc`，否则走 `0x879450/0x872e00` 的模式值恢复路径。不外推至 LPG、TCG 或所有快门。`analog16x` 只表示该段声明范围是否包含 16。

**ISO 数据来源。** `SensorHalCap.xml`：XSL/LPG 50–409600，MSJ 50–6400，MVP/YHD 50–3200；VRU 的 HAL_CUSTOM 为 50–409600，Standard:375 却为 50–6400。它们不是 `1×=ISO 50` 的证据。23 份 `pq.nanchang.cmm.*.so` 已取导出和 `getPqSetting/getPqSettingString` 分派，`pq.*.literals` 中未命中 ISO100Gain、IsoToGain、GainToIso 等 ASCII 名称；有符号的 aperture 路径不等于具名标定常数。扫描 1021 份相机 XML，`BaseISO` 子串命中的是 bshutter 的 `maxBaseISO` 上限。XSL/LPG 文件 `+0x3c9` 的 `normal_blc` 属 luxInfo 日志，不是 ISO100。`+0x1dc5/+0x1e03` 是 `vaotp.aperture/isoOtp[i].apertureF` 日志。没有把 PQ 未命名数值强行命名为 ISO100Gain。

- `H/sensor/otp/*/SensorOtpConfig.json` → `isp:e2prom_get_iso_otp@0x8113c0` → `AeDrvGetOtpIso@0xbcce40`；`0xbcd018..30` 取 F×100 的整数，`0xbcd034..3c` 为半字读取、rev16、写入。XSL golden 按 `otpAperture` 顺序：F1.4 `0xa4e8:016a=362`，F2 `0xcd04:017f=383`，F2.8 `0xf520:0188=392`，F4 `0x11d3c:0191=401`。LPG 仅有偏移 `98c2/c0de/e8fa/11116`，不借用 XSL 的值。MSJ `9afc:0124,c318:0000`，MVP `2b9c:0124`，YHD `4888:00fb`；NQK 是 32 字节，未按单个 ISO 解释。
- `SetOemIso@0x8b8a30` 写 state 0x169，`0x8b8a74` 和 `SetAeCalibInfo` 内 `0x8b7470` 调 `CalcIsoAdgainTable@0x8b76b0`，在 `0x8b7c50` 输出 state 0x16a。令 `P` 是第二参数基址加 `0x1bb4` 的 32 位字数组，`u` 是 OTP 码，`N=100F`。有效分支 `B=u·P[2]/d`，`d` 在 u<100 时 107、100…999 时 1067、其余取 P[3]（`0x8b79f8..a10`）。由 vaType 和分段表选 K；`0x8b7b18..48` 在额外标记为零且 K 非零时令 `B*=N²·100/(1024·K)`。`0x8b78b0..d4` 得 `AdGain=100000/(46·P[1]/B)`。回退路径 `0x8b79b8..d0/0x8b7a34..54` 为 `100000/(P[3]·1000/P[12])`，P[12] 为 0 时分母用 2000。**缺的是设备实际 P、状态和 OTP，不是缺少换算指令。**
- `GetIsoAdgain@0x89f270` 按 F 插值，再按光学倍率插值；`GetVaSensibilityRatio@0x89f080` 在 `0x89f188/19c` 调两次，`0x89f1c8..f4` 得 `R=(F/Fref)²·AdGain(ref,ozRef)/AdGain(F,oz)`。同 F 返回 1，缺表或校验失败可退回纯平方比。`CalcStreamOnExpoGainAlone@0x8cc5f0` 的 `0x8ccb9c` 使用此比值。`isp.iso_simulation` 用真实 golden 码和**合成 P**，3 个状态各回放 10 档；F1.4→4 的三个结果 7.36933、0.902743、8.16327 说明状态不能省略，不是三组手机标定值。

**执行器与自动策略。** `C135XSL/SensorStandardCap.xml:433–447` 为 F1.4、1.6、1.8、2、2.2、2.5、2.8、3.2、3.5、4；十档控制、四个 ISO 锚点和插值辅助表不是同一数组。两支 `GetVirtualVaInfo@0x10830` 调 `VaCodeInterpolate`（XSL `0x15f84`、LPG `0x15fcc`）。XSL `0x163b4..3f8` 在区间内按 `qLo+(F²−Flo²)/(Fhi²−Flo²)·(qHi−qLo)` 计算中间值，再查表 `0x164a0/0x165b4`、截断 `0x16674`、写半字 `0x16684`。不能直接把 F 线性映射为 Hall 码。

`c135xsl_set_va_otp_param@0x879560` 仅在类型相同、满量程 0xfff 且输入 ≤2000 时做 `4095−x`。回放 `0→4095,1000→3095,2000→2095,2001→2001,4095→4095`。`cis_set_va_f_number@0x843420 → va_set_f_number@0x883e50`，`0x884550→va_config_code@0x884600`，`0x884594→va_config_code_settings_ex@0x8830c0`；`0x883128/178/1cc` 调 `va_cci_write`，具体地址取执行器配置，不是主摄曝光寄存器。`H/va/C035VRU/VaFwConfig.json:4` 明确引用 `T5962_zoom_iris_i3c_v0023_app_v0.19.00.00_hw_v0400.bin`，声明 CRC 0x59CBC188。归属 IWC，不能移植成 XSL 执行器证据。`variableAperture/variableApertureParams.xml:4,16,24–30` 启用算法、固定 F 变焦开关为 0、普通拍照 LV 45/60、距离 20/50。F 会影响曝光比例；没发现每档重写 2200/2700 的证据。

### 4.1 从 golden 样本到运行态的缺口

同一组样本、不同合成状态下的相对感光比见下表。分母基准为 F1.4。三列都是离线函数输出，不是手机的 ISO 范围；PQ 未给出可独立确认的固定 `ISO100Gain`，第 13 列并列 AG 与 HAL / Standard 声明。

|F|状态 A|状态 B|状态 C|
|---|---|---|---|
|F1.4|1.000000|1.000000|1.000000|
|F1.6|1.281345|0.942095|1.306122|
|F1.8|1.591511|0.932456|1.653061|
|F2|1.928918|0.945170|2.040816|
|F2.2|2.320359|0.913817|2.469388|
|F2.5|2.970310|0.906705|3.188776|
|F2.8|3.693878|0.923469|4.000000|
|F3.2|4.788014|0.885221|5.224490|
|F3.5|5.695406|0.882804|6.250000|
|F4|7.369331|0.902743|8.163265|

## 5. 表的用法与复核

`settings.regular.<sensor>.rows[i]` 以 `source_fields.basicInfo` 的原名、settingIndex、mode、CFA 为准，`settingIndex_line` 直达原表。`static_writes` 保留全部 `[addr,value,delayMs]`，包括重复、页切换、初始化与 PQ；`static_AEC_address_overlap` 只匹配起始地址。`vs_index_2` 比较每个地址的有序历史，不能把分页寄存器压成最后一个值。原 `sensorResDataType` 是容器宽度，动态写宽度以 CCI 参数为准。`isp_route.trace_key` 指合成探针，不表示每个模式各实拍一次。

`LLP_hts/FLL_vts` 是原字段。仅以注释 FPS 算 `fline=VTS×fps`、`Tread=1000H/fline ms`；另算 `1e6/tLine` 和 `H×tLine/1000`。它们不是同一个测量值。XSL M03 `7456×9600`、30 fps → 288000 行/s、10.6667 ms；tLine 3.467262 µs → 10.6514 ms，原 `readoutTime=31954`。MSJ M11 12955×7 → 90685 行/s、135.502 ms；11.875 µs → 84210.53 行/s、6.50023 fps、145.92 ms，恰合 `readoutTime=145920`。常规中只有 MSJ/TP 的 M11 两行名义行频偏差 >1%。不能把 HTS/tLine 冒充 OP MHz；H>VTS 时尤其不能把简式当真实扫描时长。

`cis_enable_csi2if@0x81e920` 从 `cis+0x3c8` 指向的状态 +8 读 lane（`0x81e98c`），`0x81ea30` 传给 CAMIF，日志 `0x26e9`。`initial_lanes_isp` 仅为初始值；PHY 类型保留注释，没声明时留空。第二流尺寸共享推断和 DT 同主流推算位深均明确标出。没有独立 META 描述时不把 PDAF 当 META。`null` 不等于不支持。

### 5.1 两种行频的误差

相对偏差 = (FLL × 注释 FPS × tLine / 10⁶ − 1) × 100%。T 列基于 tLine，N 列基于注释。只对两项齐备的行计算，既不回填产线缺失 FPS，也不从 MIPI 反推像素时钟。

|域 / 模组|行|有尺寸|静态写|可比|最大绝对误差|超 1%|H>FLL|
|---|---|---|---|---|---|---|---|
|regular-C135XSL|29|27|48602|27|0.43432%|0|0|
|regular-C135LPG|27|25|42339|25|0.30714%|0|0|
|regular-C107MSJ|33|31|29043|31|7.68844%|1|19|
|regular-C107MSJTP|34|32|29352|32|7.68844%|1|20|
|regular-C019MVP|25|23|38351|23|0.86876%|0|0|
|regular-C131YHD|28|26|15439|26|0.25000%|0|0|
|regular-C071NQK|4|2|595|2|0.30188%|0|0|
|regular-C071HPG|3|1|505|1|0.18473%|0|0|
|regular-C035VRU|25|23|47559|23|0.51586%|0|0|
|regular-C806CXW|33|30|7399|0|—|0|30|
|regular-C806CXWEX1|33|30|7399|0|—|0|30|
|regular-C806MUF|50|45|13454|0|—|0|45|
|factory-C135XSL|30|28|49025|28|50.08375%|1|0|
|factory-C107MSJ|33|31|114701|0|—|0|19|
|factory-C019MVP|23|21|35457|21|0.86876%|0|0|
|factory-C131YHD|28|26|15439|26|0.25000%|0|0|
|factory-C071NQK|4|2|569|2|0.30188%|0|0|
|factory-C806CXW|33|30|7399|0|—|0|30|
|factory-C806CXWEX1|33|30|7399|0|—|0|30|
|factory-C806MUF|50|45|13454|0|—|0|45|

|域 / 模组|名|tLine µs|N 行/s|T 行/s|偏差|原 readoutTime|
|---|---|---|---|---|---|---|
|regular-C135XSL|M03|3.467262|288000|288412.009|-0.14285%|31954|
|regular-C107MSJ|M11|11.875|90685|84210.526|+7.68844%|145920|
|regular-C107MSJTP|M11|11.875|90685|84210.526|+7.68844%|145920|
|factory-C135XSL|M03|3.467262|288000|288412.009|-0.14285%|31954|
|factory-C135XSL|M17A|2.265625|220320|441379.310|-50.08375%|15660|

### 5.2 合成探针与真实写入的区别

Unicorn 内存仅映射镜像副本和测试区；服务、日志、锁、时间和 CCI 后端用桩，校准测试还隔离通用准备和大块写。`isp.bus_replay` 默认读零、`state+0xbd=1`、输入字从 0x120 每次加 0x11。`cci_payloads` 保存底层 ops 前的地址/数据缓冲区（本次分别为小端/大端），不是物理总线字节序断言。

以下仅列非 ToF 的共享探针；`W` 是标量请求，`BW` 保留原块，`R` 是桩读取。CCI 只统计标量请求进入底层前的缓冲，不将块写、读取或重复引用再计入。点击交互表的“全部探针”可看未绑定到任何行的对照探针。

|模组 : kind|W|BW|R|CCI|依此路由的表行|实际回放写列（十六进制，保序）|
|---|---|---|---|---|---|---|
|C019MVP:0|28|0|0|28|24|0x5388=0x1 0x829b=0x0 0x829a=0x0 0x8299=0x0 0x8298=0x0 0x826b=0x0 0x826a=0x0 0x8269=0x1 0x8268=0x53 0x7a6e=0x20 0x7a6f=0x3 0x826f=0x0 0x826e=0x0 0x826d=0x1 0x826c=0x31 0x8271=0x1 0x8270=0x20 0x83d1=0x0 0x8214=0x0 0x7e07=0x0 0x8275=0x1 0x8274=0x20 0x83d1=0x0 0x8214=0x0 0x7e07=0x0 0x8273=0xb 0x8272=0xa8 0x5388=0x0|
|C019MVP:1|28|0|0|28|12|0x5388=0x1 0x829b=0x0 0x829a=0x0 0x8299=0x0 0x8298=0x0 0x826b=0x0 0x826a=0x0 0x8269=0x1 0x8268=0x53 0x7a6e=0x20 0x7a6f=0x3 0x826f=0x0 0x826e=0x0 0x826d=0x1 0x826c=0x31 0x8271=0x1 0x8270=0x20 0x83d1=0x0 0x8214=0x0 0x7e07=0x0 0x8275=0x1 0x8274=0x20 0x83d1=0x0 0x8214=0x0 0x7e07=0x0 0x8273=0xb 0x8272=0xa8 0x5388=0x0|
|C019MVP:5|36|0|0|36|2|0x5388=0x1 0x826b=0x0 0x826a=0x0 0x8269=0x2 0x8268=0xb8 0x827b=0x0 0x827a=0x0 0x8279=0x1 0x8278=0x20 0x826f=0x0 0x826e=0x0 0x826d=0x1 0x826c=0x86 0x827f=0x0 0x827e=0x0 0x827d=0x1 0x827c=0x97 0x8271=0x1 0x8270=0xec 0x83d1=0x0 0x8214=0x0 0x7e07=0x0 0x8275=0x1 0x8274=0xec 0x83d1=0x0 0x8214=0x0 0x7e07=0x0 0x8281=0x1 0x8280=0xfd 0x8285=0x1 0x8284=0xfd 0x8273=0x12 0x8272=0x90 0x8283=0x13 0x8282=0x18 0x5388=0x0|
|C019MVP:7|25|0|0|25|0|0x5388=0x1 0x826b=0x0 0x826a=0x0 0x8269=0x2 0x8268=0xb8 0x826f=0x0 0x826e=0x0 0x826d=0x1 0x826c=0x86 0x827f=0x0 0x827e=0x0 0x827d=0x1 0x827c=0x97 0x8271=0x1 0x8270=0xec 0x83d1=0x0 0x8214=0x0 0x7e07=0x0 0x8275=0x1 0x8274=0xfd 0x8273=0x12 0x8272=0x90 0x8277=0x13 0x8276=0x18 0x5388=0x0|
|C019MVP:8|25|0|0|25|6|0x5388=0x1 0x826b=0x0 0x826a=0x0 0x8269=0x2 0x8268=0xb8 0x826f=0x0 0x826e=0x0 0x826d=0x1 0x826c=0x86 0x827f=0x0 0x827e=0x0 0x827d=0x1 0x827c=0x97 0x8271=0x1 0x8270=0xec 0x83d1=0x0 0x8214=0x0 0x7e07=0x0 0x8275=0x1 0x8274=0xfd 0x8273=0x12 0x8272=0x90 0x8277=0x13 0x8276=0x18 0x5388=0x0|
|C035VRU:0|6|6|0|6|13|0x1841=0x0 0x1842=0x0 0x1845=0x0 0x1846=0x0 0x660=53010000 0x658=31010000 0x630=20012001 0x5cc=00000000 0x170a=0x0 0x170e=0x0 0x808=000000000000 0x638=7501|
|C035VRU:1|6|6|0|6|8|0x1841=0x0 0x1842=0x0 0x1845=0x0 0x1846=0x0 0x660=53010000 0x658=31010000 0x630=20012001 0x5cc=00000000 0x170a=0x0 0x170e=0x0 0x808=000000000000 0x638=7501|
|C035VRU:5|6|8|3|6|1|0x1841=0x0 0x1842=0x0 0x1845=0x0 0x1846=0x0 0x660=b8020000 0x658=860100009701 0x630=ec01ec01 0x5cc=020000 0x808=000000000000 0x634=fd01fd01 0x5ce=0003 0x170a=0x0 0x170e=0x4 0x638=52026302|
|C035VRU:7|0|6|3|0|0|0x660=b8020000 0x658=86010000 0x630=ec01ec01 0x5cc=020000 0x808=000000000000 0x638=52026302|
|C035VRU:8|0|6|3|0|1|0x660=b8020000 0x658=86010000 0x630=ec01ec01 0x5cc=020000 0x808=000000000000 0x638=52026302|
|C071HPG:7|16|0|0|16|0|0x326d=0x0 0x320e=0x2 0x320f=0xb8 0x3e00=0x0 0x3e01=0x1 0x3e02=0x86 0x3e08=0x1 0x3e09=0xec 0x3e82=0x1 0x3e83=0xfd 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e80=0x0 0x3e81=0x98 0x3e90=0x3|
|C071HPG:8|16|0|0|16|1|0x326d=0x0 0x320e=0x2 0x320f=0xb8 0x3e00=0x0 0x3e01=0x1 0x3e02=0x86 0x3e08=0x1 0x3e09=0xec 0x3e82=0x1 0x3e83=0xfd 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e80=0x0 0x3e81=0x98 0x3e90=0x3|
|C071NQK:7|20|0|0|20|0|0xfd=0x1 0x5=0x2b8 0x1=0x1 0xfd=0x1 0x2=0x0 0x3=0x1 0x4=0x86 0x1=0x1 0xfd=0x1 0x25=0x1 0x24=0xec 0x3c=0x1 0x3b=0xfd 0x1=0x1 0xfd=0x1 0x21=0x2 0x22=0x52 0x3d=0x2 0x3e=0x63 0x1=0x1|
|C071NQK:8|20|0|0|20|4|0xfd=0x1 0x5=0x2b8 0x1=0x1 0xfd=0x1 0x2=0x0 0x3=0x1 0x4=0x86 0x1=0x1 0xfd=0x1 0x25=0x1 0x24=0xec 0x3c=0x1 0x3b=0xfd 0x1=0x1 0xfd=0x1 0x21=0x2 0x22=0x52 0x3d=0x2 0x3e=0x63 0x1=0x1|
|C107MSJ:0|12|0|13|12|26|0x3865=0x80 0x3840=0x0 0x380e=0x1 0x380f=0x53 0x3500=0x0 0x3501=0x1 0x3502=0x31 0x3508=0x1 0x3509=0x20 0x350a=0x0 0x350b=0x5d 0x350c=0x40|
|C107MSJ:1|12|0|13|12|10|0x3865=0x80 0x3840=0x0 0x380e=0x1 0x380f=0x53 0x3500=0x0 0x3501=0x1 0x3502=0x31 0x3508=0x1 0x3509=0x20 0x350a=0x0 0x350b=0x5d 0x350c=0x40|
|C107MSJ:5|20|0|0|20|2|0x3865=0x80 0x38a8=0x0 0x38a9=0x2 0x38aa=0xb8 0x3500=0x0 0x3501=0x1 0x3502=0x86 0x3540=0x0 0x3541=0x1 0x3542=0x97 0x3508=0x1 0x3509=0xec 0x3548=0x1 0x3549=0xfd 0x350a=0x0 0x350b=0x94 0x350c=0x80 0x354a=0x0 0x354b=0x98 0x354c=0xc0|
|C107MSJ:7|20|0|0|20|0|0x3865=0x80 0x3840=0x0 0x380e=0x2 0x380f=0xb8 0x3500=0x0 0x3501=0x1 0x3502=0x86 0x3540=0x0 0x3541=0x1 0x3542=0x97 0x3508=0x1 0x3509=0xec 0x3548=0x1 0x3549=0xfd 0x350a=0x0 0x350b=0x94 0x350c=0x80 0x354a=0x0 0x354b=0x98 0x354c=0xc0|
|C107MSJ:8|20|0|0|20|12|0x3865=0x80 0x3840=0x0 0x380e=0x2 0x380f=0xb8 0x3500=0x0 0x3501=0x1 0x3502=0x86 0x3540=0x0 0x3541=0x1 0x3542=0x97 0x3508=0x1 0x3509=0xec 0x3548=0x1 0x3549=0xfd 0x350a=0x0 0x350b=0x94 0x350c=0x80 0x354a=0x0 0x354b=0x98 0x354c=0xc0|
|C107MSJ:12|12|0|13|12|10|0x3865=0x80 0x3840=0x0 0x380e=0x1 0x380f=0x53 0x3500=0x0 0x3501=0x1 0x3502=0x31 0x3508=0x1 0x3509=0x20 0x350a=0x0 0x350b=0x5d 0x350c=0x40|
|C107MSJ:13|20|0|0|20|2|0x3865=0x80 0x3840=0x0 0x380e=0x2 0x380f=0xb8 0x3500=0x0 0x3501=0x1 0x3502=0x86 0x3540=0x0 0x3541=0x1 0x3542=0x97 0x3508=0x1 0x3509=0xec 0x3548=0x1 0x3549=0xfd 0x350a=0x0 0x350b=0x94 0x350c=0x80 0x354a=0x0 0x354b=0x98 0x354c=0xc0|
|C107MSJTP:0|12|0|13|12|13|0x3865=0x80 0x3840=0x0 0x380e=0x1 0x380f=0x53 0x3500=0x0 0x3501=0x1 0x3502=0x31 0x3508=0x1 0x3509=0x20 0x350a=0x0 0x350b=0x5d 0x350c=0x40|
|C107MSJTP:1|12|0|13|12|6|0x3865=0x80 0x3840=0x0 0x380e=0x1 0x380f=0x53 0x3500=0x0 0x3501=0x1 0x3502=0x31 0x3508=0x1 0x3509=0x20 0x350a=0x0 0x350b=0x5d 0x350c=0x40|
|C107MSJTP:5|20|0|0|20|1|0x3865=0x80 0x38a8=0x0 0x38a9=0x2 0x38aa=0xb8 0x3500=0x0 0x3501=0x1 0x3502=0x86 0x3540=0x0 0x3541=0x1 0x3542=0x97 0x3508=0x1 0x3509=0xec 0x3548=0x1 0x3549=0xfd 0x350a=0x0 0x350b=0x94 0x350c=0x80 0x354a=0x0 0x354b=0x98 0x354c=0xc0|
|C107MSJTP:8|20|0|0|20|6|0x3865=0x80 0x3840=0x0 0x380e=0x2 0x380f=0xb8 0x3500=0x0 0x3501=0x1 0x3502=0x86 0x3540=0x0 0x3541=0x1 0x3542=0x97 0x3508=0x1 0x3509=0xec 0x3548=0x1 0x3549=0xfd 0x350a=0x0 0x350b=0x94 0x350c=0x80 0x354a=0x0 0x354b=0x98 0x354c=0xc0|
|C107MSJTP:12|12|0|13|12|5|0x3865=0x80 0x3840=0x0 0x380e=0x1 0x380f=0x53 0x3500=0x0 0x3501=0x1 0x3502=0x31 0x3508=0x1 0x3509=0x20 0x350a=0x0 0x350b=0x5d 0x350c=0x40|
|C107MSJTP:13|20|0|0|20|1|0x3865=0x80 0x3840=0x0 0x380e=0x2 0x380f=0xb8 0x3500=0x0 0x3501=0x1 0x3502=0x86 0x3540=0x0 0x3541=0x1 0x3542=0x97 0x3508=0x1 0x3509=0xec 0x3548=0x1 0x3549=0xfd 0x350a=0x0 0x350b=0x94 0x350c=0x80 0x354a=0x0 0x354b=0x98 0x354c=0xc0|
|C131YHD:0|12|0|0|12|44|0x1008=0x1 0x1713=0x0 0x1712=0x0 0x1711=0x0 0x1710=0x0 0x1721=0x0 0x1720=0x0 0x179d=0x1 0x179c=0x20 0x1c5d=0x1 0x1c5c=0x75 0x1008=0x0|
|C131YHD:5|22|0|0|22|8|0x1008=0x1 0x0=0x0 0x0=0x0 0x0=0x0 0x0=0x0 0x1713=0x0 0x1712=0x0 0x1711=0x0 0x1710=0x0 0x1721=0x0 0x1720=0x0 0x1727=0x0 0x1726=0x0 0x179d=0x1 0x179c=0xec 0x179f=0x1 0x179e=0xfd 0x1c5d=0x2 0x1c5c=0x52 0x1c61=0x2 0x1c60=0x63 0x1008=0x0|
|C135LPG:0|8|0|0|8|12|0x326d=0x0 0x320e=0x153 0x3e00=0x0 0x3e01=0x131 0x3e08=0x120 0x3e06=0x0 0x3e07=0x5d 0x3e2c=0x1|
|C135LPG:1|8|0|0|8|5|0x326d=0x0 0x320e=0x153 0x3e00=0x0 0x3e01=0x131 0x3e08=0x120 0x3e06=0x0 0x3e07=0x5d 0x3e2c=0x1|
|C135LPG:5|15|0|0|15|1|0x326d=0x0 0x320e=0x2 0x320f=0xb8 0x3e00=0x0 0x3e01=0x186 0x3e22=0x0 0x3e04=0x197 0x3e08=0x1ec 0x3e12=0x1fd 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e10=0x0 0x3e11=0x98 0x3e3c=0x3|
|C135LPG:7|12|0|0|12|0|0x326d=0x0 0x320e=0x2b8 0x3e00=0x0 0x3e01=0x186 0x3e08=0x1ec 0x3e82=0x1fd 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e80=0x0 0x3e81=0x98 0x3e90=0x3|
|C135LPG:8|12|0|0|12|5|0x326d=0x0 0x320e=0x2b8 0x3e00=0x0 0x3e01=0x186 0x3e08=0x1ec 0x3e82=0x1fd 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e80=0x0 0x3e81=0x98 0x3e90=0x3|
|C135LPG:9|16|0|0|16|2|0x326d=0x0 0x320e=0x2b8 0x3e00=0x0 0x3e01=0x186 0x3e08=0x1ec 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e82=0x1fd 0x3e80=0x0 0x3e81=0x98 0x3e90=0x3 0x3e12=0x20e 0x3e10=0x0 0x3e11=0x9d 0x3e3c=0x0|
|C135LPG:10|18|0|0|18|0|0x326d=0x0 0x320e=0x2b8 0x3e00=0x0 0x3e01=0x186 0x3e22=0x0 0x3e04=0x197 0x3e08=0x1ec 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e82=0x1fd 0x3e80=0x0 0x3e81=0x98 0x3e90=0x3 0x3e12=0x20e 0x3e10=0x0 0x3e11=0x9d 0x3e3c=0x0|
|C135XSL:0|8|0|0|8|25|0x326d=0x0 0x320e=0x153 0x3e00=0x0 0x3e01=0x131 0x3e08=0x120 0x3e06=0x0 0x3e07=0x5d 0x3e2c=0x1|
|C135XSL:1|8|0|0|8|10|0x326d=0x0 0x320e=0x153 0x3e00=0x0 0x3e01=0x131 0x3e08=0x120 0x3e06=0x0 0x3e07=0x5d 0x3e2c=0x1|
|C135XSL:5|15|0|0|15|2|0x326d=0x0 0x320e=0x2 0x320f=0xb8 0x3e00=0x0 0x3e01=0x186 0x3e22=0x0 0x3e04=0x197 0x3e08=0x1ec 0x3e12=0x1fd 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e10=0x0 0x3e11=0x98 0x3e3c=0x3|
|C135XSL:7|12|0|0|12|0|0x326d=0x0 0x320e=0x2b8 0x3e00=0x0 0x3e01=0x186 0x3e08=0x1ec 0x3e82=0x1fd 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e80=0x0 0x3e81=0x98 0x3e90=0x3|
|C135XSL:8|12|0|0|12|12|0x326d=0x0 0x320e=0x2b8 0x3e00=0x0 0x3e01=0x186 0x3e08=0x1ec 0x3e82=0x1fd 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e80=0x0 0x3e81=0x98 0x3e90=0x3|
|C135XSL:9|16|0|0|16|6|0x326d=0x0 0x320e=0x2b8 0x3e00=0x0 0x3e01=0x186 0x3e08=0x1ec 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e82=0x1fd 0x3e80=0x0 0x3e81=0x98 0x3e90=0x3 0x3e12=0x20e 0x3e10=0x0 0x3e11=0x9d 0x3e3c=0x0|
|C135XSL:10|18|0|0|18|0|0x326d=0x0 0x320e=0x2b8 0x3e00=0x0 0x3e01=0x186 0x3e22=0x0 0x3e04=0x197 0x3e08=0x1ec 0x3e06=0x0 0x3e07=0x94 0x3e2c=0x2 0x3e82=0x1fd 0x3e80=0x0 0x3e81=0x98 0x3e90=0x3 0x3e12=0x20e 0x3e10=0x0 0x3e11=0x9d 0x3e3c=0x0|

### 5.3 长图的取舍与长焦 TP 差异

常规 324 行中，29 行没有成像尺寸，190 行为非 ToF 成像设置，105 行为 ToF 传输设置。按未舍入的完整设置、增益、VC 与写序归并相邻角色，保留 141 行成像对照。ToF 另按传输尺寸、位深、VC、LLP、FLL 和行周期列为 7 组。产线 234 行及全部配置仍收录在第 16 节与网页。

**C107MSJTP 对 C107MSJ**：按名称、角色和出现次序配对。31 对成像行的写数都是 304，但完整写序均不同。`orientationInfo.mirror/flip` 从 MSJ 的 `1/0` 变为 TP 的 `0/1`，两者的 `basicInfo` 去掉 idx 后逐项相同。M07B 是 TP 独有项（6848×5136，30 fps，镜像/翻转 0/1）。初始化多 5 写，PQ 均为空。第 13 列差异包括 TP 缺少同名 HAL 声明。第 1 列计入 idx，M07B 以后的索引错位不算参数变化。位次差按地址、值、延时的有序三元组逐位比较，含尾部多出的项，不等于不同寄存器数。

|TP 序号|名称|MSJ 序号|原始 14 列中有异的列号|不同写入位次数|
|---|---|---|---|---:|
|0|init|0|14|15509|
|1|pq|1|—|0|
|2|M01|2|13|184|
|3|M01|3|13|184|
|4|M01|4|13|184|
|5|M01|5|13|184|
|6|M02|6|13|88|
|7|M06|7|13|172|
|8|M07|8|13|172|
|9|M07|9|13|172|
|10|M07B|独有|—|—|
|11|M08|10|1,13|172|
|12|M09|11|1,13|230|
|13|M10|12|1,13|230|
|14|M11|13|1,13|230|
|15|M12|14|1,13|184|
|16|M12|15|1,13|184|
|17|M12|16|1,13|184|
|18|M12|17|1,13|184|
|19|M13|18|1,13|169|
|20|M13A|19|1,13|184|
|21|M14|20|1,13|184|
|22|M15|21|1,13|169|
|23|M15A|22|1,13|184|
|24|M16|23|1,13|88|
|25|M17|24|1,13|169|
|26|M18|25|1,13|172|
|27|M19|26|1,13|184|
|28|M20|27|1,13|172|
|29|M21|28|1,13|230|
|30|M22|29|1,13|184|
|31|M23|30|1,13|88|
|32|M24|31|1,13|88|
|33|M25|32|1,13|230|

**ToF**：CXW 和 EX1 各 30 个有效传输项。按数组序号配对，PH、ET 写序相同，AW 的 10 档不同。两表均为 640×3367、12 位；1280×3381、12 位只出现在未被六份板图激活的 MUF 候选中。不同组的写数与周期见下表，不能把同一输出尺寸解释成相同写入。

|表|PH / ET / AW 后缀|档数|传输尺寸|LLP / FLL|行周期|静态写数集合|
|---|---|---|---|---|---|---|
|CXW + EX1|A1 · F2 · F3 · F4 · F5 · F6|18 / 18|640×3367 · 12b|928 / 1740|22.988505 µs|233 / 234 / 253 / 273 / 274 / 281|
|CXW + EX1|A2 · F1|6 / 6|640×3367 · 12b|928 / 1740|19.156896 µs|233 / 234 / 253 / 274|
|CXW + EX1|A3|3 / 3|640×3367 · 12b|928 / 1740|2.873563 µs|233 / 273|
|CXW + EX1|A4|3 / 3|640×3367 · 12b|928 / 1740|38.313793 µs|233 / 234 / 281|
|MUF|9|5|1280×3381 · 12b|1375 / 2910|15.072164 µs|289 / 301 / 306|
|MUF|13 · 15 · 17 · 18 · 19 · 22 · 23|35|1280×3381 · 12b|1375 / 2910|11.454639 µs|288 / 289 / 300 / 301 / 305 / 306|
|MUF|16|5|1280×3381 · 12b|1375 / 2910|22.909278 µs|289 / 301 / 306|

## 6. HarmonyOS 7 全栈与双容器：四个关键结论

1. **200MP、MAXRAW 和 M11 是三种不同记录。** 产品 `P:312–345,381–423` 把 MAXRAW 列为 8192×6144，200M 列为 16384×12288 的 JPEG/YUV/HEIC；长焦 `MSJ Standard:9–12,259–272` 分开列 RAW 与 HIGH_RES。`S/C107MSJ/settings.json:7340,7402` 的 M11 才是单路 RAW10、标称 7 fps 的传感器模式。不能把它录成 200MP DNG。
2. **系统身份不等于 APL。** 两个 HAP 的发布配置同时写 `normal` 和 `hos_system_app`；`CAMERA_CONTROL` 在 Picker 申请，两个签名配置均包含 ACL。`service:0x1c7b8c` 的 CheckWhiteList 查调用身份，不读包名表；`kit:0x195430,0x196c20` 把系统标志和名单结果分开保存。
3. **ANCO 没在第一道转换里删去手动曝光三键。** `an:0x4148c,0x4166c,0x4167c` 有 AE、时间、ISO 映射，AE 枚举 0–5 原值传入。能映射不代表每个相机都接受，未得到最终帧的实际 ISO、位深或镜头清单。
4. **选模至少分两层。** AP 端 `daemon:0x91b5b8→0xd734d8→0xcad4c8`；ISP 端 `isp:0xeaaa38→0xedc080→0xee26c0`。`AeAitmCalcLoficAtrCurve` 在 ISP 固件，不在两个 IPS 库中作为同名入口；`isp:0x8b4b88,0x8b4ecc` 是两个直接调用点。阈值、帧配方和 CMOS 寄存器不能互相替代。

### 6.1 证据读法

下文 `代号:0x…` 引用第 14 节 同一行的 ELF 链接 VA，不是运行地址。`+` 或“偏移”表示文件字节；A/B 是 `system/system/app/Camera/Camera.hap` 与同目录 `CameraPicker.hap` 的解压成员 `ets/modules.abc`。`P` = `sys_prod/etc/camera/CameraProfiles.json`，`C` = `chip_prod/etc/camera`，`H` = `C/hal_repository`，`S` = `H/sensor/settings`，`X` = `H/sensor/capabilities`；`XSL/LPG/MSJ Standard` 分别指 `X/C135XSL、C135LPG、C107MSJ/SensorStandardCap.xml`，`Hal` 同理指 `SensorHalCap.xml`。行号从 1 起。JSON 内 `elf.<代号>.code.<VA>` 给出符号、文件偏移、反汇编、分支与目标；`sites_by_topic` 是已验指令索引，**不是单帧日志**。

- **直证**：文件、静态表、带目标的 B/BL 和经解析的指针或枚举。PLT 指向导入名，不能证明实际装载地址；同址折叠的 C++ 符号只作定位。
- **接口衔接**：跨进程两端按接口、参数和依赖配对。`blr`、队列、插件、内核和固件分发都不能写成同一条直接 BL。
- **候选 / 待测**：XML 可用项、默认 profile、ABC 字节模式不是实机枚举或已命中的模式。仅用本地提取物，不套用其他平台的公开枚举数值。

## 7. 原厂应用和产品覆盖

|包|模块 / ZIP 项|主 ABC 字节 / 类 / 有代码方法|签名配置 apl 字段文件偏移|原生库|
|---|---|---|---|---|
|Camera.hap|phone / 1631|21,761,708 / 1909 / 77316|0x417709e|11|
|CameraPicker.hap|picker / 875|20,480,424 / 1814 / 72676|0x294509e|11|

`module.json`：同一 bundle `com.huawei.hmos.camera`，phone 版本 `7.0.1.187`；不是两个独立包名。A 的 `ohos:multimedia.camera` 在 +0x3179c0，B 在 +0x2e94a0。A/B 的 `etc/camera/CameraProfiles.json` 在 +0x52cc78/+0x4e5de1。A 另带 `ets/widgets.abc`。两包均没有 `.plist` 成员；`hap.*.configs` 列完整 JSON/XML/PLIST 名。`libs/arm64-v8a/libappnative.so` 有 `NativeBridge::SetCameraAppCapabilityParams`，依赖 native_window、image_receiver、arcsoft_panorama、libyuv 等；11 个库的依赖和匹配符号逐项在 `hap.*.native`。没有用库名把预览滤镜当成传感器驱动。

**产品文件优先作为本机证据，不预设加载顺序。** A 内 `resources/rawfile/DefaultPhoneCameraProfiles_v2.json:50–113` 的 PRO 有 DNG，HIGH-RES 长焦是 8000×6000；同文件 1146 的 PRO-RAW 是变焦项，不是输出尺寸。P 的同类项不同：

|产品记录|内容|定位|
|---|---|---|
|模式栏|NIGHT,SNAPSHOT,PORTRAIT,PHOTO,VIDEO,CINEMA,PRO|P:1980–1988|
|更多|SUPER MACRO、HIGH-RES、SLOW-MO、APERTURE、TIME-LAPSE、LIGHT PAINTING、STITCHING、STAGE、TELE_CONVERTER、DOCUMENT_SCAN；filteredModeList 为空|P:1989–2001|
|PRO / PRO-RAW|4:3 4096×3072；RAW 档另有方形 3072×3072、全屏 4160×1928；列 XDRAW、YUV_420_SP、HEIC|P:217–310|
|PRO-MAXRAW|MAIN、WIDE、TELEPHOTO 均列 8192×6144；“isSupportedProMaxRaw” 为真|P:312–345,2159；A +0xb4012f|
|HIGH-RES|主摄 / 长焦 8192×6144，广角 7296×5472，另列 4:3 200M。200M 的格式只有 JPEG、YUV_420_SP、HEIC|P:381–423；A +0x719d44 查询 200MP 状态|
|慢动作|cameraType 1 的 4K 为 30/60，1080p 为 120/240/960；type 2 的 1080p 为 120/240|P:455–493,1035–1072,2108|
|风格和动态照片|XMAGE 启用、样式数 4；LivePhoto 启用且默认开，夜景子模式为真|P:2089–2095,2107,2126；A +0x752fa7 的 setColorEffect 在 setXmage 方法内|

A 的 `ModeTransform` 有高分辨率和专业枚举，`PhotoOutputWrap::enable` 有 `enableProRawDelivery` 配对，后者再出现 `enableRawDelivery`。同一个 ABC 搜不到 ASCII `M11` 或 `16384`，但 P 清楚写有尺寸；不把缺字符串当作缺功能。`CAMERA_FORMAT_DNG_XDRAW` 与 `isSupportedProMaxRaw` 是实有名字，未把营销名 SuperRAW 当成另一条已证实的 API。Picker 也包含共享逻辑，不能据此宣称其 UI 提供所有按钮。

### 7.1 ABC 方法内定位

按 PANDA v24 校验大小和 Adler-32，解析类、字段、方法标签、代码长度和方法所在的三段区域索引。表中第一地址为 `42 xx id16` 候选，第二地址为同一方法内 64 字节内再现同 ID 的 `dd…e1` 候选；不是完整 opcode 解码。`—` 不代表功能缺失。原始窗口、完整类名、方法实体、区域、索引在 `hap.*.abc.ets/modules.abc.patterns`。

|操作数|Camera 类 / 方法（ABC 名称尾段）|Camera 取名 / 配对|Picker 取名 / 配对|
|---|---|---|---|
|getCameraManager|CameraService::getCameraManager|0x71c885 / 0x71c889|0x6b65d3 / 0x6b65d7|
|getSupportedCameras|CameraDeviceManager::initCameraList|0x734d54 / 0x734d58|0x6ceb31 / 0x6ceb35|
|getSupportedOutputCapability|CameraPlatformCapability::queryCapability|0x76e5a7 / 0x76e5be|0x708495 / 0x7084ac|
|createCameraInput|CameraService::openCamera|0x71f719 / 0x71f731|0x6b9481 / 0x6b9499|
|createSession|CameraService::changeFormat|0x71993a / 0x71994a|0x6b3647 / 0x6b3657|
|createPreviewOutput|CameraService::openCamera|0x71f81e / 0x71f836|0x6b9586 / 0x6b959e|
|createPhotoOutput|PhotoOutputWrap::init|0x73bd07 / 0x73bd17|0x6d5b0b / 0x6d5b1b|
|createVideoOutput|CameraService::openCamera|0x71fa54 / 0x71fa7c|0x6b97bc / 0x6b97e4|
|createMetadataOutput|CameraService::openCamera|0x71f9de / 0x71f9ee|0x6b9746 / 0x6b9756|
|beginConfig|CameraService::setAndAddSessionInput|0x721f52 / 0x721f56|0x6bbce1 / 0x6bbce5|
|commitConfig|BaseSession::commitConfig|0x73fe1d / 0x73fe21|0x6d9c2e / 0x6d9c32|
|start|CameraService::startSession|0x723d76 / 0x723d7a|0x6bdb1f / 0x6bdb23|
|capture|CameraService::takePicture|0x72528e / 0x725292|0x6bf037 / 0x6bf03b|
|enableProRawDelivery|PhotoOutputWrap::enable|0x73adf1 / 0x73adf5|0x6d4bf5 / 0x6d4bf9|
|enableRawDelivery|PhotoOutputWrap::enableProRawDelivery|0x73b452 / 0x73b45d|0x6d5256 / 0x6d5261|
|setIso|BaseSession::setIso|0x74669a / 0x74669e|0x6e04ab / 0x6e04af|
|setExposureDuration|CameraService::setProfessionMessage|0x722aea / 0x722afa|0x6bc879 / 0x6bc889|
|setPhysicalAperture|CameraService::setPhysicalAperture|0x72299d / 0x7229a1|0x6bc72c / 0x6bc730|
|enableMovingPhoto|PhotoOutputWrap::setLivePhoto|0x73d93a / 0x73d945|0x6d774b / 0x6d7756|
|setColorEffect|SessionWrap::setXmage|0x752fa7 / 0x752fbd|0x6ecdf9 / 0x6ece0f|
|getHighRes200MPCaptureStatus|CameraService::checkReleaseOfflineOutput|0x719d44 / 0x719d48|0x6b3a5e / 0x6b3a62|
|setHighRes200MPCaptureStatus|CameraService::checkReleaseOfflineOutput|0x719dcf / 0x719de8|0x6b3ae9 / 0x6b3b02|
|isSupportedProMaxRaw|CameraProfilesJsonUtilV2::getIsSupportedProMaxRaw|0xb4012f / —|0xa9b3c0 / —|
|PROFESSIONAL_PHOTO|ModeTransform::modeType2SceneModeByOutput|0xa62754 / —|0x9db0c8 / —|
|PROFESSIONAL_VIDEO|ModeTransform::modeType2SceneModeByOutput|0xa62741 / —|0x9db0b5 / —|
|HIGH_RESOLUTION_PHOTO|ModeTransform::modeType2SceneMode|0xa625cd / —|0x9daf41 / —|
|SLOW_MOTION_VIDEO|ModeTransform::modeType2SceneModeRest|0xa62991 / —|0x9db305 / —|
|NIGHT_PHOTO|ModeTransform::modeType2SceneMode|0xa62594 / —|0x9daf08 / —|
|CAMERA_FORMAT_DNG|MediaLibraryWorkerService::saveHighQualityImage|0xac54de / —|0xa27b3a / —|
|CAMERA_FORMAT_DNG_XDRAW|InsightFunctionToolSettings::isSupportXdRaw|0xaab336 / —|0xa26061 / —|

例如 A `PhotoOutputWrap::enableProRawDelivery` 的方法实体 +0xab7d8、代码 +0x73b411，+0x73b452 与 +0x73b45d 都含小端 `ec 83`；B 对应 +0x6d5256/+0x6d5261 为 `87 83`。两包局部索引不可混用。

## 8. 两套绑定，一个框架，分开的权限判断

`system/system/framework/camera_framework_taihe_abc.abc` +0x5443a 有 `@ohos.multimedia.camera`，+0x871f9 有 `camera_taihe`，+0x583e7 有 `getSupportedSceneModes`。`ani:0x15daac` 在 0x15db64 调 ANIRegister；`napi:0x51e4` 在 0x5240 调 napi_module_register。两条绑定分别进入 kit，**不是 ANI 再调 NAPI**。A 的模块引用不够选择实际运行时。

|动作|Taihe / ANI|NAPI / C++|
|---|---|---|
|列表与场景|ani:0x1a8a44 调 GetSupportedCameras；0x1a8bfc 取模式，0x1a8d60 转换；ToTaiheArraySceneMode 在 0x16a39c 查身份|base:0xd362c、0xd3f68、0xd4284；kit:0x181264、0x1891a4|
|输出能力|ani:0x1a9088 判身份，0x1a9318 调普通能力；0x1a9900、0x1a9b8c 是 Full 入口|base:0xd48a8、0xd4acc；Full 为 0xd5058、0xd5278|
|创建会话|ani:0x18c7d0 检查，0x18c82c 查映射；0x18c850 后分别走 0x18c884 专用和 0x18c990 常规|base:0xd9ba0、0xda4a4；kit:0x19cc90、0x19d6f4；ex:0x6f108→0x6f15c，在 0x6f234 请求服务，0x6f2b4 调 ForSysImpl，0x6f344 SetMode|
|RawDelivery|ani:0x1981a8 检查，0x1981ac 不通过跳走；0x1981d8 调开启。查询 0x1982fc/0x198300/0x198330|base:0x10c478/0x10c540、0x10c63c/0x10c6c4；kit:0x1e3e90 调会话，0x2fb0d4 为代理；service:0x21b9ec|

**表的方向有区别。** `base:0x71a70/0x71d1c` 是 FW→JS 3/19 对，反向为 0x71aa8/0x71ae8（含 0）。ANI 的实际 Manager 构造 `0x15f650–0x15f6dc` 从 0x53644/0x5365c 读 3/17 对；`0x17a5e4` 复制基础对象，`0x18cd34`、`0x1a94d4` 选系统对象。0x56204 的 1…17 是值表，不能把序号当 JS 值。`ani:0x15e3a4–0x15e4a4` 另拼装 FW→Taihe **索引**，基础 `[[1, 0], [2, 1], [15, 11]]`。同库 0x52d34 另有 19 对，不替代 Manager 表。

|场景|JS 值|NAPI → FW|ANI Manager → FW|ANI 返回索引|
|---|---|---|---|---|
|NORMAL_PHOTO|1|1|1|0|
|NORMAL_VIDEO|2|2|2|1|
|PORTRAIT_PHOTO|3|3|3|2|
|NIGHT_PHOTO|4|4|4|3|
|PROFESSIONAL_PHOTO|5|11|11|4|
|PROFESSIONAL_VIDEO|6|12|12|5|
|SLOW_MOTION_VIDEO|7|6|6|6|
|MACRO_PHOTO|8|8|8|7|
|MACRO_VIDEO|9|9|9|8|
|LIGHT_PAINTING_PHOTO|10|17|17|9|
|HIGH_RESOLUTION_PHOTO|11|14|14|10|
|SECURE_PHOTO|12|15|15|11|
|QUICK_SHOT_PHOTO|13|16|16|12|
|APERTURE_VIDEO|14|20|20|13|
|PANORAMA_PHOTO|15|18|18|14|
|TIME_LAPSE_PHOTO|16|19|19|15|
|FLUORESCENCE_PHOTO|17|21|21|16|
|STITCHING_PHOTO|18|23|—|—|
|CINEMATIC_VIDEO|19|24|—|—|

### 8.1 APL、ACL、系统身份与名单

- `system/system/etc/access_token/permission_definitions.json:5504` 的 CAMERA 是 normal / user_grant；1548 的 MANAGE_CAMERA_CONFIG 为 system_basic / system_grant；1558 的 CAMERA_CONTROL 为 system_core / system_grant。三者 `provisionEnable=true`。该定义文件没有精确的 `ohos.permission.GET_CAMERA_INFO` 或 `ohos.permission.CAPTURE` 条目。`CAPTURE` 还会出现在 stream intent 注释中，不是权限证明。
- A/B 的签名区 `bundle-info` 都是 `apl=normal, app-feature=hos_system_app`，distribution 为 os_integration，各有 33 条 allowed-acls，含 CAMERA_CONTROL。A/B 解压 `module.json` 的 CAMERA 在 +0x99f/+0x55f，只有 B 在 +0xbf1 请求 CAMERA_CONTROL。`system/system/variant/phone/base/etc/app/install_list_permissions.json:191–222` 给该 bundle 的 CAMERA 标 `userCancellable:false`。这些分别是配置、申请和安装策略，不是设备上已读出的 AccessToken，也没有在此验证证书链。
- `service:0xf9bd8–0xf9bec`、0xf9c50–0xf9c64 分别构造 CAMERA 与 CAMERA_CONTROL 字符串对象。`CreateCameraDevice:0x1b50a0` 获取调用 token，0x1b50fc 取第一对象，0x1b5128 CheckPermission，0x1b5140 IsInForeGround；验证函数 0x149020/0x149034 调 GetTokenTypeFlag/VerifyAccessToken。`CheckControlCenterPermission:0x1be930–0x1be94c` 取第二对象；没有证据说它是 PRO 或 200M 的总开关。
- `kit:0x19541c–0x195430` 用自身 token 得出系统标志，对象偏移 +0x4b8；0x19543c 调 CheckWhiteList，0x196c20/0x196c44 把 +0x4b9 交给代理。`service:0x1c7ba4–0x1c7c1c` 先取调用 UID，0、0x440、0x448 有短路条件，其他经过 GetCallingFullTokenID 和 IsSystemAppByFullTokenID，布尔值由出参返回。没有在这段发现包名匹配。`kit:0x1c3094,0x1c33c4–0x1c341c` 的名单读取还受首字节 0x34、GetPosition()==2 等条件约束，不能把它解释为统一放行。
- `service:0x1b3914/0x1b393c` 分别调用 ParseCamerasInfos/FillCameras；0x1e4368 有 Kingkong 条件，0x1e43a0 先选默认设备，0x1e4440–0x1e4460 再判断 UID 和调用方系统身份；失败跳 0x1e47c8，避开 0x1e4488 的 ChoosePhysicalCameras。另有 `GetPhysicalCameraIds:0x1b3be0→0x1b3ca4`，不是所有返回值都从同一个入口生成。
- 事件并不是权限：`service:0x162490→0x16265c` ReportImagingInfo、`0x162e00→0x163108` ReportCameraError 调 CAMERA 域 HiSysEvent；`0x21d44c` 记录权限使用。没有把报告事件当作裁剪指令。

**IPS 另有按包名配置的算法名单，和服务层的系统身份判断不同。** `C/seamless/SeamlessMgr.xml:3` 原文 `THIRD_PARTY_ENBLAE=1`；`C/seamless/SeamlessConfig.xml:997–1001,1034–1036,1079–1083,1116–1118` 在私有场景 60/61 的 StaggerVideo、BackMain 下分别列 8/7 个包名。前者多 `com.tencent.mm`；两处局部 `Enable` 都是 **0**。这既不是 8 个应用获准 PRO，也不是它们在本机确已启用 Stagger。完整名单见 `config.algorithm_app_lists`。

`ips` LoadSupportedAppList@0x164dc24 在 0x164dc4c 引用 SupportedAppList，0x164dc64/0x164dc78 读 XML、0x164ddbc 取词。StaggerVideo 两个实现分别在 0x1651434、0x16a99c8 调 IsCurrentAppSupported；其中 0x164df4c 版本在 0x164df6c–0x164df78 对空表返回真，0x164dfcc–0x164dff8 对无该索引的情况也有返回真路径；非空分支 0x164e08c–0x164e0a4 以 `0x80040053` 取数据库字符串、0x164e11c 查树。与 `service` 的 CheckWhiteList 返回身份分属不同进程、不同对象。

### 8.2 已还原的裁剪条件

`kit:0x1819d4/0x181a30/0x181af0` 分别有设备列表、FilterDeviceList 和服务回取路径。`0x182574/0x182654` 调 SetProfile，`0x184494/0x1844f8` 按模式解析输出。`X/C135XSL/C135XSL.xml:3–14` 叠加平台、位置、产品、实体项；逻辑表 `X/C135XSL_LOGICAL/C135XSL_LOGICAL.xml:3–23` 还引入 HighSpeed、Logic、Professional 等。XML 不等于返回数组。

1. `base:0x98b7c–0x98c60` 还原 YUV_420_SP=1003、JPEG=2000、RGBA_8888=3、DNG=4、DNG_XDRAW=5、HEIC=2003。普通能力调用 `base:0xd4ac8` 和 `ani:0x1a9314` 均置 w3=1；`kit:0x1c2f8c` 保存此位。非系统且设备 +0x284 字段不等于 1 时，`0x1c3148–0x1c315c` 转 0x1c35ec，0x1c35f4 调照片过滤。在这条分支里，`0x1c3700–0x1c3714` 保留 2000 或 3；只有布尔为 0 才经 0x1c3718–0x1c3744 再收 4、5。**所以不能把显式 RawDelivery 门禁扩写成所有返回路径都不含 DNG。**
2. Full 方法 `kit:0x1c39fc–0x1c3a04` 以 w3=0 回调普通实现，并在 0x1c3a20、0x1c3d2c 出现完整预览和扩展照片处理。是否可达、设备是否有 DNG profile、是否可配置与交付，是另外三项判断。
3. `kit:0x1c37d8` 为零时跳过视频过滤；0x1c3808–0x1c3824 扫描每个帧率向量，遇到 **等于 50** 跳过该 profile，不是 `>=50`。0x1c3304–0x1c3308 非系统转 0x1c35e4；`GetNotSystemAppMetaTypes:0x1b56cc–0x1b56ec` 跳过枚举 14，其余复制。未用外部枚举猜 14 的名称。

下表“仅 CheckWhiteList 为真”只解释已追踪的那个返回位，不假定它是独立的授权等级或一定存在这种非系统样本。该列共同依据是 `service:0x1c7ba4–0x1c7c1c` 和 `kit:0x1c3094–0x1c3098,0x1c33c4–0x1c344c`。`kit:0x1c3418–0x1c341c` 读取 +0x4b9，非零回到 0x1c309c，零值还有虚方法判断。

|项目|普通原生|仅 CheckWhiteList 为真|系统身份/原厂|ANCO|证据索引|
|---|---|---|---|---|---|
|设备 ID|默认列表；未过身份分支不追加该组物理相机|不能替代服务对物理设备的独立筛选|通过 FillCameras 的条件才进入物理筛选；不等于全部可开|发布图再经 provider、CameraService；没有固定 0/1 保证|service 0x1e4440–0x1e4488；daemon 0x1e60b9c；server 0x167ea8|
|场景与会话|基础 FW 1、2、15；JS 1、2、12（安全拍照仍需设备支持）|未见用该位切换为系统场景表|有专业拍照/视频、慢动作、高分辨率映射；名单本身不赋权|Camera2 模板、characteristics、流组合，不传 JS 场景号|base 0x71a70/0x71d1c；ani 0x53644/0x5365c；an 0x11bc8c|
|预览、拍照、录像|可请求返回的 profile，非整个 XML 并集|命中前置条件时 0x1c341c 转 0x1c309c；并非整表放开|可选扩展场景；也受 profile 和组合约束|查每 ID 的输出格式、尺寸、最小帧时长与可配组合|kit 0x184424/0x1c2f34；an 0xff19c|
|Metadata|有独立输出；非系统列表跳过类型值 14|未证实该位恢复类型 14|系统分支不执行这一跳过；不等于全部 vendor tags|请求键、结果键与 capability 分开；有显式 tag 翻译|kit 0x1a5d70/0x1b56cc；an 0x158710|
|RAW / DNG / XDRAW|本版 NAPI 与 ANI 显式 RawDelivery 均有系统检查；不能据此穷尽所有 API|不能替代显式系统身份检查|PRO-RAW 与 PRO-MAXRAW 有配置；DNG、XDRAW 和传感器 RAW 非同义|未取得 RAW capability、RAW_SENSOR 尺寸或有效位深|base 0x10c478；ani 0x1981a8；P:275–345；an 0xff27c|
|200MP|无基础 HIGH_RES 映射；普通 profile 是否另报该尺寸未定|未见该位单独授予 HIGH_RES|HIGH-RES 有 16384×12288 JPEG/YUV/HEIC，不含该尺寸 RAW 声明|未证实开放或强制降采样|P:381–423；MSJ Standard:259–272；base 0x71d1c|
|帧率|依返回的列表；额外过滤分支比较 50，不是统一 60 上限|没有由该位推出的上限|产品慢动作 4K 30/60、1080p 120/240/960；960 不是读出证明|有目标 FPS range 键；高速组合和 4K120 未定|P:455–493；kit 0x1c3818；an 0x4149c|
|ISO、曝光时间|普通 PhotoSession 有 setter，受模式、范围与会话状态约束|不能替代模式检查或范围查询|ProfessionalSession 另查身份，不能推导任意增益|AE、时间、ISO 均有表项；实际接受值须核对结果|ani 0x1b5770/0x1b616c/0x1b9fe8；an 0x4148c/0x4166c/0x4167c|
|物理光圈|普通 PhotoSession 路径存在，能否调十档看 runtime range|不能据此保证十档执行|专业路径查系统身份；XSL 配置十档|未取得可用孔径数组与结果|ani 0x1b355c/0x1f80f8；kit 0x27c6e4；XSL Standard:433–481|
|XMAGE / 动态照片 / 夜景|色效、动态照片的独立能力须查询；基础场景无专用夜景|与 StaggerVideo 的局部包名表不同|产品启用 XMAGE 与 LivePhoto，模式栏有 NIGHT|未证实与原厂风格和多帧策略等价|P:1980–2001,2089–2108；A 0x752fa7/0x73d93a|
|TCG / DCG / LOFIC / MSC|未见选择模式行或物理转换增益的公共键|未见授予寄存器或融合配方控制|有 HAL 策略与算法消费端，不能证明原厂直接写寄存器|标准键翻译不等于可选 M 号或独立 MSC 流|daemon 0xcad4c8/0xebf01c；ips 0x170bdd8；isp 0xedc080|

### 8.3 手动控制：从 API 到内部键

- ISO：A +0x74669a；`base:0x160160` 和 `ani:0x1b5770` 调 CaptureSession::SetISO；`kit:0x25e910` 读 GetSensorSensitivityRange，0x25ea14 检查身份，普通路径 0x25ea20–0x25ea40 按两端值夹限，0x25ea44–0x25ea58 写 `0x10000023`。`ani:0x1b9fe8/0x1ba03c` 与 `nex:0x73494` 另达 ProfessionSession::SetISO；`ex:0x941d0` 读专业范围，0x94214–0x9426c 也用该键。`daemon:0x26dfc8` 对应 `0x80020006`。XSL Hal:56–58,565–567 为 50–409600，MSJ Hal:609–611,630–632 为 50–6400；不是任一 App、任一模式都可用的范围。
- 曝光：A +0x722aea；`base:0x15dbd0` 调 SetExposureTimeBaseOnMode，`ani:0x1b616c`、`nex:0x74be4` 调 SetSensorExposureTime。`kit:0x26cd4c` 的 BaseOnMode 版本在 0x26cf38 取曝光模式、0x26cf44 查系统身份，非系统在 0x26cf4c–0x26cf50 比较 3，不等则跳走；0x26cf88 查范围，0x26d0fc–0x26d104 构造键。另一版本 `kit:0x26c188` 在 0x26c374–0x26c38c 同样有模式值 3 比较；0x26c3c4 读范围，0x26c4c4–0x26c4f8 组分母 1,000,000 的 rational，0x252a60/0x252aa4 用 `0x10000026`；`daemon:0x26dfd0` 对应 `0x8008001a`。原生表由 0xbb6688–0xbb66ac 初始化，0x9100ec 调 0x8eda10 查询。**与下文 Camera2 的内部键不同**，不推导二者一路通到同一寄存器。
- 光圈：A +0x72299d；`ani:0x1f80f8` 的 ApertureImpl 有身份检查，普通 PhotoSessionImpl 在 0x1b355c、`base:0x14c2a0` 也直达 setter。`kit:0x27c6e4` 先验范围，再于 0x27c714–0x27c76c 查写 `0x20000021`。XSL Standard:433–465 专业照片/视频、466–481 普通 CAPTURE 都出现 1.4、1.6、1.8、2.0、2.2、2.5、2.8、3.2、3.5、4.0；前置参数和 -1 分隔符不是额外档位。普通模式不能简单标成“禁止手动光圈”。

**自动光圈策略不是手动档位表。** `C/variableAperture/variableApertureParams.xml:3–18,20–32` 写 `algo_enable=1`，普通拍照、录像、60 fps 预览三个 disable 项为 0；`enableFixFnumZoomratio=0`，不能拿旁边 1.9 的阈值宣称实机固定 F2.0。普通拍照的 LV 下/上限 45/60、距离上/下限 50/20 cm；注释给自动算法索引 0–3 对应 F1.4、F2.0、F2.8、F4.0，不是把 Standard 中的十档删成四档。

`ips:0x12ede9c/0x12ee4d8` 和 `aips:0x1015544/0x1015b70` 分别引用 normalCaptureLvLower 和 enableFixFnumZoomratio。VariableApertureV2::ProcessFrame 在 `ips:0x12eab80`，调用点 0x12eada4/0x12eadac/0x12eadb4/0x12eade0 对应 Query、GlitchFilter、Rule 和 CheckVaPosition。`aips:0x1011b24` 有对应序列 0x1011dc4/0x1011dcc/0x1011dd4/0x1011dfc。库内存在自动控制也不等于 Android 应用能锁定物理光圈。

## 9. 原生请求：进程、数据和缓冲区

```text
Camera / Picker（ABC 中有接口名，运行绑定未定）
       ├─ Taihe / ANI ─┐
       └─ NAPI ────────┴─ framework / framework_ex → ICamera*、IStream* 代理
                            ║ 应用 IPC：Parcel、远端对象
                  SA 3008 / camera_service → HostManager、CaptureSession、StreamOperator
                            ║ HDI：CameraHost、CameraDevice、StreamOperator
                    ┌───────┴─────────────────────┐
              HDF camera_host / VDI       CameraDaemon.CameraHost / vendor daemon
              （发现 USB 适配项）           ├─ 流队列、CaptureInfo、metadata → 请求调度
                                          ├─ 平台表、能力表 → sensor 选择 → HISP 消息
                                          └─ IPS → AIRAW 等算法（按用例加载）
                                                    ║ 驱动传输：未取得同帧关联
                                   ISP 固件：usecase → setting；CIS → CCI 写入口
```

### 9.1 启动与相机枚举

- `system/system/etc/init/camera_service.cfg:10–17` 是 sa_main、cameraserver 和 `u:r:camera_service:s0`；`system/system/profile/camera_service.json:2–12` 的 SA 3008 加载 `libcamera_service.z.so`，最小相机代理列 1.5。`service` 的 DT_NEEDED 中有 1.0–1.7 代理，`daemon` 有 1.0–1.8 stub。下文用两端保留的 V1_0 基础接口还原序列化，不能据此把运行版本定为 1.0。
- `chip_prod/etc/init/hdf_devhost/camera_host.cfg:8–15` 按需运行 `hdf_devhost -i 34 -n camera_host`。`vendor/etc/hdfconfig/camera_host_config.hcb` 的 +0x2f、+0x3e、+0x84 对应 vdiLibList、libcamera_external_usb_camera.so、camera_host_interface。`host:0x8f98/0x9844/0x9cb4` 是枚举、能力和打开；0x9d14/0x9d34 取 VDI 和厂商 ID。**不能把配置中的 USB VDI 串成内置镜头的必经节点。**
- `chip_prod/etc/init/CameraDaemon.cfg:8,14–19,29` 运行 `/vendor/bin/CameraDaemon nanchang CMM`，UID media，组含 camera_host、dev_camera、dev_dma_heap。`main:0x35e0,0x36ac` 为入口及 FFRT 调用，依赖厂商 daemon 库；`daemon:0xa45af4` 注册 CameraHost，0xa45bd4 引用 +0x1a5732 的 `CameraDaemon.CameraHost`。这是独立于上述 devhost 的服务证据。
- `service` 中 CameraHostInfo 的 Init、GetCameras、GetAbility 在 0x195434、0x197ce8、0x192d98。另一端 `daemon:0xa49f54` 枚举；GetCameraAbility@0xa4a2f4 在 0xa4a350 调 CapabilityReport@0xa3e5d8，0xa4a490 序列化 metadata。MediaCtrlProvider 的 LoadConfigTable、LoadPlatformDeviceInfo、LoadMediaControlDeviceInfo、QueryDeviceCap 在 0x1a8c9d8、0x1a9611c、0x1a96630、0x1a98218。框架还会执行 §8 的调用方筛选。

### 9.2 先分清四种编号

下表是 `H/system/media_control.json`，不是 App 可见列表。media 0 指向 2/4/5，1 指向 3/6；设备号按 `H/system/platform_device.json` 和 `H/system/iwc_platform_device.json` 关联，再取 ISP ID。Android 对外字符串 ID 还要经过 §10 的处理。缺省不填零。

|media ID|sensor device ID|逻辑成员|publishedFlag / mscDeviceFlag|media_control.json 行|
|---|---|---|---|---|
|0|0x20000, 0x20002, 0x20003|[2, 4, 5]|缺省 / 缺省|3|
|1|0x20001, 0x20005|[3, 6]|缺省 / 缺省|46|
|2|0x20000|—|缺省 / 缺省|80|
|3|0x20001|—|缺省 / 缺省|108|
|4|0x20002|—|缺省 / 缺省|132|
|5|0x20003|—|缺省 / 缺省|160|
|6|0x20005|—|2 / 缺省|189|
|7|0x20004|—|0 / 1|222|
|8|0x20009|—|缺省 / 缺省|241|
|9|0x2000A|—|0 / 1|274|
|10|0x20006|—|0 / 缺省|299|
|11|0x20007|—|0 / 缺省|324|
|12|0x20008|—|0 / 缺省|345|
|13|0x20010|—|缺省 / 缺省|365|

`H/system/platform_device.json:23,30,36,54,60,66,73` 指向 hisp700；C135XSL、C135LPG 共用 `0x20000 / ISP 0`，C107MSJ 是 `0x20003 / ISP 3`，C071NQK 为 `0x20004 / ISP 4`，C806CXW、C806MUF 共用 `0x20005 / ISP 5`。**同槽候选不等于两颗可同时按焦段切换的镜头。** 这里不能确定某台机器装了 XSL 还是 LPG，也不能从 media 6 唯一确定 CXW。

`daemon` 的 ProbeHardware@0xdc7254 在 0xdc7598 调 ProbeSensor@0xdc5a00，后者在 0xdc5bc4 调 ioctl；MatchId@0xd5ef04 在 0xd5ef34 调 MatchIdByHisp。LoadSensorSpec@0xdba8ac 在 0xdbabdc 加载库，0xdbac04/0xdbac38/0xdbac68 查符号。`chip_prod/lib64/hwcam/cam.CMM.c135xsl.so` 的 GetParam/GetSpec 为 0xf900/0x11184，同目录 `cam.CMM.c135lpg.so` 为 0xf900/0x111cc，`cam.CMM.c107msj.so` 为 0x16324/0x184f0。具体命中取决于探测结果；JSON `drivers` 存各模块入口。

### 9.3 三种操作不能混作一次 capture

|层次|动作和实证|
|---|---|
|创建和提交|`kit:0x1a2edc/0x1a0620/0x1a5d70` 分别创建 preview、photo、metadata 输出；CommitConfig@0x22fe80，Start@0x220b44。对应 `service` HCaptureSession 0x1f03a0/0x1f2f48，HStreamOperator 建流 0x252374、提交 0x253760。`daemon` CreateStreams@0xb76f5c、CommitStreams@0xb7798c；0xb78588 更新相机模式，0xb7869c 由模式更新数据表，0xb787e8 提交控制器。|
|预览常流|`kit` PreviewOutput@0x1fe3bc、StreamRepeatProxy@0x3019c8；`service` StreamRepeatStub@0x2abe98、HStreamRepeat::Start@0x269858/0x270e0c。0x270ebc 取 operator，0x271218 设置帧率，0x271298/0x2715ec 可见 metadata 转向量。|
|拍照单次请求|A +0x725292、PhotoOutputWrap +0x73a786；`base` Capture@0x10ae20；`kit` PhotoOutput::Capture@0x1e4580，0x1e47f8 CastStream，0x1e48b8 IsUltraHighPhoto。`service` StreamCaptureStub@0x2a95e0，HStreamCapture::Capture@0x21ce2c 在 0x21cf80 取 operator、0x21d418 处理照片参数、0x21d44c 记录权限使用。|
|参数更新|`kit:0x235980/0x2d5d20`、`service:0x168448`、`proxy:0x12984`、`daemon:0xa39e00` 可定位 UpdateSetting(s) 路径。它与对外 MetadataOutput、单张 CaptureInfo 不是同一个方向或对象。|

**两段 IPC，有两组编号。** `kit` StreamCaptureProxy@0x2f9288 在 0x2f93d0 写接口令牌、0x2f9460 写 Parcelable，0x2f94d0 置 w1=0，0x2f94d4 间接调用。`proxy` Capture@0x1efb0 在 0x1f10c/0x1f11c/0x1f12c 写 int32、CaptureInfoBlock、bool，0x1f14c 置 w1=8，0x1f154 间接调用。`stub` OnRemoteRequest@0x1ac4c 的分发点 0x1b500/0x1b54c 通往 0x1cd74，0x1ce8c/0x1ceac/0x1cec0 按同一顺序读回。这样可以配对接口，不能把两次 BLR 写成直达对端的 BL。

**请求入队。** `daemon` StreamOperator::Capture@0xb7b9c4 有 AdapterCapture 0xb7c110、PreCapture 0xb7c2f8、Burst 0xb7c604 等分支。0xb7c648 调 CreateRequestWithLock4CaptureInfo@0x93ef68，内部 0x93fa00 把向量还原成 metadata，0x93fb08 调 ConvertMeta2DataTableManager@0x90fdc4，0x9100ec 查询翻译表。0xb7cbb8 调 ScheduleRequest，0xb7cda4 有 ThreadLoop 的 InputRequest。没有证据表明每一帧都重新提交 usecase。

**像素缓冲区。** `daemon` AttachBufferQueue@0xb7a7d0；StreamBufferQueue 的 SetProducer@0x8b5e30、CreateStreamProducer@0x8b62a4、SetQueueSizeAndPrepareBuffer@0x8b6410；GetHalStreamBufferWithoutCache@0x6c36cc、ConvertHandleToHalBuffer@0x6c4974；ReturnBuffer@0x6d5f70、DelayReturnBuffer@0x6d72a0。高分辨率另有 UpdateBufCfg4HighRes@0xb64040。上述证据支持生产者、句柄和回收队列；不支持“整张图随控制 Parcel 传输”或“全链零拷贝”。

## 10. ANCO：设备发布和 Android 元数据翻译

### 10.1 两套二进制，不是只按体积判断功能

`anco_hmos/system/etc/init/cameraserver.rc:1–5` 与 `chip_prod/anco_spec/odm/etc/init/init.camera.container.rc:29–35` 分别启动 Android 相机服务和容器侧 CameraDaemon；后者参数是 `nanchang NANCHANG`，入口见 `amain:0x4388`。`search` 在提取文件树没有找到名为 `camera.anco.so` 的常规文件，亦没有 `anco_hmos/**/Sensor*Cap.xml`。实际可定位的是 provider、broker 和 socket。

|库|原生 / 容器字节|独立证据|
|---|---:|---|
|libcamera_daemon.so|38,602,912 / 3,008,760|原生建请求和选模；容器 `an:0x10728c/0xff19c` 有 AIDL provider 和设备特征转换。|
|libips_core.so|32,183,064 / 18,816,960|`ips:0x16685d0/0x16bcd18` 与 `aips:0xaf1c8c/0xb773fc` 都有 LoadTcgTH，分别在 0x1668a14/0x16bd6d4 和 0xaf2058/0xb77c40 引用 LOFIC 配置键。两边均有 AiRawPpAlgo 处理入口 0x17b93f0 / 0x638094。存在不等于容器请求装载或执行。|

`bridgeProxy` 的 BpCameraBrokerA 在 0x42ac/0x4514/0x4654 对应状态通知、AllowOpenByOHSide 和静音通知。另一组是 `daemon` GetSocketServer@0x1e6362c 在 0x1e63674 引用 +0x1e2150 的 `/data/virt_service/virt_comm/rgm_hmos/uds/cameradaemon_broker/camera_bridge.sock`；`an` GetSocketClient@0xf7738 在 0xf77a0 以 ADR 指到 +0x11889 的 `/dev/cross/uds/cameradaemon_broker/camera_bridge.sock`，0xea39c/0xea3f4/0xea6dc 有建 socket、连接封装和 connect。两端前缀不同。下面能还原设备图交换，不能推出每帧像素走此 socket。

### 10.2 发布一次，Android 还会再筛

1. `daemon` HandleInitRequest@0x1e610e0 在 0x1e611b4 调 GetPublishedDeviceMap@0x1e60b9c，0x1e611c0 调 Serialize@0x1e612a8。0x1e60c9c/0x1e60ca0 先查虚方法结果，0x1e60cc8 检查高位有效字节，0x1e60cd4 比较低 32 位是否为 2；结合 +0x8ad05 的 OHOS only 日志，这是不向该桥发布的分支。0x1e60f14–0x1e60f2c 另查 `0x80030023`，非零转 0x1e60f88；未把该键强行命名为某颗镜头。
2. `H/system/media_control.json:218` 仅 ID 6 明写 publishedFlag=2，对应 ToF 槽位。ID 7 的 C071NQK 和 ID 9 的 C071HPG 在 237–238、295–296 是 0 且 mscDeviceFlag=1。**这一条 flag 可以解释 6 被排除，不能解释为 7、9 也以同一条件隐藏，更不能反推它们一定对 App 可见。**
3. `an:0xf5510→0xf5564` 刷新图，RefreshDeviceMap@0xf4d9c 在 0xf4dec 发请求、0xf4e7c 应用返回值；0xf4f28 调 Deserialize@0xf4424，0xf4508 处理单项。AidlCameraProvider::getCameraIdList@0x10728c；设备 getCameraCharacteristics@0xff19c 在 0xff27c 调 ConvertFromHal@0x155d24，0x155d38 调 0x158d3c，0xff2ac 另调 0x155b94。反向报能力与正向控制是两处证据。
4. `server` CameraService 的特征入口 0xe7658 在 0xe76dc 调 LensDiscoveryManager::shouldHideCameraId@0x167ea8。参见状态刷新 0x16652c、开关 0x167ed4、字符 0/1 的比较 0x167f04/0x167f1c、列表 0x167f2c–0x167f70。0xe7bac 有 CameraProviderManager@0x171414；0xe7ef4 到 resolve@0x16796c，0x167a68 调 filterKingKong@0x167b28，有 erase 和 update（0x167c3c、0x167cd8）。没有用函数名推断移除的是 RAW、特定分辨率或 ISO 上限。
5. `anco_hmos/system/priv-app/HwCamera2/base-master.apk!classes.dex` 的 +0x10ed40 枚举，+0x10e15c/+0x10e694 查特征。`anco_hmos/system/framework/framework.jar!classes2.dex` 的 +0x1978c8 转 CameraManagerGlobal，+0x194bb2/+0x194bb8 取服务和列表，+0x194af6 调 shouldHideCamera（code_item +0x1947cc 读 mDeviceId），+0x196d54 查服务特征；详 `anco_dex.archives`。`ndk:0x22268/0x22764/0x2291c/0x1483c` 分别转枚举、特征、打开和拍摄。未运行 MotionCam 或 OpenCamera，不把预装应用的调用点当成其可见列表。

### 10.3 转了哪些键，哪些值有证据

`an:0x15bcdc` 的构造器在 0x15bd1c/0x15bd20 定位 0x41454，长度 0x3a8、步长 8，提取 **117 项**。名称独立按 `androidMeta:0xd5d4/0xd620` 的分段和 0x10008 表、16 字节字段项解析，不靠同名猜键。

|Camera2 名称|Android 键|内部键|ANCO 表项 VA|Android 名称偏移 / 类型码|
|---|---|---|---|---|
|android.control.aeMode|0x10003|0x806|0x4148c|0x2db4 / 0|
|android.control.aeTargetFpsRange|0x10005|0x80c|0x4149c|0x236a / 1|
|android.sensor.exposureTime|0xe0000|0x811|0x4166c|0x2e37 / 3|
|android.sensor.frameDuration|0xe0001|0x432|0x41674|0x1877 / 3|
|android.sensor.sensitivity|0xe0002|0x433|0x4167c|0x34a7 / 1|

- 请求侧 `an:0x11210c→0x11b920`，0x11ba6c 调 ConvertRequest@0x11bc8c，0x11be18 进 ConvertRequestConvertToHal@0x11c50c，0x11c6ec/0x11c8d8 调 0x155164。长度检查 0x15519c，0x1551b8 进入 0x1585e8，0x158664 到 0x1586ec；0x158710 查键 0x15bb8c，0x158774 调 NeedConvert2HalValue@0x16388c。
- 在 Unicorn 中重放 `an:0x1604c4–0x16286c` 构造片段，只记录 0x163a7c、0x163964 两个容器辅助函数的入参；外层 0x162890–0x162898 步长 0x30、总长 0xd50。取得 **71 组 / 282 对**。AE_MODE 0x160730–0x160780 的 0 至 5 均原值，0x160794 复制。曝光时间、帧时长、感光度均未进入该枚举转换集；类型码 3 对照 0x158830–0x15884c，类型码 1 对照 0x1588a4–0x1588c0。不能由字段别名推断曝光先转浮点、截断或被忽略。
- 另有 `an:0x415c4` 把 android.lens.aperture `0x80000` 映为 `0x812`；0x4152c 把 postRawSensitivityBoost `0x10028` 映为 `0x411`。后者不是 RAW_SENSOR 输出能力。对照 §8.3，原生和 ANCO 的第一层内部键并不相同。尚无跨进程逐帧证据证明两个键最终收敛、统一夹限、强制融合或固定降位。

### 10.4 完整键表与枚举转换表

两份表按 Android 键交叉核对，只有 **46 个键** 同时出现。71 组枚举中的另 25 组不在这 117 个键内。下表不从缺项推断丢弃、透传或运行时可见性。`an` 地址是 ELF 链接 VA。

|Android 名称|Camera2 键|首层内部键|类型码|键表 VA|
|---|---|---|---|---|
|android.colorCorrection.mode|0x0|0x401|0|0x41454|
|android.colorCorrection.transform|0x1|0x402|5|0x4145c|
|android.colorCorrection.gains|0x2|0x403|2|0x41464|
|android.colorCorrection.aberrationMode|0x3|0x404|0|0x4146c|
|android.control.aeAntibandingMode|0x10000|0x405|0|0x41474|
|android.control.aeExposureCompensation|0x10001|0x406|1|0x4147c|
|android.control.aeLock|0x10002|0x407|0|0x41484|
|android.control.aeMode|0x10003|0x806|0|0x4148c|
|android.control.aeRegions|0x10004|0x408|1|0x41494|
|android.control.aeTargetFpsRange|0x10005|0x80c|1|0x4149c|
|android.control.aePrecaptureTrigger|0x10006|0x409|0|0x414a4|
|android.control.afMode|0x10007|0x802|0|0x414ac|
|android.control.afRegions|0x10008|0x40a|1|0x414b4|
|android.control.afTrigger|0x10009|0x803|0|0x414bc|
|android.control.awbLock|0x1000a|0x40b|0|0x414c4|
|android.control.awbMode|0x1000b|0x805|0|0x414cc|
|android.control.awbRegions|0x1000c|0x40c|1|0x414d4|
|android.control.captureIntent|0x1000d|0x801|0|0x414dc|
|android.control.effectMode|0x1000e|0x40d|0|0x414e4|
|android.control.mode|0x1000f|0x40e|0|0x414ec|
|android.control.sceneMode|0x10010|0x40f|0|0x414f4|
|android.control.videoStabilizationMode|0x10011|0x80d|0|0x414fc|
|android.control.aePrecaptureId|0x1001e|0x410|1|0x41504|
|android.control.aeState|0x1001f|0x807|0|0x4150c|
|android.control.afState|0x10020|0x808|0|0x41514|
|android.control.afTriggerId|0x10021|0x804|1|0x4151c|
|android.control.awbState|0x10022|0x809|0|0x41524|
|android.control.postRawSensitivityBoost|0x10028|0x411|1|0x4152c|
|android.control.enableZsl|0x10029|0x412|0|0x41534|
|android.control.afSceneChange|0x1002a|0x413|0|0x4153c|
|android.demosaic.mode|0x20000|0x414|0|0x41544|
|android.edge.mode|0x30000|0x415|0|0x4154c|
|android.edge.strength|0x30001|0x416|0|0x41554|
|android.flash.firingPower|0x40000|0x417|0|0x4155c|
|android.flash.firingTime|0x40001|0x418|3|0x41564|
|android.flash.mode|0x40002|0x419|0|0x4156c|
|android.flash.state|0x40005|0x41a|0|0x41574|
|android.hotPixel.mode|0x60000|0x41b|0|0x4157c|
|android.jpeg.gpsCoordinates|0x70000|0x813|4|0x41584|
|android.jpeg.gpsProcessingMethod|0x70001|0x814|0|0x4158c|
|android.jpeg.gpsTimestamp|0x70002|0x815|3|0x41594|
|android.jpeg.orientation|0x70003|0x80a|1|0x4159c|
|android.jpeg.quality|0x70004|0x80f|0|0x415a4|
|android.jpeg.thumbnailQuality|0x70005|0x810|0|0x415ac|
|android.jpeg.thumbnailSize|0x70006|0x41c|1|0x415b4|
|android.jpeg.size|0x70009|0x41d|1|0x415bc|
|android.lens.aperture|0x80000|0x812|2|0x415c4|
|android.lens.filterDensity|0x80001|0x41e|2|0x415cc|
|android.lens.focalLength|0x80002|0x41f|2|0x415d4|
|android.lens.focusDistance|0x80003|0x80e|2|0x415dc|
|android.lens.opticalStabilizationMode|0x80004|0x420|0|0x415e4|
|android.lens.focusRange|0x80008|0x421|2|0x415ec|
|android.lens.state|0x80009|0x422|0|0x415f4|
|android.lens.intrinsicCalibration|0x8000a|0x423|2|0x415fc|
|android.lens.radialDistortion|0x8000b|0x424|2|0x41604|
|android.lens.distortion|0x8000d|0x425|2|0x4160c|
|android.noiseReduction.mode|0xa0000|0x428|0|0x41614|
|android.noiseReduction.strength|0xa0001|0x429|0|0x4161c|
|android.quirks.partialResult|0xb0004|0x42a|0|0x41624|
|android.request.frameCount|0xc0000|0x42b|1|0x4162c|
|android.request.id|0xc0001|0x42c|1|0x41634|
|android.request.inputStreams|0xc0002|0x42d|1|0x4163c|
|android.request.metadataMode|0xc0003|0x42e|0|0x41644|
|android.request.outputStreams|0xc0004|0x42f|1|0x4164c|
|android.request.type|0xc0005|0x430|0|0x41654|
|android.request.pipelineDepth|0xc0009|0x431|0|0x4165c|
|android.scaler.cropRegion|0xd0000|0x80b|1|0x41664|
|android.sensor.exposureTime|0xe0000|0x811|3|0x4166c|
|android.sensor.frameDuration|0xe0001|0x432|3|0x41674|
|android.sensor.sensitivity|0xe0002|0x433|1|0x4167c|
|android.sensor.timestamp|0xe0010|0x434|3|0x41684|
|android.sensor.temperature|0xe0011|0x435|2|0x4168c|
|android.sensor.neutralColorPoint|0xe0012|0x436|5|0x41694|
|android.sensor.noiseProfile|0xe0013|0x437|4|0x4169c|
|android.sensor.profileHueSatMap|0xe0014|0x438|2|0x416a4|
|android.sensor.profileToneCurve|0xe0015|0x439|2|0x416ac|
|android.sensor.greenSplit|0xe0016|0x43a|2|0x416b4|
|android.sensor.testPatternData|0xe0017|0x43b|1|0x416bc|
|android.sensor.testPatternMode|0xe0018|0x43c|1|0x416c4|
|android.sensor.rollingShutterSkew|0xe001a|0x43d|3|0x416cc|
|android.sensor.dynamicBlackLevel|0xe001c|0x43f|2|0x416d4|
|android.sensor.dynamicWhiteLevel|0xe001d|0x440|1|0x416dc|
|android.shading.mode|0x100000|0x441|0|0x416e4|
|android.shading.strength|0x100001|0x442|0|0x416ec|
|android.statistics.faceDetectMode|0x110000|0x443|0|0x416f4|
|android.statistics.histogramMode|0x110001|0x444|0|0x416fc|
|android.statistics.sharpnessMapMode|0x110002|0x445|0|0x41704|
|android.statistics.hotPixelMapMode|0x110003|0x446|0|0x4170c|
|android.statistics.faceIds|0x110004|0x447|1|0x41714|
|android.statistics.faceLandmarks|0x110005|0x448|1|0x4171c|
|android.statistics.faceRectangles|0x110006|0x449|1|0x41724|
|android.statistics.faceScores|0x110007|0x44a|0|0x4172c|
|android.statistics.histogram|0x110008|0x44b|1|0x41734|
|android.statistics.sharpnessMap|0x110009|0x44c|1|0x4173c|
|android.statistics.lensShadingCorrectionMap|0x11000a|0x44d|0|0x41744|
|android.statistics.lensShadingMap|0x11000b|0x44e|2|0x4174c|
|android.statistics.predictedColorGains|0x11000c|0x44f|2|0x41754|
|android.statistics.predictedColorTransform|0x11000d|0x450|5|0x4175c|
|android.statistics.sceneFlicker|0x11000e|0x451|0|0x41764|
|android.statistics.hotPixelMap|0x11000f|0x452|1|0x4176c|
|android.statistics.lensShadingMapMode|0x110010|0x453|0|0x41774|
|android.statistics.oisDataMode|0x110011|0x454|0|0x4177c|
|android.statistics.oisTimestamps|0x110012|0x455|3|0x41784|
|android.statistics.oisXShifts|0x110013|0x456|2|0x4178c|
|android.statistics.oisYShifts|0x110014|0x457|2|0x41794|
|android.tonemap.curveBlue|0x130000|0x458|2|0x4179c|
|android.tonemap.curveGreen|0x130001|0x459|2|0x417a4|
|android.tonemap.curveRed|0x130002|0x45a|2|0x417ac|
|android.tonemap.mode|0x130003|0x45b|0|0x417b4|
|android.tonemap.gamma|0x130006|0x45c|2|0x417bc|
|android.tonemap.presetCurve|0x130007|0x45d|0|0x417c4|
|android.led.transmit|0x140000|0x45e|0|0x417cc|
|android.blackLevel.lock|0x160000|0x45f|0|0x417d4|
|android.sync.frameNumber|0x170000|0x460|3|0x417dc|
|android.reprocess.effectiveExposureFactor|0x180000|0x461|2|0x417e4|
|android.logicalMultiCamera.activePhysicalId|0x1a0002|0x462|0|0x417ec|
|android.distortionCorrection.mode|0x1b0000|0x463|0|0x417f4|

**枚举构造回放 · 71 组 / 282 对**。按原序列出两项入参（源值→目标值）；复制点不是帧到达记录。缺少同键名称的组保留原始键号。

|Camera2 键|同键名称|复制点 VA|对数|枚举入参|
|---|---|---|---:|---|
|0x0|android.colorCorrection.mode|0x160578|3|0→0、1→1、2→2|
|0x3|android.colorCorrection.aberrationMode|0x1605e8|3|0→0、1→1、2→2|
|0x10000|android.control.aeAntibandingMode|0x160674|4|0→0、1→1、2→2、3→3|
|0x10002|android.control.aeLock|0x1606dc|2|0→0、1→1|
|0x10003|android.control.aeMode|0x160794|6|0→0、1→1、2→2、3→3、4→4、5→5|
|0x10006|android.control.aePrecaptureTrigger|0x160804|3|0→0、1→1、2→2|
|0x10007|android.control.afMode|0x1608b0|6|0→0、1→1、2→2、3→3、4→4、5→5|
|0x10009|android.control.afTrigger|0x160920|3|0→0、1→1、2→2|
|0x1000a|android.control.awbLock|0x16097c|2|0→0、1→1|
|0x1000b|android.control.awbMode|0x160a74|9|0→0、1→1、2→2、3→3、4→4、5→5、6→6、7→7、8→8|
|0x1000d|android.control.captureIntent|0x160b48|8|0→0、1→1、2→2、3→3、4→4、5→5、6→6、7→7|
|0x1000e|android.control.effectMode|0x160c28|9|0→0、1→1、2→2、3→3、4→4、5→5、6→6、7→7、8→8|
|0x1000f|android.control.mode|0x160cac|4|0→0、1→1、2→2、3→3|
|0x10010|android.control.sceneMode|0x160e8c|22|0→0、1→1、2→2、3→3、4→4、5→5、6→6、7→7、8→8、9→9、10→10、11→11、12→12、13→13、14→14、15→15、16→16、17→17、18→18、19→19、100→20、127→21|
|0x10011|android.control.videoStabilizationMode|0x160ee8|2|0→0、1→1|
|0x1001f|android.control.aeState|0x160f94|6|0→0、1→1、2→2、3→3、4→4、5→5|
|0x10020|android.control.afState|0x161064|7|0→0、1→1、2→2、3→3、4→4、5→5、6→6|
|0x10022|android.control.awbState|0x1610e4|4|0→0、1→1、2→2、3→3|
|0x10024|—|0x161140|2|0→0、1→1|
|0x10025|—|0x16119c|2|0→0、1→1|
|0x10029|android.control.enableZsl|0x1611f8|2|0→0、1→1|
|0x1002a|android.control.afSceneChange|0x161258|2|0→0、1→1|
|0x20000|android.demosaic.mode|0x1612b4|2|0→0、1→1|
|0x30000|android.edge.mode|0x161334|4|0→0、1→1、2→2、3→3|
|0x40002|android.flash.mode|0x1613a4|3|0→0、1→1、2→2|
|0x40005|android.flash.state|0x16144c|5|0→0、1→1、2→2、3→3、4→4|
|0x50000|—|0x1614a8|2|0→0、1→1|
|0x60000|android.hotPixel.mode|0x161518|3|0→0、1→1、2→2|
|0x80004|android.lens.opticalStabilizationMode|0x161578|2|0→0、1→1|
|0x80005|—|0x1615e8|3|0→0、1→1、2→2|
|0x80009|android.lens.state|0x161644|2|0→0、1→1|
|0x8000c|—|0x1616a0|2|0→0、1→1|
|0x90007|—|0x161714|3|0→0、1→1、2→2|
|0xa0000|android.noiseReduction.mode|0x1617a8|5|0→0、1→1、2→2、3→3、4→4|
|0xb0004|android.quirks.partialResult|0x161808|2|0→0、1→1|
|0xc0003|android.request.metadataMode|0x161868|2|0→0、1→1|
|0xc0005|android.request.type|0x1618c4|2|0→0、1→1|
|0xc000c|—|0x161a0c|14|0→0、1→1、2→2、3→3、4→4、5→5、6→6、7→7、8→8、9→9、10→10、11→11、12→12、13→13|
|0xd0001|—|0x161b0c|10|32→0、36→1、842094169→2、17→3、34→4、35→5、33→6、37→7、38→8、538982489→9|
|0xd000a|—|0x161b68|2|0→0、1→1|
|0xd000d|—|0x161bc4|2|0→0、1→1|
|0xd000e|—|0x161cb4|9|0→0、1→1、2→2、3→3、4→4、5→5、6→6、7→7、24→8|
|0xe0003|—|0x161e68|19|1→0、2→1、3→2、4→3、9→4、10→5、11→6、12→7、13→8、14→9、15→10、17→11、18→12、19→13、20→14、21→15、22→16、23→17、24→18|
|0xe0018|android.sensor.testPatternMode|0x161f18|6|0→0、1→1、2→2、3→3、4→4、256→6|
|0xf0002|—|0x161fd8|7|0→0、1→1、2→2、3→3、4→4、5→5、6→6|
|0xf0008|—|0x162028|2|0→0、1→1|
|0xf0009|—|0x162078|2|0→0、1→1|
|0x100000|android.shading.mode|0x1620dc|3|0→0、1→1、2→2|
|0x110000|android.statistics.faceDetectMode|0x162140|3|0→0、1→1、2→2|
|0x110001|android.statistics.histogramMode|0x162194|2|0→0、1→1|
|0x110002|android.statistics.sharpnessMapMode|0x1621e4|2|0→0、1→1|
|0x110003|android.statistics.hotPixelMapMode|0x162234|2|0→0、1→1|
|0x11000e|android.statistics.sceneFlicker|0x162298|3|0→0、1→1、2→2|
|0x110010|android.statistics.lensShadingMapMode|0x1622e4|2|0→0、1→1|
|0x110011|android.statistics.oisDataMode|0x162330|2|0→0、1→1|
|0x130003|android.tonemap.mode|0x1623b8|5|0→0、1→1、2→2、3→3、4→4|
|0x130007|android.tonemap.presetCurve|0x162404|2|0→0、1→1|
|0x140000|android.led.transmit|0x162450|2|0→0、1→1|
|0x140001|—|0x16248c|1|0→0|
|0x150000|—|0x162510|5|0→0、1→1、2→2、3→3、4→4|
|0x150002|—|0x162548|1|0→0|
|0x160000|android.blackLevel.lock|0x162594|2|0→0、1→1|
|0x170000|android.sync.frameNumber|0x1625e4|2|-1→0、-2→1|
|0x170001|—|0x162638|2|0→0、-1→1|
|0x190001|—|0x162684|2|0→0、1→1|
|0x190004|—|0x1626d4|2|0→0、1→1|
|0x190006|—|0x162720|2|0→0、1→1|
|0x1a0001|—|0x162770|2|0→0、1→1|
|0x1b0000|android.distortionCorrection.mode|0x1627d0|3|0→0、1→1、2→2|
|0x1c0000|—|0x16281c|2|0→0、1→1|
|0x1d0000|—|0x162868|2|0→0、1→1|

## 11. 谁把应用请求变成传感器模式

### 11.1 AP 侧：会话和无缝切换都能发起选模

`daemon` LoadSettingsInfo@0xd44c40 与 ConvertResolutionInfo2CisInfo@0xca73ec 处理的不是单张照片尺寸表。转换子调用覆盖 basic@0xca7404、AEC@0xca7460、约束@0xca746c、裁剪@0xca7478、PDAF@0xca7498、SensorResData@0xca74a4、HDR@0xca74b0、增益@0xca74e0。驱动数据和请求条件在后续匹配。

- **建立用例。** StreamController::UseCaseConfig@0x91a61c 在 0x91a760 建消息、0x91a7ac 调 GetMsgParam@0x91b040；0x91b5ac 取 `x2=x20+0x800`、0x91b5b0 取 `x3=sp+0xac`，0x91b5b8 调 DeviceSensorModeSelect@0xd734d8，0xd73598 再调 SensorModeSelector::SensorModeSelect@0xcad4c8。签名中有 SettingSelectInfo 常引用和 unsigned 输出引用，0x91b6ac–0x91b6b4 有向 `[x9+0xf4]` 回填的路径。
- **流中切换。** UpdateSensorStatusAction::Exec@0x1392e38 在 0x13940b8 也调用这一选择器。SeamlessControl::SendSensorStatusCmd@0x1710854 的 0x1712c68、0x1713750、0x171387c、0x1713a34 是四个调用点；同一函数还在 0x1710f18 取 200M HEX buffer，在 0x171233c/0x17123a0 取 HEX/Quad buffer，0x171242c 查 200M 打包状态。说明高分辨率资源与选模共处该控制过程，不证明每次选择必到 M11。
- **不是简单就近匹配。** 0xcaeb1c–0xcaeb24 先把参数 2 转为 0 传给 InitNessConditionList@0xcac7cc，0xcaec94–0xcaec98 另有传 2 的路径。参数 1 可见 ToF 谓词（0xcacc08）；2 的构造顺序是 fps、CFA、曝光、比例、尺寸、PD、vblank（0xcaccb8–0xcacd78）；常规序列为比例、尺寸、CFA、曝光、fps、PD（0xcac918–0xcac9b8）。这些是内部选择场景，不是 JS 枚举。
- 0xcaeb94、0xcaec40、0xcaed00、0xcaee70 调 SensorSettingModeSelect@0xcac474。0xcac4f0 读 16 字节成员函数项，0xcac508 `blr x8`，0xcac50c 失败跳 0xcac588，完整通过时 0xcac530 将计数写到候选 +0x58。顺序不等同于权重，尚未用某帧输入还原所有候选的最终排序。

下表偏移是从 x0 条件对象和 x1 候选起算的**十进制字节**，不是 JSON 顺序或 CMOS 地址。

|谓词 / daemon VA|条件 / 候选偏移|通过条件|
|---|---|---|
|比例 0xcac398|40 / 64|请求为 0 或相等|
|CFA 0xcac3b0|56 / 80|相等|
|曝光类型 0xcac3c4|44 / 68|两侧分别将 4 归一为 0 后相等，并非 0 匹配所有类型|
|fps 0xcac3f8|24 / 48|请求为 0，或候选无符号值大于 `(请求−2) mod 2³²`|
|PD 0xcac414|48 / 72|相等|
|尺寸 0xcac428|8、12 / 32、36|宽和高均相等|
|vblank 0xcac440|52 / 76|请求为 0 或相等|
|ToF 0xcac458|28 / 52|相等|

**实跑反例。** 对原样 AArch64 叶函数做 RAM 内仿真：曝光 121、fps 136、尺寸 6，共 263 例。请求 30、候选 29 返回 1，28 返回 0；请求 1 时无符号减法会回绕。16384×12288 对 4096×3072 返回 0。这里的请求是**已经生成的选模结构**，不是把最终 JPEG 宽高直接当作传感器输入。逐例见 `elf.daemon.predicate_tests`。

### 11.2 三种传感器的命中条件和反例

1. `S/C135XSL/settings.json` 有 29 条 resolutionInfo，含非图像项，**不是连续 M00 到 M35**。同名 M01 在 idx2–5 有不同角色。M03/idx7（3386）4096×3072@30、M16/idx25（14223）4096×2304@30、M17A/idx26（14880）4096×2304@60，都是 AP_SENSOR_TCG_2EXP、VC0/1 各 RAW14、BINNING_TCG、固件 kind 9。后两者的角色名 HIGH_RES_TCG 不代表 200MP。即使两项尺寸相同，fps 谓词仍可排除 30 档；反过来请求 30 不会仅凭该谓词淘汰 60 档。
2. `S/C135LPG/settings.json` 的 M02/idx6（2570）、M16/idx24（12934）同为双 VC RAW14，分别为 4096×3072、4096×2304 标称 30。XSL 3554/14391/15048 与 LPG 2739/13103 的 `HcgLcgCombine_Loficbypass` 是设置描述，不能当作一个已定位的 ARM 函数或某个寄存器位的定义。
3. `S/C107MSJ/settings.json:7340,7402` 的 M11/idx13 是 16384×12288、7 fps、HEX、单 VC RAW10、kind 12；11238/11349 的 M22/idx29 是 4096×2304、30 fps、HEX_DAG、单 VC RAW12、kind 13，角色 QUAD_DCG。对应 `MSJ Hal:55–58,508–532`。若条件确实要求前一种尺寸和 CFA，后者不能通过两项比较；没有得到把某个变焦倍数或 ISO 固定映成 M11/M22 的规则。**同名 M11 在 XSL/LPG 反而是 4096×2304@60**，数据库必须用传感器、索引和构建联合定位。
4. `X/C135XSL/HighSpeedCap.xml:3–23` 与 `X/C107MSJ/HighSpeedCap.xml:3–23` 记录 1080p 的 30–120、30–240、固定 120/240 等组合。第 15 节 三表中没有宽≥3840、高≥2160 且标称≥120 的图像项。P 的 960 不能当成同尺寸物理读出率；也不能仅凭缺表断言整机所有路径绝对无法输出 4K120。

**长焦还存在独立的 HEX 策略层。** `C/seamless/SeamlessConfig.xml:271–288` 中普通拍照 BackTele 的 Hex 开启，ZoomLow/ZoomHight=20/100、ZoomLowLensBoost=5.0、LvLow/LvHight=60/70、IsoLow/IsoHight=800/1000、进入/退出各 5 帧。录像 588–615 中 Hex 仍开启，LensBoost=4.0，LV=80/90；同场景 617–642 的 BackTele/HexDcg **Enable=0**，虽仍列出 2800/3200 和 HDR ratio 2.0/4.0。专业视频 796–805 又有 IsSameAsNormalVideo=1。保留原字段和量纲，不把 20 直接写成 20 倍变焦。

`C/seamless/HexConditions.xml:3–12` 给场景 0/BackTele 排列逃逸、EDOF、频闪与阈值。对应 `ips` HexProcessor 的 0x1704b08、0x1704ce0、0x1704d84、0x1705090；后者在 0x17050b4 取 zoom，0x1705140 初始化阈值，0x170515c、0x1705168、0x1705174 分别查进入、退出与阶段帧数。HexDcgProcessor@0x16f7d58 的 0x16f7e90/0x16f7ea0 也分开检查，0x16f8f5c 取 HCG ISO 与曝光。**`HexDcgConditions.xml:3–14` 自己写的是场景 28/BackMain，并非 BackTele**；未将两个文件按同名字面合并，也没把 HexDcg 当作 M22 的唯一入口。

### 11.3 HISP 边界：哪些确实走到写入口

**AP 提供数据。** `daemon` AcquireCameraById@0xd5b6a4 在 0xd5bd78 调 SendReqAcquireCameraMsg@0xd5aba0。0xd5ac54 放 OTP 缓冲，0xd5adac 放 settings，0xd5adc4 放校验和，0xd5ae9c 放名字，0xd5b2a0 放工作模式。HISPMessager::Send@0x67855c 在 0x678634 处理间接请求，0x6790d0 调 HISPDriver::SendHispMsg@0xc9d928，0xc9db1c/0xc9dbf0 有 ioctl，0x6796d4 有 WaitAck。不是一次实测成功的硬件 ACK。

**固件重新选表。** `isp` MsgHandleUsecaseConfig@0xe79ab0 在 0xe79ac8/0xe79ad8 有检查，0xe79b24 尾跳 CameraCmdDoUsecaseConfig@0xea8af0。0xea929c、0xea92dc、0xea9354、0xea97a8、0xeaa79c 依次可定位 FullSizeHex、HighRes50mQuad、HighResMode、SeamlessMode、SensorCfgFps 调用，0xeaaa38 调 SelectSensorSetting@0xedc080。0xedc15c 调 SelectSetting@0xee26c0；0xee26dc 比较 9，0xee2734 取 `[x2+8]`，0xee2750/0xee27b4 为间接调用。0xedc1e8 调 FillSettingInfoFromCisBasicInfo。不能把这里的立即数 9 直接解释成上表的 TCG kind 9。

**下列为另两条有直接分支证据的固件子链**（括号是调用指令 VA）。没有将间接分发、内核传输和不同时间的控制操作伪装成一段连续栈。

```text
isp  无缝尺寸 / 模式
cis_set_seamless_size 0x83a0e0       (0x83a494) → cis_set_mode_transition 0x839df0
cis_set_mode_transition              (0x839e6c) → cis_set_seamless_option 0x839730
cis_set_seamless_option              (0x839b84) → cis_set_mode_setting 0x8394e0
cis_set_mode_setting                 (0x839610) → sensor_cci_write 0x804870

isp  帧间隔 / 曝光 / 增益
cis_set_fi_expo_gain 0x80c9a0        (0x80cce8) → cis_fill_set_aec_array_settings 0x80b9f0
cis_fill_set_aec_array_settings      (0x80ba60) → cis_fill_set_aec_multi_expo 0x80b5a0
cis_fill_set_aec_multi_expo          (0x80b8c4) → cis_fill_aec_array_multi_expo 0x8098a0
                                     (0x80b8d0) → cis_write_aec_settings 0x80af70
cis_write_aec_settings               (0x80b058) → sensor_cci_write 0x804870
```

还有 `isp` 的 c135xsl_get_custom_dcg_ratio@0x879280、c135xsl_set_va_otp_param@0x879560、c107msj_get_dcg_ratio_fix@0x871ac0、c107msj_convert_multi_gain@0x871bf0、c107msj_get_dcg_ratio@0x872f10。它们证明存在模组专用处理；没有 OTP 样本就不能把标定输入填成固定的 P 值。

## 12. LOFIC、AIRAW 与多光谱分别在哪一层

### 12.1 同一个名字，四种不同证据

|层|定位|能落库的事实|
|---|---|---|
|开关和阈值|`C/seamless/SeamlessMgr.xml:35`；`ips:0x1634a88/0x1686964`|IS_NEED_LOFIC_ISO_TCG_THRESHOLD=1，有两处引用。|
|拍照策略|`C/seamless/SeamlessConfig.xml:3,232–250`|场景 0 NORMAL_CAPTURE，BackMain/Tcg，In/Out=3/10，IsoThreshold=400，LoficIsoThreshold=2200。|
|录像策略|同文件 292、527–531|场景 28 NORMAL_VIDEO，BackMain/Tcg，In/Out=4/10，ISO=400，LOFIC ISO=2700。两者不是同一条 ISO 滞回上下界。|
|固件曲线|`isp:0x8b48a0/0x8b4e50`|ProcessAitm、ProcessRefreshAitmParameters 分别在 0x8b4b88、0x8b4ecc 调 AeAitmCalcLoficAtrCurve@0x8c4280，后者在 0x8c43c8 调 determineAitmLgtmCurve。不是写 CMOS 的证据。|

`C/seamless/TcgConditions.xml:3–17,20–32,35–47` 为普通视频、普通拍照、人像分别列条件。视频多 CheckHighFps，阈值函数也不同；对应 `ips` CheckHighFps@0x170b850、CheckIspMode@0x170bcac、CheckTcgSwitchSmooth@0x1710d98。`DcgConditions.xml:22–42` 的专业视频有 Log、ISO 和最大曝光相关条件，不能把 DCG 与 TCG 当同一套判断。

`ips` 的 TcgSceneMode::GetSeamlessMode@0x1669c24 先有 IsTcgSeamlessEnable@调用点 0x1669d28、IsCurrentAppSupported@0x1669d3c；0x166a18c、0x166a1a0、0x166a1b0 分别检查阈值、选择最大比例类型和检查平滑切换。TcgSeamlessMode@0x16bec48 在 0x16bef94/0x16befa8/0x16befb8 也有后三步。仅凭 IsCurrentAppSupported 函数名不能反推出包名名单。

`ips` TcgProcessor::CheckTcgThresholdMeetInCapture@0x170bdd8 的 0x170be78/0x170be84/0x170be90/0x170be9c/0x170bea8 更新频闪、HDR 比、大太阳、ISO、LV；0x170bee0/0x170bf04 分开检查进入和退出。视频在 0x170eb5c，ISO 更新在 0x170ec24。**未证实 ISO 越过 2200 或 2700 就给某个传感器寄存器写特定位。** 选择策略、AITM 曲线、§11 的双 VC 设置和最终总线事务是四件事。

### 12.2 AIRAW 插件与帧配方

1. `daemon` IPSProxy::LoadIps@0x21e23d0 在 0x21e27dc 引用 `/vendor/lib64/libips_core.so`。`ips` AiRawPpAlgo::Process@0x17b93f0 在 0x17b98d8 调 InvokeAirawProcess@0x17d1d1c。另有 RGB2RawPlugin 对 `libRawDNGAiraw.so` 的引用 0x1517b20；不等于每个 DNG 都从 RGB 反推。
2. `ips` AiRawV3PpAlgo 构造@0x1aa3f50 的 0x1aa4424 引用 `libairaw_module_ep.so`，0x1aa4434 调 CObjModelDynLib@0x1aa4e90，0x1aa4ebc 调 dlopen，0x1aa4f2c 引用 getEntryPoint。`ep` 导出 getEntryPoint@0x733c8，0x742c0/0x74b50 指向注册文件，0x73a34/0x73a3c 为符号查找相关指令。`C/airaw/airaw_modules.reg:1,3,4` 三个 ID 对应 `libairaw_module.so`；`air` 导出 getEntryPoint@0x7eb250，0x26f0acc 引用 `C/airaw/airaw.dat`。这是插件发现证据，不把字符串引用当成已执行调用。
3. `C/airaw/device.config:1,3,7` 分别绑定 main_XSL、tele_MSJ、main_LPG。`C/airaw/dcgframeinfoconfig.xml:2–10` 的 airawTcg 配方 ZSL_CAP_MODE=1，八项 EXPO 是 `0,0,0,-1,0,-1,0,-1`，第 2/4/6/8 项有 lofic 注释；`C/airaw/nozsldcgframeinfoconfig.xml:2–7` 的另一配方是 `3,2,3,-1`。EXPO 是配置整数，未将其换算成 EV、快门时间或传感器同时曝光数。存在配方不证明三方被强制合并八帧。

### 12.3 多光谱不等于独立镜头输出

`X/C071NQK/SensorHalCap.xml:12–18,79–97` 有 1024×760、2–30 和 MSC RAW12。`daemon:0xebef24` 在 0xebf01c 调 MultiSpectralLibLoader 的 Process@0xebeb50；0x11f0ff4 在 0x11f1054 调 GetSmartMscXStyleOut。`ips:0x9325c0,0x932630` 和 `aips:0x44f110` 可定位多光谱统计相关处理。结合 §7 的 XMAGE 风格与 §10 的 MSC 标志，只能确认产品有风格界面、算法有光谱路径。没有证据把每一种风格或每一帧都绑定到 C071NQK，更不能从 HAL 声明推出可直接打开该 RAW 流。

## 13. 开发与实机验证边界

### 13.1 分区、配置与进程身份

`vendor/etc/fstab.Kirin9050:4–9,12–15` 为 system、vendor、chip_prod、sys_prod、anco_hmos 同时列出 erofs/ext4 候选，带 ro 和 hvb。直接读取镜像得到：

|镜像（相对 `unpacked/`）|长度|超级块字节偏移|读值 hex|
|---|---|---|---|
|images/base/system.img|4,135,657,472|0x400|e2e1f5e0|
|images/base/sys_prod.img|2,310,987,776|0x400|e2e1f5e0|
|images/base/chip_prod.img|4,480,311,296|0x400|e2e1f5e0|
|images/base/vendor.img|948,711,424|0x400|e2e1f5e0|
|images/base/anco_hmos.img|1,255,628,800|0x400|e2e1f5e0|

五份样本都是 EROFS 魔数。fstab 是启动配置，不是当前挂载记录、dm-verity 映射、启动锁状态或完整签名验证报告。`system/system/etc/init/camera_service.cfg:17`、`chip_prod/etc/init/hdf_devhost/camera_host.cfg:15`、`chip_prod/etc/init/CameraDaemon.cfg:29` 分别声明 camera_service、camera_host、cameradaemon 安全域，不能单凭域名证明 SELinux 正在 enforcing。

实际定位到的是应用 P、芯片 H、独立模块 `chip_prod/lib64/hwcam`、厂商 daemon、IPS 和独立 ISP 固件。`chip_prod/etc/init/CameraDaemon.cfg:5` 建 `/data/vendor/camera`，`system/system/etc/init/camera_service.cfg:5` 建服务目录；没有确认这两处会优先覆盖只读 settings，也没确认热重载入口。传统 Android 的 Magisk、LSPosed 或替换 `/vendor/lib64/camera` 下 sensormodule 文件，不能直接套用为这套固件的能力结论。即便 Android 应用层行为改变，也不等同于原生 HAP 的系统身份、HDI 发布内容或 HISP 模式表发生变化。

### 13.2 哪些结论必须由设备补齐

|问题|最小观测与判据|对应静态锚点|
|---|---|---|
|原生普通、授权系统应用各见什么|同构建、同一设备各保存 `@ohos.multimedia.camera` 枚举、场景、每场景 Photo/Preview/Video/Metadata profile、组合提交与错误码；身份、授权状态分列。仅返回列表不算能交付。|§8、`kit:0x184494/0x1c2f8c`|
|ANCO 的真实拓扑和 RAW|自有 Camera2/NDK 测试应用逐 ID 记录 characteristics、物理 ID、能力、可用请求/结果键、RAW_SENSOR/高速流组合、最短帧时长；保存配置结果与实际图像尺寸。|§10、`server:0xe7658`、`an:0xff19c`|
|手动与高帧率是否生效|把请求 ID、帧号、返回的 AE/ISO/时间/帧时长/光圈与连续传感器时间戳对应；DNG 分开查 BitsPerSample、WhiteLevel、黑电平、有效区。容器位宽和编码帧率不能替代 ADC 位深与读出频率。|§8.3、§10.3、§11.2|
|哪颗模组、哪个 idx、哪种融合|在授权开发机上用 `hdc shell hilog` 可见日志配对会话、流、captureId、时间、模组探测、usecase、模式索引、算法输入与结果。记录缺失字段；用帧号或时间证明关联，不以照片像素反推 M 号。|`daemon:0xdc7598/0x91b5b8/0x1712c68`、`ips:0x17b98d8`|
|物理增益和写入|还需对应设备的 OTP P、标定值、驱动 ACK 与授权实验室 I²C/I3C 总线观测，确认实际总线类型、写入顺序和生效帧。|`daemon:0xd5ac54`、`isp:0x80b058/0x839610`|

**数据库写法：** 将 `configured`、`mapped`、`advertised`、`accepted` 和 `observed` 分开。这里有前两类静态证据，没有替任何 App 填后三类实测值。公开接口在本构建中能定位到的控制列在 §8；在已解析的两套 API 和 ANCO 标准键转换表内，未发现直接指定传感器 M 索引、改 LOFIC 阈值、写 CIS 寄存器或固定 AIRAW 帧序列的普通入口。

## 14. 证据索引和复现

|代号|相对 `unpacked/fs/` 的文件|字节|选取的函数体|
|---|---|---|---|
|napi|`system/system/lib64/module/multimedia/libcamera_napi.z.so`|58,864|3|
|base|`system/system/lib64/libcamera_napi_base.z.so`|1,719,384|16|
|kit|`system/system/lib64/platformsdk/libcamera_framework.z.so`|3,676,728|73|
|service|`system/system/lib64/libcamera_service.z.so`|3,271,432|46|
|host|`vendor/lib64/libcamera_host_service_1.0.z.so`|65,664|5|
|daemon|`vendor/lib64/libcamera_daemon.so`|38,602,912|139|
|ips|`vendor/lib64/libips_core.so`|32,183,064|81|
|main|`vendor/bin/CameraDaemon`|34,488|1|
|amain|`vendor/anco_spec/vendor/bin/CameraDaemon`|52,136|2|
|server|`anco_hmos/system/bin/cameraserver`|4,669,424|26|
|client|`anco_hmos/system/lib64/libcamera_client.so`|799,112|4|
|bridgeProxy|`anco_hmos/system/lib64/ohos.anco.system.camera.Proxy.so`|51,912|30|
|bridgeStub|`anco_hmos/system/lib64/ohos.anco.system.camera.Stub.so`|51,904|32|
|an|`vendor/anco_spec/vendor/lib64/libcamera_daemon.so`|3,008,760|49|
|ani|`system/system/lib64/module/ani/libcamera_taihe.z.so`|2,766,136|28|
|air|`chip_prod/lib64/libairaw_module.so`|42,200,552|1|
|dng|`chip_prod/lib64/libRawDNGAiraw.so`|856,088|57|
|aips|`vendor/anco_spec/vendor/lib64/libips_core.so`|18,816,960|19|
|proxy|`system/system/lib64/libcamera_proxy_1.0.z.so`|152,192|7|
|stub|`vendor/lib64/libcamera_stub_1.0.z.so`|142,200|6|
|androidMeta|`anco_hmos/system/lib64/libcamera_metadata.so`|90,616|1|
|ndk|`anco_hmos/system/lib64/libcamera2ndk.so`|356,296|8|
|util|`system/system/lib64/libcamera_utils.z.so`|702,120|0|
|ep|`chip_prod/lib64/libairaw_module_ep.so`|504,304|1|
|ex|`system/system/lib64/platformsdk/libcamera_framework_ex.z.so`|1,222,160|5|
|nex|`system/system/lib64/libcamera_napi_ex.z.so`|1,031,776|2|
|isp|`chip_prod/etc/firmware/isp_fw_es.elf`|11,812,936|32|

复核依据：同构建的 317 份输入、27 个 ELF、674 个函数摘要、81 处指令与 263 例选模测试。原始字节按分区相对路径定位；构建输入指纹见第 1 节。

- 本轮取证清单 317 个文件，292 个与 Stage 2A 输入哈希复核一致。原始镜像另取超级块，不声称全镜像哈希。`provenance` 记录前置 JSON 的 SHA-256；`manifest` 为固件相对路径、大小和 SHA-256。Stage 2A 的 DEX、能力 XML、部分配置和 ISP 模式路由保留来源，非独立重做；`isp_route.trace_key` 指向前置 JSON。重新解码 ELF、HAP、设置与选模谓词，并对照原有函数汇编。
- 27 个 ELF，674 个选取的函数体，11 组 81 个调用或尾跳位置。0 个函数体表示该文件只用于表、字符串或依赖。`config.lines` 文本记录为行号、文件字节位置、去空白行；HCB 为偏移与字符串。`-0x1` 表示搜索未命中。`elf.*.literals` 是精确字节搜索，每个词最多 20 个位置，不能据此断言语义不存在。
- 工具仅对列明的指令、配置和给定输入作静态验证。`sites_by_topic` 的顺序是阅读索引，不是一次运行事件；`selector.actual_mode_per_frame` 有意留空。

## 15. 三个重点模组逐项对照

每行取自 `S/<传感器>/settings.json` 的 settingIndex 所在行。只列带图像流的项，完整 resolutionInfo 索引（含非图像记录）在 JSON `sensors`。fps 取声明注释，不是测量值。VC 位数不等于交付给应用的位数。kind 是 Stage 2A 固件路由字段，不是 Camera2 枚举。

|传感器 / idx / 行|模式|几何 / 标称 fps|图像 VC:位|CFA / 固件 raw kind|settings 角色|
|---|---|---|---|---|---|
|C135XSL / 2 / L383|M01|4096×3072 / 30|0:10|BINNING / 0|NO_USE|
|C135XSL / 3 / L970|M01|4096×3072 / 30|0:10|BINNING / 0|STAGGERED_BINNING|
|C135XSL / 4 / L1557|M01|4096×3072 / 30|0:10|BINNING / 0|APERTURE|
|C135XSL / 5 / L2144|M01|4096×3072 / 30|0:10|BINNING / 0|SEAMLESS|
|C135XSL / 6 / L2734|M02|4096×3072 / 30|0:10 1:10|BINNING_SHDR / 5|2EXP_STAGGERED_HDR_PHOTO|
|C135XSL / 7 / L3386|M03|4096×3072 / 30|0:14 1:14|BINNING_TCG / 9|TCG_PHOTO|
|C135XSL / 8 / L4040|M04|4096×3072 / 30|0:10|QUAD / 1|QUAD_CROP|
|C135XSL / 9 / L4628|M05|4096×3072 / 30|0:14|QUAD_DCG_1f / 8|QUAD_DCG|
|C135XSL / 10 / L5267|M06|8192×6144 / 30|0:10|QUAD / 1|OUTPUT_QUADRAW|
|C135XSL / 11 / L5815|M06|8192×6144 / 30|0:10|QUAD / 1|SEAMLESS|
|C135XSL / 12 / L6363|M06A|8192×6144 / 30|0:10|REMOSAIC / 0|SEAMLESS|
|C135XSL / 13 / L6911|M08|4096×2304 / 30|0:10|BINNING / 0|HIGH_RES|
|C135XSL / 14 / L7498|M08|4096×2304 / 30|0:10|BINNING / 0|STAGGERED_BINNING|
|C135XSL / 15 / L8085|M08|4096×2304 / 30|0:10|BINNING / 0|SEAMLESS|
|C135XSL / 16 / L8672|M08|4096×2304 / 30|0:10|BINNING / 0|APERTURE|
|C135XSL / 17 / L9259|M09|4096×2304 / 30|0:10|QUAD / 1|QUAD_CROP|
|C135XSL / 18 / L9846|M10|4096×2304 / 60|0:10|BINNING / 0|HIGH_RES_60|
|C135XSL / 19 / L10433|M11|4096×2304 / 60|0:10|QUAD / 1|QUAD_CROP_60|
|C135XSL / 20 / L11021|M12|4096×2304 / 30|0:14|QUAD_DCG_1f / 8|QUAD_DCG|
|C135XSL / 21 / L11661|M13|4096×2304 / 30|0:14|BINNING_DCG_1f / 8|HIGH_RES_DCG_SENSOR_MERGE|
|C135XSL / 22 / L12301|M13A|4096×2304 / 30|0:14|BINNING_DCG_1f / 8|HIGH_RES_DCG_SENSOR_MERGE|
|C135XSL / 23 / L12941|M14|4096×2304 / 60|0:14|BINNING_DCG_1f / 8|DCG_SENSOR_MERGE_60|
|C135XSL / 24 / L13581|M14A|4096×2304 / 60|0:14|BINNING_DCG_1f / 8|DCG_SENSOR_MERGE_60|
|C135XSL / 25 / L14223|M16|4096×2304 / 30|0:14 1:14|BINNING_TCG / 9|HIGH_RES_TCG|
|C135XSL / 26 / L14880|M17A|4096×2304 / 60|0:14 1:14|BINNING_TCG / 9|HIGH_RES_TCG|
|C135XSL / 27 / L15534|M18|1920×1080 / 120|0:10|BINNING_2X2 / 0|1080P_120|
|C135XSL / 28 / L16121|M19|1920×1080 / 240|0:10|BINNING_2X2 / 0|1080P_240|
|C135LPG / 2 / L319|M01|4096×3072 / 30|0:10|BINNING / 0|NO_USE|
|C135LPG / 3 / L881|M01|4096×3072 / 30|0:10|BINNING / 0|STAGGERED_BINNING|
|C135LPG / 4 / L1443|M01|4096×3072 / 30|0:10|BINNING / 0|APERTURE|
|C135LPG / 5 / L2005|M01|4096×3072 / 30|0:10|BINNING / 0|SEAMLESS|
|C135LPG / 6 / L2570|M02|4096×3072 / 30|0:14 1:14|BINNING_TCG / 9|TCG_PHOTO|
|C135LPG / 7 / L3204|M03B|4096×3072 / 30|0:10 1:10|BINNING_SHDR / 5|2EXP_STAGGERED_HDR_PHOTO|
|C135LPG / 8 / L3828|M04|4096×3072 / 30|0:10|QUAD / 1|QUAD_CROP|
|C135LPG / 9 / L4391|M05|4096×3072 / 30|0:14|QUAD_DCG_1f / 8|QUAD_DCG|
|C135LPG / 10 / L4964|M06|8192×6144 / 23|0:10|QUAD / 1|OUTPUT_QUADRAW|
|C135LPG / 11 / L5487|M06|8192×6144 / 23|0:10|QUAD / 1|SEAMLESS|
|C135LPG / 12 / L6010|M06A|8192×6144 / 23|0:10|REMOSAIC / 0|SEAMLESS|
|C135LPG / 13 / L6533|M08|4096×2304 / 30|0:10|BINNING / 0|HIGH_RES|
|C135LPG / 14 / L7095|M08|4096×2304 / 30|0:10|BINNING / 0|STAGGERED_BINNING|
|C135LPG / 15 / L7657|M08|4096×2304 / 30|0:10|BINNING / 0|SEAMLESS|
|C135LPG / 16 / L8219|M08|4096×2304 / 30|0:10|BINNING / 0|APERTURE|
|C135LPG / 17 / L8781|M09|4096×2304 / 30|0:10|QUAD / 1|QUAD_CROP|
|C135LPG / 18 / L9343|M10|4096×2304 / 60|0:10|BINNING / 0|HIGH_RES_60|
|C135LPG / 19 / L9905|M11|4096×2304 / 60|0:10|QUAD / 1|QUAD_CROP_60|
|C135LPG / 20 / L10468|M12|4096×2304 / 30|0:14|QUAD_DCG_1f / 8|QUAD_DCG|
|C135LPG / 21 / L11084|M13|4096×2304 / 30|0:14|BINNING_DCG_1f / 8|HIGH_RES_DCG_SENSOR_MERGE|
|C135LPG / 22 / L11700|M13A|4096×2304 / 30|0:14|BINNING_DCG_1f / 8|HIGH_RES_DCG_SENSOR_MERGE|
|C135LPG / 23 / L12316|M14|4096×2304 / 60|0:14|BINNING_DCG_1f / 8|DCG_SENSOR_MERGE_60|
|C135LPG / 24 / L12934|M16|4096×2304 / 30|0:14 1:14|BINNING_TCG / 9|HIGH_RES_TCG|
|C135LPG / 25 / L13564|M18|1920×1080 / 120|0:10|BINNING_2X2 / 0|1080P_120|
|C135LPG / 26 / L14126|M19|1920×1080 / 240|0:10|BINNING_2X2 / 0|1080P_240|
|C107MSJ / 2 / L4970|M01|4096×3072 / 30|0:10|BINNING / 0|NO_USE|
|C107MSJ / 3 / L5194|M01|4096×3072 / 30|0:10|BINNING / 0|SEAMLESS|
|C107MSJ / 4 / L5418|M01|4096×3072 / 30|0:10|BINNING / 0|STAGGERED_BINNING|
|C107MSJ / 5 / L5642|M01|4096×3072 / 30|0:10|BINNING / 0|APERTURE|
|C107MSJ / 6 / L5868|M02|4096×3072 / 30|0:10 1:10|BINNING_SHDR / 5|2EXP_STAGGERED_HDR_PHOTO|
|C107MSJ / 7 / L6152|M06|5120×3840 / 30|0:10|QUAD / 1|QUAD_CROP|
|C107MSJ / 8 / L6376|M07|8192×6144 / 25|0:10|QUAD / 1|OUTPUT_QUADRAW|
|C107MSJ / 9 / L6561|M07|8192×6144 / 25|0:10|QUAD / 1|SEAMLESS|
|C107MSJ / 10 / L6746|M08|8192×6144 / 15|0:10|REMOSAIC / 0|QUADRAW_TO_BAYER|
|C107MSJ / 11 / L6931|M09|4096×3072 / 30|0:10|HEX / 12|HEX|
|C107MSJ / 12 / L7155|M10|9216×6912 / 12|0:10|HEX / 12|HEX|
|C107MSJ / 13 / L7340|M11|16384×12288 / 7|0:10|HEX / 12|HEX|
|C107MSJ / 14 / L7525|M12|4096×2304 / 30|0:10|BINNING / 0|HIGH_RES|
|C107MSJ / 15 / L7749|M12|4096×2304 / 30|0:10|BINNING / 0|STAGGERED_BINNING|
|C107MSJ / 16 / L7973|M12|4096×2304 / 30|0:10|BINNING / 0|SEAMLESS|
|C107MSJ / 17 / L8197|M12|4096×2304 / 30|0:10|BINNING / 0|APERTURE|
|C107MSJ / 18 / L8422|M13|4096×2304 / 30|0:12|BINNING_DCG_1f / 8|HIGH_RES_DCG_SENSOR_MERGE|
|C107MSJ / 19 / L8710|M13A|4096×2304 / 30|0:12|BINNING_DCG_1f / 8|HIGH_RES_DCG_SENSOR_MERGE|
|C107MSJ / 20 / L9007|M14|4096×2304 / 60|0:10|BINNING / 0|HIGH_RES_60|
|C107MSJ / 21 / L9232|M15|4096×2304 / 60|0:12|BINNING_DCG_1f / 8|DCG_SENSOR_MERGE_60|
|C107MSJ / 22 / L9520|M15A|4096×2304 / 60|0:12|BINNING_DCG_1f / 8|DCG_SENSOR_MERGE_60|
|C107MSJ / 23 / L9817|M16|2048×1152 / 60|0:10|BINNING / 0|SEAMLESS|
|C107MSJ / 24 / L10042|M17|2048×1152 / 60|0:12|BINNING_DCG_1f / 8|DCG_SENSOR_MERGE_60|
|C107MSJ / 25 / L10329|M18|4096×2304 / 30|0:10|QUAD / 1|QUAD_CROP|
|C107MSJ / 26 / L10554|M19|4096×2304 / 30|0:12|QUAD_DCG_1f / 8|QUAD_DCG|
|C107MSJ / 27 / L10789|M20|4096×2304 / 60|0:10|QUAD / 1|QUAD_CROP_60|
|C107MSJ / 28 / L11013|M21|4096×2304 / 30|0:10|HEX / 12|HEX|
|C107MSJ / 29 / L11238|M22|4096×2304 / 30|0:12|HEX_DAG / 13|QUAD_DCG|
|C107MSJ / 30 / L11472|M23|1920×1080 / 120|0:10|BINNING_4X4 / 0|1080P_120|
|C107MSJ / 31 / L11696|M24|1920×1080 / 240|0:10|BINNING_4X4 / 0|1080P_240|
|C107MSJ / 32 / L11920|M25|4096×2304 / 60|0:10|HEX / 12|HEX|

## 16. 全部模式与配置行

全系 1× 基准待真机 OTP P 与总线实测。两域分列。第一格依次为原名、settingIndex、能力标签和模式缩写。ToF 多组会重置 settingIndex，额外用 # 标注原数组序号。T 和 N 各列行频和按高度算出的毫秒数。`L₀` 是初始 lane；`*` 为共享尺寸推断，`†` 为同 DT 推定位深。`@` 后为描述表地址（十六进制），按原有顺序分别列出约束与通用函数的端点码；专用回调和单次样本见第 5 节。`K` 是 ISP kind，`E` 是模式枚举。`—` 为未知或不适用。

### 16.1 regular-C135XSL · 29 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C135XSL/settings.json` · 48602 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|1271<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>NORMAL<br>NO_USE|4096×3072<br>4:3|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>8.9295 ms<br>N 343680/s<br>8.9385 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 0|
|M01<br>idx3<br>NORMAL<br>STAGGERED BINNING|4096×3072<br>4:3|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>8.9295 ms<br>N 343680/s<br>8.9385 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 44|
|M01<br>idx4<br>NORMAL<br>APERTURE|4096×3072<br>4:3|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>8.9295 ms<br>N 343680/s<br>8.9385 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 15|
|M01<br>idx5<br>NORMAL<br>SEAMLESS|4096×3072<br>4:3|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>8.9295 ms<br>N 343680/s<br>8.9385 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 12|
|M02<br>idx6<br>SHDR<br>2EXP STAGGERED HDR PHOTO|4096×3072<br>4:3|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>8.9295 ms<br>N 343680/s<br>8.9385 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|VC1 · 0x2b<br>10b<br>4096×3072*|VC2 · 0x2b<br>10b<br>4096×768<br>VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>@3E12<br>1–128×<br>0x80–0x4000<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–128×<br>HAL 50–409600|1753<br>K 5<br>E 43|
|M03<br>idx7<br>TCG_2EXP<br>Loficbypass<br>TCG PHOTO|4096×3072<br>4:3|30|7456<br>9600|3.467262 µs<br>T 288412.0/s<br>10.6514 ms<br>N 288000/s<br>10.6667 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×3072|VC1 · 0x2d<br>14b<br>4096×3072*|VC2 · 0x2d<br>14b<br>4096×768<br>VC3 · 0x2d<br>14b<br>2048×384|—|@3E08<br>@3E82<br>@3E12<br>1–96×<br>0x80–0x3000<br>1–9.6×<br>0x80–0x4cc<br>1.4–8×<br>0xb3–0x400|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–96× / 1–9.6× / 1.4–8×<br>HAL 50–409600|1753<br>K 9<br>E 58|
|M04<br>idx8<br>QUADRA<br>QUAD CROP|4096×3072<br>4:3|30|11232<br>6376|5.223214 µs<br>T 191453.0/s<br>16.0457 ms<br>N 191280/s<br>16.0602 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>2048×768|—|@3E08<br>1–16×<br>0x80–0x800|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–16×<br>HAL 50–409600|1753<br>K 1<br>E 42|
|M05<br>idx9<br>DCG<br>QUAD DCG|4096×3072<br>4:3|30|8480<br>8448|3.943452 µs<br>T 253584.9/s<br>12.1143 ms<br>N 253440/s<br>12.1212 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×3072|—|VC2 · 0x2d<br>14b<br>2048×768<br>VC3 · 0x2d<br>14b<br>2048×768|—|@3E08<br>@3E82<br>1–52×<br>0x80–0x1a00<br>1–10.4×<br>0x80–0x533|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–52× / 1–10.4×<br>HAL 50–409600|1753<br>K 8<br>E 57|
|M06<br>idx10<br>QUADRA<br>50MP<br>OUTPUT QUADRAW|8192×6144<br>4:3|30|11232<br>6376|5.223214 µs<br>T 191453.0/s<br>32.0914 ms<br>N 191280/s<br>32.1205 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@3E08<br>1–16×<br>0x80–0x800|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–16×<br>HAL 50–409600|1753<br>K 1<br>E 20|
|M06<br>idx11<br>QUADRA<br>50MP<br>SEAMLESS|8192×6144<br>4:3|30|11232<br>6376|5.223214 µs<br>T 191453.0/s<br>32.0914 ms<br>N 191280/s<br>32.1205 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@3E08<br>1–16×<br>0x80–0x800|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–16×<br>HAL 50–409600|1753<br>K 1<br>E 12|
|M06A<br>idx12<br>NORMAL<br>50MP<br>SEAMLESS|8192×6144<br>4:3|30|11232<br>6376|5.223214 µs<br>T 191453.0/s<br>32.0914 ms<br>N 191280/s<br>32.1205 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@3E08<br>1–16×<br>0x80–0x800|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–16×<br>HAL 50–409600|1753<br>K 0<br>E 12|
|M08<br>idx13<br>NORMAL<br>HIGH RES|4096×2304<br>16:9|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>6.6971 ms<br>N 343680/s<br>6.7039 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 11|
|M08<br>idx14<br>NORMAL<br>STAGGERED BINNING|4096×2304<br>16:9|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>6.6971 ms<br>N 343680/s<br>6.7039 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 44|
|M08<br>idx15<br>NORMAL<br>SEAMLESS|4096×2304<br>16:9|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>6.6971 ms<br>N 343680/s<br>6.7039 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 12|
|M08<br>idx16<br>NORMAL<br>APERTURE|4096×2304<br>16:9|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>6.6971 ms<br>N 343680/s<br>6.7039 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 15|
|M09<br>idx17<br>QUADRA<br>QUAD CROP|4096×2304<br>16:9|30|11232<br>6376|5.223214 µs<br>T 191453.0/s<br>12.0343 ms<br>N 191280/s<br>12.0452 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>2048×576|—|@3E08<br>1–16×<br>0x80–0x800|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–16×<br>HAL 50–409600|1753<br>K 1<br>E 42|
|M10<br>idx18<br>NORMAL<br>HIGH RES 60|4096×2304<br>16:9|60|9376<br>5728|2.906746 µs<br>T 344027.3/s<br>6.6971 ms<br>N 343680/s<br>6.7039 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 25|
|M11<br>idx19<br>QUADRA<br>QUAD CROP 60|4096×2304<br>16:9|60|11232<br>3184|5.223214 µs<br>T 191453.0/s<br>12.0343 ms<br>N 191040/s<br>12.0603 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>2048×576|—|@3E08<br>1–16×<br>0x80–0x800|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–16×<br>HAL 50–409600|1753<br>K 1<br>E 59|
|M12<br>idx20<br>DCG<br>QUAD DCG|4096×2304<br>16:9|30|8480<br>8448|3.943452 µs<br>T 253584.9/s<br>9.0857 ms<br>N 253440/s<br>9.0909 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>2048×576<br>VC3 · 0x2d<br>14b<br>2048×576|—|@3E08<br>@3E82<br>1–52×<br>0x80–0x1a00<br>1–10.4×<br>0x80–0x533|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–52× / 1–10.4×<br>HAL 50–409600|1753<br>K 8<br>E 57|
|M13<br>idx21<br>DCG<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|7040<br>11632|2.864583 µs<br>T 349090.9/s<br>6.6000 ms<br>N 348960/s<br>6.6025 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>4096×576<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–128×<br>0x80–0x4000<br>1–12.8×<br>0x80–0x666|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–12.8×<br>HAL 50–409600|1753<br>K 8<br>E 53|
|M13A<br>idx22<br>DCG<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|9216<br>11656|2.857142 µs<br>T 350000.1/s<br>6.5829 ms<br>N 349680/s<br>6.5889 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>2048×288<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–128×<br>0x80–0x4000<br>1–12.8×<br>0x80–0x666|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–12.8×<br>HAL 50–409600|1753<br>K 8<br>E 53|
|M14<br>idx23<br>DCG<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|60|7040<br>5816|2.864583 µs<br>T 349090.9/s<br>6.6000 ms<br>N 348960/s<br>6.6025 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>4096×576<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–128×<br>0x80–0x4000<br>1–12.8×<br>0x80–0x666|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–12.8×<br>HAL 50–409600|1753<br>K 8<br>E 61|
|M14A<br>idx24<br>DCG<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|60|9216<br>5808|2.857142 µs<br>T 350000.1/s<br>6.5829 ms<br>N 348480/s<br>6.6116 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>2048×288<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–128×<br>0x80–0x4000<br>1–12.8×<br>0x80–0x666|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–12.8×<br>HAL 50–409600|1753<br>K 8<br>E 61|
|M16<br>idx25<br>TCG_2EXP<br>Loficbypass<br>HIGH RES TCG|4096×2304<br>16:9|30|9824<br>7284|4.573413 µs<br>T 218655.1/s<br>10.5371 ms<br>N 218520/s<br>10.5437 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|VC1 · 0x2d<br>14b<br>4096×2304*|VC2 · 0x2d<br>14b<br>4096×576<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>@3E12<br>1–128×<br>0x80–0x4000<br>1–12.8×<br>0x80–0x666<br>1.4–8×<br>0xb3–0x400|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–12.8× / 1.4–8×<br>HAL 50–409600|1753<br>K 9<br>E 54|
|M17A<br>idx26<br>TCG_2EXP<br>Loficbypass<br>HIGH RES TCG|4096×2304<br>16:9|60|4896<br>7320|2.276785 µs<br>T 439215.8/s<br>5.2457 ms<br>N 439200/s<br>5.2459 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|VC1 · 0x2d<br>14b<br>4096×2304*|VC2 · 0x2d<br>14b<br>2048×288<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>@3E12<br>1–128×<br>0x80–0x4000<br>1–12.8×<br>0x80–0x666<br>1.4–8×<br>0xb3–0x400|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–12.8× / 1.4–8×<br>HAL 50–409600|1753<br>K 9<br>E 54|
|M18<br>idx27<br>NORMAL<br>120fps<br>1080P 120|1920×1080<br>16:9|120|9280<br>2896|2.876984 µs<br>T 347586.2/s<br>3.1071 ms<br>N 347520/s<br>3.1077 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC3 · 0x2b<br>10b<br>1920×270|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 10|
|M19<br>idx28<br>NORMAL<br>240fps<br>1080P 240|1920×1080<br>16:9|240|9280<br>1448|2.876984 µs<br>T 347586.2/s<br>3.1071 ms<br>N 347520/s<br>3.1077 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC3 · 0x2b<br>10b<br>1920×270|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1753<br>K 0<br>E 22|

### 16.2 regular-C135LPG · 27 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C135LPG/settings.json` · 42339 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|1014<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>NORMAL<br>NO_USE|4096×3072<br>4:3|30|11264<br>6352|5.238095 µs<br>T 190909.1/s<br>16.0914 ms<br>N 190560/s<br>16.1209 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 0|
|M01<br>idx3<br>NORMAL<br>STAGGERED BINNING|4096×3072<br>4:3|30|11264<br>6352|5.238095 µs<br>T 190909.1/s<br>16.0914 ms<br>N 190560/s<br>16.1209 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 44|
|M01<br>idx4<br>NORMAL<br>APERTURE|4096×3072<br>4:3|30|11264<br>6352|5.238095 µs<br>T 190909.1/s<br>16.0914 ms<br>N 190560/s<br>16.1209 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 15|
|M01<br>idx5<br>NORMAL<br>SEAMLESS|4096×3072<br>4:3|30|11264<br>6352|5.238095 µs<br>T 190909.1/s<br>16.0914 ms<br>N 190560/s<br>16.1209 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 12|
|M02<br>idx6<br>TCG_2EXP<br>Loficbypass<br>TCG PHOTO|4096×3072<br>4:3|30|7456<br>9600|3.467262 µs<br>T 288412.0/s<br>10.6514 ms<br>N 288000/s<br>10.6667 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×3072|VC1 · 0x2d<br>14b<br>4096×3072*|VC2 · 0x2d<br>14b<br>4096×768<br>VC3 · 0x2d<br>14b<br>2048×384|—|@3E08<br>@3E82<br>@3E12<br>1–96×<br>0x80–0x3000<br>1–9.6×<br>0x80–0x4cc<br>1.4–8×<br>0xb3–0x400|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–96× / 1–9.6× / 1.4–8×<br>HAL 50–409600|1653<br>K 9<br>E 58|
|M03B<br>idx7<br>SHDR<br>2EXP STAGGERED HDR PHOTO|4096×3072<br>4:3|30|10464<br>6840|4.866071 µs<br>T 205504.6/s<br>14.9486 ms<br>N 205200/s<br>14.9708 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|VC1 · 0x2b<br>10b<br>4096×3072*|VC2 · 0x2b<br>10b<br>4096×768<br>VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>@3E12<br>1–128×<br>0x80–0x4000<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–128×<br>HAL 50–409600|1653<br>K 5<br>E 43|
|M04<br>idx8<br>QUADRA<br>QUAD CROP|4096×3072<br>4:3|30|11008<br>4880|6.825397 µs<br>T 146511.6/s<br>20.9676 ms<br>N 146400/s<br>20.9836 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>2048×768|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1653<br>K 1<br>E 42|
|M05<br>idx9<br>DCG<br>QUAD DCG|4096×3072<br>4:3|30|10880<br>6568|5.059524 µs<br>T 197647.1/s<br>15.5429 ms<br>N 197040/s<br>15.5907 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×3072|—|VC3 · 0x2d<br>14b<br>2048×768|—|@3E08<br>@3E82<br>1–63.75×<br>0x80–0x1fe0<br>1–12.75×<br>0x80–0x660|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75× / 1–12.75×<br>HAL 50–409600|1653<br>K 8<br>E 57|
|M06<br>idx10<br>QUADRA<br>50MP<br>OUTPUT QUADRAW|8192×6144<br>4:3|23|11008<br>6352|6.825397 µs<br>T 146511.6/s<br>41.9352 ms<br>N 146096/s<br>42.0545 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1653<br>K 1<br>E 20|
|M06<br>idx11<br>QUADRA<br>50MP<br>SEAMLESS|8192×6144<br>4:3|23|11008<br>6352|6.825397 µs<br>T 146511.6/s<br>41.9352 ms<br>N 146096/s<br>42.0545 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1653<br>K 1<br>E 12|
|M06A<br>idx12<br>NORMAL<br>50MP<br>SEAMLESS|8192×6144<br>4:3|23|11008<br>6352|6.825397 µs<br>T 146511.6/s<br>41.9352 ms<br>N 146096/s<br>42.0545 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1653<br>K 0<br>E 12|
|M08<br>idx13<br>NORMAL<br>HIGH RES|4096×2304<br>16:9|30|11264<br>6352|5.238095 µs<br>T 190909.1/s<br>12.0686 ms<br>N 190560/s<br>12.0907 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 11|
|M08<br>idx14<br>NORMAL<br>STAGGERED BINNING|4096×2304<br>16:9|30|11264<br>6352|5.238095 µs<br>T 190909.1/s<br>12.0686 ms<br>N 190560/s<br>12.0907 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 44|
|M08<br>idx15<br>NORMAL<br>SEAMLESS|4096×2304<br>16:9|30|11264<br>6352|5.238095 µs<br>T 190909.1/s<br>12.0686 ms<br>N 190560/s<br>12.0907 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 12|
|M08<br>idx16<br>NORMAL<br>APERTURE|4096×2304<br>16:9|30|11264<br>6352|5.238095 µs<br>T 190909.1/s<br>12.0686 ms<br>N 190560/s<br>12.0907 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 15|
|M09<br>idx17<br>QUADRA<br>QUAD CROP|4096×2304<br>16:9|30|11008<br>4880|6.825397 µs<br>T 146511.6/s<br>15.7257 ms<br>N 146400/s<br>15.7377 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>2048×576|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1653<br>K 1<br>E 42|
|M10<br>idx18<br>NORMAL<br>HIGH RES 60|4096×2304<br>16:9|60|11264<br>3176|5.238095 µs<br>T 190909.1/s<br>12.0686 ms<br>N 190560/s<br>12.0907 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 25|
|M11<br>idx19<br>QUADRA<br>QUAD CROP 60|4096×2304<br>16:9|60|10624<br>2528|6.587302 µs<br>T 151807.2/s<br>15.1771 ms<br>N 151680/s<br>15.1899 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>2048×576|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1653<br>K 1<br>E 59|
|M12<br>idx20<br>DCG<br>QUAD DCG|4096×2304<br>16:9|30|10880<br>6568|5.059524 µs<br>T 197647.1/s<br>11.6571 ms<br>N 197040/s<br>11.6931 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>2048×576<br>VC3 · 0x2d<br>14b<br>2048×576|—|@3E08<br>@3E82<br>1–63.75×<br>0x80–0x1fe0<br>1–12.75×<br>0x80–0x660|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75× / 1–12.75×<br>HAL 50–409600|1653<br>K 8<br>E 57|
|M13<br>idx21<br>DCG<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|7936<br>9024|3.690476 µs<br>T 270967.8/s<br>8.5029 ms<br>N 270720/s<br>8.5106 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>4096×576<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–255×<br>0x80–0x7f80<br>1–25.5×<br>0x80–0xcc0|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–255× / 1–25.5×<br>HAL 50–409600|1653<br>K 8<br>E 53|
|M13A<br>idx22<br>DCG<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|9120<br>11776|2.827381 µs<br>T 353684.2/s<br>6.5143 ms<br>N 353280/s<br>6.5217 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>2048×288<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–255×<br>0x80–0x7f80<br>1–25.5×<br>0x80–0xcc0|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–255× / 1–25.5×<br>HAL 50–409600|1653<br>K 8<br>E 53|
|M14<br>idx23<br>DCG<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|60|9120<br>5888|2.827381 µs<br>T 353684.2/s<br>6.5143 ms<br>N 353280/s<br>6.5217 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>2048×288<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–255×<br>0x80–0x7f80<br>1–25.5×<br>0x80–0xcc0|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–255× / 1–25.5×<br>HAL 50–409600|1653<br>K 8<br>E 61|
|M16<br>idx24<br>TCG_2EXP<br>Loficbypass<br>HIGH RES TCG|4096×2304<br>16:9|30|14752<br>7284|4.573413 µs<br>T 218655.1/s<br>10.5371 ms<br>N 218520/s<br>10.5437 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|VC1 · 0x2d<br>14b<br>4096×2304*|VC2 · 0x2d<br>14b<br>4096×576<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>@3E12<br>1–255×<br>0x80–0x7f80<br>1–25.5×<br>0x80–0xcc0<br>1.4–8×<br>0xb3–0x400|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–255× / 1–25.5× / 1.4–8×<br>HAL 50–409600|1653<br>K 9<br>E 54|
|M18<br>idx25<br>NORMAL<br>120fps<br>1080P 120|1920×1080<br>16:9|120|12416<br>1440|5.77381 µs<br>T 173195.9/s<br>6.2357 ms<br>N 172800/s<br>6.2500 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC3 · 0x2b<br>10b<br>1920×270|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 10|
|M19<br>idx26<br>NORMAL<br>240fps<br>1080P 240|1920×1080<br>16:9|240|10368<br>1296|3.214286 µs<br>T 311111.1/s<br>3.4714 ms<br>N 311040/s<br>3.4722 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC3 · 0x2b<br>10b<br>960×134|—|@3E08<br>1–255×<br>0x80–0x7f80|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–255×<br>HAL 50–409600|1653<br>K 0<br>E 22|

### 16.3 regular-C107MSJ · 33 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C107MSJ/settings.json` · 29043 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|19619<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>NORMAL<br>NO_USE<br>H>FLL|4096×3072<br>4:3|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms<br>N 73830/s<br>41.6091 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 0|
|M01<br>idx3<br>NORMAL<br>H>FLL<br>SEAMLESS|4096×3072<br>4:3|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms<br>N 73830/s<br>41.6091 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 12|
|M01<br>idx4<br>NORMAL<br>H>FLL<br>STAGGERED BINNING|4096×3072<br>4:3|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms<br>N 73830/s<br>41.6091 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 44|
|M01<br>idx5<br>NORMAL<br>H>FLL<br>APERTURE|4096×3072<br>4:3|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms<br>N 73830/s<br>41.6091 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 15|
|M02<br>idx6<br>SHDR<br>H>FLL<br>2EXP STAGGERED HDR PHOTO|4096×3072<br>4:3|30|1625<br>2460|13.541667 µs<br>T 73846.2/s<br>41.6000 ms<br>N 73800/s<br>41.6260 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|VC1 · 0x2B<br>10b†<br>4096×3072*|VC2 · 0x2B<br>10b<br>4096×768<br>VC3 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>@3548/3549<br>1–127.5×<br>0x100–0x7f80<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5× / 1–127.5×<br>HAL 50–6400|304<br>K 5<br>E 43|
|M06<br>idx7<br>QUADRA<br>H>FLL<br>QUAD CROP|5120×3840<br>4:3|30|1475<br>2711|12.291667 µs<br>T 81355.9/s<br>47.2000 ms<br>N 81330/s<br>47.2150 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>5120×3840|—|VC2 · 0x2B<br>10b<br>5120×960|—|@3508/3509<br>1–32×<br>0x100–0x2000|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–32×<br>HAL 50–6400|304<br>K 1<br>E 42|
|M07<br>idx8<br>QUADRA<br>50MP<br>H>FLL<br>OUTPUT QUADRAW|8192×6144<br>4:3|25|1475<br>3254|12.291667 µs<br>T 81355.9/s<br>75.5200 ms<br>N 81350/s<br>75.5255 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>8192×6144|—|—|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL 50–6400|304<br>K 1<br>E 20|
|M07<br>idx9<br>QUADRA<br>50MP<br>H>FLL<br>SEAMLESS|8192×6144<br>4:3|25|1475<br>3254|12.291667 µs<br>T 81355.9/s<br>75.5200 ms<br>N 81350/s<br>75.5255 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>8192×6144|—|—|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL 50–6400|304<br>K 1<br>E 12|
|M08<br>idx10<br>NORMAL<br>50MP<br>H>FLL<br>QUADRAW TO BAYER|8192×6144<br>4:3|15|1475<br>5423|12.291667 µs<br>T 81355.9/s<br>75.5200 ms<br>N 81345/s<br>75.5301 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>8192×6144|—|—|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL 50–6400|304<br>K 0<br>E 13|
|M09<br>idx11<br>HEX|4096×3072<br>4:3|30|950<br>4210|7.916667 µs<br>T 126315.8/s<br>24.3200 ms<br>N 126300/s<br>24.3230 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>2048×768|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL 50–6400|304<br>K 12<br>E 62|
|M10<br>idx12<br>HEX<br>64MP|9216×6912<br>4:3|12|1225<br>8163|10.208333 µs<br>T 97959.2/s<br>70.5600 ms<br>N 97956/s<br>70.5623 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>9216×6912|—|—|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL 50–6400|304<br>K 12<br>E 62|
|M11<br>idx13<br>HEX<br>200MP<br>Δf>1%|16384×12288<br>4:3|7|1425<br>12955|11.875 µs<br>T 84210.5/s<br>145.9200 ms<br>N 90685/s<br>135.5020 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>16384×12288|—|—|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL 50–6400|304<br>K 12<br>E 62|
|M12<br>idx14<br>NORMAL<br>HIGH RES|4096×2304<br>16:9|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms<br>N 73830/s<br>31.2068 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 11|
|M12<br>idx15<br>NORMAL<br>STAGGERED BINNING|4096×2304<br>16:9|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms<br>N 73830/s<br>31.2068 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 44|
|M12<br>idx16<br>NORMAL<br>SEAMLESS|4096×2304<br>16:9|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms<br>N 73830/s<br>31.2068 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 12|
|M12<br>idx17<br>NORMAL<br>APERTURE|4096×2304<br>16:9|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms<br>N 73830/s<br>31.2068 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 15|
|M13<br>idx18<br>DCG<br>H>FLL<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|3000<br>1333|25 µs<br>T 40000.0/s<br>57.6000 ms<br>N 39990/s<br>57.6144 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–31.875×<br>0x100–0x1fe0<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–31.875× / 1–15.9375×<br>HAL 50–6400|304<br>K 8<br>E 53|
|M13A<br>idx19<br>DCG<br>H>FLL<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|2400<br>1666|20 µs<br>T 50000.0/s<br>46.0800 ms<br>N 49980/s<br>46.0984 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>1024×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–31.875×<br>0x100–0x1fe0<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–31.875× / 1–15.9375×<br>HAL 50–6400|304<br>K 8<br>E 53|
|M14<br>idx20<br>NORMAL<br>H>FLL<br>HIGH RES 60|4096×2304<br>16:9|60|1625<br>1230|13.541667 µs<br>T 73846.2/s<br>31.2000 ms<br>N 73800/s<br>31.2195 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 25|
|M15<br>idx21<br>DCG<br>H>FLL<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|60|3000<br>666|25 µs<br>T 40000.0/s<br>57.6000 ms<br>N 39960/s<br>57.6577 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–31.875×<br>0x100–0x1fe0<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–31.875× / 1–15.9375×<br>HAL 50–6400|304<br>K 8<br>E 61|
|M15A<br>idx22<br>DCG<br>H>FLL<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|60|2400<br>833|20 µs<br>T 50000.0/s<br>46.0800 ms<br>N 49980/s<br>46.0984 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>1024×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–31.875×<br>0x100–0x1fe0<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–31.875× / 1–15.9375×<br>HAL 50–6400|304<br>K 8<br>E 61|
|M16<br>idx23<br>NORMAL<br>SEAMLESS|2048×1152<br>16:9|60|1625<br>1230|13.541667 µs<br>T 73846.2/s<br>15.6000 ms<br>N 73800/s<br>15.6098 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>2048×1152|—|VC2 · 0x2B<br>10b<br>2048×288|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 12|
|M17<br>idx24<br>DCG<br>H>FLL<br>DCG SENSOR MERGE 60|2048×1152<br>16:9|60|3000<br>666|25 µs<br>T 40000.0/s<br>28.8000 ms<br>N 39960/s<br>28.8288 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>2048×1152|—|VC2 · 0x2B<br>10b<br>2048×288<br>VC3 · 0x2B<br>10b<br>512×288|—|@3508/3509<br>@3548/3549<br>1–31.875×<br>0x100–0x1fe0<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–31.875× / 1–15.9375×<br>HAL 50–6400|304<br>K 8<br>E 61|
|M18<br>idx25<br>QUADRA<br>QUAD CROP|4096×2304<br>16:9|30|1475<br>2711|12.291667 µs<br>T 81355.9/s<br>28.3200 ms<br>N 81330/s<br>28.3290 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL 50–6400|304<br>K 1<br>E 42|
|M19<br>idx26<br>DCG<br>H>FLL<br>QUAD DCG|4096×2304<br>16:9|30|2450<br>1632|20.416667 µs<br>T 48979.6/s<br>47.0400 ms<br>N 48960/s<br>47.0588 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>@3548/3549<br>1–16×<br>0x100–0x1000<br>1–8×<br>0x100–0x800|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–16× / 1–8×<br>HAL 50–6400|304<br>K 8<br>E 57|
|M20<br>idx27<br>QUADRA<br>H>FLL<br>QUAD CROP 60|4096×2304<br>16:9|60|1475<br>1355|12.291667 µs<br>T 81355.9/s<br>28.3200 ms<br>N 81300/s<br>28.3395 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL 50–6400|304<br>K 1<br>E 59|
|M21<br>idx28<br>HEX|4096×2304<br>16:9|30|950<br>4210|7.916667 µs<br>T 126315.8/s<br>18.2400 ms<br>N 126300/s<br>18.2423 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>2048×576|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL 50–6400|304<br>K 12<br>E 62|
|M22<br>idx29<br>HEX_DAG<br>QUAD DCG|4096×2304<br>16:9|30|1225<br>3265|10.208333 µs<br>T 97959.2/s<br>23.5200 ms<br>N 97950/s<br>23.5222 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>2048×576|—|@3508/3509<br>@3548/3549<br>1–15.9375×<br>0x100–0xff0<br>1–1×<br>0x100–0x100|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375× / 1–1×<br>HAL 50–6400|304<br>K 13<br>E 57|
|M23<br>idx30<br>NORMAL<br>120fps<br>H>FLL<br>1080P 120|1920×1080<br>16:9|120|1450<br>689|12.083333 µs<br>T 82758.6/s<br>13.0500 ms<br>N 82680/s<br>13.0624 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>1920×1080|—|VC2 · 0x2B<br>10b<br>1920×270|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 10|
|M24<br>idx31<br>NORMAL<br>240fps<br>H>FLL<br>1080P 240|1920×1080<br>16:9|240|1450<br>344|12.083333 µs<br>T 82758.6/s<br>13.0500 ms<br>N 82560/s<br>13.0814 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>1920×1080|—|VC2 · 0x2B<br>10b<br>1920×270|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|304<br>K 0<br>E 22|
|M25<br>idx32<br>HEX|4096×2304<br>16:9|60|750<br>2666|6.25 µs<br>T 160000.0/s<br>14.4000 ms<br>N 159960/s<br>14.4036 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>2048×576|—|@3508/3509<br>1–4×<br>0x100–0x400|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–4×<br>HAL 50–6400|304<br>K 12<br>E 62|

### 16.4 regular-C107MSJTP · 34 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C107MSJTP/settings.json` · 29352 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|19624<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>NORMAL<br>NO_USE<br>H>FLL|4096×3072<br>4:3|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms<br>N 73830/s<br>41.6091 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 0|
|M01<br>idx3<br>NORMAL<br>H>FLL<br>SEAMLESS|4096×3072<br>4:3|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms<br>N 73830/s<br>41.6091 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 12|
|M01<br>idx4<br>NORMAL<br>H>FLL<br>STAGGERED BINNING|4096×3072<br>4:3|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms<br>N 73830/s<br>41.6091 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 44|
|M01<br>idx5<br>NORMAL<br>H>FLL<br>APERTURE|4096×3072<br>4:3|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms<br>N 73830/s<br>41.6091 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 15|
|M02<br>idx6<br>SHDR<br>H>FLL<br>2EXP STAGGERED HDR PHOTO|4096×3072<br>4:3|30|1625<br>2460|13.541667 µs<br>T 73846.2/s<br>41.6000 ms<br>N 73800/s<br>41.6260 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|VC1 · 0x2B<br>10b†<br>4096×3072*|VC2 · 0x2B<br>10b<br>4096×768<br>VC3 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>@3548/3549<br>1–127.5×<br>0x100–0x7f80<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5× / 1–127.5×<br>HAL —|304<br>K 5<br>E 43|
|M06<br>idx7<br>QUADRA<br>H>FLL<br>QUAD CROP|5120×3840<br>4:3|30|1475<br>2711|12.291667 µs<br>T 81355.9/s<br>47.2000 ms<br>N 81330/s<br>47.2150 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>5120×3840|—|VC2 · 0x2B<br>10b<br>5120×960|—|@3508/3509<br>1–32×<br>0x100–0x2000|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–32×<br>HAL —|304<br>K 1<br>E 42|
|M07<br>idx8<br>QUADRA<br>50MP<br>H>FLL<br>OUTPUT QUADRAW|8192×6144<br>4:3|25|1475<br>3254|12.291667 µs<br>T 81355.9/s<br>75.5200 ms<br>N 81350/s<br>75.5255 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>8192×6144|—|—|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL —|304<br>K 1<br>E 20|
|M07<br>idx9<br>QUADRA<br>50MP<br>H>FLL<br>SEAMLESS|8192×6144<br>4:3|25|1475<br>3254|12.291667 µs<br>T 81355.9/s<br>75.5200 ms<br>N 81350/s<br>75.5255 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>8192×6144|—|—|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL —|304<br>K 1<br>E 12|
|M07B<br>idx10<br>QUADRA<br>H>FLL<br>QUAD CROP|6848×5136<br>4:3|30|1475<br>2711|12.291667 µs<br>T 81355.9/s<br>63.1300 ms<br>N 81330/s<br>63.1501 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>6848×5136|—|VC2 · 0x2B<br>10b<br>6848×1284|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL —|304<br>K 1<br>E 42|
|M08<br>idx11<br>NORMAL<br>50MP<br>H>FLL<br>QUADRAW TO BAYER|8192×6144<br>4:3|15|1475<br>5423|12.291667 µs<br>T 81355.9/s<br>75.5200 ms<br>N 81345/s<br>75.5301 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>8192×6144|—|—|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL —|304<br>K 0<br>E 13|
|M09<br>idx12<br>HEX|4096×3072<br>4:3|30|950<br>4210|7.916667 µs<br>T 126315.8/s<br>24.3200 ms<br>N 126300/s<br>24.3230 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>2048×768|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL —|304<br>K 12<br>E 62|
|M10<br>idx13<br>HEX<br>64MP|9216×6912<br>4:3|12|1225<br>8163|10.208333 µs<br>T 97959.2/s<br>70.5600 ms<br>N 97956/s<br>70.5623 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>9216×6912|—|—|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL —|304<br>K 12<br>E 62|
|M11<br>idx14<br>HEX<br>200MP<br>Δf>1%|16384×12288<br>4:3|7|1425<br>12955|11.875 µs<br>T 84210.5/s<br>145.9200 ms<br>N 90685/s<br>135.5020 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>16384×12288|—|—|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL —|304<br>K 12<br>E 62|
|M12<br>idx15<br>NORMAL<br>HIGH RES|4096×2304<br>16:9|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms<br>N 73830/s<br>31.2068 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 11|
|M12<br>idx16<br>NORMAL<br>STAGGERED BINNING|4096×2304<br>16:9|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms<br>N 73830/s<br>31.2068 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 44|
|M12<br>idx17<br>NORMAL<br>SEAMLESS|4096×2304<br>16:9|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms<br>N 73830/s<br>31.2068 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 12|
|M12<br>idx18<br>NORMAL<br>APERTURE|4096×2304<br>16:9|30|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms<br>N 73830/s<br>31.2068 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 15|
|M13<br>idx19<br>DCG<br>H>FLL<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|3000<br>1333|25 µs<br>T 40000.0/s<br>57.6000 ms<br>N 39990/s<br>57.6144 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–31.875×<br>0x100–0x1fe0<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–31.875× / 1–15.9375×<br>HAL —|304<br>K 8<br>E 53|
|M13A<br>idx20<br>DCG<br>H>FLL<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|2400<br>1666|20 µs<br>T 50000.0/s<br>46.0800 ms<br>N 49980/s<br>46.0984 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>1024×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–31.875×<br>0x100–0x1fe0<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–31.875× / 1–15.9375×<br>HAL —|304<br>K 8<br>E 53|
|M14<br>idx21<br>NORMAL<br>H>FLL<br>HIGH RES 60|4096×2304<br>16:9|60|1625<br>1230|13.541667 µs<br>T 73846.2/s<br>31.2000 ms<br>N 73800/s<br>31.2195 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 25|
|M15<br>idx22<br>DCG<br>H>FLL<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|60|3000<br>666|25 µs<br>T 40000.0/s<br>57.6000 ms<br>N 39960/s<br>57.6577 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–31.875×<br>0x100–0x1fe0<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–31.875× / 1–15.9375×<br>HAL —|304<br>K 8<br>E 61|
|M15A<br>idx23<br>DCG<br>H>FLL<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|60|2400<br>833|20 µs<br>T 50000.0/s<br>46.0800 ms<br>N 49980/s<br>46.0984 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>1024×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–31.875×<br>0x100–0x1fe0<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–31.875× / 1–15.9375×<br>HAL —|304<br>K 8<br>E 61|
|M16<br>idx24<br>NORMAL<br>SEAMLESS|2048×1152<br>16:9|60|1625<br>1230|13.541667 µs<br>T 73846.2/s<br>15.6000 ms<br>N 73800/s<br>15.6098 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>2048×1152|—|VC2 · 0x2B<br>10b<br>2048×288|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 12|
|M17<br>idx25<br>DCG<br>H>FLL<br>DCG SENSOR MERGE 60|2048×1152<br>16:9|60|3000<br>666|25 µs<br>T 40000.0/s<br>28.8000 ms<br>N 39960/s<br>28.8288 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>2048×1152|—|VC2 · 0x2B<br>10b<br>2048×288<br>VC3 · 0x2B<br>10b<br>512×288|—|@3508/3509<br>@3548/3549<br>1–31.875×<br>0x100–0x1fe0<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–31.875× / 1–15.9375×<br>HAL —|304<br>K 8<br>E 61|
|M18<br>idx26<br>QUADRA<br>QUAD CROP|4096×2304<br>16:9|30|1475<br>2711|12.291667 µs<br>T 81355.9/s<br>28.3200 ms<br>N 81330/s<br>28.3290 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL —|304<br>K 1<br>E 42|
|M19<br>idx27<br>DCG<br>H>FLL<br>QUAD DCG|4096×2304<br>16:9|30|2450<br>1632|20.416667 µs<br>T 48979.6/s<br>47.0400 ms<br>N 48960/s<br>47.0588 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>@3548/3549<br>1–16×<br>0x100–0x1000<br>1–8×<br>0x100–0x800|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–16× / 1–8×<br>HAL —|304<br>K 8<br>E 57|
|M20<br>idx28<br>QUADRA<br>H>FLL<br>QUAD CROP 60|4096×2304<br>16:9|60|1475<br>1355|12.291667 µs<br>T 81355.9/s<br>28.3200 ms<br>N 81300/s<br>28.3395 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL —|304<br>K 1<br>E 59|
|M21<br>idx29<br>HEX|4096×2304<br>16:9|30|950<br>4210|7.916667 µs<br>T 126315.8/s<br>18.2400 ms<br>N 126300/s<br>18.2423 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>2048×576|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL —|304<br>K 12<br>E 62|
|M22<br>idx30<br>HEX_DAG<br>QUAD DCG|4096×2304<br>16:9|30|1225<br>3265|10.208333 µs<br>T 97959.2/s<br>23.5200 ms<br>N 97950/s<br>23.5222 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>2048×576|—|@3508/3509<br>@3548/3549<br>1–15.9375×<br>0x100–0xff0<br>1–1×<br>0x100–0x100|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375× / 1–1×<br>HAL —|304<br>K 13<br>E 57|
|M23<br>idx31<br>NORMAL<br>120fps<br>H>FLL<br>1080P 120|1920×1080<br>16:9|120|1450<br>689|12.083333 µs<br>T 82758.6/s<br>13.0500 ms<br>N 82680/s<br>13.0624 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>1920×1080|—|VC2 · 0x2B<br>10b<br>1920×270|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 10|
|M24<br>idx32<br>NORMAL<br>240fps<br>H>FLL<br>1080P 240|1920×1080<br>16:9|240|1450<br>344|12.083333 µs<br>T 82758.6/s<br>13.0500 ms<br>N 82560/s<br>13.0814 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>1920×1080|—|VC2 · 0x2B<br>10b<br>1920×270|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL —|304<br>K 0<br>E 22|
|M25<br>idx33<br>HEX|4096×2304<br>16:9|60|750<br>2666|6.25 µs<br>T 160000.0/s<br>14.4000 ms<br>N 159960/s<br>14.4036 ms|3000<br>CPHY<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>2048×576|—|@3508/3509<br>1–4×<br>0x100–0x400|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–4×<br>HAL —|304<br>K 12<br>E 62|

### 16.5 regular-C019MVP · 25 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C019MVP/settings.json` · 38351 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|5070<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>NORMAL<br>NO_USE|3648×2736<br>4:3|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>11.4000 ms<br>N 239190/s<br>11.4386 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|—|VC2 · 0x2b<br>10b<br>3648×684|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 0|
|M01<br>idx3<br>NORMAL<br>SEAMLESS|3648×2736<br>4:3|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>11.4000 ms<br>N 239190/s<br>11.4386 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|—|VC2 · 0x2b<br>10b<br>3648×684|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 12|
|M01<br>idx4<br>NORMAL<br>STAGGERED BINNING|3648×2736<br>4:3|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>11.4000 ms<br>N 239190/s<br>11.4386 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|—|VC2 · 0x2b<br>10b<br>3648×684|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 44|
|M01<br>idx5<br>NORMAL<br>APERTURE|3648×2736<br>4:3|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>11.4000 ms<br>N 239190/s<br>11.4386 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|—|VC2 · 0x2b<br>10b<br>3648×684|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 15|
|M02<br>idx6<br>SHDR<br>2EXP STAGGERED HDR PHOTO|3648×2736<br>4:3|30|14336<br>7999|4.166667 µs<br>T 240000.0/s<br>11.4000 ms<br>N 239970/s<br>11.4014 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|VC1 · 0x2b<br>10b†<br>3648×2736*|VC2 · 0x2b<br>10b<br>3648×684<br>VC3 · 0x2b<br>10b<br>3648×684|—|@8271/8270<br>@8275/8274<br>@8281/8280<br>@8285/8284<br>1–64×<br>0x0–0x3f00<br>1–64×<br>0x0–0x3f00|@8273/8272<br>@8283/8282<br>1–16×<br>0x100–0x1000<br>1–16×<br>0x100–0x1000|AG 1–64× / 1–64×<br>HAL 50–3200|1447<br>K 5<br>E 43|
|M03<br>idx7<br>QUADRA<br>QUAD CROP|3648×2736<br>4:3|30|18816<br>6074|5.46875 µs<br>T 182857.1/s<br>14.9625 ms<br>N 182220/s<br>15.0148 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|—|VC2 · 0x2b<br>10b<br>1824×680|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 42|
|M04<br>idx8<br>QUADRA<br>OUTPUT QUADRAW|7296×5472<br>4:3|22|18816<br>8274|5.46875 µs<br>T 182857.1/s<br>29.9250 ms<br>N 182028/s<br>30.0613 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>7296×5472|—|—|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 20|
|M04<br>idx9<br>QUADRA<br>SEAMLESS|7296×5472<br>4:3|22|18816<br>8274|5.46875 µs<br>T 182857.1/s<br>29.9250 ms<br>N 182028/s<br>30.0613 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>7296×5472|—|—|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 12|
|M04C<br>idx10<br>QUADRA<br>OUTPUT QUADRAW|7296×5472<br>4:3|22|18816<br>8274|5.46875 µs<br>T 182857.1/s<br>29.9250 ms<br>N 182028/s<br>30.0613 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>7296×5472|—|—|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 20|
|M04C<br>idx11<br>QUADRA<br>SEAMLESS|7296×5472<br>4:3|22|18816<br>8274|5.46875 µs<br>T 182857.1/s<br>29.9250 ms<br>N 182028/s<br>30.0613 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>7296×5472|—|—|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 12|
|M05<br>idx12<br>NORMAL<br>APERTURE|2048×1536<br>4:3|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>6.4000 ms<br>N 239190/s<br>6.4217 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>2048×1536|—|VC2 · 0x2b<br>10b<br>2048×384|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 15|
|M06<br>idx13<br>NORMAL<br>HIGH RES|3968×2232<br>16:9|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>9.3000 ms<br>N 239190/s<br>9.3315 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>3968×556|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 11|
|M06<br>idx14<br>NORMAL<br>STAGGERED BINNING|3968×2232<br>16:9|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>9.3000 ms<br>N 239190/s<br>9.3315 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>3968×556|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 44|
|M06<br>idx15<br>NORMAL<br>SEAMLESS|3968×2232<br>16:9|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>9.3000 ms<br>N 239190/s<br>9.3315 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>3968×556|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 12|
|M07<br>idx16<br>NORMAL<br>HIGH RES 60|3968×2232<br>16:9|60|14336<br>3993|4.166667 µs<br>T 240000.0/s<br>9.3000 ms<br>N 239580/s<br>9.3163 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>3968×556|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 25|
|M08<br>idx17<br>QUADRA<br>QUAD CROP|3968×2232<br>16:9|30|18816<br>6074|5.46875 µs<br>T 182857.1/s<br>12.2063 ms<br>N 182220/s<br>12.2489 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>1984×552|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 42|
|M09<br>idx18<br>QUADRA<br>QUAD CROP 60|3968×2232<br>16:9|60|18816<br>3042|5.46875 µs<br>T 182857.1/s<br>12.2063 ms<br>N 182520/s<br>12.2288 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>1984×552|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 59|
|M13<br>idx19<br>NORMAL<br>APERTURE|2048×1152<br>16:9|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>4.8000 ms<br>N 239190/s<br>4.8163 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>2048×1152|—|VC2 · 0x2b<br>10b<br>2048×288|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 15|
|M14<br>idx20<br>NORMAL<br>120fps<br>1080P 120|1920×1080<br>16:9|120|15232<br>1866|4.427083 µs<br>T 225882.4/s<br>4.7812 ms<br>N 223920/s<br>4.8232 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC2 · 0x2b<br>10b<br>1920×270|—|@8271/8270<br>@8275/8274<br>1–38×<br>0x0–0x3e50|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–38×<br>HAL 50–3200|1447<br>K 0<br>E 10|
|M15<br>idx21<br>NORMAL<br>240fps<br>1080P 240|1920×1080<br>16:9|240|10528<br>1356|3.059896 µs<br>T 326808.5/s<br>3.3047 ms<br>N 325440/s<br>3.3186 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC2 · 0x2b<br>10b<br>480×270|—|@8271/8270<br>@8275/8274<br>1–38×<br>0x0–0x3e50|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–38×<br>HAL 50–3200|1447<br>K 0<br>E 22|
|M16<br>idx22<br>DCG<br>HIGH RES DCG SENSOR MERGE|3968×2232<br>16:9|30|29568<br>3865|8.59375 µs<br>T 116363.6/s<br>19.1812 ms<br>N 115950/s<br>19.2497 ms|2700<br>—<br>L₀ 3|VC0 · 0x2d<br>14b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>3968×556<br>VC3 · 0x2b<br>10b<br>496×1112|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>@8277/8276<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 8<br>E 53|
|M16C<br>idx23<br>DCG<br>HIGH RES DCG SENSOR MERGE|3968×2232<br>16:9|30|23296<br>4906|6.770833 µs<br>T 147692.3/s<br>15.1125 ms<br>N 147180/s<br>15.1651 ms|2700<br>—<br>L₀ 3|VC0 · 0x2d<br>14b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>496×1112<br>VC3 · 0x2b<br>10b<br>496×1112|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>@8277/8276<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 8<br>E 53|
|M17<br>idx24<br>DCG<br>DCG SENSOR MERGE 60|3968×2232<br>16:9|60|23296<br>2457|6.770833 µs<br>T 147692.3/s<br>15.1125 ms<br>N 147420/s<br>15.1404 ms|2700<br>—<br>L₀ 3|VC0 · 0x2d<br>14b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>496×1112<br>VC3 · 0x2b<br>10b<br>496×1112|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>@8277/8276<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 8<br>E 61|

### 16.6 regular-C131YHD · 28 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C131YHD/settings.json` · 15439 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|1601<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>NORMAL<br>NO_USE|4160×3120<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>16.2500 ms<br>N 192000/s<br>16.2500 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4160×3120|—|VC3 · 0x2b<br>10b<br>520×768|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 0|
|M01<br>idx3<br>NORMAL<br>SEAMLESS|4160×3120<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>16.2500 ms<br>N 192000/s<br>16.2500 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4160×3120|—|VC3 · 0x2b<br>10b<br>520×768|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 12|
|M01<br>idx4<br>NORMAL<br>STAGGERED BINNING|4160×3120<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>16.2500 ms<br>N 192000/s<br>16.2500 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4160×3120|—|VC3 · 0x2b<br>10b<br>520×768|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 44|
|M01<br>idx5<br>NORMAL<br>APERTURE|4160×3120<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>16.2500 ms<br>N 192000/s<br>16.2500 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4160×3120|—|VC3 · 0x2b<br>10b<br>520×768|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 15|
|M02<br>idx6<br>SHDR<br>2EXP STAGGERED HDR PHOTO|4160×3120<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>16.2500 ms<br>N 192000/s<br>16.2500 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4160×3120|VC1 · 0x2b<br>10b†<br>4160×3120*|VC3 · 0x2b<br>10b<br>520×768|—|@179D/179C<br>@179F/179E<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>@1C61/1C60<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 5<br>E 43|
|M03<br>idx7<br>NORMAL<br>HIGH RES|4576×2576<br>286:161|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>13.4167 ms<br>N 192000/s<br>13.4167 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4576×2576|—|VC3 · 0x2b<br>10b<br>576×640|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 11|
|M03<br>idx8<br>NORMAL<br>STAGGERED BINNING|4576×2576<br>286:161|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>13.4167 ms<br>N 192000/s<br>13.4167 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4576×2576|—|VC3 · 0x2b<br>10b<br>576×640|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 44|
|M03<br>idx9<br>NORMAL<br>APERTURE|4576×2576<br>286:161|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>13.4167 ms<br>N 192000/s<br>13.4167 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4576×2576|—|VC3 · 0x2b<br>10b<br>576×640|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 15|
|M04<br>idx10<br>SHDR<br>2EXP STAGGERED HDR|4576×2576<br>286:161|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>13.4167 ms<br>N 192000/s<br>13.4167 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4576×2576|VC1 · 0x2b<br>10b†<br>4576×2576*|VC3 · 0x2b<br>10b<br>576×640|—|@179D/179C<br>@179F/179E<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>@1C61/1C60<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 5<br>E 32|
|M05<br>idx11<br>NORMAL<br>HIGH RES 60|4576×2576<br>286:161|60|17920<br>3200|5.208 µs<br>T 192012.3/s<br>13.4158 ms<br>N 192000/s<br>13.4167 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4576×2576|—|VC3 · 0x2b<br>10b<br>576×640|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 25|
|M06<br>idx12<br>NORMAL<br>APERTURE|3584×2688<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>14.0000 ms<br>N 192000/s<br>14.0000 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3584×2688|—|VC3 · 0x2b<br>10b<br>448×672|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 15|
|M06<br>idx13<br>NORMAL<br>SEAMLESS|3584×2688<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>14.0000 ms<br>N 192000/s<br>14.0000 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3584×2688|—|VC3 · 0x2b<br>10b<br>448×672|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 12|
|M06<br>idx14<br>NORMAL<br>SMART TRACKING|3584×2688<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>14.0000 ms<br>N 192000/s<br>14.0000 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3584×2688|—|VC3 · 0x2b<br>10b<br>448×672|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 36|
|M06<br>idx15<br>NORMAL<br>FRONT THIRD PARTY 4 3|3584×2688<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>14.0000 ms<br>N 192000/s<br>14.0000 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3584×2688|—|VC3 · 0x2b<br>10b<br>448×672|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 47|
|M07<br>idx16<br>SHDR<br>2EXP STAGGERED HDR PHOTO|3584×2688<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>14.0000 ms<br>N 192000/s<br>14.0000 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3584×2688|VC1 · 0x2b<br>10b†<br>3584×2688*|VC3 · 0x2b<br>10b<br>448×672|—|@179D/179C<br>@179F/179E<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>@1C61/1C60<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 5<br>E 43|
|M08<br>idx17<br>NORMAL<br>HIGH RES|3968×2232<br>16:9|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>11.6250 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 11|
|M08<br>idx18<br>NORMAL<br>SMART TRACKING|3968×2232<br>16:9|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>11.6250 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 36|
|M08<br>idx19<br>NORMAL<br>FRONT THIRD PARTY 16 9|3968×2232<br>16:9|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>11.6250 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 48|
|M08<br>idx20<br>NORMAL<br>APERTURE|3968×2232<br>16:9|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>11.6250 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 15|
|M09<br>idx21<br>SHDR<br>2EXP STAGGERED HDR|3968×2232<br>16:9|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>11.6250 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|VC1 · 0x2b<br>10b†<br>3968×2232*|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>@179F/179E<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>@1C61/1C60<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 5<br>E 32|
|M10<br>idx22<br>NORMAL<br>HIGH RES 60|3968×2232<br>16:9|60|17920<br>3200|5.208 µs<br>T 192012.3/s<br>11.6243 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 25|
|M11<br>idx23<br>NORMAL<br>120fps<br>1080P 120|1920×1080<br>16:9|120|17920<br>1600|5.208333 µs<br>T 192000.0/s<br>5.6250 ms<br>N 192000/s<br>5.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC3 · 0x2b<br>10b<br>480×268|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|529<br>K 0<br>E 10|
|M12<br>idx24<br>NORMAL<br>240fps<br>1080P 240|1920×1080<br>16:9|240|9408<br>1520|2.734375 µs<br>T 365714.3/s<br>2.9531 ms<br>N 364800/s<br>2.9605 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|—|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|529<br>K 0<br>E 22|
|M13<br>idx25<br>NORMAL<br>FACE ID|2080×1560<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>8.1250 ms<br>N 192000/s<br>8.1250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>2080×1560|—|VC3 · 0x2b<br>10b<br>520×388|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|529<br>K 0<br>E 39|
|M14<br>idx26<br>NORMAL<br>BACK THIRD PARTY 16 9|2288×1288<br>286:161|30|9408<br>12184|2.734375 µs<br>T 365714.3/s<br>3.5219 ms<br>N 365520/s<br>3.5237 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>2288×1288|—|—|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|529<br>K 0<br>E 50|
|M15<br>idx27<br>NORMAL<br>2EXP STAGGERED HDR|2288×1288<br>286:161|30|9408<br>12184|2.734375 µs<br>T 365714.3/s<br>3.5219 ms<br>N 365520/s<br>3.5237 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>2288×1288|VC1 · 0x2b<br>10b†<br>2288×1288*|—|—|@179D/179C<br>1–16×<br>0x0–0x3c00<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000<br>1–16×<br>0x100–0x1000|AG 1–16× / 1–16×<br>HAL 50–3200|529<br>K 0<br>E 32|

### 16.7 regular-C071NQK · 4 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C071NQK/settings.json` · 595 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|1<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|C02<br>idx2<br>DCG<br>NO_USE|1024×760<br>128:95|10|1186<br>4035|24.708333 µs<br>T 40472.2/s<br>18.7783 ms<br>N 40350/s<br>18.8352 ms|960<br>—<br>L₀ 1<br>L 1|VC0 · 0x2c<br>12b<br>1024×760|—|—|—|@0025/0024<br>@003C/003B<br>1–15.5×<br>0x10–0xf8|@0021/0022<br>@003D/003E<br>1–15.99×<br>0x400–0x3ff5|AG 1–15.5×<br>HAL —|297<br>K 8<br>E 0|
|C05<br>idx3<br>DCG<br>NO_USE|1024×760<br>128:95|30|1186<br>1348|24.708333 µs<br>T 40472.2/s<br>18.7783 ms<br>N 40440/s<br>18.7933 ms|960<br>—<br>L₀ 1<br>L 1|VC0 · 0x2c<br>12b<br>1024×760|—|—|—|@0025/0024<br>@003C/003B<br>1–15.5×<br>0x10–0xf8|@0021/0022<br>@003D/003E<br>1–15.99×<br>0x400–0x3ff5|AG 1–15.5×<br>HAL —|297<br>K 8<br>E 0|

### 16.8 regular-C071HPG · 3 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C071HPG/settings.json` · 505 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|488<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|C05<br>idx2<br>DCG<br>NO_USE|1024×760<br>128:95|30|1112<br>3016|11.03175 µs<br>T 90647.4/s<br>8.3841 ms<br>N 90480/s<br>8.3996 ms|998.4<br>DPHY<br>L₀ 1<br>L 1|VC0 · 0x2c<br>12b<br>1024×760|—|—|—|@3E08/3E09<br>@3E82/3E83<br>1–64×<br>0x80–0x2000<br>1–16×<br>0x80–0x800|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.9×<br>0x400–0x3f99<br>1–15.9×<br>0x400–0x3f99|AG 1–64× / 1–16×<br>HAL —|17<br>K 8<br>E 0|

### 16.9 regular-C035VRU · 25 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C035VRU/settings.json` · 47559 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|10575<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>QUADRA<br>50MP<br>MODE_MAX|8192×6144<br>4:3|30|17920<br>6368|5.210658 µs<br>T 191914.3/s<br>32.0143 ms<br>N 191040/s<br>32.1608 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@0630/0631/0632/0633<br>1–16×<br>0x0–0x3c00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–16×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 1<br>E 63|
|M02<br>idx3<br>QUADRA<br>50MP<br>QUADRAW TO BAYER|8192×6144<br>4:3|30|17920<br>6368|5.210658 µs<br>T 191914.3/s<br>32.0143 ms<br>N 191040/s<br>32.1608 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@0630/0631/0632/0633<br>1–16×<br>0x0–0x3c00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–16×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 1<br>E 13|
|M02<br>idx4<br>QUADRA<br>50MP<br>OUTPUT QUADRAW|8192×6144<br>4:3|30|17920<br>6368|5.210658 µs<br>T 191914.3/s<br>32.0143 ms<br>N 191040/s<br>32.1608 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@0630/0631/0632/0633<br>1–16×<br>0x0–0x3c00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–16×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 1<br>E 20|
|M03<br>idx5<br>QUADRA<br>QUAD CROP|5120×3840<br>4:3|30|23296<br>4896|6.773158 µs<br>T 147641.6/s<br>26.0089 ms<br>N 146880/s<br>26.1438 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>5120×3840|—|VC3 · 0x2b<br>10b<br>2560×1920|—|@0630/0631/0632/0633<br>1–16×<br>0x0–0x3c00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–16×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 1<br>E 42|
|M03<br>idx6<br>QUADRA<br>APERTURE|5120×3840<br>4:3|30|23296<br>4896|6.773158 µs<br>T 147641.6/s<br>26.0089 ms<br>N 146880/s<br>26.1438 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>5120×3840|—|VC3 · 0x2b<br>10b<br>2560×1920|—|@0630/0631/0632/0633<br>1–16×<br>0x0–0x3c00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–16×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 1<br>E 15|
|M04<br>idx7<br>NORMAL<br>NO_USE|4096×3072<br>4:3|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>12.8036 ms<br>N 239040/s<br>12.8514 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 0|
|M04<br>idx8<br>NORMAL<br>STAGGERED BINNING|4096×3072<br>4:3|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>12.8036 ms<br>N 239040/s<br>12.8514 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 44|
|M04<br>idx9<br>NORMAL<br>SEAMLESS|4096×3072<br>4:3|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>12.8036 ms<br>N 239040/s<br>12.8514 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 12|
|M04<br>idx10<br>NORMAL<br>APERTURE|4096×3072<br>4:3|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>12.8036 ms<br>N 239040/s<br>12.8514 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 15|
|M04<br>idx11<br>NORMAL<br>BACK THIRD PARTY 4 3|4096×3072<br>4:3|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>12.8036 ms<br>N 239040/s<br>12.8514 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 49|
|M05<br>idx12<br>SHDR<br>2EXP STAGGERED HDR PHOTO|4096×3072<br>4:3|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>12.8036 ms<br>N 239040/s<br>12.8514 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|VC1 · 0x2b<br>10b†<br>4096×3072*|VC3 · 0x2b<br>10b<br>4096×768|—|@0630/0631/0632/0633<br>@0634/0635/0636/0637<br>1–64×<br>0x0–0x3f00<br>1–64×<br>0x0–0x3f00|@0638/0639<br>@063A/063B<br>1–4×<br>0x100–0x400<br>1–4×<br>0x100–0x400|AG 1–64× / 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 5<br>E 43|
|M07<br>idx13<br>NORMAL<br>HIGH RES 60|4096×2304<br>16:9|60|14336<br>3992|4.167829 µs<br>T 239933.1/s<br>9.6027 ms<br>N 239520/s<br>9.6192 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 25|
|M08<br>idx14<br>NORMAL<br>HIGH RES|4096×2304<br>16:9|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>9.6027 ms<br>N 239040/s<br>9.6386 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 11|
|M08<br>idx15<br>NORMAL<br>STAGGERED BINNING|4096×2304<br>16:9|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>9.6027 ms<br>N 239040/s<br>9.6386 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 44|
|M08<br>idx16<br>NORMAL<br>SEAMLESS|4096×2304<br>16:9|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>9.6027 ms<br>N 239040/s<br>9.6386 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 12|
|M08<br>idx17<br>NORMAL<br>APERTURE|4096×2304<br>16:9|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>9.6027 ms<br>N 239040/s<br>9.6386 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 15|
|M08<br>idx18<br>NORMAL<br>BACK THIRD PARTY 16 9|4096×2304<br>16:9|30|14336<br>7968|4.167829 µs<br>T 239933.1/s<br>9.6027 ms<br>N 239040/s<br>9.6386 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@0630/0631/0632/0633<br>1–64×<br>0x0–0x3f00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–64×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 50|
|M09<br>idx19<br>DCG<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|32704<br>3488|9.507533 µs<br>T 105179.8/s<br>21.9054 ms<br>N 104640/s<br>22.0183 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2c<br>12b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@0630/0631/0632/0633<br>1–16×<br>0x0–0x3c00|@0638/0639<br>@063A/063B<br>1–4×<br>0x100–0x400|AG 1–16×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 8<br>E 53|
|M11<br>idx20<br>QUADRA<br>QUAD CROP|4096×2304<br>16:9|30|23296<br>4896|6.773158 µs<br>T 147641.6/s<br>15.6054 ms<br>N 146880/s<br>15.6863 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>2048×1152|—|@0630/0631/0632/0633<br>1–16×<br>0x0–0x3c00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–16×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 1<br>E 42|
|M12<br>idx21<br>QUADRA<br>QUAD CROP 60|4096×2304<br>16:9|60|23296<br>2448|6.773158 µs<br>T 147641.6/s<br>15.6054 ms<br>N 146880/s<br>15.6863 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>2048×1152|—|@0630/0631/0632/0633<br>1–16×<br>0x0–0x3c00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–16×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 1<br>E 59|
|M13<br>idx22<br>NORMAL<br>120fps<br>1080P 120|1920×1080<br>16:9|120|10304<br>2780|2.995954 µs<br>T 333783.5/s<br>3.2356 ms<br>N 333600/s<br>3.2374 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC3 · 0x2b<br>10b<br>1920×270|—|@0630/0631/0632/0633<br>1–32×<br>0x0–0x3e00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–32×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 10|
|M14<br>idx23<br>NORMAL<br>240fps<br>1080P 240|1920×1080<br>16:9|240|10304<br>1388|2.995954 µs<br>T 333783.5/s<br>3.2356 ms<br>N 333120/s<br>3.2421 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC3 · 0x2b<br>10b<br>1920×270|—|@0630/0631/0632/0633<br>1–32×<br>0x0–0x3e00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–32×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 0<br>E 22|
|M15<br>idx24<br>QUADRA<br>50MP<br>OUTPUT QUADRAW|8192×6144<br>4:3|30|17920<br>6368|5.210658 µs<br>T 191914.3/s<br>32.0143 ms<br>N 191040/s<br>32.1608 ms|3100<br>HIPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|VC3 · 0x2b<br>10b<br>4096×3072|—|@0630/0631/0632/0633<br>1–16×<br>0x0–0x3c00|@0638/0639<br>1–4×<br>0x100–0x400|AG 1–16×<br>HAL 50–409600<br>Std 50–6400|1608<br>K 1<br>E 20|

### 16.10 regular-C806CXW · 33 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C806CXW/settings.json` · 7399 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|PH_CURRENT_SETTING<br>#0 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|PH_SETTING_A1<br>#1 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|281<br>K 0<br>E 161<br>ToF|
|PH_SETTING_A2<br>#2 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|253<br>K 0<br>E 162<br>ToF|
|PH_SETTING_A3<br>#3 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|273<br>K 0<br>E 163<br>ToF|
|PH_SETTING_F1<br>#4 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 241<br>ToF|
|PH_SETTING_F2<br>#5 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 242<br>ToF|
|PH_SETTING_F3<br>#6 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|273<br>K 0<br>E 243<br>ToF|
|PH_SETTING_F4<br>#7 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 244<br>ToF|
|PH_SETTING_F5<br>#8 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 245<br>ToF|
|PH_SETTING_F6<br>#9 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|253<br>K 0<br>E 246<br>ToF|
|PH_SETTING_A4<br>#10 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|281<br>K 0<br>E 164<br>ToF|
|ET_CURRENT_SETTING<br>#11 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|ET_SETTING_A1<br>#12 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 161<br>ToF|
|ET_SETTING_A2<br>#13 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 162<br>ToF|
|ET_SETTING_A3<br>#14 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 163<br>ToF|
|ET_SETTING_F1<br>#15 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 241<br>ToF|
|ET_SETTING_F2<br>#16 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 242<br>ToF|
|ET_SETTING_F3<br>#17 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 243<br>ToF|
|ET_SETTING_F4<br>#18 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 244<br>ToF|
|ET_SETTING_F5<br>#19 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 245<br>ToF|
|ET_SETTING_F6<br>#20 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 246<br>ToF|
|ET_SETTING_A4<br>#21 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 164<br>ToF|
|AW_CURRENT_SETTING<br>#22 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|AW_SETTING_A1<br>#23 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 161<br>ToF|
|AW_SETTING_A2<br>#24 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 162<br>ToF|
|AW_SETTING_A3<br>#25 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 163<br>ToF|
|AW_SETTING_F1<br>#26 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 241<br>ToF|
|AW_SETTING_F2<br>#27 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 242<br>ToF|
|AW_SETTING_F3<br>#28 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 243<br>ToF|
|AW_SETTING_F4<br>#29 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 244<br>ToF|
|AW_SETTING_F5<br>#30 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 245<br>ToF|
|AW_SETTING_F6<br>#31 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 246<br>ToF|
|AW_SETTING_A4<br>#32 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 164<br>ToF|

### 16.11 regular-C806CXWEX1 · 33 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C806CXWEX1/settings.json` · 7399 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|PH_CURRENT_SETTING<br>#0 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|PH_SETTING_A1<br>#1 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|281<br>K 0<br>E 161<br>ToF|
|PH_SETTING_A2<br>#2 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|253<br>K 0<br>E 162<br>ToF|
|PH_SETTING_A3<br>#3 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|273<br>K 0<br>E 163<br>ToF|
|PH_SETTING_F1<br>#4 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 241<br>ToF|
|PH_SETTING_F2<br>#5 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 242<br>ToF|
|PH_SETTING_F3<br>#6 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|273<br>K 0<br>E 243<br>ToF|
|PH_SETTING_F4<br>#7 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 244<br>ToF|
|PH_SETTING_F5<br>#8 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 245<br>ToF|
|PH_SETTING_F6<br>#9 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|253<br>K 0<br>E 246<br>ToF|
|PH_SETTING_A4<br>#10 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|281<br>K 0<br>E 164<br>ToF|
|ET_CURRENT_SETTING<br>#11 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|ET_SETTING_A1<br>#12 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 161<br>ToF|
|ET_SETTING_A2<br>#13 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 162<br>ToF|
|ET_SETTING_A3<br>#14 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 163<br>ToF|
|ET_SETTING_F1<br>#15 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 241<br>ToF|
|ET_SETTING_F2<br>#16 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 242<br>ToF|
|ET_SETTING_F3<br>#17 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 243<br>ToF|
|ET_SETTING_F4<br>#18 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 244<br>ToF|
|ET_SETTING_F5<br>#19 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 245<br>ToF|
|ET_SETTING_F6<br>#20 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 246<br>ToF|
|ET_SETTING_A4<br>#21 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 164<br>ToF|
|AW_CURRENT_SETTING<br>#22 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|AW_SETTING_A1<br>#23 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 161<br>ToF|
|AW_SETTING_A2<br>#24 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 162<br>ToF|
|AW_SETTING_A3<br>#25 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 163<br>ToF|
|AW_SETTING_F1<br>#26 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 241<br>ToF|
|AW_SETTING_F2<br>#27 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 242<br>ToF|
|AW_SETTING_F3<br>#28 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 243<br>ToF|
|AW_SETTING_F4<br>#29 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 244<br>ToF|
|AW_SETTING_F5<br>#30 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 245<br>ToF|
|AW_SETTING_F6<br>#31 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 246<br>ToF|
|AW_SETTING_A4<br>#32 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 164<br>ToF|

### 16.12 regular-C806MUF · 50 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C806MUF/settings.json` · 13454 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|AW_CURRENT_SETTING<br>#0 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|9<br>K —<br>E 24<br>ToF|
|AW_SETTING_9<br>#1 · idx1<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|15.072164 µs<br>T 66347.5/s<br>50.9590 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 9<br>ToF|
|AW_SETTING_13<br>#2 · idx2<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 13<br>ToF|
|AW_SETTING_15<br>#3 · idx3<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 15<br>ToF|
|AW_SETTING_17<br>#4 · idx4<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 17<br>ToF|
|AW_SETTING_18<br>#5 · idx5<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|288<br>K 0<br>E 18<br>ToF|
|AW_SETTING_19<br>#6 · idx6<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|288<br>K 0<br>E 19<br>ToF|
|AW_SETTING_22<br>#7 · idx7<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 22<br>ToF|
|AW_SETTING_23<br>#8 · idx8<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 23<br>ToF|
|AW_SETTING_16<br>#9 · idx9<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|22.909278 µs<br>T 43650.4/s<br>77.4563 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 16<br>ToF|
|AW_CURRENT_SETTING<br>#10 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|9<br>K —<br>E 24<br>ToF|
|AW_SETTING_9<br>#11 · idx1<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|15.072164 µs<br>T 66347.5/s<br>50.9590 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 9<br>ToF|
|AW_SETTING_13<br>#12 · idx2<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 13<br>ToF|
|AW_SETTING_15<br>#13 · idx3<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 15<br>ToF|
|AW_SETTING_17<br>#14 · idx4<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 17<br>ToF|
|AW_SETTING_18<br>#15 · idx5<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|288<br>K 0<br>E 18<br>ToF|
|AW_SETTING_19<br>#16 · idx6<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|288<br>K 0<br>E 19<br>ToF|
|AW_SETTING_22<br>#17 · idx7<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 22<br>ToF|
|AW_SETTING_23<br>#18 · idx8<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 23<br>ToF|
|AW_SETTING_16<br>#19 · idx9<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|22.909278 µs<br>T 43650.4/s<br>77.4563 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 16<br>ToF|
|PH_CURRENT_SETTING<br>#20 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|9<br>K —<br>E 24<br>ToF|
|PH_SETTING_9<br>#21 · idx1<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|15.072164 µs<br>T 66347.5/s<br>50.9590 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 9<br>ToF|
|PH_SETTING_13<br>#22 · idx2<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 13<br>ToF|
|PH_SETTING_15<br>#23 · idx3<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 15<br>ToF|
|PH_SETTING_17<br>#24 · idx4<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 17<br>ToF|
|PH_SETTING_18<br>#25 · idx5<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|305<br>K 0<br>E 18<br>ToF|
|PH_SETTING_19<br>#26 · idx6<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|305<br>K 0<br>E 19<br>ToF|
|PH_SETTING_22<br>#27 · idx7<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 22<br>ToF|
|PH_SETTING_23<br>#28 · idx8<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 23<br>ToF|
|PH_SETTING_16<br>#29 · idx9<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|22.909278 µs<br>T 43650.4/s<br>77.4563 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 16<br>ToF|
|PH_CURRENT_SETTING<br>#30 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|9<br>K —<br>E 24<br>ToF|
|PH_SETTING_9<br>#31 · idx1<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|15.072164 µs<br>T 66347.5/s<br>50.9590 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 9<br>ToF|
|PH_SETTING_13<br>#32 · idx2<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 13<br>ToF|
|PH_SETTING_15<br>#33 · idx3<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 15<br>ToF|
|PH_SETTING_17<br>#34 · idx4<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 17<br>ToF|
|PH_SETTING_18<br>#35 · idx5<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|305<br>K 0<br>E 18<br>ToF|
|PH_SETTING_19<br>#36 · idx6<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|305<br>K 0<br>E 19<br>ToF|
|PH_SETTING_22<br>#37 · idx7<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 22<br>ToF|
|PH_SETTING_23<br>#38 · idx8<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 23<br>ToF|
|PH_SETTING_16<br>#39 · idx9<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|22.909278 µs<br>T 43650.4/s<br>77.4563 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 16<br>ToF|
|ET_CURRENT_SETTING<br>#40 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|9<br>K —<br>E 24<br>ToF|
|ET_SETTING_9<br>#41 · idx1<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|15.072164 µs<br>T 66347.5/s<br>50.9590 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 9<br>ToF|
|ET_SETTING_13<br>#42 · idx2<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 13<br>ToF|
|ET_SETTING_15<br>#43 · idx3<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 15<br>ToF|
|ET_SETTING_17<br>#44 · idx4<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 17<br>ToF|
|ET_SETTING_18<br>#45 · idx5<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|300<br>K 0<br>E 18<br>ToF|
|ET_SETTING_19<br>#46 · idx6<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|300<br>K 0<br>E 19<br>ToF|
|ET_SETTING_22<br>#47 · idx7<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 22<br>ToF|
|ET_SETTING_23<br>#48 · idx8<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 23<br>ToF|
|ET_SETTING_16<br>#49 · idx9<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|22.909278 µs<br>T 43650.4/s<br>77.4563 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 16<br>ToF|

### 16.13 factory-C135XSL · 30 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C135XSL/factory/settings.json` · 49025 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|1005<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>NORMAL<br>NO_USE|4096×3072<br>4:3|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>8.9295 ms<br>N 343680/s<br>8.9385 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 0|
|M01<br>idx3<br>NORMAL<br>STAGGERED BINNING|4096×3072<br>4:3|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>8.9295 ms<br>N 343680/s<br>8.9385 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 44|
|M01<br>idx4<br>NORMAL<br>APERTURE|4096×3072<br>4:3|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>8.9295 ms<br>N 343680/s<br>8.9385 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 15|
|M01<br>idx5<br>NORMAL<br>SEAMLESS|4096×3072<br>4:3|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>8.9295 ms<br>N 343680/s<br>8.9385 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 12|
|M02<br>idx6<br>SHDR<br>2EXP STAGGERED HDR PHOTO|4096×3072<br>4:3|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>8.9295 ms<br>N 343680/s<br>8.9385 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|VC1 · 0x2b<br>10b<br>4096×3072*|VC2 · 0x2b<br>10b<br>4096×768<br>VC3 · 0x2b<br>10b<br>4096×768|—|@3E08<br>@3E12<br>1–128×<br>0x80–0x4000<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–128×<br>HAL 50–409600|1715<br>K 5<br>E 43|
|M03<br>idx7<br>TCG_2EXP<br>Loficbypass<br>TCG PHOTO|4096×3072<br>4:3|30|7456<br>9600|3.467262 µs<br>T 288412.0/s<br>10.6514 ms<br>N 288000/s<br>10.6667 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×3072|VC1 · 0x2d<br>14b<br>4096×3072*|VC2 · 0x2d<br>14b<br>4096×768<br>VC3 · 0x2d<br>14b<br>2048×384|—|@3E08<br>@3E82<br>@3E12<br>1–96×<br>0x80–0x3000<br>1–31.875×<br>0x80–0xff0<br>1.4–8×<br>0xb3–0x400|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–96× / 1–31.875× / 1.4–8×<br>HAL 50–409600|1715<br>K 9<br>E 58|
|M04<br>idx8<br>QUADRA<br>QUAD CROP|4096×3072<br>4:3|30|10112<br>7072|4.702381 µs<br>T 212658.2/s<br>14.4457 ms<br>N 212160/s<br>14.4796 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×3072|—|—|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1715<br>K 1<br>E 42|
|M05<br>idx9<br>DCG<br>QUAD DCG|4096×3072<br>4:3|30|10880<br>6568|5.059524 µs<br>T 197647.1/s<br>15.5429 ms<br>N 197040/s<br>15.5907 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×3072|—|VC2 · 0x2d<br>14b<br>2048×768<br>VC3 · 0x2d<br>14b<br>2048×768|—|@3E08<br>@3E82<br>1–63.75×<br>0x80–0x1fe0<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75× / 1–63.75×<br>HAL 50–409600|1715<br>K 8<br>E 57|
|M06<br>idx10<br>QUADRA<br>50MP<br>OUTPUT QUADRAW|8192×6144<br>4:3|30|11200<br>6384|5.208333 µs<br>T 192000.0/s<br>32.0000 ms<br>N 191520/s<br>32.0802 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1715<br>K 1<br>E 20|
|M06<br>idx11<br>QUADRA<br>50MP<br>SEAMLESS|8192×6144<br>4:3|30|11200<br>6384|5.208333 µs<br>T 192000.0/s<br>32.0000 ms<br>N 191520/s<br>32.0802 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1715<br>K 1<br>E 12|
|M06A<br>idx12<br>NORMAL<br>50MP<br>SEAMLESS|8192×6144<br>4:3|30|10112<br>7088|4.702381 µs<br>T 212658.2/s<br>28.8914 ms<br>N 212640/s<br>28.8939 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>8192×6144|—|—|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1715<br>K 0<br>E 12|
|M08<br>idx13<br>NORMAL<br>HIGH RES|4096×2304<br>16:9|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>6.6971 ms<br>N 343680/s<br>6.7039 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 11|
|M08<br>idx14<br>NORMAL<br>STAGGERED BINNING|4096×2304<br>16:9|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>6.6971 ms<br>N 343680/s<br>6.7039 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 44|
|M08<br>idx15<br>NORMAL<br>SEAMLESS|4096×2304<br>16:9|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>6.6971 ms<br>N 343680/s<br>6.7039 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 12|
|M08<br>idx16<br>NORMAL<br>APERTURE|4096×2304<br>16:9|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>6.6971 ms<br>N 343680/s<br>6.7039 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 15|
|M09<br>idx17<br>QUADRA<br>QUAD CROP|4096×2304<br>16:9|30|10112<br>7072|4.702381 µs<br>T 212658.2/s<br>10.8343 ms<br>N 212160/s<br>10.8597 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|—|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1715<br>K 1<br>E 42|
|M10<br>idx18<br>NORMAL<br>HIGH RES 60|4096×2304<br>16:9|60|9376<br>5728|2.906746 µs<br>T 344027.3/s<br>6.6971 ms<br>N 343680/s<br>6.7039 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|VC3 · 0x2b<br>10b<br>4096×576|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 25|
|M11<br>idx19<br>QUADRA<br>QUAD CROP 60|4096×2304<br>16:9|60|10112<br>3540|4.702381 µs<br>T 212658.2/s<br>10.8343 ms<br>N 212400/s<br>10.8475 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>4096×2304|—|—|—|@3E08<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75×<br>HAL 50–409600|1715<br>K 1<br>E 59|
|M12<br>idx20<br>DCG<br>QUAD DCG|4096×2304<br>16:9|30|10880<br>6568|5.059524 µs<br>T 197647.1/s<br>11.6571 ms<br>N 197040/s<br>11.6931 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>2048×576<br>VC3 · 0x2d<br>14b<br>2048×576|—|@3E08<br>@3E82<br>1–63.75×<br>0x80–0x1fe0<br>1–63.75×<br>0x80–0x1fe0|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–63.75× / 1–63.75×<br>HAL 50–409600|1715<br>K 8<br>E 57|
|M13<br>idx21<br>DCG<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|8192<br>8736|3.809524 µs<br>T 262500.0/s<br>8.7771 ms<br>N 262080/s<br>8.7912 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>4096×576<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–128×<br>0x80–0x4000<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–128×<br>HAL 50–409600|1715<br>K 8<br>E 53|
|M13A<br>idx22<br>DCG<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|30|9248<br>11616|2.867063 µs<br>T 348789.0/s<br>6.6057 ms<br>N 348480/s<br>6.6116 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>2048×288<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–128×<br>0x80–0x4000<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–128×<br>HAL 50–409600|1715<br>K 8<br>E 53|
|M14<br>idx23<br>DCG<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|60|6784<br>5280|3.154762 µs<br>T 316981.1/s<br>7.2686 ms<br>N 316800/s<br>7.2727 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>4096×576<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–128×<br>0x80–0x4000<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–128×<br>HAL 50–409600|1715<br>K 8<br>E 61|
|M14A<br>idx24<br>DCG<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|60|9248<br>5808|2.867063 µs<br>T 348789.0/s<br>6.6057 ms<br>N 348480/s<br>6.6116 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|—|VC2 · 0x2d<br>14b<br>2048×288<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>1–128×<br>0x80–0x4000<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–128×<br>HAL 50–409600|1715<br>K 8<br>E 61|
|M16<br>idx25<br>TCG_2EXP<br>Loficbypass<br>HIGH RES TCG|4096×2304<br>16:9|30|14752<br>7284|4.573413 µs<br>T 218655.1/s<br>10.5371 ms<br>N 218520/s<br>10.5437 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|VC1 · 0x2d<br>14b<br>4096×2304*|VC2 · 0x2d<br>14b<br>4096×576<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>@3E12<br>1–128×<br>0x80–0x4000<br>1–64×<br>0x80–0x2000<br>1.4–8×<br>0xb3–0x400|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–64× / 1.4–8×<br>HAL 50–409600|1715<br>K 9<br>E 54|
|M17A<br>idx26<br>TCG_2EXP<br>Loficbypass<br>Δf>1%<br>HIGH RES TCG|4096×2304<br>16:9|30|7424<br>7344|2.265625 µs<br>T 441379.3/s<br>5.2200 ms<br>N 220320/s<br>10.4575 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2d<br>14b<br>4096×2304|VC1 · 0x2d<br>14b<br>4096×2304*|VC2 · 0x2d<br>14b<br>2048×288<br>VC3 · 0x2d<br>14b<br>2048×288|—|@3E08<br>@3E82<br>@3E12<br>1–128×<br>0x80–0x4000<br>1–64×<br>0x80–0x2000<br>1.4–8×<br>0xb3–0x400|@3E06/3E07/3E2C<br>@3E80/3E81/3E90<br>@3E10/3E11/3E3C<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5<br>1–15.99×<br>0x400–0x3ff5|AG 1–128× / 1–64× / 1.4–8×<br>HAL 50–409600|1715<br>K 9<br>E 54|
|M18<br>idx27<br>NORMAL<br>120fps<br>1080P 120|1920×1080<br>16:9|120|9280<br>2880|2.876984 µs<br>T 347586.2/s<br>3.1071 ms<br>N 345600/s<br>3.1250 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC3 · 0x2b<br>10b<br>1920×270|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 10|
|M19<br>idx28<br>NORMAL<br>240fps<br>1080P 240|1920×1080<br>16:9|240|9376<br>1432|2.906746 µs<br>T 344027.3/s<br>3.1393 ms<br>N 343680/s<br>3.1425 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC3 · 0x2b<br>10b<br>960×134|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 22|
|M20<br>idx29<br>NORMAL<br>MODE_MAX|1280×720<br>16:9|30|9376<br>11456|2.906746 µs<br>T 344027.3/s<br>2.0929 ms<br>N 343680/s<br>2.0950 ms|3456<br>CPHY<br>L₀ 3|VC0 · 0x2b<br>10b<br>1280×720|—|VC3 · 0x2b<br>10b<br>1280×180|—|@3E08<br>1–128×<br>0x80–0x4000|@3E06/3E07/3E2C<br>1–15.99×<br>0x400–0x3ff5|AG 1–128×<br>HAL 50–409600|1715<br>K 0<br>E 63|

### 16.14 factory-C107MSJ · 33 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C107MSJ/factory/settings.json` · 114701 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7906<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>NORMAL<br>NO_USE<br>H>FLL|4096×3072<br>4:3|—|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 0|
|M01<br>idx3<br>NORMAL<br>H>FLL<br>SEAMLESS|4096×3072<br>4:3|—|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 12|
|M01<br>idx4<br>NORMAL<br>H>FLL<br>STAGGERED BINNING|4096×3072<br>4:3|—|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 44|
|M01<br>idx5<br>NORMAL<br>H>FLL<br>APERTURE|4096×3072<br>4:3|—|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>41.6000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 15|
|M02<br>idx6<br>SHDR<br>H>FLL<br>2EXP STAGGERED HDR PHOTO|4096×3072<br>4:3|—|1625<br>2460|13.541667 µs<br>T 73846.2/s<br>41.6000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|VC1 · 0x2B<br>10b†<br>4096×3072*|VC2 · 0x2B<br>10b<br>4096×768<br>VC3 · 0x2B<br>10b<br>4096×768|—|@3508/3509<br>@3548/3549<br>1–127.5×<br>0x100–0x7f80<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5× / 1–127.5×<br>HAL 50–6400|3445<br>K 5<br>E 43|
|M06<br>idx7<br>QUADRA<br>H>FLL<br>QUAD CROP|5120×3840<br>4:3|—|1475<br>2711|12.291667 µs<br>T 81355.9/s<br>47.2000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>5120×3840|—|VC2 · 0x2B<br>10b<br>5120×960|—|@3508/3509<br>1–32×<br>0x100–0x2000|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–32×<br>HAL 50–6400|3445<br>K 1<br>E 42|
|M07<br>idx8<br>QUADRA<br>50MP<br>H>FLL<br>OUTPUT QUADRAW|8192×6144<br>4:3|—|1475<br>3254|12.291667 µs<br>T 81355.9/s<br>75.5200 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>8192×6144|—|VC2 · 0x2B<br>10b<br>8192×1536|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL 50–6400|3445<br>K 1<br>E 20|
|M07<br>idx9<br>QUADRA<br>50MP<br>H>FLL<br>SEAMLESS|8192×6144<br>4:3|—|1475<br>3254|12.291667 µs<br>T 81355.9/s<br>75.5200 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>8192×6144|—|VC2 · 0x2B<br>10b<br>8192×1536|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL 50–6400|3445<br>K 1<br>E 12|
|M08<br>idx10<br>NORMAL<br>50MP<br>H>FLL<br>QUADRAW TO BAYER|8192×6144<br>4:3|—|1475<br>5423|12.291667 µs<br>T 81355.9/s<br>75.5200 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>8192×6144|—|VC2 · 0x2B<br>10b<br>8192×1536|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL 50–6400|3445<br>K 0<br>E 13|
|M09<br>idx11<br>HEX|4096×3072<br>4:3|—|950<br>4210|7.916667 µs<br>T 126315.8/s<br>24.3200 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×3072|—|VC2 · 0x2B<br>10b<br>2048×768|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL 50–6400|3445<br>K 12<br>E 62|
|M10<br>idx12<br>HEX<br>64MP|9216×6912<br>4:3|—|1225<br>8163|10.208333 µs<br>T 97959.2/s<br>70.5600 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>9216×6912|—|—|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL 50–6400|3445<br>K 12<br>E 62|
|M11<br>idx13<br>HEX<br>200MP|16384×12288<br>4:3|—|1425<br>12955|11.875 µs<br>T 84210.5/s<br>145.9200 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>16384×12288|—|—|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL 50–6400|3445<br>K 12<br>E 62|
|M12<br>idx14<br>NORMAL<br>HIGH RES|4096×2304<br>16:9|—|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 11|
|M12<br>idx15<br>NORMAL<br>STAGGERED BINNING|4096×2304<br>16:9|—|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 44|
|M12<br>idx16<br>NORMAL<br>SEAMLESS|4096×2304<br>16:9|—|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 12|
|M12<br>idx17<br>NORMAL<br>APERTURE|4096×2304<br>16:9|—|1625<br>2461|13.541667 µs<br>T 73846.2/s<br>31.2000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 15|
|M13<br>idx18<br>DCG<br>H>FLL<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|—|3000<br>1333|25 µs<br>T 40000.0/s<br>57.6000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–15.9375×<br>0x100–0xff0<br>1–31.875×<br>0x100–0x1fe0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375× / 1–31.875×<br>HAL 50–6400|3445<br>K 8<br>E 53|
|M13A<br>idx19<br>DCG<br>H>FLL<br>HIGH RES DCG SENSOR MERGE|4096×2304<br>16:9|—|2400<br>1666|20 µs<br>T 50000.0/s<br>46.0800 ms|3000<br>—<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>1024×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–15.9375×<br>0x100–0xff0<br>1–31.875×<br>0x100–0x1fe0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375× / 1–31.875×<br>HAL 50–6400|3445<br>K 8<br>E 53|
|M14<br>idx20<br>NORMAL<br>H>FLL<br>HIGH RES 60|4096×2304<br>16:9|—|1625<br>1230|13.541667 µs<br>T 73846.2/s<br>31.2000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 25|
|M15<br>idx21<br>DCG<br>H>FLL<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|—|3000<br>666|25 µs<br>T 40000.0/s<br>57.6000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–15.9375×<br>0x100–0xff0<br>1–31.875×<br>0x100–0x1fe0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375× / 1–31.875×<br>HAL 50–6400|3445<br>K 8<br>E 61|
|M15A<br>idx22<br>DCG<br>H>FLL<br>DCG SENSOR MERGE 60|4096×2304<br>16:9|—|2400<br>833|20 µs<br>T 50000.0/s<br>46.0800 ms|3000<br>—<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>1024×576<br>VC3 · 0x2B<br>10b<br>1024×576|—|@3508/3509<br>@3548/3549<br>1–15.9375×<br>0x100–0xff0<br>1–31.875×<br>0x100–0x1fe0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375× / 1–31.875×<br>HAL 50–6400|3445<br>K 8<br>E 61|
|M16<br>idx23<br>NORMAL<br>SEAMLESS|2048×1152<br>16:9|—|1625<br>1230|13.541667 µs<br>T 73846.2/s<br>15.6000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>2048×1152|—|VC2 · 0x2B<br>10b<br>2048×288|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 12|
|M17<br>idx24<br>DCG<br>H>FLL<br>DCG SENSOR MERGE 60|2048×1152<br>16:9|—|3000<br>666|25 µs<br>T 40000.0/s<br>28.8000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2C<br>12b<br>2048×1152|—|VC2 · 0x2B<br>10b<br>2048×288<br>VC3 · 0x2B<br>10b<br>512×288|—|@3508/3509<br>@3548/3549<br>1–15.9375×<br>0x100–0xff0<br>1–31.875×<br>0x100–0x1fe0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375× / 1–31.875×<br>HAL 50–6400|3445<br>K 8<br>E 61|
|M18<br>idx25<br>QUADRA<br>QUAD CROP|4096×2304<br>16:9|—|1475<br>2711|12.291667 µs<br>T 81355.9/s<br>28.3200 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL 50–6400|3445<br>K 1<br>E 42|
|M19<br>idx26<br>DCG<br>H>FLL<br>QUAD DCG|4096×2304<br>16:9|—|2450<br>1632|20.416667 µs<br>T 48979.6/s<br>47.0400 ms|3000<br>—<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>@3548/3549<br>1–8×<br>0x100–0x800<br>1–16×<br>0x100–0x1000|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5<br>1–31.99×<br>0x400–0x7ff5|AG 1–8× / 1–16×<br>HAL 50–6400|3445<br>K 8<br>E 57|
|M20<br>idx27<br>QUADRA<br>H>FLL<br>QUAD CROP 60|4096×2304<br>16:9|—|1475<br>1355|12.291667 µs<br>T 81355.9/s<br>28.3200 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>4096×576|—|@3508/3509<br>1–63.75×<br>0x100–0x3fc0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–63.75×<br>HAL 50–6400|3445<br>K 1<br>E 59|
|M21<br>idx28<br>HEX|4096×2304<br>16:9|—|950<br>4210|7.916667 µs<br>T 126315.8/s<br>18.2400 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>2048×576|—|@3508/3509<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL 50–6400|3445<br>K 12<br>E 62|
|M22<br>idx29<br>HEX_DAG<br>QUAD DCG|4096×2304<br>16:9|—|1200<br>3333|10 µs<br>T 100000.0/s<br>23.0400 ms|3000<br>—<br>L₀ 3|VC0 · 0x2C<br>12b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>2048×576|—|@3508/3509<br>@3548/3549<br>1–15.9375×<br>0x100–0xff0|@350A/350B/350C<br>@354A/354B/354C<br>1–31.99×<br>0x400–0x7ff5|AG 1–15.9375×<br>HAL 50–6400|3445<br>K 13<br>E 57|
|M23<br>idx30<br>NORMAL<br>H>FLL<br>1080P 120|1920×1080<br>16:9|—|1450<br>689|12.083333 µs<br>T 82758.6/s<br>13.0500 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>1920×1080|—|VC2 · 0x2B<br>10b<br>1920×270|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 10|
|M24<br>idx31<br>NORMAL<br>H>FLL<br>1080P 240|1920×1080<br>16:9|—|1450<br>344|12.083333 µs<br>T 82758.6/s<br>13.0500 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>1920×1080|—|VC2 · 0x2B<br>10b<br>1920×270|—|@3508/3509<br>1–127.5×<br>0x100–0x7f80|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–127.5×<br>HAL 50–6400|3445<br>K 0<br>E 22|
|M25<br>idx32<br>HEX|4096×2304<br>16:9|—|750<br>2666|6.25 µs<br>T 160000.0/s<br>14.4000 ms|3000<br>—<br>L₀ 3|VC0 · 0x2B<br>10b<br>4096×2304|—|VC2 · 0x2B<br>10b<br>2048×576|—|@3508/3509<br>1–4×<br>0x100–0x400|@350A/350B/350C<br>1–31.99×<br>0x400–0x7ff5|AG 1–4×<br>HAL 50–6400|3445<br>K 12<br>E 62|

### 16.15 factory-C019MVP · 23 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C019MVP/factory/settings.json` · 35457 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|5070<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>NORMAL<br>NO_USE|3648×2736<br>4:3|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>11.4000 ms<br>N 239190/s<br>11.4386 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|—|VC2 · 0x2b<br>10b<br>3648×684|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 0|
|M01<br>idx3<br>NORMAL<br>SEAMLESS|3648×2736<br>4:3|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>11.4000 ms<br>N 239190/s<br>11.4386 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|—|VC2 · 0x2b<br>10b<br>3648×684|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 12|
|M01<br>idx4<br>NORMAL<br>STAGGERED BINNING|3648×2736<br>4:3|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>11.4000 ms<br>N 239190/s<br>11.4386 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|—|VC2 · 0x2b<br>10b<br>3648×684|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 44|
|M01<br>idx5<br>NORMAL<br>APERTURE|3648×2736<br>4:3|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>11.4000 ms<br>N 239190/s<br>11.4386 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|—|VC2 · 0x2b<br>10b<br>3648×684|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 15|
|M02<br>idx6<br>SHDR<br>2EXP STAGGERED HDR PHOTO|3648×2736<br>4:3|30|14336<br>7999|4.166667 µs<br>T 240000.0/s<br>11.4000 ms<br>N 239970/s<br>11.4014 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|VC1 · 0x2b<br>10b†<br>3648×2736*|VC2 · 0x2b<br>10b<br>3648×684<br>VC3 · 0x2b<br>10b<br>3648×684|—|@8271/8270<br>@8275/8274<br>@8281/8280<br>@8285/8284<br>1–64×<br>0x0–0x3f00<br>1–64×<br>0x0–0x3f00|@8273/8272<br>@8283/8282<br>1–16×<br>0x100–0x1000<br>1–16×<br>0x100–0x1000|AG 1–64× / 1–64×<br>HAL 50–3200|1447<br>K 5<br>E 43|
|M03<br>idx7<br>QUADRA<br>QUAD CROP|3648×2736<br>4:3|30|18816<br>6074|5.46875 µs<br>T 182857.1/s<br>14.9625 ms<br>N 182220/s<br>15.0148 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3648×2736|—|VC2 · 0x2b<br>10b<br>1824×680|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 42|
|M04<br>idx8<br>QUADRA<br>OUTPUT QUADRAW|7296×5472<br>4:3|22|18816<br>8274|5.46875 µs<br>T 182857.1/s<br>29.9250 ms<br>N 182028/s<br>30.0613 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>7296×5472|—|—|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 20|
|M04<br>idx9<br>QUADRA<br>SEAMLESS|7296×5472<br>4:3|22|18816<br>8274|5.46875 µs<br>T 182857.1/s<br>29.9250 ms<br>N 182028/s<br>30.0613 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>7296×5472|—|—|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 12|
|M05<br>idx10<br>NORMAL<br>APERTURE|2048×1536<br>4:3|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>6.4000 ms<br>N 239190/s<br>6.4217 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>2048×1536|—|VC2 · 0x2b<br>10b<br>2048×384|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 15|
|M06<br>idx11<br>NORMAL<br>HIGH RES|3968×2232<br>16:9|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>9.3000 ms<br>N 239190/s<br>9.3315 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>3968×556|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 11|
|M06<br>idx12<br>NORMAL<br>STAGGERED BINNING|3968×2232<br>16:9|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>9.3000 ms<br>N 239190/s<br>9.3315 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>3968×556|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 44|
|M06<br>idx13<br>NORMAL<br>SEAMLESS|3968×2232<br>16:9|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>9.3000 ms<br>N 239190/s<br>9.3315 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>3968×556|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 12|
|M07<br>idx14<br>NORMAL<br>HIGH RES 60|3968×2232<br>16:9|60|14336<br>3993|4.166667 µs<br>T 240000.0/s<br>9.3000 ms<br>N 239580/s<br>9.3163 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>3968×556|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 25|
|M08<br>idx15<br>QUADRA<br>QUAD CROP|3968×2232<br>16:9|30|18816<br>6074|5.46875 µs<br>T 182857.1/s<br>12.2063 ms<br>N 182220/s<br>12.2489 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>1984×552|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 42|
|M09<br>idx16<br>QUADRA<br>QUAD CROP 60|3968×2232<br>16:9|60|18816<br>3042|5.46875 µs<br>T 182857.1/s<br>12.2063 ms<br>N 182520/s<br>12.2288 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>1984×552|—|@8271/8270<br>@8275/8274<br>1–16×<br>0x0–0x3c00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|1447<br>K 1<br>E 59|
|M10<br>idx17<br>DCG<br>HIGH RES DCG SENSOR MERGE|3968×2232<br>16:9|30|29568<br>3865|8.59375 µs<br>T 116363.6/s<br>19.1812 ms<br>N 115950/s<br>19.2497 ms|2700<br>—<br>L₀ 3|VC0 · 0x2c<br>12b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>3968×556<br>VC3 · 0x2b<br>10b<br>496×1112|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>@8277/8276<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 8<br>E 53|
|M10C<br>idx18<br>DCG<br>HIGH RES DCG SENSOR MERGE|3968×2232<br>16:9|30|23296<br>4906|6.770833 µs<br>T 147692.3/s<br>15.1125 ms<br>N 147180/s<br>15.1651 ms|2700<br>—<br>L₀ 3|VC0 · 0x2c<br>12b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>496×1112<br>VC3 · 0x2b<br>10b<br>496×1112|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>@8277/8276<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 8<br>E 53|
|M11<br>idx19<br>DCG<br>DCG SENSOR MERGE 60|3968×2232<br>16:9|60|23296<br>2457|6.770833 µs<br>T 147692.3/s<br>15.1125 ms<br>N 147420/s<br>15.1404 ms|2700<br>—<br>L₀ 3|VC0 · 0x2c<br>12b<br>3968×2232|—|VC2 · 0x2b<br>10b<br>496×1112<br>VC3 · 0x2b<br>10b<br>496×1112|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>@8277/8276<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 8<br>E 61|
|M13<br>idx20<br>NORMAL<br>APERTURE|2048×1152<br>16:9|30|14336<br>7973|4.166667 µs<br>T 240000.0/s<br>4.8000 ms<br>N 239190/s<br>4.8163 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>2048×1152|—|VC2 · 0x2b<br>10b<br>2048×288|—|@8271/8270<br>@8275/8274<br>1–64×<br>0x0–0x3f00|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–64×<br>HAL 50–3200|1447<br>K 0<br>E 15|
|M14<br>idx21<br>NORMAL<br>120fps<br>1080P 120|1920×1080<br>16:9|120|15232<br>1866|4.427083 µs<br>T 225882.4/s<br>4.7812 ms<br>N 223920/s<br>4.8232 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC2 · 0x2b<br>10b<br>1920×270|—|@8271/8270<br>@8275/8274<br>1–38×<br>0x0–0x3e50|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–38×<br>HAL 50–3200|1447<br>K 0<br>E 10|
|M15<br>idx22<br>NORMAL<br>240fps<br>1080P 240|1920×1080<br>16:9|240|10528<br>1356|3.059896 µs<br>T 326808.5/s<br>3.3047 ms<br>N 325440/s<br>3.3186 ms|2700<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC2 · 0x2b<br>10b<br>480×270|—|@8271/8270<br>@8275/8274<br>1–38×<br>0x0–0x3e50|@8273/8272<br>1–16×<br>0x100–0x1000|AG 1–38×<br>HAL 50–3200|1447<br>K 0<br>E 22|

### 16.16 factory-C131YHD · 28 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C131YHD/factory/settings.json` · 15439 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|1601<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|M01<br>idx2<br>NORMAL<br>NO_USE|4160×3120<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>16.2500 ms<br>N 192000/s<br>16.2500 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4160×3120|—|VC3 · 0x2b<br>10b<br>520×768|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 0|
|M01<br>idx3<br>NORMAL<br>SEAMLESS|4160×3120<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>16.2500 ms<br>N 192000/s<br>16.2500 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4160×3120|—|VC3 · 0x2b<br>10b<br>520×768|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 12|
|M01<br>idx4<br>NORMAL<br>STAGGERED BINNING|4160×3120<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>16.2500 ms<br>N 192000/s<br>16.2500 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4160×3120|—|VC3 · 0x2b<br>10b<br>520×768|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 44|
|M01<br>idx5<br>NORMAL<br>APERTURE|4160×3120<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>16.2500 ms<br>N 192000/s<br>16.2500 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4160×3120|—|VC3 · 0x2b<br>10b<br>520×768|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 15|
|M02<br>idx6<br>SHDR<br>2EXP STAGGERED HDR PHOTO|4160×3120<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>16.2500 ms<br>N 192000/s<br>16.2500 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4160×3120|VC1 · 0x2b<br>10b†<br>4160×3120*|VC3 · 0x2b<br>10b<br>520×768|—|@179D/179C<br>@179F/179E<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>@1C61/1C60<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 5<br>E 43|
|M03<br>idx7<br>NORMAL<br>HIGH RES|4576×2576<br>286:161|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>13.4167 ms<br>N 192000/s<br>13.4167 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4576×2576|—|VC3 · 0x2b<br>10b<br>576×640|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 11|
|M03<br>idx8<br>NORMAL<br>STAGGERED BINNING|4576×2576<br>286:161|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>13.4167 ms<br>N 192000/s<br>13.4167 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4576×2576|—|VC3 · 0x2b<br>10b<br>576×640|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 44|
|M03<br>idx9<br>NORMAL<br>APERTURE|4576×2576<br>286:161|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>13.4167 ms<br>N 192000/s<br>13.4167 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4576×2576|—|VC3 · 0x2b<br>10b<br>576×640|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 15|
|M04<br>idx10<br>SHDR<br>2EXP STAGGERED HDR|4576×2576<br>286:161|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>13.4167 ms<br>N 192000/s<br>13.4167 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4576×2576|VC1 · 0x2b<br>10b†<br>4576×2576*|VC3 · 0x2b<br>10b<br>576×640|—|@179D/179C<br>@179F/179E<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>@1C61/1C60<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 5<br>E 32|
|M05<br>idx11<br>NORMAL<br>HIGH RES 60|4576×2576<br>286:161|60|17920<br>3200|5.208 µs<br>T 192012.3/s<br>13.4158 ms<br>N 192000/s<br>13.4167 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>4576×2576|—|VC3 · 0x2b<br>10b<br>576×640|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 25|
|M06<br>idx12<br>NORMAL<br>APERTURE|3584×2688<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>14.0000 ms<br>N 192000/s<br>14.0000 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3584×2688|—|VC3 · 0x2b<br>10b<br>448×672|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 15|
|M06<br>idx13<br>NORMAL<br>SEAMLESS|3584×2688<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>14.0000 ms<br>N 192000/s<br>14.0000 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3584×2688|—|VC3 · 0x2b<br>10b<br>448×672|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 12|
|M06<br>idx14<br>NORMAL<br>SMART TRACKING|3584×2688<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>14.0000 ms<br>N 192000/s<br>14.0000 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3584×2688|—|VC3 · 0x2b<br>10b<br>448×672|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 36|
|M06<br>idx15<br>NORMAL<br>FRONT THIRD PARTY 4 3|3584×2688<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>14.0000 ms<br>N 192000/s<br>14.0000 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3584×2688|—|VC3 · 0x2b<br>10b<br>448×672|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 47|
|M07<br>idx16<br>SHDR<br>2EXP STAGGERED HDR PHOTO|3584×2688<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>14.0000 ms<br>N 192000/s<br>14.0000 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3584×2688|VC1 · 0x2b<br>10b†<br>3584×2688*|VC3 · 0x2b<br>10b<br>448×672|—|@179D/179C<br>@179F/179E<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>@1C61/1C60<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 5<br>E 43|
|M08<br>idx17<br>NORMAL<br>HIGH RES|3968×2232<br>16:9|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>11.6250 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 11|
|M08<br>idx18<br>NORMAL<br>SMART TRACKING|3968×2232<br>16:9|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>11.6250 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 36|
|M08<br>idx19<br>NORMAL<br>FRONT THIRD PARTY 16 9|3968×2232<br>16:9|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>11.6250 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 48|
|M08<br>idx20<br>NORMAL<br>APERTURE|3968×2232<br>16:9|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>11.6250 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 15|
|M09<br>idx21<br>SHDR<br>2EXP STAGGERED HDR|3968×2232<br>16:9|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>11.6250 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|VC1 · 0x2b<br>10b†<br>3968×2232*|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>@179F/179E<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>@1C61/1C60<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 5<br>E 32|
|M10<br>idx22<br>NORMAL<br>HIGH RES 60|3968×2232<br>16:9|60|17920<br>3200|5.208 µs<br>T 192012.3/s<br>11.6243 ms<br>N 192000/s<br>11.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>3968×2232|—|VC3 · 0x2b<br>10b<br>496×552|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|533<br>K 0<br>E 25|
|M11<br>idx23<br>NORMAL<br>120fps<br>1080P 120|1920×1080<br>16:9|120|17920<br>1600|5.208333 µs<br>T 192000.0/s<br>5.6250 ms<br>N 192000/s<br>5.6250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|VC3 · 0x2b<br>10b<br>480×268|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|529<br>K 0<br>E 10|
|M12<br>idx24<br>NORMAL<br>240fps<br>1080P 240|1920×1080<br>16:9|240|9408<br>1520|2.734375 µs<br>T 365714.3/s<br>2.9531 ms<br>N 364800/s<br>2.9605 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>1920×1080|—|—|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|529<br>K 0<br>E 22|
|M13<br>idx25<br>NORMAL<br>FACE ID|2080×1560<br>4:3|30|17920<br>6400|5.208333 µs<br>T 192000.0/s<br>8.1250 ms<br>N 192000/s<br>8.1250 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>2080×1560|—|VC3 · 0x2b<br>10b<br>520×388|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|529<br>K 0<br>E 39|
|M14<br>idx26<br>NORMAL<br>BACK THIRD PARTY 16 9|2288×1288<br>286:161|30|9408<br>12184|2.734375 µs<br>T 365714.3/s<br>3.5219 ms<br>N 365520/s<br>3.5237 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>2288×1288|—|—|—|@179D/179C<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000|AG 1–16×<br>HAL 50–3200|529<br>K 0<br>E 50|
|M15<br>idx27<br>NORMAL<br>2EXP STAGGERED HDR|2288×1288<br>286:161|30|9408<br>12184|2.734375 µs<br>T 365714.3/s<br>3.5219 ms<br>N 365520/s<br>3.5237 ms|2265.6<br>—<br>L₀ 3|VC0 · 0x2b<br>10b<br>2288×1288|VC1 · 0x2b<br>10b†<br>2288×1288*|—|—|@179D/179C<br>1–16×<br>0x0–0x3c00<br>1–16×<br>0x0–0x3c00|@1C5D/1C5C<br>1–16×<br>0x100–0x1000<br>1–16×<br>0x100–0x1000|AG 1–16× / 1–16×<br>HAL 50–3200|529<br>K 0<br>E 32|

### 16.17 factory-C071NQK · 4 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C071NQK/factory/settings.json` · 569 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|init<br>idx0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|1<br>K —<br>E 7|
|pq<br>idx1<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|0<br>K —<br>E 8|
|C02<br>idx2<br>DCG<br>NO_USE|1024×760<br>128:95|10|1186<br>4035|24.708333 µs<br>T 40472.2/s<br>18.7783 ms<br>N 40350/s<br>18.8352 ms|960<br>—<br>L₀ 1<br>L 1|VC0 · 0x2c<br>12b<br>1024×760|—|—|—|@0025/0024<br>@003C/003B<br>1–15.5×<br>0x10–0xf8|@0021/0022<br>@003D/003E<br>1–15.99×<br>0x400–0x3ff5|AG 1–15.5×<br>HAL —|284<br>K 8<br>E 0|
|C05<br>idx3<br>DCG<br>NO_USE|1024×760<br>128:95|30|1186<br>1348|24.708333 µs<br>T 40472.2/s<br>18.7783 ms<br>N 40440/s<br>18.7933 ms|960<br>—<br>L₀ 1<br>L 1|VC0 · 0x2c<br>12b<br>1024×760|—|—|—|@0025/0024<br>@003C/003B<br>1–15.5×<br>0x10–0xf8|@0021/0022<br>@003D/003E<br>1–15.99×<br>0x400–0x3ff5|AG 1–15.5×<br>HAL —|284<br>K 8<br>E 0|

### 16.18 factory-C806CXW · 33 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C806CXW/factory/settings.json` · 7399 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|PH_CURRENT_SETTING<br>#0 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|PH_SETTING_A1<br>#1 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|281<br>K 0<br>E 161<br>ToF|
|PH_SETTING_A2<br>#2 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|253<br>K 0<br>E 162<br>ToF|
|PH_SETTING_A3<br>#3 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|273<br>K 0<br>E 163<br>ToF|
|PH_SETTING_F1<br>#4 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 241<br>ToF|
|PH_SETTING_F2<br>#5 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 242<br>ToF|
|PH_SETTING_F3<br>#6 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|273<br>K 0<br>E 243<br>ToF|
|PH_SETTING_F4<br>#7 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 244<br>ToF|
|PH_SETTING_F5<br>#8 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 245<br>ToF|
|PH_SETTING_F6<br>#9 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|253<br>K 0<br>E 246<br>ToF|
|PH_SETTING_A4<br>#10 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|281<br>K 0<br>E 164<br>ToF|
|ET_CURRENT_SETTING<br>#11 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|ET_SETTING_A1<br>#12 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 161<br>ToF|
|ET_SETTING_A2<br>#13 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 162<br>ToF|
|ET_SETTING_A3<br>#14 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 163<br>ToF|
|ET_SETTING_F1<br>#15 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 241<br>ToF|
|ET_SETTING_F2<br>#16 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 242<br>ToF|
|ET_SETTING_F3<br>#17 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 243<br>ToF|
|ET_SETTING_F4<br>#18 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 244<br>ToF|
|ET_SETTING_F5<br>#19 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 245<br>ToF|
|ET_SETTING_F6<br>#20 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 246<br>ToF|
|ET_SETTING_A4<br>#21 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 164<br>ToF|
|AW_CURRENT_SETTING<br>#22 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|AW_SETTING_A1<br>#23 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 161<br>ToF|
|AW_SETTING_A2<br>#24 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 162<br>ToF|
|AW_SETTING_A3<br>#25 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 163<br>ToF|
|AW_SETTING_F1<br>#26 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 241<br>ToF|
|AW_SETTING_F2<br>#27 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 242<br>ToF|
|AW_SETTING_F3<br>#28 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 243<br>ToF|
|AW_SETTING_F4<br>#29 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 244<br>ToF|
|AW_SETTING_F5<br>#30 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 245<br>ToF|
|AW_SETTING_F6<br>#31 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 246<br>ToF|
|AW_SETTING_A4<br>#32 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 164<br>ToF|

### 16.19 factory-C806CXWEX1 · 33 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C806CXWEX1/factory/settings.json` · 7399 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|PH_CURRENT_SETTING<br>#0 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|PH_SETTING_A1<br>#1 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|281<br>K 0<br>E 161<br>ToF|
|PH_SETTING_A2<br>#2 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|253<br>K 0<br>E 162<br>ToF|
|PH_SETTING_A3<br>#3 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|273<br>K 0<br>E 163<br>ToF|
|PH_SETTING_F1<br>#4 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 241<br>ToF|
|PH_SETTING_F2<br>#5 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 242<br>ToF|
|PH_SETTING_F3<br>#6 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|273<br>K 0<br>E 243<br>ToF|
|PH_SETTING_F4<br>#7 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 244<br>ToF|
|PH_SETTING_F5<br>#8 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|274<br>K 0<br>E 245<br>ToF|
|PH_SETTING_F6<br>#9 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|253<br>K 0<br>E 246<br>ToF|
|PH_SETTING_A4<br>#10 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|281<br>K 0<br>E 164<br>ToF|
|ET_CURRENT_SETTING<br>#11 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|ET_SETTING_A1<br>#12 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 161<br>ToF|
|ET_SETTING_A2<br>#13 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 162<br>ToF|
|ET_SETTING_A3<br>#14 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 163<br>ToF|
|ET_SETTING_F1<br>#15 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 241<br>ToF|
|ET_SETTING_F2<br>#16 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 242<br>ToF|
|ET_SETTING_F3<br>#17 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 243<br>ToF|
|ET_SETTING_F4<br>#18 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 244<br>ToF|
|ET_SETTING_F5<br>#19 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 245<br>ToF|
|ET_SETTING_F6<br>#20 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 246<br>ToF|
|ET_SETTING_A4<br>#21 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|234<br>K 0<br>E 164<br>ToF|
|AW_CURRENT_SETTING<br>#22 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|7<br>K —<br>E 247<br>ToF|
|AW_SETTING_A1<br>#23 · idx1<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 161<br>ToF|
|AW_SETTING_A2<br>#24 · idx2<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 162<br>ToF|
|AW_SETTING_A3<br>#25 · idx3<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|2.873563 µs<br>T 348000.0/s<br>9.6753 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 163<br>ToF|
|AW_SETTING_F1<br>#26 · idx4<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|19.156896 µs<br>T 52200.5/s<br>64.5013 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 241<br>ToF|
|AW_SETTING_F2<br>#27 · idx5<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 242<br>ToF|
|AW_SETTING_F3<br>#28 · idx6<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 243<br>ToF|
|AW_SETTING_F4<br>#29 · idx7<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 244<br>ToF|
|AW_SETTING_F5<br>#30 · idx8<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 245<br>ToF|
|AW_SETTING_F6<br>#31 · idx9<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|22.988505 µs<br>T 43500.0/s<br>77.4023 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 246<br>ToF|
|AW_SETTING_A4<br>#32 · idx10<br>ToF<br>H>FLL|640×3367<br>640:3367|—|928<br>1740|38.313793 µs<br>T 26100.3/s<br>129.0025 ms|—<br>—|VC0 · 0x2c<br>12b<br>640×3367|—|—|—|—|—|—|233<br>K 0<br>E 164<br>ToF|

### 16.20 factory-C806MUF · 50 行

`chip_prod/etc/camera/hal_repository/sensor/settings/C806MUF/factory/settings.json` · 13454 笔静态写入

|模式 / 能力|输出 / 比例|FPS|LLP / FLL|tLine / 行频 / 读出|MIPI / PHY|主图像|副流 / 2nd EXP|PDAF|META|模拟增益 / 地址与码|片上 DG / 地址与码|ISO 声明 / 增益约束|静态写数 / ISP 类型|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|AW_CURRENT_SETTING<br>#0 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|9<br>K —<br>E 24<br>ToF|
|AW_SETTING_9<br>#1 · idx1<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|15.072164 µs<br>T 66347.5/s<br>50.9590 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 9<br>ToF|
|AW_SETTING_13<br>#2 · idx2<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 13<br>ToF|
|AW_SETTING_15<br>#3 · idx3<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 15<br>ToF|
|AW_SETTING_17<br>#4 · idx4<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 17<br>ToF|
|AW_SETTING_18<br>#5 · idx5<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|288<br>K 0<br>E 18<br>ToF|
|AW_SETTING_19<br>#6 · idx6<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|288<br>K 0<br>E 19<br>ToF|
|AW_SETTING_22<br>#7 · idx7<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 22<br>ToF|
|AW_SETTING_23<br>#8 · idx8<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 23<br>ToF|
|AW_SETTING_16<br>#9 · idx9<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|22.909278 µs<br>T 43650.4/s<br>77.4563 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 16<br>ToF|
|AW_CURRENT_SETTING<br>#10 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|9<br>K —<br>E 24<br>ToF|
|AW_SETTING_9<br>#11 · idx1<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|15.072164 µs<br>T 66347.5/s<br>50.9590 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 9<br>ToF|
|AW_SETTING_13<br>#12 · idx2<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 13<br>ToF|
|AW_SETTING_15<br>#13 · idx3<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 15<br>ToF|
|AW_SETTING_17<br>#14 · idx4<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 17<br>ToF|
|AW_SETTING_18<br>#15 · idx5<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|288<br>K 0<br>E 18<br>ToF|
|AW_SETTING_19<br>#16 · idx6<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|288<br>K 0<br>E 19<br>ToF|
|AW_SETTING_22<br>#17 · idx7<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 22<br>ToF|
|AW_SETTING_23<br>#18 · idx8<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 23<br>ToF|
|AW_SETTING_16<br>#19 · idx9<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|22.909278 µs<br>T 43650.4/s<br>77.4563 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|289<br>K 0<br>E 16<br>ToF|
|PH_CURRENT_SETTING<br>#20 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|9<br>K —<br>E 24<br>ToF|
|PH_SETTING_9<br>#21 · idx1<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|15.072164 µs<br>T 66347.5/s<br>50.9590 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 9<br>ToF|
|PH_SETTING_13<br>#22 · idx2<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 13<br>ToF|
|PH_SETTING_15<br>#23 · idx3<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 15<br>ToF|
|PH_SETTING_17<br>#24 · idx4<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 17<br>ToF|
|PH_SETTING_18<br>#25 · idx5<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|305<br>K 0<br>E 18<br>ToF|
|PH_SETTING_19<br>#26 · idx6<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|305<br>K 0<br>E 19<br>ToF|
|PH_SETTING_22<br>#27 · idx7<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 22<br>ToF|
|PH_SETTING_23<br>#28 · idx8<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 23<br>ToF|
|PH_SETTING_16<br>#29 · idx9<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|22.909278 µs<br>T 43650.4/s<br>77.4563 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 16<br>ToF|
|PH_CURRENT_SETTING<br>#30 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|9<br>K —<br>E 24<br>ToF|
|PH_SETTING_9<br>#31 · idx1<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|15.072164 µs<br>T 66347.5/s<br>50.9590 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 9<br>ToF|
|PH_SETTING_13<br>#32 · idx2<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 13<br>ToF|
|PH_SETTING_15<br>#33 · idx3<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 15<br>ToF|
|PH_SETTING_17<br>#34 · idx4<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 17<br>ToF|
|PH_SETTING_18<br>#35 · idx5<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|305<br>K 0<br>E 18<br>ToF|
|PH_SETTING_19<br>#36 · idx6<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|305<br>K 0<br>E 19<br>ToF|
|PH_SETTING_22<br>#37 · idx7<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 22<br>ToF|
|PH_SETTING_23<br>#38 · idx8<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 23<br>ToF|
|PH_SETTING_16<br>#39 · idx9<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|22.909278 µs<br>T 43650.4/s<br>77.4563 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|306<br>K 0<br>E 16<br>ToF|
|ET_CURRENT_SETTING<br>#40 · 0<br>CFG|—|—|—|—|—|—|—|—|—|—|—|—|9<br>K —<br>E 24<br>ToF|
|ET_SETTING_9<br>#41 · idx1<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|15.072164 µs<br>T 66347.5/s<br>50.9590 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 9<br>ToF|
|ET_SETTING_13<br>#42 · idx2<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 13<br>ToF|
|ET_SETTING_15<br>#43 · idx3<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 15<br>ToF|
|ET_SETTING_17<br>#44 · idx4<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 17<br>ToF|
|ET_SETTING_18<br>#45 · idx5<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|300<br>K 0<br>E 18<br>ToF|
|ET_SETTING_19<br>#46 · idx6<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|300<br>K 0<br>E 19<br>ToF|
|ET_SETTING_22<br>#47 · idx7<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 22<br>ToF|
|ET_SETTING_23<br>#48 · idx8<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|11.454639 µs<br>T 87300.9/s<br>38.7281 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 23<br>ToF|
|ET_SETTING_16<br>#49 · idx9<br>ToF<br>H>FLL|1280×3381<br>1280:3381|—|1375<br>2910|22.909278 µs<br>T 43650.4/s<br>77.4563 ms|—<br>—<br>L₀ 2|VC0 · 0x2c<br>12b<br>1280×3381|—|—|—|—|—|—|301<br>K 0<br>E 16<br>ToF|
