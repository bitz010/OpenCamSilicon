# 03　Camera2 探测与 RAW 采集

> [!IMPORTANT]
> **编写与阅读铁律（必须包含 100% 完整思维链）**  
> 换一台手机，所有 `.so` 函数地址、栈偏移与厂商 Sensor Mode 编号都会完全变化（同款硅片核心寄存器虽可作差分参考锚点，但模式编号、PLL/PHY 与外围表绝不能照抄；换不同传感器时寄存器表亦完全不同）。**只贴具体地址或代码、不写“怎么想到、怎么从零一步步推出来”的文档，就是没用的垃圾。**  
> 本章及后续所有增补必须 100% 写明完整思维链：① 观察到的现象与约束 → ② 跨机型不变锚点与搜索路径 → ③ 为什么排除其他分支而选择当前方案 → ④ 最小实机验证闭环。跨机型通用推导框架见 [00　逆向思维链与跨机型通用定位方法论](00_逆向思维链与跨机型排障方法论.md)。

本章从 Android 应用能看到的相机 ID 出发，直到把一帧 RAW 像素与同次曝光的元数据写入 DNG。第一次采集选一个公开 ID、默认像素模式、一条 `RAW_SENSOR` 输出和一次快门。记录这个结果，再分别改变物理路由、尺寸或预览组合，失败时就能找到首先改变结果的那一层。

## 1　取得权限，画出应用实际可用的镜头关系

在应用清单声明 `<uses-permission android:name="android.permission.CAMERA" />`。API 23+ 在前台界面检查 `checkSelfPermission`，缺权时通过 `ActivityResultContracts.RequestPermission()` 请求，收到授权回调后再探测、打开。授权被拒时保留原因，回到界面可重新检查。应用专属 `filesDir` 可保存测试 DNG，无需存储权限。发布到公共相册是另外的输出目的地。[运行时权限](https://developer.android.com/training/permissions/requesting?hl=en) · [应用专属文件](https://developer.android.com/training/data-storage/app-specific?hl=en)

| 探测结果 | 应用实际操作 | 如何解释 |
|---|---|---|
| ID 出现在 `CameraManager.cameraIdList` | 读取该 ID 的 characteristics，调用 `openCamera(id, …)` | 这是独立打开的候选。记录镜头朝向、可用焦距、硬件级别和能力。ID 是不透明字符串，列表顺序不能确定主摄或辅助摄。占用、策略和断开仍可使打开失败 |
| 公开 ID 声明 `LOGICAL_MULTI_CAMERA`，API 28+ | 枚举其 `physicalCameraIds`，把每个子 ID 与公开列表取交集 | 交集内的子 ID 也可单独尝试打开。仅出现在子集合的 ID 走逻辑设备的物理输出。API 29+ 可直接查询这种子 ID 的静态特征，API 28 可以枚举和路由，但没有这项隐藏子 ID 查询保证 |
| 通过逻辑设备指定物理 RAW | 打开父 ID，给 RAW 的 `OutputConfiguration` 在创建会话前调用 `setPhysicalCameraId(childId)`，请求中加入这一个 Surface | 父 ID 管会话，子 ID 决定输出和 DNG 标定。普通逻辑流保持物理 ID 为空。结果中的活动物理 ID（若提供）可解释自动切换；它不能代替显式物理输出的结果字典 |
| 没有公开 ID 或父子关系覆盖所需镜头 | 记录应用、权限状态和两张 ID 列表 | 此应用缺少该镜头的公开路由。一次打开一个设备即可做 RAW 验收。同时打开多个独立 ID 是另一项能力，API 30+ 有 `getConcurrentCameraIds()` 可查 |

API 29+ 有些静态键受 CAMERA 权限保护，`getKeysNeedingPermission()` 能列出这些键。采集前在授权后重新取得 characteristics。区分“没有权限”“键缺失／值为 null”“格式或尺寸确实没有枚举到”。[CameraManager](https://developer.android.com/reference/android/hardware/camera2/CameraManager?hl=en) · [CameraCharacteristics](https://developer.android.com/reference/android/hardware/camera2/CameraCharacteristics?hl=en) · [多相机开发指南](https://developer.android.com/media/camera/camera2/multi-camera?hl=en) · [物理输出配置](https://developer.android.com/reference/android/hardware/camera2/params/OutputConfiguration?hl=en#setPhysicalCameraId(java.lang.String))

## 2　按 ID、格式、尺寸表探测

以下 Kotlin 段落可合并在同一个源文件中，使用 Android SDK 和 Kotlin 标准库。以 compileSdk 35 为例；探测函数兼容 API 21+，后面的单次采集函数选用 API 28+ 的会话接口。先在授权后取得 `CameraManager`，调用 `probeRaw(manager) { line -> Log.i("RawProbe", line) }`。尺寸逐组输出，保留来源；一组为空时查看同格式的其他组。

```kotlin
import android.annotation.TargetApi
import android.graphics.ImageFormat
import android.hardware.camera2.*
import android.hardware.camera2.params.OutputConfiguration
import android.hardware.camera2.params.SessionConfiguration
import android.hardware.camera2.params.StreamConfigurationMap
import android.media.Image
import android.media.ImageReader
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.util.Size
import java.io.File
import java.util.concurrent.Executor
import java.util.concurrent.TimeoutException

private fun sizes(map: StreamConfigurationMap?, fmt: Int, slow: Boolean): List<Size> {
    if (map == null || fmt !in map.outputFormats) return emptyList()
    val values = if (!slow) map.getOutputSizes(fmt)
        else if (Build.VERSION.SDK_INT >= 23) map.getHighResolutionOutputSizes(fmt)
        else null
    return values.orEmpty().sortedByDescending { it.width.toLong() * it.height }
}

fun probeRaw(manager: CameraManager, emit: (String) -> Unit) {
    val sdk = Build.VERSION.SDK_INT
    val publicIds = manager.cameraIdList.toSet()
    emit("API=$sdk public=$publicIds")
    val formats = mutableListOf("RAW_SENSOR" to ImageFormat.RAW_SENSOR,
        "RAW10" to ImageFormat.RAW10)
    if (sdk >= 23) formats += "RAW12" to ImageFormat.RAW12

    fun inspect(id: String): CameraCharacteristics? {
        try {
            val c = manager.getCameraCharacteristics(id)
            val caps = c[CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES].orEmptyInts()
            val raw = CameraMetadata.REQUEST_AVAILABLE_CAPABILITIES_RAW in caps
            val ultra = sdk >= 31 &&
                CameraMetadata.REQUEST_AVAILABLE_CAPABILITIES_ULTRA_HIGH_RESOLUTION_SENSOR in caps
            val pixelKey = sdk >= 31 && CaptureRequest.SENSOR_PIXEL_MODE in c.availableCaptureRequestKeys
            emit("id=$id facing=${c[CameraCharacteristics.LENS_FACING]} " +
                "level=${c[CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL]} " +
                "focalMm=${c[CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS]?.contentToString()} " +
                "raw=$raw ultra=$ultra pixelModeRequest=$pixelKey")
            val normal = c[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP]
            val maximum = if (sdk >= 31)
                c[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP_MAXIMUM_RESOLUTION] else null
            for ((label, map) in listOf("default" to normal, "maximum" to maximum)) {
                if (map == null) { emit("$id $label map unavailable"); continue }
                for ((name, fmt) in formats) {
                    emit("$id $label $name regular=${sizes(map, fmt, false)} " +
                        "highRes=${sizes(map, fmt, true)}")
                }
            }
            return c
        } catch (e: CameraAccessException) {
            emit("$id cameraAccess reason=${e.reason}")
        } catch (e: SecurityException) {
            emit("$id permission: ${e.message}")
        } catch (e: IllegalArgumentException) {
            emit("$id invalid/unavailable: ${e.message}")
        }
        return null
    }

    for (id in publicIds) {
        val c = inspect(id) ?: continue
        val caps = c[CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES].orEmptyInts()
        if (sdk >= 28 && CameraMetadata.REQUEST_AVAILABLE_CAPABILITIES_LOGICAL_MULTI_CAMERA in caps) {
            for (child in c.physicalCameraIds) {
                emit("parent=$id physical=$child independent=${child in publicIds}")
                if (sdk >= 29 && child !in publicIds) inspect(child)
            }
        }
    }
}

private fun IntArray?.orEmptyInts(): IntArray = this ?: intArrayOf()
```

`REQUEST_AVAILABLE_CAPABILITIES_RAW` 是标准 RAW 缓冲和解释这些数据所需元数据的能力声明。DNG 基线还要在选定的源上找到 `RAW_SENSOR` 尺寸。`RAW10`、`RAW12` 是独立的可选打包输出，须各自查表。探测中的包装函数将未支持的格式、空列表、API 不可用都显示为空；需要区分时同步记录 API、`outputFormats` 和原始返回值。若列表枚举本身抛出 `CameraAccessException`，由调用方记录原因并在设备可用时重试。[RAW 能力](https://developer.android.com/reference/android/hardware/camera2/CameraMetadata?hl=en#REQUEST_AVAILABLE_CAPABILITIES_RAW) · [图像格式](https://developer.android.com/reference/android/graphics/ImageFormat?hl=en)

| 问题 | 读取或设置 | 成功条件与失败定位 |
|---|---|---|
| 默认模式可用哪些尺寸？ | API 21+ 默认 `SCALER_STREAM_CONFIGURATION_MAP.getOutputSizes(format)`；API 23+ 对同一张表再取 `getHighResolutionOutputSizes(format)` | 后者是按 BURST_CAPTURE 的 20 fps 条件分出的慢速档，判定不含 stall。无 BURST_CAPTURE 时可返回 null。它仍属于默认模式；手动挑最大尺寸时要遍历两组 |
| 最大分辨率模式是否有此 RAW？ | API 31+ 分别读 `SCALER_STREAM_CONFIGURATION_MAP_MAXIMUM_RESOLUTION` 的普通和 high-res 列表，并查请求键 `SENSOR_PIXEL_MODE` | 有 `ULTRA_HIGH_RESOLUTION_SENSOR` 时有相应协议。部分未声明该能力的设备也可公开像素模式键和最大表，可用的强制流组合保证不同，按实表、实键和实际会话判断 |
| 尺寸为何能拍却很慢？ | 对该表、格式、尺寸读取 `getOutputMinFrameDuration` 和 `getOutputStallDuration`（纳秒） | 最短帧周期大于零时，理想速率上界为 `1e9 / minFrameDurationNs` fps。零或缺值跳过换算。另记 stall、曝光和连续结果时间戳；单次写 DNG 的耗时包含 I/O |

依据见 [StreamConfigurationMap](https://developer.android.com/reference/android/hardware/camera2/params/StreamConfigurationMap?hl=en#getHighResolutionOutputSizes(int)) 与 [像素模式及其可选实现](https://developer.android.com/reference/android/hardware/camera2/CaptureRequest?hl=en#SENSOR_PIXEL_MODE)。

## 3　先选 Surface 能用的模式，再对每一帧设置请求

查表的键是同一源的 **格式、宽、高** 三元组。API 31 上已有 `OutputConfiguration.addSensorPixelModeUsed(int)` 和 `CaptureRequest.SENSOR_PIXEL_MODE`。前者在建会话前声明这个 Surface 将在哪些模式使用，后者决定这一帧采用什么模式。API 33 新增的是另一个控制项 `setTimestampBase(int)`。[输出模式规则](https://developer.android.com/reference/android/hardware/camera2/params/OutputConfiguration?hl=en#addSensorPixelModeUsed(int)) · [时间基准](https://developer.android.com/reference/android/hardware/camera2/params/OutputConfiguration?hl=en#setTimestampBase(int))

| 三元组出现位置 | 未显式声明时的推断 | 拍一帧时的做法 |
|---|---|---|
| 仅默认表 | Surface 只供 DEFAULT | 默认请求即可。给此输出添加 MAXIMUM 会导致会话配置失败 |
| 仅最大表 | Surface 只供 MAXIMUM_RESOLUTION | 可以让系统推断输出用途，仍须在采集请求设 MAXIMUM_RESOLUTION。添加 DEFAULT 会导致会话配置失败 |
| 两张表均有 | Surface 只供 DEFAULT | 若拍最大模式，建会话前显式添加 MAXIMUM_RESOLUTION。同一 Surface 要跨两种请求复用，显式添加 DEFAULT 和 MAXIMUM_RESOLUTION，两种模式分别提交请求 |

默认档与最大档专属的 Surface 可以分别属于不同请求；单个请求里的每个 target 都须适配该帧模式，会话组合也须成立。先只配置一条 RAW。可选预览使用查表支持的 SurfaceTexture／SurfaceView 尺寸，在同一会话增加输出，用 `TEMPLATE_PREVIEW` 仅向预览 Surface 发 repeating request；静态快门只瞄准 RAW 即可。先观察 AE/AF 收敛状态（有相应算法时），再采图。若加预览后配置失败，回到单流，依次核预览尺寸、路由、像素模式和组合。预览有画面只验证预览流。[会话与请求](https://developer.android.com/media/camera/camera2/capture-sessions-requests?hl=en) · [CameraDevice 的输出组合](https://developer.android.com/reference/android/hardware/camera2/CameraDevice?hl=en)

## 4　一次快门生成一份 DNG

**调用前置。** 宿主从前台取得权限，在独立的 `HandlerThread` 上串行运行相机状态机。用 `manager.openCamera(publicId, stateCallback, handler)` 打开公开设备，在 `onOpened(device)` 中调用下例。传入已经查表的 `Size`、尚不存在的专属目录文件名，以及要固定的子 ID（独立相机或自动逻辑流传 null）。同一时间只允许一个正在进行的调用，禁用第二次快门，直至完成回调。此例独占设备且拥有会话和 ImageReader；设备由宿主关闭。以下函数不需要预览。没有预热的第一帧可验证传输，画质对照宜另加预览使自动曝光／对焦稳定。[打开设备](https://developer.android.com/reference/android/hardware/camera2/CameraManager?hl=en#openCamera(java.lang.String,android.hardware.camera2.CameraDevice.StateCallback,android.os.Handler)) · [设备状态](https://developer.android.com/reference/android/hardware/camera2/CameraDevice.StateCallback?hl=en)

```kotlin
@TargetApi(28)
fun captureOneDng(
    manager: CameraManager, device: CameraDevice, physicalId: String?,
    size: Size, maximum: Boolean, file: File, handler: Handler,
    done: (Throwable?) -> Unit
): () -> Unit {
    require(Looper.myLooper() == handler.looper)
    val executor = Executor { command -> handler.post(command) }
    var reader: ImageReader? = null
    var session: CameraCaptureSession? = null
    var frame: Image? = null
    var result: TotalCaptureResult? = null
    var ended = false
    var ownsFile = false
    var timer: Runnable? = null

    fun finish(error: Throwable?) {
        if (ended) return
        ended = true
        timer?.let { handler.removeCallbacks(it) }
        session?.close()
        frame?.close()
        frame = null
        reader?.close()
        if (error != null && ownsFile && !file.delete())
            Log.w("RawShot", "清理未完成的 DNG 失败：$file")
        done(error)
    }

    fun guarded(block: () -> Unit) {
        if (!ended) try { block() } catch (e: Exception) { finish(e) }
    }

    guarded {
        val parent = manager.getCameraCharacteristics(device.id)
        val source = if (physicalId == null) parent else {
            require(physicalId in parent.physicalCameraIds)
            require(Build.VERSION.SDK_INT >= 29 || physicalId in manager.cameraIdList)
            manager.getCameraCharacteristics(physicalId)
        }
        require(CameraMetadata.REQUEST_AVAILABLE_CAPABILITIES_RAW in
            source[CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES].orEmptyInts())

        val fmt = ImageFormat.RAW_SENSOR
        val map = if (maximum) {
            require(Build.VERSION.SDK_INT >= 31)
            require(CaptureRequest.SENSOR_PIXEL_MODE in parent.availableCaptureRequestKeys)
            source[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP_MAXIMUM_RESOLUTION]
        } else source[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP]
        require(size in sizes(map, fmt, false) || size in sizes(map, fmt, true))

        val raw = ImageReader.newInstance(size.width, size.height, fmt, 2)
        reader = raw
        val output = OutputConfiguration(raw.surface)
        if (physicalId != null) output.setPhysicalCameraId(physicalId)
        if (maximum && Build.VERSION.SDK_INT >= 31)
            output.addSensorPixelModeUsed(CameraMetadata.SENSOR_PIXEL_MODE_MAXIMUM_RESOLUTION)

        fun pairAndWrite() {
            val image = frame ?: return
            val total = result ?: return
            val meta: CaptureResult = if (physicalId == null) total else {
                @Suppress("DEPRECATION")
                val physical: CaptureResult? = if (Build.VERSION.SDK_INT >= 31)
                    total.physicalCameraTotalResults[physicalId]
                else total.physicalCameraResults[physicalId]
                requireNotNull(physical) { "缺少指定物理相机的本帧结果 $physicalId" }
            }
            val requestTs = total[CaptureResult.SENSOR_TIMESTAMP]
            val sourceTs = meta[CaptureResult.SENSOR_TIMESTAMP]
            Log.i("RawShot", "frame=${total.frameNumber} image=${image.timestamp} " +
                "request=$requestTs source=$sourceTs physical=$physicalId")
            // 默认时间基准的 RAW ImageReader。用请求时间识别帧，用物理 ID 选择标定。
            require(requestTs != null && requestTs > 0 && image.timestamp == requestTs) {
                "RAW 与本次请求的时间戳不匹配"
            }
            if (maximum && Build.VERSION.SDK_INT >= 31) {
                val reported = meta[CaptureResult.SENSOR_PIXEL_MODE]
                check(reported == null || reported == CameraMetadata.SENSOR_PIXEL_MODE_MAXIMUM_RESOLUTION)
                Log.i("RawShot", if (reported == null) "已请求最大模式，逐帧模式未报告"
                      else "HAL 结果已报告最大模式")
            }
            check(image.format == fmt && image.width == size.width && image.height == size.height)
            val normalArray = source[CameraCharacteristics.SENSOR_INFO_PIXEL_ARRAY_SIZE]
            val normalPre = source[CameraCharacteristics.SENSOR_INFO_PRE_CORRECTION_ACTIVE_ARRAY_SIZE]
            Log.i("RawShot", "已收到 RAW ${image.width}x${image.height}，默认阵列=$normalArray 校正前=$normalPre")
            if (Build.VERSION.SDK_INT >= 31) {
                val maxArray = source[CameraCharacteristics.SENSOR_INFO_PIXEL_ARRAY_SIZE_MAXIMUM_RESOLUTION]
                val maxPre = source[CameraCharacteristics.SENSOR_INFO_PRE_CORRECTION_ACTIVE_ARRAY_SIZE_MAXIMUM_RESOLUTION]
                Log.i("RawShot", "最大模式阵列=$maxArray 校正前=$maxPre")
            }
            check(file.createNewFile()) { "请为本次快门提供新文件名" }
            ownsFile = true
            DngCreator(source, meta).use { dng ->
                file.outputStream().use { out -> dng.writeImage(out, image) }
            }
            finish(null)
        }

        raw.setOnImageAvailableListener({ src ->
            guarded imageReady@{
                val next = src.acquireNextImage() ?: return@imageReady
                if (frame != null) { next.close(); error("单次请求收到多帧") }
                frame = next
                pairAndWrite()
            }
        }, handler)

        val captureCallback = object : CameraCaptureSession.CaptureCallback() {
            override fun onCaptureCompleted(s: CameraCaptureSession, q: CaptureRequest,
                                            total: TotalCaptureResult) {
                guarded { result = total; pairAndWrite() }
            }
            override fun onCaptureFailed(s: CameraCaptureSession, q: CaptureRequest,
                                         failure: CaptureFailure) {
                finish(IllegalStateException("capture failed reason=${failure.reason} frame=${failure.frameNumber}"))
            }
            override fun onCaptureSequenceAborted(s: CameraCaptureSession, id: Int) {
                finish(IllegalStateException("sequence aborted $id"))
            }
            override fun onCaptureBufferLost(s: CameraCaptureSession, q: CaptureRequest,
                                             target: android.view.Surface, number: Long) {
                finish(IllegalStateException("RAW buffer lost frame=$number"))
            }
        }
        val state = object : CameraCaptureSession.StateCallback() {
            override fun onConfigured(s: CameraCaptureSession) {
                if (ended) { s.close(); return }
                session = s
                guarded {
                    val request = device.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE)
                    request.addTarget(raw.surface)
                    if (maximum && Build.VERSION.SDK_INT >= 31)
                        request.set(CaptureRequest.SENSOR_PIXEL_MODE,
                            CameraMetadata.SENSOR_PIXEL_MODE_MAXIMUM_RESOLUTION)
                    s.capture(request.build(), captureCallback, handler)
                }
            }
            override fun onConfigureFailed(s: CameraCaptureSession) {
                s.close()
                finish(IllegalStateException("onConfigureFailed"))
            }
        }
        val config = SessionConfiguration(SessionConfiguration.SESSION_REGULAR,
            listOf(output), executor, state)
        timer = Runnable { finish(TimeoutException("等待会话、RAW 或完整结果超时")) }
        handler.postDelayed(timer!!, 15_000L)
        device.createCaptureSession(config)
    }
    return { if (Looper.myLooper() == handler.looper) finish(java.util.concurrent.CancellationException())
             else handler.post { finish(java.util.concurrent.CancellationException()) }
             Unit }
}
```

- **宿主接线。** 在 `onOpened` 里保存函数返回的取消动作。完成回调在同一工作线程执行，接收 null 表示 DNG 已写完，异常表示失败；一次性宿主可在此 `device.close()`。在 `onDisconnected`、`onError` 和前台界面退出时，串行取消当前拍摄、关闭设备，再在设备 `onClosed` 后 `quitSafely()`。若退出早于 `onOpened`，宿主保留取消标志，迟到的设备直接关闭。打开时的同步 `SecurityException`、`CameraAccessException`、非法 ID 和设备回调错误要分别上报；尚未拿到设备也要释放自建线程。15 秒是示例的等帧期限，可按慢速档调整，写盘在工作线程同步完成。API 21–27 做公开 ID 默认 RAW 时，可沿用配对逻辑，改用 `createCaptureSession(listOf(reader.surface), callback, handler)`。
- **DNG 的尺寸门槛。** 写入前日志单独确认 RAW 缓冲已收到。AOSP DngCreator 另检查图像是否匹配源相机的像素阵列或畸变校正前有效阵列，选择最大分辨率参数还涉及能力声明。可选最大模式即使成功出 RAW，写入器仍可能拒绝该尺寸。按这两个阶段分别记录结果；若需保存不匹配的原始平面，可按真实 stride 另存原始字节与同帧元数据用于分析。[AOSP DngCreator 尺寸检查](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/jni/android_hardware_camera2_DngCreator.cpp)
- **会话可选预检。** API 29+ 可在已打开设备上用同一个 `SessionConfiguration` 调 `isSessionConfigurationSupported`。返回 false 记录组合被拒，抛 `UnsupportedOperationException` 记录设备没有预检能力，继续尝试建会话。实际成功以 `onConfigured`、`capture` 和收到两类回调为准。API 28 使用 `SessionConfiguration` 已足够，API 29 的预检不是建会话前提。[预检接口](https://developer.android.com/reference/android/hardware/camera2/CameraDevice?hl=en#isSessionConfigurationSupported(android.hardware.camera2.params.SessionConfiguration))
- **匹配与清理。** 保留默认 ImageReader 时间基准，记录纳秒时间戳和帧号。Image 和最终结果的回调到达顺序不限。`onCaptureProgressed` 仅含部分元数据；写 DNG 等 `onCaptureCompleted`。逻辑设备配物理输出时，同一请求的最终结果中按子 ID 取元数据，配同一子 ID 的静态特征。API 28–30 用 `getPhysicalCameraResults()`，API 31+ 用 `getPhysicalCameraTotalResults()`。示例限制一条物理输出和一个在途请求；多路、多帧实现应按请求与 Surface/物理 ID 分桶，校验时间域，不用最近到达的结果补位。若物理时钟为近似同步，两个镜头自身的曝光起点可不同。默认逻辑 RAW 看逻辑结果。每张取得的 Image 都要关闭，超出 `maxImages` 会阻塞后续帧或在取帧时抛异常。[传感器时间戳](https://developer.android.com/reference/android/hardware/camera2/CaptureResult?hl=en#SENSOR_TIMESTAMP) · [完整与物理结果](https://developer.android.com/reference/android/hardware/camera2/TotalCaptureResult?hl=en) · [图像队列](https://developer.android.com/reference/android/media/ImageReader?hl=en)
- **物理控制。** 指定物理输出路由即可请求其图像。若还要分别设置某个镜头的曝光等覆盖值，应先读父设备的 `getAvailablePhysicalCameraRequestKeys()`，再用 `createCaptureRequest(template, physicalIdSet)` 和 `setPhysicalCameraKey` 设置允许的键。样例只设置请求级像素模式。隐藏子 ID 缺特征、物理帧结果缺失、源没有匹配尺寸或路由组合失败时，分别报告该层，保留独立 ID 或逻辑流的基线。[物理请求键](https://developer.android.com/reference/android/hardware/camera2/CaptureRequest.Builder?hl=en#setPhysicalCameraKey(android.hardware.camera2.CaptureRequest.Key,T,java.lang.String)) · [多相机输出边界](https://source.android.com/docs/core/camera/multi-camera?hl=en)

## 5　解读 RAW 缓冲、黑白电平与 DNG

| 输入 | 操作 | 可复查的结果 |
|---|---|---|
| `RAW_SENSOR` | 记录 image 的宽高、cropRect、plane 数、rowStride 和 pixelStride。标准缓冲单平面，每个样本占 16 位。对这类有定义步幅的平面，坐标 (x,y) 相对首样本的字节位置为 `y*rowStride + x*pixelStride`。用 `plane.buffer.duplicate().order(java.nio.ByteOrder.nativeOrder())` 读取 u16，Kotlin 中 `short.toInt() and 0xffff` 得无符号值。检查实际 buffer limit，末行尾部填充可能不映射 | 行距单位是字节，合法像素位深由元数据和数据决定。DNG 用 `writeImage` 直接消费原 Image，保留 stride；只读统计使用 buffer 的 duplicate，不改原 position |
| 打包 RAW10 / RAW12 | RAW10 每行 4 像素占 5 字节，前 4 字节是各像素高 8 位，第 5 字节由低到高分别存 P0…P3 的低 2 位。RAW12 每 2 像素占 3 字节，第三字节低／高半字节分别给 P0／P1。按 rowStride 换行，打包格式的 pixelStride 为 0 | RAW10/12 都是可选读取路径。DngCreator.writeImage 接收 `RAW_SENSOR`；打包数据另存时同时保留格式、步幅、尺寸和匹配结果 |
| 黑电平与白电平 | API 24+ 优先查该帧 `SENSOR_DYNAMIC_BLACK_LEVEL`（4 个浮点值）、`SENSOR_DYNAMIC_WHITE_LEVEL`；分别缺失时回退同一源的 `SENSOR_BLACK_LEVEL_PATTERN`、`SENSOR_INFO_WHITE_LEVEL`。动态黑电平按源 CFA 声明的通道顺序，标准 Bayer 的静态 2×2 模板按行优先位置，静态 `getOffsetForIndex(column,row)` 接受列在前 | 对已确认的标准 2×2 CFA，以传感器有效坐标定位模板（裁剪时保留原始奇偶位置），按 `(sample-black)/(white-black)` 得线性归一值，前提为 white > black。饱和统计保留原始值；显示时可截到 [0,1]。白电平使用 RAW 码值单位，不能从 16 位容器推定为 65535 |
| DNG 文件 | 核对像素尺寸、有效区、CFA、BlackLevel、WhiteLevel、曝光时间、ISO 与匹配结果。Bayer 源另核色彩变换；单色与其他阵列按实际源元数据解释。最大模式记录返回的像素模式及对应活动区／预校正活动区。若提供 `SENSOR_RAW_BINNING_FACTOR_USED`，一并记录 | 有效 DNG 验收包括重新打开、读取像素和标定，并与受控灰阶、几何实拍对照。最大模式的 RAW 尺寸和排列可能随重马赛克路径改变，尺寸本身只证明应用收到这些像素 |

依据见 [ImageFormat 的具体打包表](https://developer.android.com/reference/android/graphics/ImageFormat?hl=en#RAW10)、[Image.Plane 的步幅和缓冲边界](https://developer.android.com/reference/android/media/Image.Plane?hl=en)、[逐帧黑电平](https://developer.android.com/reference/android/hardware/camera2/CaptureResult?hl=en#SENSOR_DYNAMIC_BLACK_LEVEL)、[静态黑电平模板](https://developer.android.com/reference/android/hardware/camera2/params/BlackLevelPattern?hl=en)、[逐帧白电平](https://developer.android.com/reference/android/hardware/camera2/CaptureResult?hl=en#SENSOR_DYNAMIC_WHITE_LEVEL) 和 [DngCreator 的输入与异常](https://developer.android.com/reference/android/hardware/camera2/DngCreator?hl=en#writeImage(java.io.OutputStream,android.media.Image))。

- **真/伪高位深（如 RAW14）像素级验收判据**：容器 `RAW_SENSOR (16-bit)`、文件头白电平 `16383`、甚至驱动请求侧见到 `RG14/8192` **都不足以证明交付了真实 >10-bit 采样**。必须对解码后的原始 `uint16_t` Bayer 逐点统计**低位非零比例**与**四通道码值步长最大公约数（GCD）**（并配对驱动侧实际 `DT` 与 Gate 使能对照）：
  - **伪 RAW14 反例**（X90 Pro 11-28 `15:44` 失败片）：虽标 `raw16` / 白电平 `16383`，但 56 帧 `704,643,072` 样本**低 4 位全为 0**、步长 `16`（范围 `1008..16368`），仅为 10-bit `63..1023` 左移 4 位；同理在保持 RG14 接收但关闭 DCG Gate `0x3170=0` 时，47 帧亦全部退回 `16` 的倍数；
  - **真 RAW14 验收**（同日 `17:00` 修正片）：57 帧中有 `187,120,241` 样本低 4 位非零，四通道码值步长 **`GCD = 1`**，有效范围实测直达 `15408`。

## 6　按最后一个成功事件定位

| 最后成功事件 | 下一个检查点 | 应保留的证据 |
|---|---|---|
| 已授权，未打开 | 公共 ID、设备占用、设备策略、拔出或前后台状态 | SDK、公开 ID、父子关系、CameraAccessException.reason 或设备错误码 |
| 已打开，会话配置失败 | 用源相机的精确三元组建立单流 DEFAULT 基线，再单独改变物理 ID、MAXIMUM 或添加预览 | 普通／高分／最大表、OutputConfiguration 的物理 ID 和模式、预检结果、onConfigureFailed |
| 已配置，提交失败或缓冲丢失 | request target 是否就是配置过的 Surface，pixel mode 是否覆盖该 target，用 capture failure／buffer lost 的帧号核对 | 请求模式、图像格式、物理路由、请求序号、失败原因 |
| 已发快门，只有结果或只有图像 | 核回调线程是否阻塞、队列是否有未关图像、是否误用部分结果、物理结果字典和时间基准 | 回调事件序列、frameNumber、image／逻辑／物理时间戳、超时和清理结果 |
| 图像和结果已匹配，DNG 写入失败 | 非 RAW_SENSOR 或尺寸／元数据不相容可抛参数异常；必要元数据不足可抛状态异常；写盘检查路径、空间和 I/O 异常 | 完整异常类型、源 ID、元数据缺项、image 三元组。先保留默认单流的结果，逐项复查新组合 |
| 能写 DNG，颜色、亮度、视场异常 | 按源核 CFA、有效区、黑白电平、字节序、行距、物理标定和像素模式；顺序检查源 RAW、解码结果及显示 | 一帧配套的请求、结果、文件标签与实际像素统计。应用验收可确认交付格式；传感器读出和传输模式另需下层证据 |

[返回主手册](README.md)
