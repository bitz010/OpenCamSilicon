# 02　从 CSI 接收到相机 HAL 的全像素 RAW 通路

> [!IMPORTANT]
> **编写与阅读铁律（必须包含 100% 完整思维链）**  
> 换一台手机，所有 `.so` 函数地址、栈偏移与厂商 Sensor Mode 编号都会完全变化（同款硅片核心寄存器虽可作差分参考锚点，但模式编号、PLL/PHY 与外围表绝不能照抄；换不同传感器时寄存器表亦完全不同）。**只贴具体地址或代码、不写“怎么想到、怎么从零一步步推出来”的文档，就是没用的垃圾。**  
> 本章及后续所有增补必须 100% 写明完整思维链：① 观察到的现象与约束 → ② 跨机型不变锚点与搜索路径 → ③ 为什么排除其他分支而选择当前方案 → ④ 最小实机验证闭环。跨机型通用推导框架见 [00　逆向思维链与跨机型通用定位方法论](00_逆向思维链与跨机型排障方法论.md)。

在应用里拿到一张大尺寸图像，只能确认输出缓冲的尺寸。要验收全像素 RAW，需要沿同一物理相机的一次拍摄回答三个问题：传感器实际读出了哪个区域、哪些采样进入了 RAW 输出端口、应用按什么格式收到了这些采样。先以已知可用模式采一组基线，再换目标模式。两次都保留相同的请求条件和画面，逐层找出首次偏离预期的位置。

| 边界 | 一次采集至少记下什么 |
|---|---|
| 模组 → CSI 接收器 | 物理相机、实际启用的模式、读出窗口与合并方式、各流 VC/DT、有效行数、每种长包的有效字节数、帧周期 |
| 接收器 → ISP → 内存 | 接收端口、路由、RAW 取数点、取数点前的处理、裁剪和缩放、DMA 格式、有效宽高、行跨度、完成序号 |
| HAL → 应用 | 会话配置、设备与流 ID、请求帧号、实际模式、曝光时间戳、缓冲标识和 fence、应用读到的格式/尺寸/行跨度 |

控制从应用经 CameraService、HAL 向下传递。像素沿传感器、CSI-2、前端、DMA、共享缓冲到达应用。元数据由 HAL 随拍摄结果返回。下文的厂商内部模式名、计数器名和端口名均需由目标 BSP 对应。同一次拍摄中，硬件计数器、HAL 帧号和缓冲 ID 可以属于不同编号空间。[AOSP 相机体系结构](https://source.android.com/docs/core/camera) · [AOSP 捕获请求生命周期](https://source.android.com/docs/core/camera/camera3_requests_hal)

## 1. 从板级连线建立 CSI-2 输入

| 操作 | 要改的源码或配置 | 如何观测，以及在哪里停下排查 |
|---|---|---|
| 接通 PHY | 输入为板级原理图、模组输出能力和 SoC 支持的 PHY 档位。找到两端实际绑定的 endpoint，核对 `remote-endpoint`、`bus-type`、`data-lanes`、`link-frequencies`。D-PHY 按绑定核对 clock lane、连续/非连续时钟、极性。C-PHY 按 trio 连线和接收器支持核对线序。接收器的 settle 时间按本 PHY 文档的单位从目标速率推导。 | 先确认接收器上电、时钟和端口选择，再看 stop-state、HS 活动、同步错误计数及首个帧起始事件。所有 VC 均无活动时先查连线、起流顺序、速率和时序。感光器内部测试图仍需经过该链路。 |
| 声明每路数据 | 从目标模式的帧描述或模组文档逐路列出 VC（虚拟通道）、DT（包数据类型）、主图/嵌入数据/相位数据/曝光分路、尺寸和打包规则。修改 sensor pad 的 `get_frame_desc` 或厂商等价模式描述，以及接收器的 VC/DT 匹配表。标准 RAW10、RAW12 的 DT 为 `0x2B`、`0x2C`，8 位嵌入数据为 `0x12`。用户自定义 DT 的语义须由模组描述确定。 | 对照每个 VC 的帧起止、每类长包的 word count（字节）、每帧包数和接收过滤器命中数。多曝光可分 VC、分 DT 或按行复用，按实际协议核对。有包但主图通道计数为零，先查 VC/DT、路由或流使能。 |
| 配置前端路由 | 将接收端 sink pad/stream 映射到主图、统计、嵌入数据各自的 source pad/stream。V4L2 streams API 在支持的驱动中使用 `VIDIOC_SUBDEV_S_ROUTING`、逐 pad/stream 的 `S_FMT` 和选择框。先 TRY，再登记 ACTIVE 实际接受值。在旧 BSP 查单流 `s_stream` 或厂商内部多流表。媒体总线像素码还要给出采样位深和 CFA 排列。 | 保存实际 graph、路由及每端返回的宽高/像素码。stream ID 是 pad 本地标识，和线上的 VC 分别记录。若 CSI 主图帧齐全而 ISP 没有帧起始，检查接收器输出到 ISP 输入的链路和使能掩码。出现 ECC/CRC 错误累增时，同时查包头/负载、物理时序和接收能力。 |

英文依据见 [Linux 视频 endpoint 绑定](https://github.com/torvalds/linux/blob/master/Documentation/devicetree/bindings/media/video-interfaces.yaml)、[CSI-2 DT 定义](https://github.com/torvalds/linux/blob/master/include/media/mipi-csi2.h)、[V4L2 sub-device 路由与格式协商](https://www.kernel.org/doc/html/latest/userspace-api/media/v4l/dev-subdev.html) 和 [V4L2 内核 subdev 接口](https://docs.kernel.org/driver-api/media/v4l2-subdev.html)。

### 核算三种带宽

1. **线上有效负载。** 对每路长包，取实际每帧各包 word count 之和，乘 `8 × 帧率` 得 bit/s，再合并所有 VC、辅助流及曝光流。只在无压缩、整组打包、单主图时用 `W × H × bpp × fps` 快速估算。另计包头/校验、短包、行间切换和可用传输时间。即使帧平均带宽够，活动行的突发仍可能超过接收 FIFO 或行缓冲能力。
2. **PHY 传输上限。** 采用 Linux 文档的 `link_freq`（Hz）口径，`R = link_freq × 2 × N × 16 / k`，单位 bit/s。D-PHY 的 `N` 是数据 lane 数、`k=16`。文档所述 C-PHY 编码的 `N` 是 trio 数、`k=7`。若 BSP 输入已是每 lane 的 bit/s，或给的是每 trio 的 symbol/s，先换算单位和编码，避免重复乘二。相同位深的总线像素率为 `R / bits_per_sample`。传感器阵列帧周期另算为 `(模拟裁剪宽 + HBLANK) × (模拟裁剪高 + VBLANK) / 阵列像素率`，按目标驱动定义的时序校验，再用相邻帧起始实测。读出消隐和 CSI 有效载荷各自计量。
3. **内存写带宽。** 对线性、每帧写满分配行的单平面，用 `bytesperline × 写入行数 × fps` 作预算，多平面分别求和。加上预览、统计、重读、重排和额外拷贝。核对平台时钟、互连带宽请求、最大行宽与 FIFO 水位。换全像素后只有并发预览时溢出，先复核共享端口和 DDR 峰值需求。

**算例。** 假定主图 4000 × 3000，RAW10，20 fps，线上有效负载为 2.40 Gbit/s。D-PHY 四数据 lane、`link_freq = 400 MHz` 对应毛容量 3.20 Gbit/s。RAW10 每行有效 5000 B，若 DMA 以 64 B 对齐则 stride 为 5056 B，写满跨度时为 303.36 MB/s。若前端展开到 16 位容器，同一帧每行 8000 B，写带宽变为 480 MB/s。两者均用十进制单位，均未计其他流。工程上用接收错误、DMA 完成率和长时间实测帧间隔复核余量。[Linux 发送器与接收器频率约定](https://www.kernel.org/doc/html/latest/driver-api/media/tx-rx.html) · [Linux 感光阵列帧周期](https://docs.kernel.org/6.10/userspace-api/media/drivers/camera-sensor.html)

## 2. 确定 ISP 在哪里取 RAW，DMA 写出了什么

**输入。** 拿到接收端确认的主图尺寸、裁剪原点、CFA 周期、有效位深和行组织，再拿 HAL 承诺给应用的 RAW 格式。画出这两点之间所有可能改变采样的步骤，包括光学黑行剔除、按奇偶行拆分/合并、缺陷校正、黑电平校正、重排（remosaic）、裁剪、缩放和解包。选择能保留所需采样的 RAW 取数点（raw tap），标出已执行的处理。分组 CFA、已重排 Bayer、普通 Bayer 三种情况要靠同模式资料和实帧核对。

| 位置 | 源级动作 | 验证和故障界线 |
|---|---|---|
| ISP 输入与取数点 | 改 use case 或图配置的输入端口、尺寸、格式和实际 RAW 输出端；在驱动的 pad format/selection 或等价命令中设置输入 ROI 和有效输出。全幅路径逐级核查 binning、skipping、scaler、数字裁剪及奇数原点造成的 CFA 相位变化。若宽度超过单前端能力，按硬件支持启用分条/双前端，并配置接缝、重叠和裁回范围。 | 在同一帧记录输入宽高、裁剪矩形、每条带宽度和最终有效宽高。用模式已知的图案验证坐标和拼缝，再用固定视场的细节图比对普通模式。大输出内重复行列、视场变窄或接缝错色，回查首个改变坐标或采样的位置。硬件前端自带图案只能验收到它下游。 |
| DMA 写端 | 改 capture node 的内存 FourCC 或厂商格式、pack/unpack、有效位对齐、行跨度、扫描行数、plane 布局、队列最小容量、DMA 描述符。V4L2 在 `S_FMT` 后读回 `G_FMT` 的 `bytesperline/sizeimage`，多平面读各 `plane_fmt`。供 vb2 使用的平面长度应能容纳硬件对齐后的写入范围。按导入的缓冲完成 DMA/IOMMU 映射并检查失败返回。 | 同时看 SOF/EOF、写完成 IRQ、队列序号、完成状态、`bytesused` 和溢出。CSI 正常而 DMA 无完成，先看输出端使能、是否已排队有效缓冲、映射与总线错误。完成而画面对角错行多见于写端与读端 stride 不一致；每组像素固定错位需逐组核对位打包。 |
| 对照端口输出 | 在平台许可的调试路径取得一帧线性 RAW，标明取数位置。若还有可读的接收端输出，用同一帧、相同 ROI 对照。先按格式解包并消除行尾填充，再比对行首、行尾、边界和逐行校验值。重排或校正启用时，改用几何、相位和已知图案的预期变换验收。 | 能从一个端口得到正确图像，仅能定位到该端口。若端口正确而应用图像错，沿实际输出流核对后续转换和缓冲布局；若两个取数点之间有不可见固件处理，记录可观测的两端和仍未知的处理步骤。 |

可查阅 [V4L2 格式结构](https://docs.kernel.org/userspace-api/media/v4l/pixfmt-v4l2.html)、[Linux DMA-BUF 导入及同步](https://docs.kernel.org/driver-api/dma-buf.html) 和 [Linux CAMSS 的 RAW 取数、打包及展开实例](https://docs.kernel.org/admin-guide/media/qcom_camss.html)。

## 3. 把 DMA 帧交给 BufferQueue 和 ImageReader

`ImageReader.getSurface()` 提供消费端对应的 Surface。典型路径由相机框架在生产端获取缓冲、将 handle 交给 HAL，HAL 导入缓冲供硬件写入或完成必要的格式转换，再将缓冲和同步状态归还。框架将完成的缓冲排入 Surface 队列，应用通过 ImageReader 获取 Image，读完调用 `Image.close()`。BufferQueue 传递缓冲所有权，gralloc 的 allocator/mapper 负责分配、导入和布局。Binder 可传控制、元数据和 handle，像素保存在共享缓冲中。某些 HAL 另设中间 RAW 池，应把其中一次读和一次写计入预算。[AOSP BufferQueue 与 gralloc](https://source.android.com/docs/core/graphics/arch-bq-gralloc) · [Android ImageReader](https://developer.android.com/reference/android/media/ImageReader)

| 输入 | 改哪个对象、怎样改 | 观测与定位 |
|---|---|---|
| 流的格式、尺寸、消费用途 | 在 HAL 的流配置返回中填写与生产端相容的 `producerUsage`、`consumerUsage`、`maxBuffers` 等适用字段，并按接口规则返回 format。AIDL HalStream 对输出流填写 producerUsage、令 consumerUsage=0，对输入流填写 consumerUsage、令 producerUsage=0。显式 RAW 输出的 overrideFormat 应与请求格式相同。按 streamId、方向及返回值逐流核对。落实 mapper 导入、分配器支持的格式/usage 组合及平面布局。应用申请明确的 RAW 格式时，输出须满足该字节布局；私有压缩/平铺端口需接有定义的转换。 | 同时记录应用请求、HAL 返回、mapper 导入以及驱动使用的 pitch/容量。明确各接口 stride 的单位，传到 DMA 与 Java Plane 时换成字节；记录 plane 起点与可用长度。分配拒绝先查 format/usage，导入成功但 DMA 报越界再核对写入范围。 |
| 一个可写缓冲及其同步状态 | 按流和 bufferId 管理 handle 缓存，处理 `cachesToRemove`。HAL 写前等待 `acquireFence` 或将等待交给支持的硬件队列；归还时 `releaseFence` 代表最后一次异步写完成，工作已同步完成可按接口返回空 fence。若出错且从未等待 acquire，按 StreamBuffer 契约传递相应依赖。 | 给每次获取、提交、完成、归还和 fence signal 记时，追同一流/缓冲。写完但 fence 长期未 signal，查完成中断与 fence 传播；出现旧帧、半帧，查提前 signal、缓冲提早复用及 CPU 映射的缓存同步。CPU 访问按 mapper lock/unlock 或导出方约定处理一致性。 |
| 拍摄深度与消费速度 | 依实测写入队列深度配置 `maxBuffers`，应用为并发读取选择 `maxImages` 并及时 close。Android 10 引入可选 HAL3 缓冲管理，启用时 HAL 可按需 `requestStreamBuffers`、归还未用缓冲 `returnStreamBuffers`。核对本版本及本流实际采用的方式。 | 连拍数帧后停住，比较在手 Image 数、HAL 持有数、获取缓冲耗时、未 signal 的 fence。若只在应用持有 Image 时复现，先恢复消费端归还。检查大量全幅 RAW 常驻造成的内存压力时，逐池计算“实际分配长度 × 同时占用数”。 |

**应用按行读。** Android `RAW_SENSOR` 每像素使用 16 位容器，按相机的 CFA、黑电平和白电平解释样本。Android `RAW10` 每 4 像素 5 B、`RAW12` 每 2 像素 3 B，两种接口均要求宽为 4 的倍数、高为偶数，`pixelStride=0`。按各自的打包表解码。对每行用 `rowStride` 找起点，仅取该行有效字节。最后一行只保证映射到最后一个有效像素，按 `ByteBuffer.remaining()` 验证有效区即可。测试故意选有行尾 padding 的合法分辨率，比对首行、中间行、末行。对 `RAW_PRIVATE` 应取得私有格式契约再解释。[Android ImageFormat](https://developer.android.com/reference/android/graphics/ImageFormat) · [Image.Plane](https://developer.android.com/reference/android/media/Image.Plane) · [AOSP StreamBuffer fence 契约](https://android.googlesource.com/platform/hardware/interfaces/%2B/refs/heads/main/camera/device/aidl/android/hardware/camera/device/StreamBuffer.aidl) · [HAL3 缓冲管理](https://source.android.com/docs/core/camera/buffer-management-api)

## 4. 找到 Binder 两端和标准标签的生产者

从应用向下，先定位 `CameraManager` 通过 Binder 访问的 CameraService（通常在 `cameraserver` 进程），再定位 CameraService 所发现的厂商 camera provider 实例。provider 枚举设备、报告状态并提供 device 接口；device 给出静态特性，`open` 后建立 session，接收配置和请求，并保存框架提供的回调。CameraService 负责访问控制、设备仲裁以及客户端会话管理；厂商 HAL 负责把可接受的请求翻译成成像管线。调试时将 provider 实例、逻辑/物理相机 ID、device/session 及流 ID 记在同一条记录里。[AOSP Camera HAL](https://source.android.com/docs/core/camera/camera3) · [ICameraProvider](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/camera/provider/aidl/android/hardware/camera/provider/ICameraProvider.aidl) · [ICameraDevice](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/camera/device/aidl/android/hardware/camera/device/ICameraDevice.aidl)

| 层或对象 | 谁生成什么、移植时改哪里 | 读回与失败定位 |
|---|---|---|
| Provider 与设备发现 | 在产品构建中核对实际安装的服务、init 服务声明、VINTF 实例及接口版本；实现 provider 的设备列表、状态回调、设备接口和物理设备查询。已有可用相机增加一种 RAW 尺寸时，沿现有设备的 capability builder 修改。 | 用工程环境的服务清单、CameraService dump 和应用 `getCameraIdList()` 对照。逻辑相机下的物理 ID 可经 `getPhysicalCameraIds()` 发现，能否单独打开按公布的设备能力处理。provider 已注册却找不到目标设备，检查 provider 返回的 ID、状态和 CameraService 映射；相机可开但缺尺寸，转查静态元数据。 |
| 静态元数据 | 由厂商 HAL 的 characteristics 构建器从模组、模式和标定资料生成。核对 `ANDROID_REQUEST_AVAILABLE_CAPABILITIES`、`ANDROID_SCALER_AVAILABLE_STREAM_CONFIGURATIONS` 及配套的最小帧时长/停顿时长数组；按能力生成最大分辨率对应数组。逐项填写格式、宽、高、方向和 ns，核对像素阵列、有效阵列、畸变校正前有效阵列及其最大分辨率变体、CFA、黑白电平、标定数据与可用键清单。 | 直接比对 HAL `getCameraCharacteristics` 与同一 ID 的应用 `CameraCharacteristics`。默认与最大分辨率分别列出格式、尺寸、持续时间，再试实际流组合。单流出现在枚举里，组合仍可能超过硬件资源。像素阵列可含光学黑区，RAW 缓冲尺寸和有效阵列矩形分别核对。 |
| 框架公开对象、请求与结果 | Camera2 的 `SCALER_STREAM_CONFIGURATION_MAP` 是框架从底层配置和时长数组等构造的对象。请求模板由 HAL 提供默认设置，应用选择 targets 并写 `CaptureRequest`，框架分配帧号、流标识并传入会话。HAL 从实际传感器、3A、ISP 和请求执行状态生成逐帧结果；框架将其关联到请求并组装为 `CaptureResult/TotalCaptureResult`。 | 同帧保存请求/结果的 `SENSOR_PIXEL_MODE`、`SENSOR_EXPOSURE_TIME`、`SENSOR_FRAME_DURATION`、`SENSOR_SENSITIVITY`、`SENSOR_TIMESTAMP` 及适用的物理相机结果。按实际处理填写动态黑白电平等可选结果。应用控件值是输入，曝光寄存控制的生效帧、流水线延迟及结果才是执行证据。 |

AOSP 的标准标签定义给出名称、类型、方向与能力约束，平台私有标签应由对应 provider 登记和解释。旧 BSP 接入新读取模式时，先在本发布分支确认元数据定义、公开 API 和 HAL 接口都存在。框架收到新名称前，单独添加厂商枚举无法产生公共 Camera2 键。[AOSP 元数据定义](https://android.googlesource.com/platform/system/media/+/refs/heads/main/camera/docs/metadata_definitions.xml) · [框架 CameraMetadataNative](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/java/android/hardware/camera2/impl/CameraMetadataNative.java) · [CameraCharacteristics](https://developer.android.com/reference/android/hardware/camera2/CameraCharacteristics) · [CaptureResult](https://developer.android.com/reference/android/hardware/camera2/CaptureResult)

### HIDL 与 AIDL 的版本边界

Android 8.0 通过 Treble 引入稳定的 HIDL 相机 HAL。Android 13 开始，相机 HAL 接口开发采用稳定 AIDL；框架仍支持 HIDL，Android 13 及以后新增的相机 HAL 特性经 AIDL 提供。Camera2 API level、provider 接口版本、device/session 接口版本分别核对。最大分辨率像素模式是 Android 12 / API 31 引入的公共 API，HIDL device 3.7 已有相应流结构；是否可用还取决于相机公布的能力和配置。

| 对照项 | HIDL 产品 | AIDL 产品 |
|---|---|---|
| 从服务找到实现 | 查看 VINTF 的 HIDL 包、版本、接口和实例，核对 hwservicemanager 中实际注册实例。沿 provider 2.x、device 3.x 的已实现 `.hal` 版本查找，例如 `configureStreams_3_7`。 | 查看 VINTF 的 AIDL HAL 声明、服务实例和产品冻结版本，在 servicemanager 查对应 Binder 服务。沿 `ICameraProvider → ICameraDevice → ICameraDeviceSession` 的稳定 AIDL 及目标版本快照找实现。 |
| 修改并验证协议边界 | 检查入口是否把新版 StreamConfiguration 完整转换到内部结构；在旧结构扩展、回调结果和状态返回处核对字段是否丢失。公开接口以实际部署的 HIDL 版本为准。 | 检查 parcelable 与内部结构的转换、`ScopedAStatus`/服务错误、结果回调及缓冲缓存。两者都应按各自契约处理可用的 FMQ 元数据与内联元数据。用本版本 provider VTS 核对接口、Camera CTS/ITS 核对应用行为与成像。 |

英文依据见 [AOSP HAL 版本与验证](https://source.android.com/docs/core/camera/camera3)、[HIDL 3.7 会话](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/camera/device/3.7/ICameraDeviceSession.hal)、[HIDL 3.7 流类型](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/camera/device/3.7/types.hal) 和 [AIDL Stream](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/camera/device/aidl/android/hardware/camera/device/Stream.aidl)。AOSP 主分支可用于找符号，产品兼容性以出货分支的冻结接口和测试为准。

## 5. 会话选模、逐帧执行和归还

**先构造可验收的最小会话。** 应用读取目标相机的 RAW 能力、两套流配置和键列表，从目标像素模式对应的 map 选择一个明确支持的 RAW 格式/尺寸，以同尺寸创建 ImageReader。API 31 起，若该格式/尺寸同时在两套 map 中，未声明用途时框架按默认模式处理。对这种输出用 `OutputConfiguration.addSensorPixelModeUsed(...)` 明确列出计划使用的模式；只在一张表里的格式/尺寸按其所属模式使用。将这个 OutputConfiguration 加入会话，然后在普通拍摄请求中设置 `CaptureRequest.SENSOR_PIXEL_MODE = SENSOR_PIXEL_MODE_MAXIMUM_RESOLUTION` 并把相应 Surface 加为 target。同一次请求中的所有 target 均须支持该像素模式。API 31 起，少数未声明 `ULTRA_HIGH_RESOLUTION_SENSOR` 的设备也可提供这个请求键和最大分辨率 map，此时标准的最大分辨率强制流组合保证不适用，按设备枚举和实际会话验证。若当前设备只在默认 map 公布全幅 RAW，走默认路径并检验实际读出。逐步加入预览或其他流，每次只改一个变量。[OutputConfiguration](https://developer.android.com/reference/android/hardware/camera2/params/OutputConfiguration) · [CaptureRequest 像素模式契约](https://developer.android.com/reference/android/hardware/camera2/CaptureRequest)

| 时点 | 厂商实现的输入及改动 | 必须能观测到什么，失败从哪里查 |
|---|---|---|
| `configureStreams` | 输入为全部流的 ID、方向、格式、宽高、usage、data space、物理相机、允许的像素模式，以及 operation mode/session parameters 等版本适用字段。改组合校验器、模式候选表和管线构建器。用读出区域、采样方式、帧周期、RAW 取数点、并发带宽和内存筛选候选，再给每个流绑定节点/端口。返回每个流实际可用的 HAL 配置、usage 与缓冲深度。如实现 `isStreamCombinationSupported`，查询和配置应采用一致的硬件约束。 | 记录完整输入、候选及排除原因、选中或预留的模式、输出端口和拒绝原因。静态 map 有该格式/尺寸而单 RAW 流也配置失败，先核对枚举方向、像素模式、格式转换和资源预算。配置阶段只预留模式的实现，继续追到逐帧选择。 |
| `processCaptureRequest` | 按请求帧号、设置、物理设备设置和本次 targets 从已配置管线中选模式。第一份常规请求需有效设置，后续空设置按接口复用先前设置；处理重配置后首请求及缓冲缓存。把像素模式、曝光/帧时长、裁剪等映射到驱动和 ISP，按传感器控制生效延迟登记对应帧。持有的目标缓冲按 fence 规则入队，记录批请求实际接受数。 | 对比策略决策、实际下发模式、CSI 行长包、DMA 有效区域、返回模式。请求为全幅但底层仍使用默认读出，依次检查设置复用、逻辑相机切换、预览并发触发的策略回退和驱动应用时机。曝光变化用前后多帧确认延迟。 |
| `notify` 与 `processCaptureResult` | 以同一 frameNumber 发送 SHUTTER 曝光时间戳、结果元数据和所归还的流缓冲。填写 `partialResult` 序号及最后一份元数据；同一缓冲只归还一次。HAL 可以先交付带有效 release fence 的缓冲；框架按协议协调 SHUTTER、元数据和应用可见交付。独立维护帧序、流内顺序和错误状态。 | 在 HAL 用 frameNumber/streamId，比对 SHUTTER 与结果 `SENSOR_TIMESTAMP`。应用用 `TotalCaptureResult.getFrameNumber()` 定位结果；对普通传感器曝光时间基的 RAW Image 用 `Image.getTimestamp()` 配对。若配置了读出时间戳、不同 timestamp base 或重处理，先按相应规则校正关联。观察帧号和 Surface 到达顺序可发现复用上一帧元数据、漏交 partial 或早交缓冲。 |
| `flush`、重配置及报错 | 实现停止/取消待处理项、归还已接受请求的缓冲、按契约报告状态和完成已在途工作。区分 `ERROR_REQUEST`、`ERROR_RESULT`、`ERROR_BUFFER` 和设备级错误；整帧失败、仅元数据失败和单输出失败的归还方式分别处理。协调可能与 flush 并发的提交。按当前 AIDL 契约，flush 应争取 100 ms 内返回，必须在 1000 ms 内返回，并满足接口所列流水线延迟约束。 | 在 RAW 连拍中触发取消，记录调用起止、所有已接受帧、各流归还和 fence，再按另一组合法尺寸重配并检查首帧。每个已接管缓冲都能归账；仍未 signal 的 release fence 须按其依赖跟踪。仅取消后卡死时查遗留队列和回调，重配后第一帧错尺寸时查缓存失效与旧管线完成事件。 |

逐方法的顺序、返回与错误语义应读目标版本的 [ICameraDeviceSession](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/camera/device/aidl/android/hardware/camera/device/ICameraDeviceSession.aidl)、[ICameraDeviceCallback](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/camera/device/aidl/android/hardware/camera/device/ICameraDeviceCallback.aidl) 和 [CaptureResult parcelable](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/camera/device/aidl/android/hardware/camera/device/CaptureResult.aidl)。

## 6. 在不同 ISP 栈中找到同一条通路

| 栈与术语来源 | 从哪些源码或配置开始改 | 如何证明改动落到了实际使用的图 |
|---|---|---|
| MediaTek | MediaTek 的公开 V4L2 集成文档展示 sensor → SENINF（传感器输入前端）→ CAMSV（采集模块）的一种连接。以本 BSP 的 media entity 名、DT compatible 和链接回调找到输入、路由与 DMA 格式处理。若手机使用厂商私有 HAL，从 session 的 streamId 向下跟到传感器场景选择、首级 RAW 端口及其池，分别修改候选约束、主图 VC/DT、端口尺寸和 stride。 | 逐 pad 保存实际格式与路由，记录 HAL 选中的场景、硬件接收帧和对应 DMA 写完成。公开示例证明如何找实体和复用流；手机具体主图端口及片上处理顺序，以目标平台图和跟踪记录确定。[MediaTek 相机集成](https://genio.mediatek.com/doc/iot-yocto/latest/sw/yocto/porting-guide/camera/camera-porting-g1200-v4l2.html) · [MediaTek 虚拟通道路由](https://genio.mediatek.com/doc/iot-yocto/latest/sw/yocto/app-dev/camera/camera-g1200-evk-v4l2-vc.html) |
| Qualcomm CamX / CHI | Qualcomm 的公开实例在 CHI 用例层给出 `FindBestSensorMode`、`CreateDescriptor`，在 CamX 会话层的 `SetRealtimePipeline` 报告最终选模。以这些职责检索本版本实现，定位 sensor-mode 过滤条件、用例/图描述、实时输入前端和 RAW 输出 target。核对图中格式/尺寸约束、端口连接、缓冲池及实际装载的图配置。上游 Linux CAMSS 另有 CSIPHY、CSID、VFE 的 RDI（RAW 接口）示例。 | 比对用例层候选、实时 pipeline 选择、前端输入和实际 RAW 端口四处记录。若选择了全幅读出却落到缩放节点，调整 RAW target 连接；若图改变而运行记录仍为旧图，检查构建产物和加载的配置版本。CAMSS 的节点名及 RDI 格式能力只适用于文档描述的实现。[Qualcomm QIM SDK，§5.1.2.2](https://docs.qualcomm.com/doc/80-50450-50/80-50450-50_REV_AC_Qualcomm_Intelligent_Multimedia_SDK__QIM_SDK__Reference.pdf) · [Linux CAMSS](https://docs.kernel.org/admin-guide/media/qcom_camss.html) |
| 其他公开栈或闭源 ISP | 公开栈沿设备图找到 sensor、receiver、ISP 与写端，在 HAL 或 pipeline handler 修改配置验证、输入格式、raw/pre-ISP 与 processed/post-ISP 输出选择和请求完成。私有栈从厂商 SDK 的 session 接口、模式查询、管线描述、缓冲分配及完成回调反向对应；内部由固件实现的节点用厂商支持的配置和诊断接口定位。 | 在可见边界固定输入流、输出格式、请求号和时间戳，分别取得选模、输入和输出证据。无法观察取数点之前的处理时，将该段标为待厂商确认；仍可独立检查输出尺寸、行布局和逐帧关联。libcamera 可从 `generateConfiguration` 和 `configure` 追到 `queueRequestDevice`，再用 `completeBuffer`、`completeRequest` 核对归还。[libcamera PipelineHandler 接口](https://docs.libcamera.org/master/internal-api/classlibcamera_1_1PipelineHandler.html) |

### 6.1 闭源 HAL 高位深格式链追踪、离线 ARM64 回归与副流失配铁律

在闭源 MTK / 厂商 HAL 上打通非原厂位深（如 RAW14）时，仅改传感器 `DT=0x2d` 远远不够，必须沿格式枚举链逐段核对并离线验证：
1. **完整格式映射链（以 MTK ISP7s RAW14 为例）**：
   - `libcam.halsensor.so` 中必须**同时**修补 `ImgSensorDrv::getType()` 与 `getType_by_Scenario()`，将 `outputFormat 20..23`（RAW14）归入类型 `8`；
   - **易漏双表联动**：`HalSensorList::querySensorInfo` 不仅用类型 `8` 查 `rawSensorBit[8] = 3`（14-bit），还要同步将 `rawFmtType[8]` 由 `1` 改为 **`3`**——因为下游 `FeatureSettingPolicy::evaluateDeviceRawBitDepth` 默认按 `bitdepth = 8 + 2 × rawFmtType` 计算位深；
   - 继续向下游核实 `pipemgr` 媒体码到 V4L2 FourCC 映射（如 `0x885f → RG14`、`0x880f → MBRE`、`0x881f → MFRE`）、`camcoordinator` 的 NodeId 跳表以及 `RAW16NodeImp::unpackRaw10` 解包分支。
2. **离线 ARM64 回归测试法（上机前先 100% 证伪分支错误）**：
   - 修改复杂分类函数前，像早期 `verify_raw14_mapping.py` 那样，从修补后的 `.so` 中抽出目标机器码，编译成独立 ARM64 宿主机/QEMU/ADB 命令行测试程序，遍历全部 `0..255` 及边界输入验证返回值与原版期望逐一吻合，再挂载上机。
3. **副流（PDAF）失配可直接让主 RAW 整队零帧**：
   - 切忌以为“只坏副流不影响主图”。在 X90 Pro 早期 TraceFS A/B 实测中，主图一直是 `DT=0x2d` 未变，仅因 PDAF 发送 `0x3087=0x32` 与接收描述符 `0x30` 不一致（`cam_mux_37 RES=0`），主 RAW 队列 `DQBUF` 直接归 **0**（辅助队列却吐出 1 次，极具迷惑性）；仅将 `0x3087` 退回 `0x30` 立即恢复 **107 次**，直到两端同步补齐 `dt=0x32 / valid_bit=10 / remap=0x03 (RAW14)` 后才完整切到 `0x32`。

### 6.2 闭源 ELF 代码洞段界铁律、单 `.so` A/B 定位与确定性打包

在闭源 HAL `.so` 末尾追加代码洞或定位回归崩溃时，务必守住三项工程边界（实证见 [00 · 思维链 20 / 21](00_逆向思维链与跨机型排障方法论.md)）：
1. **代码洞必须显式校验并扩展 RX `PT_LOAD` 边界**：哪怕填充位置在文件内恰好全 `0`，也绝不能写到 `p_offset + p_filesz` 之外而依赖内核 `0x1000` 页对齐“凑巧可用”；必须核实当前 RX `PT_LOAD` 的 `p_filesz == p_memsz` 并在不超过下一个段起始地址（如 `0x10c000`）的前提下，同步扩展程序头中的 `p_filesz` 与 `p_memsz`（例如将 `libmtkcam_hal_core_featurepolicy.so` 由 `0xcda40` 扩至 `0xcda5c`）。
2. **新功能引入回归崩溃优先做单 `.so` A/B 热替换**：遇到“同驱动下某版本某模式闪退”时，在 `STATE=on` 下只临时 `mount --bind` 替换单个可疑 `.so` 并**重启对应 `camerahalserver` / 相机服务使新映射真正生效**（或核对新进程 PID 与 `/proc/<pid>/maps`），对照切换前后 `dmesg` 场景码（例如回退 `featurepolicy` 重启 HAL 即恢复原厂 4K60 `scen: 6`），30 秒即可将 20 个文件的搜索面收敛到单一目标。
3. **二进制修改必须可确定性重建与离线指令仿真**：禁止脱离脚本手工 hex 编辑后直接发布；应在构建脚本（如 `rebuild_v39_tmfix.py`）锁定未修改基线输入与精确输出 SHA-256、对所有修改字节区间做白名单 diff、并用 **NDK `llvm-objdump`** 与分支仿真（覆盖全部条件路径）及原子发布恢复 `--self-test` 全量验证。

## 7. 以同一帧完成验收

1. **单 RAW。** 对默认模式和目标模式各保存一组请求、结果与原始平面。记录所用物理相机、目标模式读出窗口、接收主图有效行数、RAW tap 的 CFA/位深、DMA 尺寸和应用实际行跨度。按行解包，核对有效区域四角、裁剪与 CFA 相位。申请尺寸、预览放大或 DNG 文件体积单独只能支持对应层的结论。
2. **逐项加流。** 给可行组合增加预览，再尝试应用同时需要的其他输出。分别记录组合是否公布、配置是否接受、当帧 target、底层模式、帧间隔、DMA 溢出和可用缓冲数。若只有特定组合失败，保留最后一个成功组合以及首次失败的输入差异。
3. **校验元数据和图像。** 在 CSI、ISP 的 RAW 取数点和应用 Image 三处分别登记可见分量、采样编码、已知处理以及同帧关联证据。对线性输出，在固定增益/光照下扫曝光，检验未饱和区的减黑响应。仅有应用 RAW 时，能实测容器布局与输出响应；两条增益分量及融合位置可能仍未知。 以稳定照明拍固定细节图和均匀区域，比较视场、边缘真实细节、黑白电平和采样排列。`SENSOR_INFO_BINNING_FACTOR` 描述分组信息。设备同时声明超高分辨率和 `REMOSAIC_REPROCESSING` 能力时，查询适用的逐帧布尔结果 `SENSOR_RAW_BINNING_FACTOR_USED`，结合像素模式判断 RAW 是否保留分组 Bayer 排列。曝光起始、帧完成和 fence signal 是三个不同时间点，应分别记录。[Android 逐帧 RAW 元数据](https://developer.android.com/reference/android/hardware/camera2/CaptureResult)
4. **连拍、取消、重开。** 在消费者保持正常归还及刻意延迟归还两种情况下统计完成帧与缓冲。取消后重配回默认，再回目标模式。验收记录写明首次失配在 PHY、VC 路由、RAW 取数、DMA 布局、HAL 分派或应用解包中的哪一层，并附相邻两层的同帧数据。没有传感器读出与 RAW 取数证据的设备，可报告“应用已收到指定尺寸 RAW，物理采样方式待证”。

[返回主手册](README.md)
