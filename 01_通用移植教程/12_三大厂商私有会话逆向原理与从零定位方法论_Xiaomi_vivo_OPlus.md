# 12 · 三大厂商私有会话逆向原理与从零定位方法论

> [!IMPORTANT]
> **编写与阅读铁律。** 每条结论按「观察到的现象与约束 → 跨机型可追的锚点 → 排除分支的证据 → 最小验证闭环」展开。地址、位域、Camera ID、模式索引和结构步长都随样本记录。缺写入者、缺传感器表或缺干净态实测时，把断点留在缺证据的那一层。[00 · 通用逆向与排障方法论](00_逆向思维链与跨机型排障方法论.md)

从一项可量化的目标开始，例如「同一颗潜望长焦让普通应用收到一帧满幅 200 MP RAW」或「主摄把片上融合 RAW14 交付到 RAW16 缓冲」。先读第二节建立证据表，再按厂商定位第一处分歧。已有失败日志时，可直接从第六节的复查锚点回溯。

全文用三种标签标注来源。`[固件静态反汇编已证实]` 表示在指明的样本上能复查读取、写回、分支或调用。`[应用源码/开源文档记录]` 表示应用提交逻辑、公开工程记录或其中注明的实机观察，运行结果限定在原记录的设备和条件。`[未闭合断点/缺少二进制]` 表示赋值链、样本或现场证据待补。静态细节以 Astra 6.3 实证报告、PD2454 总表、补充的 `libcameraservice.so` 反汇编，以及本轮对小米 17U `OS4.0.9.0.XPACNXM` 与一加 13 `PJZ110` 的 `camera.qcom.core.so` / `camera.qcom.sm8850.so` / `libcamxhwlfrontend.so` / `libchifeature2.so` / `libchicore.so` 静态反汇编为准。开源对照固定为 `adityawarmanfw/rawr` commit `2acf16ab`。本文引用的地址为相应 ELF 的虚拟地址（VA）。

## 一、三厂私有会话架构总览与本质差异

| 样本 | 会话入口与主要决策 | 下游选模与第一处典型限制 | 可跨机型复查的锚点 |
|---|---|---|---|
| Xiaomi 15 Ultra / 17 Ultra，Mivi | `VendorOpMode`、角色、场景、`CameraUser` 匹配内部流配置。每路 `stream_use_case` 再参与 CHI 的 XCFA/重排判断 | 15U/17U 的 `current_mode` 均已穷举，零处写 `DesiredSensorMode.forceMode`。17U 光变 debug 键在 `camera.qcom.core.so` 直接消费（无包名/Root 门限），SM8850 MCTFE/MCIFE 以 `+0xC = 14016 px` 限宽 | `isAlgoStreamConfigMode`、流配置解析器、`GetXCFASensorModeIndexForStream`、`camxzoom.cpp`、`FetchSensorInfo` |
| vivo X200 Ultra / X300 Ultra，VCF/VCH | CameraService 客户端分类，VCF 选流拓扑，VCH 解释会话键。PD2454 以 `0xF0xx` 控制码和高位位域配合 selector 规则 | PD2454 的 `forceSensorMode` 可直接返回物理模式记录。MotionCam RAW16 DCG 另受 IFE 输入几何限制 | `configureStreamsLocked`、`GetConfigParameters`、`FindBestSensorModeForVivoCamera`、尺寸失配日志 |
| OnePlus 13 / Find X8 Ultra / Find X9 Ultra，OPlus | SDK 与 Extension 是两条分类路径。OP13 的 OEM 配置独立构造强制选模 metadata | OP13 CHI 读取 `ForceSensorModeInfo`，MCTFE 按 `+0x100 = 14016 px`（`2×7008`）拒绝超宽 IPP 输入。X9U 50 MP 应用配方使用 still 工程键 | VendorTag 导出表、`UpdateSensorModeMetadata`、`FindBestSensorMode`、`FetchSensorInfo`、`libcamxhwlfrontend.so` |

```mermaid
flowchart TD
    A["Camera2 / NDK 应用：会话参数、逐帧请求、输出流"] --> S["CameraService / Provider：设备访问与会话分派"]
    S --> X["Xiaomi Mivi：opMode、角色、场景、CameraUser"]
    S --> V["vivo VCF / VCH：AppType、SceneMode、Session Keys"]
    S --> O["OPlus OEM：SDK / Extension 分类与场景配置"]
    X --> XC["CHI：内部流提示、XCFA 与期望模式"]
    V --> VC["CHI：forceSensorMode 或 selector 规则"]
    O --> OC["CHI：ForceSensorModeInfo 与能力分派"]
    XC --> M["选中的物理镜头模式：索引、窗口、VC / DT"]
    VC --> M
    OC --> M
    M --> I["ISP / IFE / MCTFE：输入几何与图拓扑校验"]
    I --> R["输出缓冲与 CaptureResult：按帧配对"]
```

图中的箭头表示决策依赖。`opMode` 属于整场会话，`stream_use_case` 属于某一输出，`usage` 描述缓冲用法。三者都可能参与选路，每个值都要在自身的入口和消费者处复查。

## 二、不看现成项目也能推出的通用逆向思维链

### 2.1 先用现象决定从哪一端查

1. **记录最小可比较现象。** 保存构建指纹、应用身份、Camera2 ID 与物理镜头、标准工作会话的流表、请求模板和一帧 RAW。目标档固定照明、构图与曝光条件。若枚举阶段缺目标尺寸，先查静态流表与过滤。若配置失败，先找会话参数和流组合。若配置成功却收不到帧，优先查选模、节点判定和输出回调。
2. **正向追踪输入。** 从固件的明文配置列名、运行日志和导出符号出发，用 `llvm-readelf -Ws` 定位导出，用 `llvm-objdump -d -C` 看交叉引用与读写宽度。按「section / leaf → 注册类型与数量 → 运行时 ID 或缓存 → 回读值 → 状态或结构字段」记录。用 ELF 段、重定位、调用者或 `.eh_frame` 校对函数边界，尤其是剥符号的库。
3. **反向追踪结果。** 从模式数组索引、尺寸错误或图节点向上回溯。记下调用者传的指针、表步长、范围判断、能力位，以及最终选择的索引来自哪个字段。正反两端能在同一字段、同一对象或同一参数上会合，才能给整条赋值链盖章。
4. **用分歧位置排除候选。** 只见 tag ID 被追加，排除「已经读取请求值」。出现实际模式高 `2632` 而请求高 `3072`，优先复查尺寸硬条件。缓冲宽高正确却只有角落有像素，优先查回落、裁切与重处理。每次 A/B 只改一个键、作用域、目标流或状态，把结果落在下文六层验收表。

### 2.2 同名 `sensorMode` 的五种含义

| 含义 | 怎么认 | 能证明到哪里 |
|---|---|---|
| 物理传感器模式 | 模组对应模式数组，索引有范围检查，记录含窗口、LLP/FLL、CSI VC/DT、寄存器 | 底表支持的读出候选。该帧实际生效要与运行时模式关联 |
| 逻辑/会话模式 | `opMode`、场景枚举、逻辑 ID 或管线 Usecase 的分派值 | 某个流或会话入口被选择 |
| Tuning mode | 值被传入 `FillTuningModeData` 等参数构造器 | 选中的 ISP/算法调参类别 |
| AISP/selector 分类 | `aispsensormodesettings.json` 或 `sensormode-selector/*.json` 按场景、能力与条件归类 | 期望模式或候选条件。物理几何与时序回到 QTI SensorModule BIN 等底表核实 |
| 后处理策略模式 | policy 写 metadata，adapter / 离线节点读取，如 `com.xiaomi.ext.control.policy.sensorMode` | 后处理按哪个策略解释或生成输出 |

### 2.3 四种 metadata 动作

| 动作 | 静态锚点 | 经常误判到哪一步 |
|---|---|---|
| 注册描述符 | `chi_hal_query_vendertag`、section 数量、名称指针、`type/count` | 声明存在，仍需追公开过滤和作用域 |
| 宣告可用键 | 静态池追加 ID 到 `AVAILABLE_REQUEST_KEYS` 或 `AVAILABLE_SESSION_KEYS` | 只写 ID 的代码不能说明值怎样消费 |
| 解析与读取 | section/leaf 查 ID、缓存、`find_camera_metadata_entry` 后解引用，确认缓冲和 `ldrb`/`ldr` 等 | 查 ID 与读取请求值是两个动作，读取值之后还要追它流向哪里 |
| 写入或覆盖 | 应用 setter、OEM 的 `add/update_camera_metadata_entry`、结果回写 | 区分写入对象、阶段和先后次序，追下一个消费者是否收到了最终值 |

同一个 key 可以在配置、repeating、拍照和结果中分别出现。对比 Session Parameters 与实际下发的 repeating/still，核模板默认项、物理相机作用域、框架过滤与覆盖顺序。应用 setter 返回成功只完成应用侧写入。

### 2.4 四个反模式与防漏搜

| 反模式 | 复查手段 | 本章实证 |
|---|---|---|
| 连续字符串零命中就断言没有包名比较 | 从读取点回查 `mov`/`movk`、短块比较和长度判断，按小端顺序还原字节 | 小米 15U 将 `com.android.camera` 拆成三块立即数 |
| 只搜完整 vendor tag | 独立搜 section 与 leaf，找 `adrp/add` 指针和表项，再交叉验证类型及消费者 | `sensor_meta_data` 与 `current_mode`、`com.oplus` 与 `engineercamera.agingtest.mode.select` |
| 只沿字符串交叉引用找消费者 | 从构造器恢复缓存基址、步长与索引公式，用除法反推内部枚举，搜枚举作为参数的调用点 | OP13 OEM `0x39`、`0x63` 与 CHI `0x95` 是各自的内部槽号 |
| 用扩展名认格式，JSON 失败就丢弃 | 先看头部和长度，再按明文、Protobuf、待识别容器分类。以加载者和解析入口为下一步 | OP13 两个 `.json` 以 `01 01` 开头。文件头只支持「样本并非普通 JSON」 |

### 2.5 六层验收模型

| 层 | 最小证据 | 何时停止外推 |
|---|---|---|
| 1 静态证据 | 样本版本、库与 VA、注册类型、读取和赋值点、适用分支。物理模式另记底表来源 | 只有分类表、只读到值或只见邻近符号时，卡在相应节点 |
| 2 运行时提交 | 实际 `opMode`、每路尺寸/格式/usage/useCase、会话参数、repeating 与 still 的最终 tag/type/count/value/targets | setter 成功仍需查 framework 之后的有效数据 |
| 3 HAL 接受 | 会话配置返回，首个结果、节点/管线选择、错误日志，关联同一镜头和帧号 | 配置成功但拍照回调失败，分别标记 |
| 4 图像交付 | 匹配 timestamp 的缓冲与结果，记录尺寸、stride、有效区域、CFA，排除角落回落、空行与插值 | 文件分辨率或 reader 请求尺寸单独不足 |
| 5 物理读出 | 该帧的物理镜头与模式，和底表的窗口、CSI VC/DT、位宽、曝光关系交叉验证。必要时加视场、码值步进与饱和/增益对照 | `RAW16` 容器、静态白位 `16383`、结果单个 enum 都不能独立证明片上 RAW14 DCG |
| 6 无 Root 干净态 | 普通签名、普通权限、原厂构建与库，无补丁、无残留实验属性或全局 gate。冷启动复现目标层并验证退出后的基线恢复 | 受补丁或历史状态帮助的结果单列，失败也保存原日志和第一处分歧 |

最小闭环按「默认路径 A → 仅改一项的目标路径 B → 恢复 A」采集，并记录三次实际提交与结果。全尺寸核四角和细节，ISZ 核中心视场与采样，DCG 核融合或分 VC 与码值。同一条件下重复首帧和连续帧，分开记录「明确拒绝」「有缓冲但回落」和「缺少观测点」。[08 · 实测与故障定位](08_实测与故障定位.md)

## 三、小米（Mivi）逆向原理与从零定位

### 3.1 现象与约束

`[应用源码/开源文档记录]` 15U 与 17U 的 50 MP profile 均未显式设置 `opMode`，应用默认值为 `0`。15U 的 14/69/95 mm 采用全尺寸 live RAW 和小 YUV companion，95 mm 另带 JPEG。23 mm 则保留小 RAW 取景，用另一条大 RAW 拍照。17U 的六条 200 MP 配置才显式用 `opMode=0x9004`，均为 Camera ID `4`、小 RAW10 `4080×3072`、大 RAW10 `16320×12288`、photo useCase `0x80103` 与 PRIVATE `1440×1080` companion（`usage=0x100`、targeted）。六条都未提交 `current_mode`。同一 200 MP reader 可经应用输出为 full、50 MP 或 25 MP，保存尺寸另记。

在 `rawr` 中，设置非零 opMode 或输出 useCase 会让 `cameraApi: auto` 选择 Java Camera2，分别经 `SessionConfiguration` 与 `OutputConfiguration.setStreamUseCase` 提交。用 NDK 会话对照时先核对这两个输入实际有没有提交。15U 实证样本的 SHA-256 前缀为 core `1c629f6bfdae`、policy `70734b2e89dc`、CHI override `f6567d5db68c`；17U（`nezha`，`OS4.0.9.0.XPACNXM`）实证样本的 SHA-256 前缀为 `camera.qcom.core.so` `19f8e51d636f`、`camera.qcom.sm8850.so` `1285648b2d96`、`libcamxhwlfrontend.so` `3b0150784093`、`libchifeature2.so` `0de0ff64c191`、`libchicore.so` `2493ffd6ae27`，可用于对地址前核版。

观察到 50 MP 与 200 MP 共用 reader 的 use case，却用不同的会话条件，就有必要分别定位**整场分类、每路流解释、每帧触发**。诊断时把 repeating RAW、大 RAW 和 companion 分别列出来。17U 200 MP 的 `includePreview=false` 让 still 跳过小 RAW，仍向大 RAW 和 targeted companion 发请求。`ignoreLostCompanion` 允许缺少伴随缓冲时继续收有效 RAW，不能证明配置阶段可去掉副流。

### 3.2 跨机型锚点与从零搜索路径

1. **从流配置回到运行中的查询。** `[固件静态反汇编已证实]` 15U `odm/etc_camera/xiaomi/mivivendorstreamconfig.json` 的 `0x9004 / SuperHD` 行按 `RoleIds` `[0]`、`[20,21]`、`[23]` 分组，普通全尺寸 RAW 行为 `format=37`、`usage=3`、`stream_use_case=524547 (0x80103)`。长焦/特殊角色组另有 `isSuperRemosaic=true` 的 `200M` 行，use case `524549 (0x80105)`。先搜 `VendorOpMode`、`MialgoOpMode`、`RoleIds`、`CameraUser` 与 `stream_use_case`，再沿文件名模板引用 `0x213d28` 找 `libmicamera_hal_core.so` 的 `MiviSettings::parseAllStreamConfigInfo @ 0x21d9c8`。`usage`、`stream_use_case`、`isRemosaic`、`isSuperRemosaic` 分别在 `0x221fe8`、`0x222544`、`0x223560`、`0x223814` 处有字段引用。`libmicamera_hal_policy.so` 的 `DeviceSessionPolicy::buildVendorConfiguration @ 0x47c1c` 在 `0x485b4–0x485ec` 组合 opMode、role、场景和 cameraUser，查 core 的 `getStreamConfigInfo @ 0x22bd70`。17U 新固件的 `mivivendorstreamconfig.json` 中，`0x9004 / SuperHD` 与 `0x9007 / ManualSuperHD` 的 200M `isSuperRemosaic` 流均为 `0x80106`，常规全尺寸 remosaic 为 `0x80103`。最后沿流属性到 CHI：15U `UsecaseSelector::IsXCFASensorModeSupported @ 0x69f7b0` 在 `0x69f890` / `0x69f90c` 分别识别 `0x80105` / `0x80103`；17U `UsecaseSelector::GetXCFASnapshotStreamList @ 0x70bf90` 于 `0x70c934` 直接放行 `0x80103`，另检查 `0x80104`（受 `[settings+0x548]` 控制）与 `0x80110`。17U 该函数未见 `0x80105` / `0x80106` 的立即数比较。
2. **查算法会话入口，有包名比较时还原两条路径。** `[固件静态反汇编已证实]` 从 `com.xiaomi.sessionparams.clientName` 的引用 `0x410064` 进入 `VendorCameraSession::isAlgoStreamConfigMode @ 0x40ffe0`。在 `0x41010c` 找到长度 `0x12`，`0x410124–0x410158` 由 `mov`/`movk` 拼 `0x72646e612e6d6f63`、`0x656d61632e64696f`、`0x6172`，小端解出 `com.andr`、`oid.came`、`ra`。字段缺失时 `0x410080` 转到 opMode 检查，`0x410260–0x410268` 判断 `(opMode & 0xfffffff0) == 0x9000`，`0x9004` 可命中。`createSession` 在 `0x4099d0` 调用并消费分类结果。换样本先找这个会话分支及其输入来源，再查有没有额外的身份条件。
3. **从 `current_mode` 追值，再从物理选模反向找写入者。** `[固件静态反汇编已证实]` 15U `com.qti.chi.override.so` 将 `org.codeaurora.qcamera3.sensor_meta_data` 与 `current_mode` 分开存放（`0x70570` / `0xe018e`），描述符为 `INT32 × 1`。全库对字符串 ID 的 `adrp+add` 引用仅三处：`0x4539a4` 构造器缓存 ID 到 `+0x558`，`0x2fa684` 由 `FillInputZoomMetadata` 读取并写 `+0x1a8`，以及 `0x590474`。缓存槽 `ldr w*, [x*, #0x558]` 仅六处：`0x15ccac` 的 `GetSensorModeIndex`、`0x1b8488` 的 `UpdateSensorMode`（反向把 `ChiSensorModeInfo+0x4` 写回 `current_mode`）、`0x596cd8/0x596cf8` 的 `Usecase::UpdateSensorModeIndex`，以及 `0x596f78/0x596f94` 的 `Usecase::GetSensorModeIndex`。后两函数的唯一调用点分别为 `0x65a7b8`、`0x65b63c`，后者进入 `FillTuningModeData`。17U 拆分后的 `libchicore.so::ChiVendorTagCache::GetVendorTagId @ 0xbf30`（表基址 `0x14270`、步长 `0x18`）将 `current_mode` 编为枚举 `6`；`libchifeature2.so` 全库仅 7 处调用 `GetVendorTagId(6)`（`0x175cc4/0x175cec` `ChiFeature2Base::GetSensorModeIndex`、`0x1d7bc8` `ChiFeature2Base::UpdateSensorMode` 反向写回、`0x625454/0x6254a8` `Usecase::UpdateSensorModeIndex`、`0x6cf698/0x6cf6c0` `Usecase::GetSensorModeIndex`）外加 1 处字符串引用（`0x312e00` `FillInputZoomMetadata` 写 `+0x1b4`）；`camera.qcom.core.so` 仅 3 处引用 `current_mode`（`0x229a15`：`0x55600c` `VendorTagManager` 查表、`0x15aa3b0`/`0x15b0550` StatsUtil 与结果追踪）。两代全库穷举均零处将 `current_mode` 写入 `DesiredSensorMode+0x28`。独立选模仍由 `GetMiDesireSensorMode`（15U `0x5d87c0`）写该字段、`FindBestSensorMode`（15U `0x54fab4`）读取并按步长取物理模式数组；静态路径内两者无赋值会合。
4. **追 remosaic 的阶段与实际分支。** `[固件静态反汇编已证实]` 15U 的 `xiaomi.remosaic.enabled` 在 CHI 拆成 `xiaomi.remosaic` 和 `enabled` 注册。`ChiMulticameraBase::CreateUsecaseRequestObjectInputParam` 先于 `0x5006b8–0x5006c0` 检查 `0x9004`，再于 `0x500778–0x500794` 通过 `ldrb` 比较首字节为 `1`，进入 `setLastXCFASnapId`。`RemosaicMfnrPhotographer::applyDependencySettings` 在 `0xbefd4–0xbefec` 按名查 tag 并写 BYTE。`enabled`、`mode`、`com.xiaomi.control.qcfa.isSuperRemosaic` 分别追踪。`[应用源码/开源文档记录]` 17U 200 MP repeating 写 `enabled=0`，still 先应用 request-scope 的 `0` 再用 still-scope 的 `1` 覆盖。15U 的静态分支解释了这种时序设计的用途。17U 的消费者还要用对应固件确认。

### 3.3 排除其他解释，保留未闭合断点

| 容易混用的证据 | 判别与下一处锚点 |
|---|---|
| `0x80105`、`0x80106`、`0x80103` | 15U Mivi 内部 200M 行是 `0x80105`。17U 新固件中 `0x9004/0x9007` 的 200M 流为 `0x80106`，常规全尺寸 remosaic 为 `0x80103`；CHI XCFA 快照列表直接放行 `0x80103`。应用 200 MP reader 的 `0x80103` 与 Mivi 内部 200M 流是不同层级 |
| `0x100003` 的位义 | `[固件静态反汇编已证实]` 15U `libmicamera_aidl_device.so` 的 `BufferUsage` 字符串转换 `0x311a8` 显示 `0x100003` 由 `RENDERSCRIPT (0x100000)` 与 `CPU_READ_OFTEN (0x3)` 按位或得到，`CAMERA_OUTPUT` 单独是 `0x20000`（`0x31280`）。`0x1100003` 再加 `GPU_DATA_BUFFER (0x1000000)`，`0x100` 是 `GPU_TEXTURE`。应用传入的 usage 与生产者协商后的实际 usage 分别记录 |
| 看到包名常数就断定身份必需 | 比较对象是 `clientName` metadata。缺项分支可凭 `0x9004` 分类，所见片段没有查 UID 或签名。会话分类之后还要过流组合与设备可见性 |
| 把 `current_mode` 当作 `forceMode` 的别名 | `[固件静态反汇编已证实]` 15U 与 17U 两代均已完成全库穷举（15U 缓存槽 6 处 + 字符串 3 处；17U `libchifeature2.so` `GetVendorTagId(6)` 7 处 + `FillInputZoomMetadata @ 0x312e00` + `camera.qcom.core.so` 3 处），存在 `UpdateSensorMode` 反向写回 metadata，但静态库内均零处写入 `DesiredSensorMode+0x28`。`ChiMcxStaticPolicy::GetSensorModeListByVendorTag @ 0x43ad70` 消费的是 `CustomizedSensorModeInfo`，不能连接这两端 |
| 15U/17U companion 的 `1440×1080` 是硬条件 | `[固件静态反汇编已证实]` 两机 `mivivendorstreamconfig.json` 均无 `1440` / `1080`。15U core 对 BLOB/JPEG 有 `w>=1440 && h>=1080` 合并判断，CHI 另有 1440×1080 / 1920×1080 槽位类型 2、4080×2304 类型 4 与归一化分支；17U CHI 同样识别 1440×1080 / 1920×1080 类型 2，另有 2816×1584 类型 5。未证实这是 0x9004 的 200MP 专用拒绝条件，必要性仍待单变量 A/B |
| 17U 光变 debug 键在 CHI 里找不到消费者就以为失效 | `[固件静态反汇编已证实]` 注册在 `libchifeature2.so`（section `0x779130→0x1054b4`、`zoomRatioDebugEnable` `0x77f090→0x9ed7e` INT32×1、`setZoomRatioCode` `0x77f0b0→0x597cf` FLOAT×1）与 `libchicore.so::CHICustomizeEntry @ 0xc928–0xc9e4`（枚举 `335/0x14f`、`336/0x150`），但真正消费者不在 CHI，而是直接落在 `odm/lib64/hw/camera.qcom.core.so`（源码 `camx-nezha/src/swl/sensor/camxzoom.cpp`）：`IsAppSetZoomRatioEnable @ 0x13a143c..0x13a1588` 查 `zoomRatioDebugEnable` 并读输入 metadata `INT32`（`0x13a1570`），**零包名/Root/UID 拦截**；非零后 `GetZoomRatioFromApp @ 0x13a15f4..0x13a210c` 读 `setZoomRatioCode` `FLOAT`（`0x13a20a0`），以 `±1e-6f`（`0xb58637bd`）容差核对镜头标定范围 `[+0x48, +0x4c]`，再查马达目标步进表 `x1+0x24a8`（项数 `[x1+0x24a0]`）直接驱动连续光变潜望镜组。静态链路已全闭合，无 Root 实机反馈单列第 6 层 |
| 用 AISP 补底表，或用 RAW16 证明 DCG14 | `[固件静态反汇编已证实]` 15U `qti-chromatix-v5` BIN 已重解且 CRC32 OK。LYT900 与 S5KHP9 的 ofilm/semco 双供表一致，HP9 `M10` 是双流 `SPLIT_DXG_2X10B`、`DCG_Type19`，不是单路 RAW14。17U 新固件 `qti-chromatix-v6` 的 7/7 BIN CRC64 OK，覆盖主摄、超广、长焦与前摄。细节见各机型底表归档 |

15U 的 `rawr` `current_mode` 与物理 BIN 模式索引逐项吻合：主摄 `0→LYT900 M00`（8192×6144、RAW10、约30 fps）及 `3→M03`（4096×3072、RAW10、单流 ISZ/CROP）；超广 `0→S5KJN5 M00`（8192×6144、约15.1 fps），3× `0→IMX858 M00`（8192×6144、约12 fps）；HP9 `1→M01`（8160×6144、约24.1 fps）、`10→M10`（4080×3072、双流 `SPLIT_DXG_2X10B` / `DCG_Type19`、约30.1 fps）、`38/39→M38/M39`（单流 ISZ/CROP、约30 fps）；前摄 `OV32B40 M01` 为 3264×2448、约30.1 fps，M00 为 6528×4896、约15 fps。主摄 M03 是 ISZ/CROP，不是 HW remosaic。15U 底层 BIN 已完成对账，逐模式 VC/DT 与精确 crop 仍待细表补列。17U 已核验 7/7 `qti-chromatix-v6` BIN（CRC64 OK），含 `ovx10500u_wide` 四份（含 as1、ofilm/semco 双供）、`s5kjn5_ultra`、`s5khpe_tele`、`ov50m_front`，同时在 `odm/lib64/hw/camera.qcom.sm8850.so` 与 `odm/lib64/libcamxhwlfrontend.so` 中闭合了 SM8850 限宽链路：`MCTFENode::FetchSensorInfo(int) @ 0x26bd40` 先以 `[x19, #0xb24] == 1` 放行 RDI-only（`0x26be5c–0x26be64`），再取 `m_pHWStaticCaps = [x19, #0x5b0]` 并加载 **`+0xC`**（`0x26be68–0x26be6c`），与模式闭区间宽度 `[x5+0x32c] - [x5+0x328] + 1` 比较，超限打印行号 `4742` `IPP Path input width(%d) is Out-of limit:%d, Only RDIONLY usecase support` 并返回 `1`；`MCIFENode::FetchSensorInfo() @ 0x25f010` 同样读 `[x19, #0x940]` 的 **`+0xC`**（`0x25f240`，行号 `3335`，RDI-only 标志在 `[x19, #0x3c4]`）。其上限由 `libcamxhwlfrontend.so` 中 Titan `0xa0707 / 0xa0800` 的 `GetHWStaticCaps @ 0x1c2bf0`（`0x1c2d40` `mov x10, #0x36c0` → `0x1c2db0` `stur x10, [x1, #0xc]`）硬编码为 **`14016 px`（`0x36c0`）**，与下文 OP13 SM8750 的 `+0x100 = 14016 px` 数值完全一致，实证 `+0x100 → +0xC` 是高通 SM8750 升至 SM8850 的 CamX 结构体跨代变更，而非小米或欧加的私有差异。

17U `isAlgoStreamConfigMode @ 0x5372f0` 与 15U 同构，于 `0x53751c–0x537558` 以 64 位立即数拼接 `com.android.camera`，连续明文搜索为零。`1440×1080` 在 15U JSON 中出现 0 次；`libmicamera_hal_core.so::mihal::updataMergedStaticInfo @ 0x157dfc–0x157e08` 对 BLOB/JPEG（`format==0x21`）做 `w>=1440 && h>=1080` 判断。CHI `ExtensionModule::InitializeOverrideSession` 于 `0x47cd08–0x47cd1c`、`0x47d128–0x47d190` 识别 1440×1080 / 1920×1080 槽位类型 2、4080×2304 类型 4，且有归一化至 1440×1080（`w16=2`）分支。17U JSON 同样 0 次；`libchifeature2.so::InitializeOverrideSession @ 0x50a510–0x50a54c` 识别 1440×1080 / 1920×1080 类型 2 与 2816×1584 类型 5。两机均未证实这是 `0x9004` 200MP 专用硬拒绝条件，必要性仍待单变量实机 A/B。

### 3.4 最小验证闭环与 15 分钟检索 SOP

| 验收层 | 小米最小取证 |
|---|---|
| 静态证据 | 记录上述 Mivi 解析/查询、CHI 判断与 15U/17U 各自的输入证据。模式寄存器只用同版底表复查 |
| 运行时提交 | 固定镜头、opMode 和 photo useCase，逐个测试 companion 尺寸、是否 targeted、是否保留。另开一组固定流拓扑只比较 still `remosaic` 值。各组保存 session/repeating/still 的格式、usage 与 target 集合 |
| HAL 接受 | 对齐 configure 返回、首帧、拍照结果、丢失副流和 XCFA 状态。用图拓扑确认宽度限制在哪条路径上，区分 RDI 与 IPP |
| 图像交付 | 200 MP 先验 `16320×12288` 输入缓冲和有效区域，再验 app 保存尺寸。50 MP live 和 still 分开比较，各自保留 timestamp 与 companion 回调 |
| 物理读出 | 15U/17U 以同版 BIN 对账模式、窗口与 VC/DT；17U `camera.qcom.sm8850.so` 的 `MCTFENode::FetchSensorInfo @ 0x26bd40` / `MCIFENode::FetchSensorInfo @ 0x25f010` 及 `libcamxhwlfrontend.so @ 0x1c2bf0` 已闭合 `+0xC = 14016 px`，200 MP（`16320 px`）必走 RDI-only 或受 IPP 限宽拦截 |
| 无 Root 干净态 | 用普通签名枚举 `2/3/4` 等目标 ID 并做冷启动、首次和重复拍照。2026-12-09 的旧归档曾见普通诊断应用仅列 `0/1`，历史 `0x9002` 项目有实验态残留。2026-12-18 的 `rawr` 提交支持「应用配方无补丁步骤」，本轮只读核查未取得全套干净态交付 |

**15 分钟 SOP。** `0–2` 分钟记录固件/库指纹，跑 `ocs_atlas.py scan` 盘点底表，写清 Camera2 ID、Mivi RoleId 和 AISP PhysicalId。`2–5` 分钟以底表找窗口与 VC/DT 候选，再查 AISP 分类。`5–8` 分钟从 `VendorOpMode` 与 `stream_use_case` 走到 parser 和 policy。`8–11` 分钟恢复 `current_mode` 和 remosaic 的注册、读写与直接使用者，并搜 `isAlgoStreamConfigMode` 的立即数。`11–13` 分钟查 usage、targets 和限宽日志。`13–15` 分钟标记六层证据，并写下一次单变量 A/B。开源提交侧对照见 `app/src/main/cpp/camera/profiles/xiaomi_15_ultra.json`、`app/src/main/cpp/camera/profiles/xiaomi_17_ultra.json`、`app/src/main/cpp/camera/CameraDeviceSession.cpp` 与 `docs/camera-recipes.md`。两代 `isAlgoStreamConfigMode` 均将 `com.android.camera` 拆成 64 位立即数拼接，连续明文搜索为零不能排除该判断。

## 四、vivo（VCF/VCH）逆向原理与从零定位

### 4.1 现象与约束

PD2454 的场景数量远多于可识别的私有 opMode 数量。与此相符，X200U 选中 DCG 模式后，MotionCam 的 RAW_SENSOR 仍可在 IFE 配置阶段失败。`[应用源码/开源文档记录]` X300U 的 MotionCam 对照可交付 4:3 RAW16 DCG，相关模式具备 4:3 RAW14 读出。另一个问题是 full-size still。`rawr` 的 V2454DA 路径通过分类 gate 与独立拍照会话交付，而 V2562 的 X300U 记录还需要低增益 decision frame。两套实测分别限定在各自的固件和应用。

### 4.2 跨机型锚点与从零搜索路径

1. **跟 opMode 实参到第一个消费者，再清点场景入口。** `[固件静态反汇编已证实]` PD2454 的 VCF `convertFromAidl` 透传 `operationMode`。从 CHI `InitializeOverrideSession` 反查，主控制码为标准 `0/1`、`0xF001`（刷新 AppType）、`0xF002`、`0xF010`、`0xF040`（FSR）、`0xF080`（高速批处理），另有 `0xF120`（内部 NIS）。`0x3d927c` 保存原 32 位值，`0x3da264` 用 `ubfx` 取 `bits[19:16]`。该 4 位字段非零时对应 `modeIdx = ((opMode >> 16) & 0xF) - 1`，覆盖 `M00–M14` 并检验范围。`0x3d9d88` / `0x3da258` 表明该分支还要求带视频编码 usage 的视频流。只搜 `0x80xx` 会漏掉大部分场景，PD2454 总表用「95%」形容这一漏搜规模，未列出精确漏搜比例的计数口径。零星 `0x8002` / `0x8003` 命中要看寄存器来源，它们在该样本中可属于其他字段。
2. **从配置名与注册器补齐真正的场景决策。** `[固件静态反汇编已证实]` 从 VCF 流配置找到 `StreamConfigInfo.xml` 的 65 个 `SceneMode`，它控制流拓扑。`libvchinterface.so` 的 `VchStaticInfo::SetVivoCustomAvailableSessionKeys @ 0xA4A00` 宣告 68 个 Session Keys，用 `GetConfigParameters` 追 `current_ui_module`、`ultra_highresolution`、`EnableDCGHDR` 等输入。跟到 `libVivoModeSelector.so` 的 `app_types[]` 和 `PD2454.json` 320 条规则，核对 AppType、UI、尺寸比例、fps 与输出候选，`SensorModeSelector` 的 133 项再用属性匹配模式。`DEFAULT` 与微信/快手/抖音的自动 DCG 注入分支有区别，其掩码为 `0x0000_0008_0000_0300`。`PD2454.json` 是上层决策表，物理几何另查底表。
3. **在 CameraService 中追 provider key 的分派。** `[固件静态反汇编已证实]` 以下地址来自 **X200 Ultra `PD2454` `libcameraservice.so`**。`Camera3Device::configureStreamsLocked (0x2f69f8..0x2f9758)` 分别于 `0x2f8384` 调 `VivoUtils::setUseVivoCamera(packageName, sessionParams, ...)`、于 `0x2f83c0` 调 `Camera3Device::setUseVivoCamera() (0x2fb3e8..0x2fb744)`。后者在 `0x2fb44c` 调 `IVivoCameraProvider::tryGetService("default")`，`0x2fb494` 走 vtable `+0x98` 读 `getInfo(0x28)`，即 key `40`。`0x2fb518..0x2fb51c` 比较 `w22` 与 `1`，不等跳 `0x2fb5cc`。相等分支在 `0x2fb53c..0x2fb544` 写 `setValue(1, 1)`，在 `0x2fb570..0x2fb578` 写 `setValue(33, 1)`。另一分支于 `0x2fb5d0` 调 `VivoUtils::findAppType` 并写 key `1`，于 `0x2fb610` 调 `VivoUtils::findVCFAppType` 并写 key `33`。从 `configureStreamsLocked` 调用者和虚表读写回查，可定位「输入覆盖 → AppType / VCFAppType」，整数键属于 provider 存储。
4. **正向追强制值，反向追模式数组。** `[固件静态反汇编已证实]` `camera.qcom.so @ 0x505398 / 0x92e6a0` 的过滤表公开 `vivo.control.forceSensorMode`，VCH 将其作为 Session Key 宣告（表索引 `[39]`）。从 `convertFromAidl` 经 `StreamHandlerBase::generateConfigInfo @ 0x350d8`、`StreamHandlerQcomBase::getSessionParams`、`DataConverter::convertToLegacy @ 0x24e8a4`、`OfflineInterfaceHelper_V2::createAndroidMetadata` 进入 `camera3_stream_configuration->session_parameters`。CHI 在 `InitializeOverrideSession @ 0x3de4b8` 克隆，再由 `Pipeline::CreateDescriptor → FindBestSensorModeForVivoCamera @ 0x485650 → VChxSensorModeSelectHelper::FindBestSensorMode` 消费。`0x4919e8` 读 `INT32`，合法索引直接取对应模式，优先于 `FindBestSensorModeForThirdPartyApp`，该直取分支未检查 AppType、UI 或 HDR 参数。值哪怕已通过范围检查，后面还有图与几何约束。

### 4.3 排除错误解释，选择适用的拍照与 RAW 路径

- **分类 gate 与固定模式是两类输入。** `[应用源码/开源文档记录]` `vivoFullSize` 反射 `android.hardware.vivocamera.VivoCameraManager.getInstance()` 的 `getInfo(int)` / `setValue(int, int)`，仅改 key `40` 并恢复原值，key `1` 与 `33` 在上述 PD2454 CameraService 分派中写入。`vivoFullSizeVcf` 才额外写 `33=2`，配置过程中可能再被框架改写。`[未闭合断点/缺少二进制]` X300U 官方升级接口已探测到 `16.0.19.10 → 16.0.22.11 → 17.1.15.4` 增量差分包（ZUCCHINI/SOURCE_COPY），常规 `isfull=true` 版本探测返回 `retcode=210`，尚未取得公开全量包。因此 X300U `libcameraservice.so` 的反汇编与调用者链仍待补；PD2454 的 `0x2fb3e8` 不可搬作 X300U 证据。
- **PD2454 RAW16 DCG 的硬断点在几何校验。** `[固件静态反汇编已证实]` `camera.qcom.sm8750.so @ 0x478a60..0x478a70` 计算物理高度 `lastLine - firstLine + 1`，`0x478a68` 与 RAW 输入高度比较，`0x478a6c` 只放行严格相等。MotionCam 无 Root 记录中的主/超广 RAW_SENSOR 为 `4096×3072`，长焦为 `4080×3072`。目标 DCG 读出属于 16:10（如 `2632` / `2616` 行）或 16:9（如 `2304` / `2296` 行）一组，失败日志有 `Mismatch between input [4096 * 3072] and sensor dimensions[4096 * 2632]`。这里的「死锁」指公开流几何与可选 DCG 读出无交集，日志表明 IFE 直接拒绝。X300U 的 MotionCam 实机对照有匹配的 4:3 RAW14 DCG 读出，能通过同类几何约束。RAW 直出应与 YUV/ISP HDR 会话分测，后者允许裁切缩放，并另有 `EnableSHDR`、`EnableHDRDCGMode` 和 `numHDRexposure` 条件。双 VC 的 Split DCG 同样需要独立验证，单路 RAW16 reader 不会自动融合两路 RAW10。[PD2454 总表 §7](../offline-mode-atlases/vivo-X200-Ultra/PD2454_厂商私有会话与无Root调起表.md)
- **X200U 的 full-size still 优先解决同场流冲突。** `[应用源码/开源文档记录]` V2454DA 在大输出与 viewfinder 同场配置时失败。`H14` / `Q35` / `Q85` / `F85` 均用 `vivoFullSize`、`separatePhotoSession: true`、`keepTemplateEntries`，`vivo.control.forceSensorMode` 为 INT32、`scope: still`，值依次 `0/4/1/0`。独立拍照会话使用自身输出和参数。`app/src/main/cpp/camera/CameraDeviceSession.cpp` 的独立会话路径可把 still 类键带进该拍照会话的 session parameters，和 MotionCam 将同键显式设置为 Session Key 的路径相容。`keepTemplateEntries` 保留 AE 曝光、帧长、AF/AE 区域等模板项。开源记录的首帧 provider 崩溃与清除模板项相伴，不能用这个现象推断传感器模式缺失。F85 的 `16320×12288` photo reader 以 `photoOutput: reduced` 输出 50 MP Bayer，要分别验输入与输出。
- **X300U decision frame 解决的是按增益决策与拍照时序。** `[应用源码/开源文档记录]` V2562 的 F35/F85 由低增益、`com.vivo.current_ui_module=74` 的 YUV-only 预备帧触发决策，等决定帧的结果，再停 repeating，提交 still，最后恢复取景。实际验证用相反的预备帧增益能令相同 still 设置交付大图或回落到角落里的 binned 图。只调 still ISO 无法解释结果。文档记录预备帧 ISO ≤ 500 与 ≥ 519 两侧出现全尺寸和回落，把 UI 74 发给 RAW 取景还可触发设备错误。该序列用 `vcf.parameter.seamlessMode`、按时间戳配对的有效图像和恢复后的新取景帧验收。X200U 的独立会话和 X300U 的 decision frame 各自解决了已观测的故障。

### 4.4 最小验证闭环

| 验收层 | vivo 最小取证 |
|---|---|
| 静态证据 | 分列 PD2454 的 key `40/1/33`、68 键注册、`forceSensorMode` 透传及 IFE 相等比较。X300U service 汇编列为待补 |
| 运行时提交 | RAW 路径固定独立可见的单摄，记录实际尺寸与 `forceSensorMode` 的类型/作用域。full-size 测试分别比较 gate、独立会话、保留模板，每组只变一项。X300U 另取 decision、still 和恢复取景请求 |
| HAL 接受 | 读 gate acquired/configured 状态和 configure/first frame 回调。MotionCam 比较 4:3 默认模式和 DCG 模式的 IFE 参数，保留 `Mismatch` 原文。YUV 会话单独留 HDR 选择与配置结果 |
| 图像交付 | X200U 比较两种会话安排采到的 still。X300U 比较低/高增益 decision 的有效像素、回落区域、结果时间戳和新取景帧。DCG 的 YUV 与 RAW 交付分别记账 |
| 物理读出 | 以底表条目和实际物理模式匹配 ROI、VC/DT 与位宽。PD2454 主摄 `M12` 一路 `4096×2632` RAW14 与 `M09` 两路同尺寸 RAW10 是两种不同交付前的读出 |
| 无 Root 干净态 | 恢复全局 provider key，记录开前、配置后、关后取值及异常恢复，冷启普通签名分别复现。PD2454 无 Root MotionCam RAW16 DCG 的尺寸失败是已知边界，X300U 4:3 成功记录限定在对照机型和构建 |

应用侧可复查 `docs/vivo-fullres.md`、`docs/camera-recipes.md`、`app/src/main/cpp/camera/profiles/vivo_x200_ultra.json` 和 `app/src/main/kotlin/com/rawr/camera/integration/VendorCameraGate.kt`。固件交叉索引见 [PD2454 厂商私有会话与无 Root 调起表](../offline-mode-atlases/vivo-X200-Ultra/PD2454_厂商私有会话与无Root调起表.md)。

## 五、欧加（ColorOS / OPlus）逆向原理与从零定位

### 5.1 现象与约束

`[应用源码/开源文档记录]` X8U/X9U 的全尺寸配方共用两个 session 标签，50 MP 在 still 请求放工程选模值，X9U 200 MP 则去掉工程键，由大 RAW 流触发 mode 0。X9U 已测试 200 MP 路径还依赖 Root 与 MCTFE 限宽修改。`[固件静态反汇编已证实]` OP13 `PJZ110` 有同名工程键和同名限宽函数，但注册类型与结构偏移已有差异。这个组合提示至少要把分类、模式选择、下游限宽拆开验证。

OP13 实证样本的 SHA-256 前缀为 OEM `ba434dc25864`、CHI override `fc6ff5db4b5e`、QCOM `237478624a46`、SM8750 平台库 `9b0e6c78ae12`、`libcamxhwlfrontend.so` `4cfc104f9271`。

以下四条文件路径均相对于 `adityawarmanfw/rawr` commit `2acf16ab`。

| Profile 与样本 | 目标输出及工程值 | 会话与图像差异 |
|---|---|---|
| `app/src/main/cpp/camera/profiles/oppo_x8u.json`，`PKJ110` | H1x 从 RAW16 `4096×3072` 到 `8192×6144`，still `32`。2x/6x/12x 的 request 值 `5/22/5` | H1x 默认 Native，自动 companion，仍向预览输出。该拓扑只对应 X8U 配方 |
| `app/src/main/cpp/camera/profiles/oppo_x9u_50mp_native_raw.json` | H0.6/H1x/H3x/H10x 的 RAW10 still 值 `5/13/8/25`，H1x `8160×6128`，其余 `8192×6144`。另有 2x/6x/20x request 值 `15/45/9` | H 系列 Java/minimal，关闭 companion，双 RAW10，小流持续取景，大流交付 Quad 2×2 后由 app 重排。ISZ 配方是另一组请求 |
| `app/src/main/cpp/camera/profiles/oppo_x9u_50mp_remosaiced.json` | H0.6/H1x/H10x 的同尺寸 RAW10 still 值 `0/5/0`，H3x 的 remosaiced 候选 `7` 在开源记录中未成功 | 大流为 HAL remosaic 后的 Bayer。其余会话形状与 X9U 50 MP native 对照 |
| `app/src/main/cpp/camera/profiles/oppo_x9u_200mp.json` | 1xF `16320×12256`、3xF `16384×12288` RAW10，无 `agingtest` | Java/minimal、companion off、4×4 CFA。`includePreview=false` 仅改 still targets，repeating 可继续。已测试配置依赖外部限宽修改 |

三个 X9U 文件均匹配 `CPH2841`、`PMA110`、`PMA120`。它们的高像素 still 使用 photo usage `0x3`、两个 photo buffers，且未设置非零 Camera2 `opMode`。四个 profile 的高像素配方都用 SDK/Extension 分类键。读到 OP13 原厂照片 `0x8001` 的配置，只能用于那个配置入口的回溯。

### 5.2 从零恢复 SDK 与 Extension 双路径

1. **从注册入口找到字段与过滤表。** `[固件静态反汇编已证实]` OP13 `com.qti.chi.override.so` 导出 `chi_hal_query_vendertag @ 0x13c7a0`。返回的 `com.oplus` section 记录在 `0x6e55d8`，描述符数组在 `0x6e8f38`。描述符字段 `+0x00` 为 leaf 指针、`+0x08` 为类型、`+0x10` 为数量。`com.oplus.is.sdk.camera.package` 在 `0x6e8fb8` 为 BYTE×1，`com.oplus.is.from.extension` 在 `0x6e9f78` 为 INT32×1，`com.oplus.engineercamera.agingtest.mode.select` 在 `0x6eacf8` 为 BYTE×1。`camera.qcom.so` 的名称对表提供过滤与查找锚点，类型回到 CHI 描述符核对。
2. **SDK 路径。** 从 `is SDK camera` 或 `HandlePackageName` 日志回到 `camera.qcom.so` 的 `OnPreConfigureStreams @ 0x64ba40 → HandlePackageName @ 0x647f30`，查 ID 后在 `0x648774–0x64877c` 用 `ldrb` 取值并比较 `1`，结果进 `0x9ccadc` 的 SDK 状态。`LoadOPPackageName` 的下游分支与软件人脸检测相连。OEM `PreConfig` 则从 `GetVendorTagId(0x63)` 查到同一个名称，于 `0xfb59c` 读取 BYTE，并与 `LogicalCameraInfoMap`、额外状态及 `0x8001` / `0x8019` 会话条件联动。
3. **Extension 路径。** 从 `ExtensionPerflist`、`IsExtensionRequest`、`InputMetadataSectionTagExtension` 搜日志和消费者。OEM `IsExtensionRequest @ 0x10b228` 于 `0x10b30c` 用 `0x39` 查 Extension，`0x10b32c–0x10b330` 用 32 位值判断 `==1`，失败路径再查 SDK `0x63`。QCOM 的 AWB 读取路径在 `0x91da10–0x91da1c` 把值送入算法输入 `+0x48`。在 OEM 样本从基址 `0x140118` 按名称对步长 `0x10` 可复算这些索引。两类标签能影响策略，但以上写入结果流向 SDK/Extension 状态、性能与 AWB，证据没有延伸到模式数组或限宽字段。
4. **用类型回退日志核对应用侧。** `[应用源码/开源文档记录]` 四份 profile 中带 `agingtest` 的 X8U/X9U 配方声明为 INT32，OP13 本地 descriptor 是 BYTE。`app/src/main/cpp/camera/CameraKeyInjection.cpp` 先解析名字，再按「已缓存类型 → 声明类型 → BYTE、INT32、INT64、FLOAT、DOUBLE」去重尝试。首次声明 INT32 时一般先试 INT32 再试 BYTE，成功类型按运行时 tag ID 缓存。BYTE 只接受可表示的整数 `0–255`。`CAMERA_KEY_INJECTION ... attempts=` 给出 setter 的结果，配置提交与 HAL 消费另查。X9U 的 INT32 来自应用资料，本轮缺 X9U ELF 来复核其 OEM 登记类型。

### 5.3 OP13 已闭合的物理选模通道

先从 `FindBestSensorMode` 的第三个实参反追到 CHI，再从 `CameraHWConfiguration.config` 的 `[OemCamSeamlessSettingMap]` 正向追 OEM 写入。必须让两条线在同一个 tag 和同一段结构上会合。

| 链路 | `[固件静态反汇编已证实]` 的 OP13 复查锚点 |
|---|---|
| `OemCamSeamlessSettingMap` → OEM 读取 | `camera.oemlayer.so` 的单/多摄 `UpdateRTConfigStream` 于 `0xc2f5c` / `0xd2a60` 调 `UpdateSensorModeMetadata @ 0xc1988` / `0xcf458`。两路于 `0xc1a3c` / `0xcf4ac` 引用配置段，按场景条件、模组、feature mask 与 opMode 匹配，`MatchOpMode` 支持配置值 `0` 或匹配当前 opMode |
| → `ForceSensorModeInfo`（`0x104 B`，260 字节） | `0xc19bc–0xc19d0` 以 `0xff` 初始化 `0x104` 字节。布局为 4 字节头，加八组各 8 个 INT32 模式索引。组偏移 `+0x04/+0x24/+0x44/+0x64/+0x84/+0xa4/+0xc4/+0xe4` 对应 Normal、XCFA、IZOOM、IZOOM SFE、SHDR 2Exp/1Exp、IZOOM 2Exp/QBC 2Exp，`-1` 表示未指定。首字段的原始成员名未定 |
| → Qualcomm Session Parameter | OEM 表索引 `0x4b` 指向 `org.codeaurora.qcamera3.sessionParameters.ForceSensorMode`。单摄 `0xc1f74–0xc1f8c`、多摄 `0xcfc40–0xcfc58` 把 `0x104` 字节交给 `OverrideMetadata @ 0x84084`，由它 add/update metadata。`0x4b` 是 OEM 表索引，与字节数 `0x104` 无关 |
| → CHI 缓存 `0x95` → Pipeline | `ExtensionModule` 构造器把 section/name 存到 `+0x1300/+0x1308`，ID 槽 `+0x1310`。以 `+0x518` 为首槽和 `0x18` 为步长得 `(0x1310 - 0x518) / 0x18 = 0x95`，缓存位置 `0x7379c0`。`CreateDescriptor` 于 `0x56e574–0x56e590` 取 `0x95` 并把 payload 指针传给 `FindBestSensorMode`。`OnSelectSensorMode`、`BufferRenegotiation`、`GetSensorModeInfo` 有独立调用点 |
| → `FindBestSensorMode` → 物理模式数组 | 实现 `0x5dac70`。Normal 分支检查 `frameworkId <= 7`、索引非 `-1` 且小于模式总数，`0x5db0f4–0x5db100` 计算 `base + index × 0x6c8`。能力位 bit `17/8/6/11` 分别进入 IZOOM 2Exp、IZOOM、SHDR、XCFA 相关分支。`0x6c8` 属于该 CHI 模式记录，MCTFE 内部模式对象使用另一套布局 |

### 5.4 排除 `agingtest` 混淆项与定位尺寸门限

- **公布工程键与消费工程数值之间仍差一段。** `[固件静态反汇编已证实]` OP13 `camera.qcom.so @ 0x2815e4` 是 `engineercamera.agingtest.mode.select` 唯一代码引用，将 Tag ID 加入 Request/Session Keys 列表。该字符串在两棵目录扫描的 238 个 `.so` 实例（221 份不同内容）中只见于 3 份独立库、5 个文件路径：`camera.qcom.so`、`com.qti.chi.override.so`、`libchifeature2.so`；后两者仅注册 descriptor 指针 `0x6eacf8`，无 `adrp+add` 代码引用。`OtherCamSensorSettingMap` 在扫描的 SO/XML/JSON/config/text 中只见于 `CameraHWConfiguration.config`，二进制 ASCII 与 UTF-16LE 引用均为零。工程数值到 `ForceSensorModeInfo` 的转换仍未定位。`GetSensorModeListByVendorTag @ 0x494500` 的缓存 `0x738158` 对应另一条 `CustomizedSensorModeInfo` tag，不能补上该链。
- **从报错找比较式，再追 `libcamxhwlfrontend.so` 闭合精确限宽。** `[固件静态反汇编已证实]` OP13 `camera.qcom.sm8750.so::CamX::MCTFENode::FetchSensorInfo(int) @ 0xaad9e0` 中，`0xaadc5c–0xaadc60` 从节点 `+0x588` 取 `m_pHWStaticCaps` 后读 `+0x100` 的 32 位上限。`0xaadc6c–0xaadc80` 从模式的 `+0x32c` / `+0x328` 算闭区间输入宽度 `lastPixel - firstPixel + 1`，`0xaadc84–0xaadc88` 比较。超限走错误日志 `0x1b5cbe`（`IPP Path input width ... Out-of limit`、`Only RDIONLY usecase support`），返回 `1`。沿 `MCTFENode::Create @ 0xaa730c–0xaa7324` 经 `dlsym("FrontEndHWLInterfaceEntry")` 追入 `vendor/lib64/libcamxhwlfrontend.so`，`TFE::Create @ 0x8b360` 将内嵌静态能力区 `x19+0x10` 回传至 `[x21, #8]`（即 `MCTFENode+0x588`），其 Titan `0x90800`（SM8750）实现 `GetHWStaticCaps @ 0x18ec30` 在 `0x18ecd4` 加载只读常量 `0x47a0 = (720, 3840, 2160, 14016)` 并于 `0x18ecf4` 执行 `stur q1, [x1, #0xf4]`，将 **`+0x100` 精确写为 `14016`（`0x36c0`）**，同时在 `0x18eda4` 将 `+0x104`（单管线行缓冲宽）写为 `7008`（`0x1b60`，双路并管正好 `2 × 7008 = 14016`）；同库旧代 Titan `0x90700`（SM8650，`0x183c40`、`0x43d0`）为 `9344`（`0x2480`）。对照小米 17U SM8850 的 `camera.qcom.sm8850.so`（`MCTFENode @ 0x26bd40` 与 `MCIFENode @ 0x25f010` 均读 `+0xC`）与 `libcamxhwlfrontend.so`（`0x90700` 为 `9344`，`0x90705` / `0x90800` / `0xa0707` / `0xa0800` / `0xb0900` 全系列 `+0xC` 均为 **`14016`**），可见 **`+0x100 → +0xC` 是高通 SM8750 至 SM8850 的跨代结构体位移，而非厂商私有改动**；且两代 IPP 硬件限宽同为 `14016 px`，因此 50 MP（`8192 px`）可直接过 IPP，而 200 MP（`16320 / 16384 px`）必然撞线，只能走 RDI-only 或依赖改库。`[应用源码/开源文档记录]` X9U 的 `docs/oppo-fullres.md` 记录 SM8850 同名函数从能力结构 `+0xC` 加载上限，与上述 17U SM8850 静态反汇编互相印证，已测试 200 MP 配方需要 Root 与修改后的库（本轮仍缺 X9U 本机 ELF 以复核其具体构建偏移）。
- **区分 OEM 路由和物理能力。** `[固件静态反汇编已证实]` OP13 `dodge*.bin` 8/8 CRC32 OK，共 179 个物理模式：`dodgemain` LYT-808 43 个；`dodgeultrawide` S5KJN5 L/S 各 21 个，D EVT 残余 11 个；`dodgetele2` LYT-600/IMX882 24 个；`dodgetele` EVT OV64B 残余 21 个；`dodgefront` IMX615 14 个。量产模组最高 50.3 MP，EVT 残余最高 64.2 MP，前摄最高 32.3 MP；量产模组不存在 200 MP 物理读出。OEM setting index 与 BIN mode index 一致，例如主摄 1=M01 Normal、19=M19 2×ISZ、13=M13 2DOL、12/18=M12/M18 双流 `SPLIT_DXG_2X10B`、42/40=M42/M40 单流 RAW12（DT `0x2C`）DCG；潜望 17=M17 2×ISZ、5=M05 2DOL。OP13 的 `m_pHWStaticCaps+0x100` 上限已闭合为 `14016 px`（单管 `7008 px`），足以覆盖本机全部量产传感器最大宽度（`8192 px`）。

### 5.5 `odm/etc_camera/` 分类与跨机型复用矩阵

| 实际类型 | OP13 入口与用途 |
|---|---|
| 明文 `.config` | `CameraHWConfiguration.config` 的 `OemCamSeamlessSettingMap` 已追到 OEM 写入。`OemCamSensorSettingMap` 与 `SHDRTypeMatching` 提供视频/多曝光条件。`InsensorZoom` 里的 iZoomId、配置物理 ID、setting index 与 Framework ID 分列 |
| 明文 JSON / XML | `camera_unit_config`（无 `.json` 后缀）含拍照 `8001`、视频 `800b` 等 opMode 线索。`oplus_camera_algo_traversal_config.json`、`quick_visibility_white_list` 是 JSON。`camera_engmode.xml` 用于比对工程编号、模组与 EEPROM 名 |
| 二进制容器 | `oplus_camera_preview_decision_config.json`、`oplus_preview_decision_params.json` 及三个 `oplus_camera_*config` 样本以 `01 01` 开头。先找加载者与解码入口，文件头不支持推断具体编码、压缩或加密算法 |
| Protobuf | `camera_unit_feature_config.protobuf`、`camera_third_party_feature_config.protobuf` 单列。按消息结构及消费者取证 |

| 对象 | 可跨 OPlus 机型复用 | 换样本要重取的值 |
|---|---|---|
| 注册器与 SDK/Extension | 搜 `chi_hal_query_vendertag`、名称对表、`IsExtensionRequest`，检查读宽与下游字段 | 描述符、缓存索引、标签类型、过滤、SDK/Extension 的具体前置条件 |
| 强制选模 | 从 `FindBestSensorMode` 的指针反追，从 OEM config 写入正追 | `ForceSensorModeInfo` 大小、分组偏移、CHI 索引、数组步长、feature mask |
| RAW 与显式工程键 | A/B 区分流尺寸自动选模、still 控制与 repeating 裁切 | Camera ID、模式号、可用几何、原生 CFA 与 remosaiced CFA |
| 限宽 | 从错误日志找输入宽度、来源字段和返回条件 | 使用 RDI 或 IPP、capability 字段偏移、运行时限值、实际 sensor crop |

### 5.6 最小验证闭环

| 验收层 | 欧加最小取证 |
|---|---|
| 静态证据 | 固定 PJZ110 ELF 指纹，分别保存 SDK/Extension 读写、`agingtest` 静态键列表和 OEM `ForceSensorModeInfo → CHI 0x95`。标出二者间缺失的转换 |
| 运行时提交 | 固定镜头与流拓扑，分别 A/B 两个 session 标签及 still 工程键，记录 `attempts=`、声明及实际类型、最终 session/repeating/still dump。X9U 200 MP 的大流自动选模单独测 |
| HAL 接受 | 匹配 configure、still 回调、日志中的模式及输入宽度。50 MP 先用 still-only 复现，小流取景出错再查键是否泄漏到 session/repeating。200 MP 验证 IPP 限制或记录其拒绝 |
| 图像交付 | 比较相同 50 MP reader 下 native Quad 与 HAL remosaic 的 CFA 和有效边界。200 MP 用实际回调尺寸、payload 和时间戳证明交付 |
| 物理读出 | OP13 `dodge*.bin` 已完成 8/8 CRC32 校验与 179 个模式对账，量产模组最高 50.3 MP，EVT 残余最高 64.2 MP；无 200MP 物理读出。`libcamxhwlfrontend.so @ 0x18ec30` 已闭合 SM8750 MCTFE 上限为 `14016 px`（`2×7008`） |
| 无 Root 干净态 | X8U/X9U 50 MP 与 OP13 实测分别记录构建、签名、权限、原厂库和属性。X9U 文档所测 200 MP 方案依赖 Root/改库，干净态只能记录依同版本重测的结果 |

源码对照见 `docs/oppo-fullres.md`、`docs/camera-recipes.md`、`app/src/main/cpp/camera/CameraKeyInjection.cpp` 与 `app/src/main/cpp/camera/CameraDeviceSession.cpp`。

## 六、常见误传与伪结论纠偏速查表

| 误传 | 实证真相 | 复查锚点 |
|---|---|---|
| 小米所有 50 MP 都用 `0x9004` | 两份 50 MP profile 的 opMode 默认 `0`。17U 六条 200 MP 显式设 `0x9004` | 两份 Xiaomi profile 的 `session.opMode`，`app/src/main/cpp/camera/CameraRouting.h` 默认值 |
| `0x100003` 含相机写入位 | 由 `RENDERSCRIPT` 与 `CPU_READ_OFTEN` 按位或得到，相机写入位是 `0x20000` | 15U `libmicamera_aidl_device.so @ 0x31280 / 0x3133c` |
| 一个 200M use case 足够解释所有流 | 15U Mivi 200M 为 `0x80105`；17U Mivi 200M 为 `0x80106`、常规全尺寸 remosaic 与应用 reader 为 `0x80103`，CHI 直接放行后者 | 15U/17U Mivi JSON、17U `GetXCFASnapshotStreamList @ 0x70c934` |
| 搜不到 `com.android.camera` 明文就没有比较 | 有立即数拼串，缺 `clientName` 的 `0x9004` 也有算法类入口 | 15U core `0x410124–0x410158`、`0x410260–0x410268` |
| `current_mode` 已等同 `forceMode` | 15U 与 17U 静态路径穷举均零处写入 `DesiredSensorMode+0x28`，`UpdateSensorMode` 还会反向写回 metadata | 15U `0x1b8488` / `0x5d87c0`；17U `libchicore.so @ 0xbf30` 枚举 `6`、`libchifeature2.so` 7 处调用、`camera.qcom.core.so` 3 处引用 |
| 1440×1080 是小米全像素硬条件 | 两机 JSON 均零命中，但 HAL 有固定尺寸槽位识别与归一化；未证实为 `0x9004` 专用拒绝条件 | 15U `0x47cd08` / `0x157dfc`，17U `0x50a510` |
| 17U 光变 debug 键只在 CHI 注册、没有真正消费者 | 真正消费者不在 CHI，而是直接落在 `camera.qcom.core.so`（`camxzoom.cpp`），无包名/Root 门限，按标定范围查表驱动潜望镜组 | `libchifeature2.so @ 0x77f090/0x77f0b0`、`camera.qcom.core.so @ 0x13a143c / 0x13a15f4` |
| vivo 只扫 `0x80xx` 就能穷尽 | 多数场景由键、规则与 XML 拓扑决定。高位字段也有独立条件 | PD2454 `InitializeOverrideSession`、68 Keys / 320 规则 / 65 SceneMode |
| vivo gate 必然直接写 `1/33` | `vivoFullSize` 只改 `40`，PD2454 CameraService 分派写 `1/33`，`vivoFullSizeVcf` 才额外改 `33` | `app/src/main/kotlin/com/rawr/camera/integration/VendorCameraGate.kt`、`libcameraservice.so @ 0x2fb3e8` |
| PD2454 强制模式索引合法就能交付 RAW16 DCG | 索引先过选模，后续 IFE 仍拒绝高度不相等的 RAW_SENSOR | `0x4919e8` 与 SM8750 `0x478a68` |
| X300U still 再降 ISO 就能挽救 binned 回落 | V2562 记录把决定点定位在低增益、UI 74 的 YUV-only 预备帧 | `docs/vivo-fullres.md` 的高/低增益对照与 `seamlessMode` |
| RAW16 或白位 `16383` 已证明片上 DCG14 | 容器与白位只描述交付约定。区分一路 RAW14、两路 RAW10 与重处理 | 物理模式底表、VC/DT、增益与像素码值 |
| OP13 的 `agingtest` 是 INT32 | OP13 注册为 BYTE，X8U/X9U profile 声明 INT32，setter 可能回退 | CHI `0x6eacf8` / `0x6ead00`，`CAMERA_KEY_INJECTION` |
| `CustomizedSensorModeInfo` 证明 OP13 `agingtest` 会强制选模 | 对应缓存属于另一条高通 tag，工程数值到强制结构仍断开 | `GetSensorModeListByVendorTag @ 0x494500`、缓存 `0x738158` |
| OP13 没有已闭合的强制通道 | OEM 场景配置写 260 字节结构，CHI 按 `0x95` 读入并索引模式数组 | OEM `0xc1f8c`、CHI `0x56e590` 与 stride `0x6c8` |
| 两代欧加 MCTFE 偏移不同是欧加私有改动 | `+0x100`（SM8750）→ `+0xC`（SM8850）是高通跨代结构体变更，小米 17U 与 X9U 均读 `+0xC`；两代 `libcamxhwlfrontend.so` 上限均为 `14016 px`（`2×7008`） | OP13 `0xaad9e0` / `0x18ec30`；17U `0x26bd40` / `0x1c2bf0` |
| `*.json` 都能按 JSON 打开 | OP13 两个 `.json` 的实测头为 `01 01`，无扩展名的 `camera_unit_config` 可解析为 JSON | 文件头、解析入口与 `odm/etc_camera/` 分类 |
| 选模配置列出 200M 就证明 OP13 有该读出 | 8/8 BIN CRC32 OK；量产模组最高 50.3 MP，EVT 残余最高 64.2 MP，无 200MP 物理读出 | PJZ110 底表与 OEM setting index 对物理 mode index 对账 |

## 七、陌生机型私有会话 15 分钟通用检索 Checklist

- [ ] **0–2 分钟，锁定样本。** 记录设备代号、固件指纹、SoC、应用权限与基线流。标注 camera ID 的命名空间。用 `ocs_atlas.py scan` 盘点底层 BIN/SO，有底表再走对应解码流程。需要从 OTA 提取时使用 `ocs_ota.py`，以 `ocs_render.py` 生成模式图谱。
- [ ] **2–5 分钟，建入口候选。** 搜 `operation_mode`、`stream_use_case`、`ConfigureStreams`、`SessionParameters`、`FindBestSensorMode` 和首条真实错误。配置先按文件头分型，再从解析器确认字段。对每个候选记 scope、类型、默认值和作用条件。
- [ ] **5–8 分钟，双向追踪。** 从注册入口到 ID、缓存、读宽、比较和写入。反向从模式数组、图拓扑或 IFE/MCTFE 报错追调用实参。保存能把两端连起来的字段与交叉引用。缺边则写下一处库、字段或样本。
- [ ] **8–11 分钟，主动复查漏项。** 拆 section/leaf，按缓存步长反算枚举，检查 `mov`/`movk`、掩码、高位位域和小端拼串。遇到只公布 ID 或只打印日志的函数，继续找值的解引用和最终用途。
- [ ] **11–13 分钟，锁定一个可证伪实验。** 固定物理镜头、光照、流几何与模板，只改一个 tag、作用域或副流属性。预先写下 A/B 各自的首个可观察分歧，例如「B 已选中目标模式但 IFE 拒绝输入高度」。
- [ ] **13–15 分钟，登记六层证据。** 为每层写「通过 / 失败 / 待取证」、原始证据位置与下一个动作。随后实机运行 A→B→A，保存配置状态、逐帧结果与缓冲。做无 Root 结论时再按干净态单独复现。

记录模板可用一行存档：`构建 / 镜头和 ID / 配置与目标流 / 最终提交 / HAL 返回与模式 / 图像和结果 / 物理读出 / 干净态证据 / 首个待补点`。

关联文档

- 将静态候选接回各层证据。[00 · 通用逆向与排障](00_逆向思维链与跨机型排障方法论.md) · [02 · CSI、ISP 与 HAL](02_CSI_ISP与相机HAL.md) · [03 · Camera2 探测与 RAW](03_Camera2探测与RAW采集.md)
- 用图像确认全尺寸、中心变焦与增益读出。[04 · 全像素与传感器内变焦](04_全像素与传感器内变焦.md) · [05 · 双增益与 HDR](05_双增益_HDR与低噪读出.md) · [08 · 实测与故障定位](08_实测与故障定位.md)
- 查同机型的私有键、物理模式与记录。[PD2454 厂商私有会话与无 Root 调起表](../offline-mode-atlases/vivo-X200-Ultra/PD2454_厂商私有会话与无Root调起表.md) · [15U 模式归档](../offline-mode-atlases/Xiaomi-15-Ultra/xuanyuan_传感器模式与增益分析报告.md) · [PJZ110 模式归档](../offline-mode-atlases/OnePlus-13/PJZ110_传感器模式与增益分析报告.md) · [案例索引](案例索引.md)
- 查应用字段、日志与各机配方。`adityawarmanfw/rawr` commit `2acf16ab` 的 `docs/camera-recipes.md`、`docs/vivo-fullres.md`、`docs/oppo-fullres.md`，以及各专题标注的仓库内相对路径。
