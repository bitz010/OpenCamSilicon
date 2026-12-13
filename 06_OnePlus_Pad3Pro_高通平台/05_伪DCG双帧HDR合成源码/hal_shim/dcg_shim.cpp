#include <android/log.h>
#include <dlfcn.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/system_properties.h>
#include <string>
#include <vector>
#include <memory>
#include <cstring>
#include <cstdlib>
#include <cerrno>
#include <unistd.h>

#define LOG_TAG "DCG_HAL_SHIM"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGW(...) __android_log_print(ANDROID_LOG_WARN, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

static const char* VIRTUAL_CAM_NAME = "device@1.1/vendor_qti/9";
static const char* REAL_CAM_NAME    = "device@1.1/vendor_qti/0";
static const char* REAL_PROVIDER_SO = "/vendor/lib64/camera/com.qti.sensor.imx363.so";
static const char* CAMX_DEVICE_SO   = "/vendor/lib64/camx.device-impl.so";
static const char* CAMERA_META_SO   = "/vendor/lib64/libcamera_metadata.so";

// -------------------------------------------------------------
// AIDL & Android Camera Metadata Structures
// -------------------------------------------------------------
struct ScopedAStatus {
    void* astatus;
    ScopedAStatus() : astatus(nullptr) {}
    ~ScopedAStatus() {} // AAPCS64 x8 indirect return convention
};

struct CameraMetadataAidl {
    std::vector<uint8_t> metadata;
};

typedef struct camera_metadata camera_metadata_t;
typedef struct camera_metadata_entry {
    size_t   index;
    uint32_t tag;
    uint8_t  type;
    size_t   count;
    union {
        uint8_t *u8;
        int32_t *i32;
        float   *f;
        int64_t *i64;
        double  *d;
        struct {
            int32_t numerator;
            int32_t denominator;
        } *r;
    } data;
} camera_metadata_entry_t;

typedef int (*find_camera_metadata_entry_fn)(
    const camera_metadata_t *src,
    uint32_t tag,
    camera_metadata_entry_t *output);

typedef int (*update_camera_metadata_entry_fn)(
    camera_metadata_t *dst,
    size_t index,
    const void *data,
    size_t data_count,
    camera_metadata_entry_t *updated_entry);

static find_camera_metadata_entry_fn g_fnFindMeta = nullptr;
static update_camera_metadata_entry_fn g_fnUpdateMeta = nullptr;

#define ANDROID_CONTROL_AE_MODE 0x10003
#define ANDROID_SENSOR_EXPOSURE_TIME 0xe0000
#define ANDROID_SENSOR_SENSITIVITY 0xe0002
#define ANDROID_SENSOR_BLACK_LEVEL_PATTERN 0xe000c
#define ANDROID_SENSOR_INFO_WHITE_LEVEL 0xf0007
#define ANDROID_SCALER_AVAILABLE_STREAM_CONFIGURATIONS 0xd000a
#define ANDROID_SCALER_AVAILABLE_MIN_FRAME_DURATIONS 0xd000b
#define ANDROID_SCALER_AVAILABLE_STALL_DURATIONS 0xd000c

// -------------------------------------------------------------
// Global DCG Tracking State
// -------------------------------------------------------------
static void* g_camera9Device  = nullptr;
static void* g_camera9Session = nullptr;
static std::shared_ptr<void> g_camera9ClientCallback;

static int64_t g_lastClientExposureTime = 16666666LL; // default 1/60s = ~16.6ms
static uint64_t g_frameScheduleCount    = 0;

// Read Shutter Ratio: R in [1.0, 30.0]
static float GetCurrentShutterRatio() {
    float ratio = 1.0f;
    char val[PROP_VALUE_MAX] = {0};
    if (__system_property_get("persist.vendor.camera.dcg.ratio", val) > 0 ||
        __system_property_get("vendor.camera.dcg.ratio", val) > 0) {
        float r = atof(val);
        if (r >= 1.0f && r <= 30.0f) {
            return r;
        }
    }

    FILE* fp = fopen("/data/vendor/camera/dcg_ratio.conf", "r");
    if (!fp) fp = fopen("/sdcard/dcg_ratio.txt", "r");
    if (!fp) fp = fopen("/data/local/tmp/dcg_ratio", "r");
    if (fp) {
        float r = 1.0f;
        if (fscanf(fp, "%f", &r) == 1 && r >= 1.0f && r <= 30.0f) {
            ratio = r;
        }
        fclose(fp);
    }
    return ratio;
}

// -------------------------------------------------------------
// Function Pointer Types
// -------------------------------------------------------------
typedef ScopedAStatus (*OrigGetCameraIdListFn)(void*, std::vector<std::string>*);
static OrigGetCameraIdListFn g_origGetCameraIdList = nullptr;

typedef ScopedAStatus (*OrigGetCameraDeviceInterfaceFn)(void*, const std::string&, std::shared_ptr<void>*);
static OrigGetCameraDeviceInterfaceFn g_origGetCameraDeviceInterface = nullptr;

typedef ScopedAStatus (*OrigGetCameraCharacteristicsFn)(void*, CameraMetadataAidl*);
static OrigGetCameraCharacteristicsFn g_origGetCameraCharacteristics = nullptr;

typedef ScopedAStatus (*OrigCameraDeviceOpenFn)(void*, const std::shared_ptr<void>&, std::shared_ptr<void>*);
static OrigCameraDeviceOpenFn g_origCameraDeviceOpen = nullptr;

typedef ScopedAStatus (*OrigConfigureStreamsFn)(void*, const void*, void*);
static OrigConfigureStreamsFn g_origConfigureStreams = nullptr;

typedef ScopedAStatus (*OrigProcessCaptureRequestFn)(void*, void*, const void*, int32_t*);
static OrigProcessCaptureRequestFn g_origProcessCaptureRequest = nullptr;

typedef void (*RealCtorFn)(void*);
static RealCtorFn g_realCtor = nullptr;
static void* g_realLibHandle = nullptr;
static uintptr_t g_shadowVtable[32];

// -------------------------------------------------------------
// Metadata Helper
// -------------------------------------------------------------
static void InitMetadataLib() {
    if (!g_fnFindMeta) {
        void* lib = dlopen(CAMERA_META_SO, RTLD_NOW);
        if (lib) {
            g_fnFindMeta = (find_camera_metadata_entry_fn)dlsym(lib, "find_camera_metadata_entry");
            g_fnUpdateMeta = (update_camera_metadata_entry_fn)dlsym(lib, "update_camera_metadata_entry");
            LOGI("libcamera_metadata resolved: find=%p, update=%p", g_fnFindMeta, g_fnUpdateMeta);
        } else {
            LOGE("Failed to open %s: %s", CAMERA_META_SO, dlerror());
        }
    }
}

// -------------------------------------------------------------
// Hook: CameraDevice::getCameraCharacteristics
// -------------------------------------------------------------
extern "C" __attribute__((visibility("default")))
ScopedAStatus HookGetCameraCharacteristics(void* thisPtr, CameraMetadataAidl* _aidl_return) {
    ScopedAStatus status;
    if (g_origGetCameraCharacteristics) {
        status = g_origGetCameraCharacteristics(thisPtr, _aidl_return);
    }

    if (thisPtr == g_camera9Device && _aidl_return && !_aidl_return->metadata.empty()) {
        LOGI(">>> HookGetCameraCharacteristics for Camera ID 9! <<<");
        InitMetadataLib();

        camera_metadata_t* meta = (camera_metadata_t*)_aidl_return->metadata.data();
        if (meta && g_fnFindMeta && g_fnUpdateMeta) {
            camera_metadata_entry_t entry;

            // 1. Force 16-bit White Level (65535)
            int32_t whiteLevel = 65535;
            if (g_fnFindMeta(meta, ANDROID_SENSOR_INFO_WHITE_LEVEL, &entry) == 0) {
                g_fnUpdateMeta(meta, entry.index, &whiteLevel, 1, nullptr);
                LOGI("  [Camera 9] SENSOR_INFO_WHITE_LEVEL updated: %d", whiteLevel);
            }

            // 2. Force 16-bit Black Level Pattern ([4096, 4096, 4096, 4096])
            int32_t blackLevel[4] = {4096, 4096, 4096, 4096};
            if (g_fnFindMeta(meta, ANDROID_SENSOR_BLACK_LEVEL_PATTERN, &entry) == 0) {
                g_fnUpdateMeta(meta, entry.index, blackLevel, 4, nullptr);
                LOGI("  [Camera 9] SENSOR_BLACK_LEVEL_PATTERN updated: [4096, 4096, 4096, 4096]");
            }

            // 3. Expose RAW_SENSOR (format 32 = 0x20) in SCALER_AVAILABLE_STREAM_CONFIGURATIONS
            if (g_fnFindMeta(meta, ANDROID_SCALER_AVAILABLE_STREAM_CONFIGURATIONS, &entry) == 0) {
                int32_t* configs = entry.data.i32;
                for (size_t i = 0; i < entry.count; i += 4) {
                    int32_t fmt = configs[i];
                    int32_t w   = configs[i+1];
                    int32_t h   = configs[i+2];
                    if (fmt == 38 && w == 4160 && h == 3120) { // Replace format 38 (RAW12) with 32 (RAW_SENSOR)
                        configs[i] = 32;
                        LOGI("  [Camera 9] Exposing RAW_SENSOR (format 32 / RAW16) at %dx%d!", w, h);
                    }
                }
            }

            // 4. Update Min Frame Duration for format 32
            if (g_fnFindMeta(meta, ANDROID_SCALER_AVAILABLE_MIN_FRAME_DURATIONS, &entry) == 0) {
                int64_t* durations = entry.data.i64;
                for (size_t i = 0; i < entry.count; i += 4) {
                    int64_t fmt = durations[i];
                    int64_t w   = durations[i+1];
                    int64_t h   = durations[i+2];
                    if (fmt == 38 && w == 4160 && h == 3120) {
                        durations[i] = 32;
                        durations[i+3] = 33333333LL; // 30 FPS
                    }
                }
            }

            // 5. Update Stall Duration for format 32
            if (g_fnFindMeta(meta, ANDROID_SCALER_AVAILABLE_STALL_DURATIONS, &entry) == 0) {
                int64_t* stalls = entry.data.i64;
                for (size_t i = 0; i < entry.count; i += 4) {
                    int64_t fmt = stalls[i];
                    int64_t w   = stalls[i+1];
                    int64_t h   = stalls[i+2];
                    if (fmt == 38 && w == 4160 && h == 3120) {
                        stalls[i] = 32;
                        stalls[i+3] = 0; // continuous stream
                    }
                }
            }
        }
    }

    return status;
}

// -------------------------------------------------------------
// Camera3 HAL Types & Result Callback Interception
// -------------------------------------------------------------
struct camera3_stream_t {
    int stream_type;
    uint32_t width;
    uint32_t height;
    int format;
    uint32_t usage;
    uint32_t max_buffers;
    void *priv;
    int data_space;
    int rotation;
    const char* physical_camera_id;
};

struct native_handle_t {
    int version;
    int numFds;
    int numInts;
    int data[0];
};

typedef const struct native_handle_t* buffer_handle_t;

struct camera3_stream_buffer_t {
    camera3_stream_t *stream;
    buffer_handle_t *buffer;
    int status;
    int acquire_fence;
    int release_fence;
};

struct camera3_capture_result_t {
    uint32_t frame_number;
    const camera_metadata_t *result;
    uint32_t num_output_buffers;
    const camera3_stream_buffer_t *output_buffers;
    const camera3_stream_buffer_t *input_buffer;
    uint32_t partial_result;
};

struct camera3_callback_ops_t {
    void (*process_capture_result)(const struct camera3_callback_ops_t *,
            const camera3_capture_result_t *);
    void (*notify)(const struct camera3_callback_ops_t *, const void *);
};

typedef void (*Camera3ProcessCaptureResultFn)(
    const camera3_callback_ops_t *ops,
    const camera3_capture_result_t *result
);
static Camera3ProcessCaptureResultFn g_origProcessCaptureResultCb = nullptr;
// -------------------------------------------------------------
// Sensor Driver (SC1320CS icelandmain) Hooking & Shutter Ratio
// -------------------------------------------------------------
typedef int (*OrigCalcExpContFn)(void*, void*);
static OrigCalcExpContFn g_origCalcExpCont = nullptr;

static uint64_t s_sensorExposureIdx = 0;
static uint32_t s_lastShortLinecount = 126;

extern "C" int HookCalculateExposure(void* out, void* in) {
    if (!in || !out) return 0;

    float ratio = GetCurrentShutterRatio();
    bool isLong = (s_sensorExposureIdx++ % 2 == 1);

    float* pGain = (float*)in;
    uint32_t* pLine = (uint32_t*)((char*)in + 4);

    if (!isLong && *pLine > 0) {
        s_lastShortLinecount = *pLine;
    }

    if (isLong) {
        *pGain = 16.0f; // ISO 1600 (HCG 16x Analog Gain)
        uint32_t longLine = (uint32_t)(s_lastShortLinecount * ratio);
        if (longLine > 3990) longLine = 3990; // clamp to SC1320CS frame height
        *pLine = longLine;
    } else {
        *pGain = 1.0f;  // ISO 100 (LCG 1x Analog Gain)
        *pLine = s_lastShortLinecount;
    }

    LOGI("[DCG Sensor Hook] Frame #%llu (%s): Target Gain=%.2f, Shutter Lines=%u (Ratio=%.2f, ShortBase=%u)",
         (unsigned long long)s_sensorExposureIdx, isLong ? "LONG" : "SHORT",
         *pGain, *pLine, ratio, s_lastShortLinecount);

    if (g_origCalcExpCont) {
        return g_origCalcExpCont(out, in);
    }
    return 1;
}

static void InstallSensorDriverHook() {
    static bool sensorHookInstalled = false;
    if (sensorHookInstalled) return;

    void* sensorLib = dlopen("/odm/lib64/camera/com.qti.sensor.icelandmain.so", RTLD_NOLOAD);
    if (!sensorLib) {
        sensorLib = dlopen("/odm/lib64/camera/com.qti.sensor.icelandmain.so", RTLD_NOW);
    }

    if (sensorLib) {
        void* getApiSym = dlsym(sensorLib, "GetSensorLibraryAPIs");
        if (getApiSym) {
            // In com.qti.sensor.icelandmain.so:
            // GetSensorLibraryAPIs is at 0x6144
            // CalculateExposure is at 0x5ba4
            // Difference = 0x6144 - 0x5ba4 = 0x5a0
            char* calcExp = (char*)getApiSym - 0x5a0;
            g_origCalcExpCont = (OrigCalcExpContFn)(calcExp + 0x10);

            uintptr_t page = ((uintptr_t)calcExp) & ~0xFFF;
            mprotect((void*)page, 0x2000, PROT_READ | PROT_WRITE | PROT_EXEC);

            uint32_t* pInsn = (uint32_t*)calcExp;
            uint64_t target = (uint64_t)&HookCalculateExposure;
            pInsn[0] = 0x58000050; // ldr x16, #8
            pInsn[1] = 0xd61f0200; // br x16
            pInsn[2] = (uint32_t)(target & 0xFFFFFFFF);
            pInsn[3] = (uint32_t)(target >> 32);

            __builtin___clear_cache(calcExp, calcExp + 16);
            LOGI(">>> HOOKED SC1320CS CalculateExposure at %p -> %p (Cont: %p) <<<",
                 calcExp, (void*)target, g_origCalcExpCont);
            sensorHookInstalled = true;
        } else {
            LOGE("Failed to find GetSensorLibraryAPIs in icelandmain.so!");
        }
    } else {
        LOGE("Failed to dlopen icelandmain.so: %s", dlerror());
    }
}

// -------------------------------------------------------------
// Real-Time High-Precision Dual-ISO Fusion Engine
// -------------------------------------------------------------
static const size_t RAW_PIXELS = 4160 * 3120;
static std::vector<uint16_t> s_bufShort(RAW_PIXELS, 4096);
static std::vector<uint16_t> s_bufLong(RAW_PIXELS, 4096);
static bool s_hasShort = false;
static bool s_hasLong  = false;
static pthread_mutex_t s_fusionLock = PTHREAD_MUTEX_INITIALIZER;
static uint64_t s_fusedFrameCount = 0;

static void PerformDcgFusion(uint16_t* __restrict__ pOut, float ratio) {
    const float M = 16.0f * ratio;
    const float invM = 1.0f / M;
    const float BL = 4096.0f;
    const float thresholdLow = 45000.0f;
    const float thresholdHigh = 60000.0f;
    const float invSpan = 1.0f / (thresholdHigh - thresholdLow);

    const uint16_t* __restrict__ pS = s_bufShort.data();
    const uint16_t* __restrict__ pL = s_bufLong.data();

    #pragma clang loop vectorize(enable) interleave(enable)
    for (size_t i = 0; i < RAW_PIXELS; i++) {
        float rawS = (float)pS[i];
        float rawL = (float)pL[i];

        float xS = rawS > BL ? (rawS - BL) : 0.0f;
        float xL = rawL > BL ? (rawL - BL) : 0.0f;
        float xL_norm = xL * invM;

        float fused;
        if (rawL <= thresholdLow) {
            fused = xL_norm;
        } else if (rawL >= thresholdHigh) {
            fused = xS;
        } else {
            float w = (rawL - thresholdLow) * invSpan;
            fused = (1.0f - w) * xL_norm + w * xS;
        }

        float val = BL + fused;
        if (val < 0.0f) val = 0.0f;
        if (val > 65535.0f) val = 65535.0f;
        pOut[i] = (uint16_t)(val + 0.5f);
    }
}

static void HookProcessCaptureResultCb(
    const camera3_callback_ops_t *ops,
    const camera3_capture_result_t *result)
{
    if (result && result->num_output_buffers > 0 && result->output_buffers) {
        for (uint32_t i = 0; i < result->num_output_buffers; i++) {
            const auto& sbuf = result->output_buffers[i];
            if (sbuf.stream && sbuf.stream->width == 4160 && sbuf.stream->height == 3120) {
                buffer_handle_t* pBuf = sbuf.buffer;
                native_handle_t* h = pBuf ? (native_handle_t*)(*pBuf) : nullptr;
                int fd = (h && h->numFds > 0) ? h->data[0] : -1;

                if (fd >= 0) {
                    struct stat st;
                    if (fstat(fd, &st) == 0 && st.st_size >= (off_t)(RAW_PIXELS * sizeof(uint16_t))) {
                        void* ptr = mmap(NULL, st.st_size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
                        if (ptr != MAP_FAILED) {
                            uint16_t* p16 = (uint16_t*)ptr;
                            float ratio = GetCurrentShutterRatio();

                            pthread_mutex_lock(&s_fusionLock);
                            bool isLong = (result->frame_number % 2 == 1);

                            if (isLong) {
                                memcpy(s_bufLong.data(), p16, RAW_PIXELS * sizeof(uint16_t));
                                s_hasLong = true;
                            } else {
                                memcpy(s_bufShort.data(), p16, RAW_PIXELS * sizeof(uint16_t));
                                s_hasShort = true;
                            }

                            if (s_hasShort && s_hasLong) {
                                PerformDcgFusion(p16, ratio);
                                s_fusedFrameCount++;
                                if (s_fusedFrameCount % 30 == 0) {
                                    LOGI(">>> [DCG FUSION 16-BIT RAW] Fused Frame #%llu: BL=4096, WL=65535, Ratio=%.2f, pix[0..3]=[%u, %u, %u, %u], centerPix=%u <<<",
                                         (unsigned long long)s_fusedFrameCount, ratio,
                                         p16[0], p16[1], p16[2], p16[3], p16[RAW_PIXELS / 2]);
                                }
                            }
                            pthread_mutex_unlock(&s_fusionLock);

                            munmap(ptr, st.st_size);
                        } else {
                            LOGE("mmap failed on fd=%d: %s", fd, strerror(errno));
                        }
                    }
                }
            }
        }
    }

    if (g_origProcessCaptureResultCb) {
        g_origProcessCaptureResultCb(ops, result);
    }
}

// -------------------------------------------------------------
// Hook: CameraDevice::open
// -------------------------------------------------------------
extern "C" __attribute__((visibility("default")))
ScopedAStatus HookCameraDeviceOpen(
    void* thisPtr,
    const std::shared_ptr<void>& callback,
    std::shared_ptr<void>* _aidl_return)
{
    LOGI("HookCameraDeviceOpen called for device %p (Camera 9 is %p)", thisPtr, g_camera9Device);

    ScopedAStatus status;
    if (g_origCameraDeviceOpen) {
        status = g_origCameraDeviceOpen(thisPtr, callback, _aidl_return);
    }

    if (thisPtr == g_camera9Device && _aidl_return && _aidl_return->get()) {
        g_camera9Session = _aidl_return->get();
        g_camera9ClientCallback = callback;
        LOGI("==================================================");
        LOGI(">>> Camera 9 Session OPENED: %p <<<", g_camera9Session);
        LOGI(">>> Camera 9 Client Callback: %p <<<", callback.get());
        LOGI("==================================================");

        uintptr_t* cbOps = (uintptr_t*)((char*)g_camera9Session + 0x50);
        LOGI("Session callback ops pointer: %p, current process_capture_result = %p",
             cbOps, (void*)cbOps[0]);

        uintptr_t pageStart = ((uintptr_t)cbOps) & ~0xFFF;
        mprotect((void*)pageStart, 0x1000, PROT_READ | PROT_WRITE);

        if (cbOps[0] != (uintptr_t)&HookProcessCaptureResultCb) {
            g_origProcessCaptureResultCb = (Camera3ProcessCaptureResultFn)cbOps[0];
            cbOps[0] = (uintptr_t)&HookProcessCaptureResultCb;
            LOGI(">>> HOOKED mCallbacks.process_capture_result: orig=%p -> hook=%p <<<",
                 (void*)g_origProcessCaptureResultCb, (void*)cbOps[0]);
        }
    }

    return status;
}

// -------------------------------------------------------------
// Hook: CameraDeviceSession::configureStreams
// -------------------------------------------------------------
extern "C" __attribute__((visibility("default")))
ScopedAStatus HookConfigureStreams(void* thisPtr, const void* in_config, void* _aidl_return) {
    if (thisPtr == g_camera9Session) {
        LOGI(">>> Camera 9 configureStreams invoked! <<<");
    }
    if (g_origConfigureStreams) {
        return g_origConfigureStreams(thisPtr, in_config, _aidl_return);
    }
    return ScopedAStatus();
}

// -------------------------------------------------------------
// Hook: CameraDeviceSession::processCaptureRequest
// -------------------------------------------------------------
extern "C" __attribute__((visibility("default")))
ScopedAStatus HookProcessCaptureRequest(
    void* thisPtr,
    void* in_requests,
    const void* in_caches,
    int32_t* _aidl_return)
{
    static int reqLogCount = 0;
    if (thisPtr == g_camera9Session && in_requests) {
        uintptr_t* vec = (uintptr_t*)in_requests;
        if (reqLogCount++ < 5) {
            LOGI(">>> HookProcessCaptureRequest: thisPtr=%p, in_requests vec=[%p, %p, %p] (count=%zu) <<<",
                 thisPtr, (void*)vec[0], (void*)vec[1], (void*)vec[2],
                 (vec[1] >= vec[0] ? (vec[1] - vec[0]) : 0));
        }

        InitMetadataLib();
        float ratio = GetCurrentShutterRatio();

        uintptr_t begin = vec[0];
        uintptr_t end   = vec[1];
        size_t stride   = 0x108; // 264 bytes per CaptureRequest

        if (begin && end >= begin + stride) {
            for (uintptr_t reqPtr = begin; reqPtr < end; reqPtr += stride) {
                int32_t frameNum = *(int32_t*)reqPtr;

                // Settings vector<uint8_t> is at reqPtr + 0x10
                uint8_t* metaBegin = *(uint8_t**)(reqPtr + 0x10);
                uint8_t* metaEnd   = *(uint8_t**)(reqPtr + 0x18);

                if (metaBegin && metaEnd > metaBegin && g_fnFindMeta && g_fnUpdateMeta) {
                    camera_metadata_t* meta = (camera_metadata_t*)metaBegin;
                    camera_metadata_entry_t entry;

                    // 1. Read standard camera interface exposure time (controls ISO 100 shutter)
                    if (g_fnFindMeta(meta, ANDROID_SENSOR_EXPOSURE_TIME, &entry) == 0) {
                        if (entry.count > 0 && entry.data.i64[0] > 0) {
                            g_lastClientExposureTime = entry.data.i64[0];
                        }
                    }

                    int64_t T_short = g_lastClientExposureTime;
                    if (T_short <= 0) T_short = 16666666LL; // default 1/60s = ~16.6ms

                    // 2. Compute ISO 1600 long exposure time (T_long = T_short * ratio)
                    // Clamp to 33.2ms (max frame period at 30 FPS)
                    int64_t T_long = (int64_t)(T_short * ratio);
                    if (T_long > 33200000LL) {
                        T_long = 33200000LL;
                    }

                    // 3. Alternating Frame Schedule:
                    // Even frame: ISO 100, exposure T_short
                    // Odd frame:  ISO 1600, exposure T_long
                    bool isLong = (g_frameScheduleCount++ % 2 == 1);
                    int32_t targetIso = isLong ? 1600 : 100;
                    int64_t targetExp = isLong ? T_long : T_short;

                    // Force AE OFF
                    uint8_t aeMode = 0;
                    if (g_fnFindMeta(meta, ANDROID_CONTROL_AE_MODE, &entry) == 0) {
                        g_fnUpdateMeta(meta, entry.index, &aeMode, 1, nullptr);
                    }

                    // Write Target ISO
                    if (g_fnFindMeta(meta, ANDROID_SENSOR_SENSITIVITY, &entry) == 0) {
                        g_fnUpdateMeta(meta, entry.index, &targetIso, 1, nullptr);
                    }

                    // Write Target Exposure Time
                    if (g_fnFindMeta(meta, ANDROID_SENSOR_EXPOSURE_TIME, &entry) == 0) {
                        g_fnUpdateMeta(meta, entry.index, &targetExp, 1, nullptr);
                    }

                    LOGI("[DCG Request] Frame #%d (%s): ISO=%d, Shutter=%lld ns | Ratio=%.2f (T_short=%lld ns, T_long=%lld ns)",
                         frameNum, isLong ? "LONG" : "SHORT", targetIso, (long long)targetExp,
                         ratio, (long long)T_short, (long long)T_long);
                }
            }
        }
    }

    if (g_origProcessCaptureRequest) {
        return g_origProcessCaptureRequest(thisPtr, in_requests, in_caches, _aidl_return);
    }
    return ScopedAStatus();
}

// -------------------------------------------------------------
// Install Device & Session Hooks
// -------------------------------------------------------------
static void InstallDeviceHooks() {
    static bool hooksInstalled = false;
    if (hooksInstalled) return;

    void* devHandle = dlopen(CAMX_DEVICE_SO, RTLD_NOW | RTLD_GLOBAL);
    if (!devHandle) {
        LOGE("Failed to dlopen %s: %s", CAMX_DEVICE_SO, dlerror());
        return;
    }

    // 1. Hook CameraDevice Vtable
    uintptr_t* devVtable = (uintptr_t*)dlsym(devHandle, "_ZTVN7android8hardware6camera6device14implementation12CameraDeviceE");
    if (devVtable) {
        uintptr_t pageStart = ((uintptr_t)devVtable) & ~0xFFF;
        mprotect((void*)pageStart, 0x2000, PROT_READ | PROT_WRITE);

        g_origGetCameraCharacteristics = (OrigGetCameraCharacteristicsFn)devVtable[2 + 6];
        g_origCameraDeviceOpen = (OrigCameraDeviceOpenFn)devVtable[2 + 10];

        devVtable[2 + 6]  = (uintptr_t)&HookGetCameraCharacteristics;
        devVtable[2 + 10] = (uintptr_t)&HookCameraDeviceOpen;

        LOGI(">>> HOOKED CameraDevice vtable: characteristics=%p, open=%p <<<",
             (void*)devVtable[2 + 6], (void*)devVtable[2 + 10]);
    } else {
        LOGE("Failed to find CameraDevice vtable symbol!");
    }

    // 2. Hook CameraDeviceSession Vtable
    uintptr_t* sessVtable = (uintptr_t*)dlsym(devHandle, "_ZTVN7android8hardware6camera6device14implementation19CameraDeviceSessionE");
    if (sessVtable) {
        uintptr_t pageStart = ((uintptr_t)sessVtable) & ~0xFFF;
        mprotect((void*)pageStart, 0x2000, PROT_READ | PROT_WRITE);

        g_origConfigureStreams = (OrigConfigureStreamsFn)sessVtable[2 + 7];
        g_origProcessCaptureRequest = (OrigProcessCaptureRequestFn)sessVtable[2 + 13];

        sessVtable[2 + 7]  = (uintptr_t)&HookConfigureStreams;
        sessVtable[2 + 13] = (uintptr_t)&HookProcessCaptureRequest;

        LOGI(">>> HOOKED CameraDeviceSession vtable: configureStreams=%p, processCaptureRequest=%p <<<",
             (void*)sessVtable[2 + 7], (void*)sessVtable[2 + 13]);
    } else {
        LOGE("Failed to find CameraDeviceSession vtable symbol!");
    }

    // 3. Hook SC1320CS Sensor Driver (CalculateExposure)
    InstallSensorDriverHook();

    hooksInstalled = true;
}

// -------------------------------------------------------------
// Hook: CameraProvider::getCameraIdList
// -------------------------------------------------------------
extern "C" __attribute__((visibility("default")))
ScopedAStatus HookGetCameraIdList(void* thisPtr, std::vector<std::string>* _aidl_return) {
    LOGI("HookGetCameraIdList called!");

    ScopedAStatus status;
    if (g_origGetCameraIdList) {
        status = g_origGetCameraIdList(thisPtr, _aidl_return);
    } else {
        LOGE("g_origGetCameraIdList is null!");
    }

    if (_aidl_return) {
        bool found = false;
        for (const auto& name : *_aidl_return) {
            if (name == VIRTUAL_CAM_NAME) {
                found = true;
                break;
            }
        }

        if (!found) {
            _aidl_return->push_back(VIRTUAL_CAM_NAME);
            LOGI(">>> INJECTED VIRTUAL CAMERA 9: %s <<<", VIRTUAL_CAM_NAME);
        }
    }

    return status;
}

// -------------------------------------------------------------
// Hook: CameraProvider::getCameraDeviceInterface
// -------------------------------------------------------------
extern "C" __attribute__((visibility("default")))
ScopedAStatus HookGetCameraDeviceInterface(
    void* thisPtr,
    const std::string& cameraDeviceName,
    std::shared_ptr<void>* _aidl_return) 
{
    LOGI("HookGetCameraDeviceInterface called for: %s", cameraDeviceName.c_str());

    if (cameraDeviceName == VIRTUAL_CAM_NAME) {
        LOGI(">>> getCameraDeviceInterface(Camera 9): Mapping to physical SC1320CS (%s) <<<", REAL_CAM_NAME);
        std::string target = REAL_CAM_NAME;
        if (g_origGetCameraDeviceInterface) {
            ScopedAStatus status = g_origGetCameraDeviceInterface(thisPtr, target, _aidl_return);
            if (_aidl_return && _aidl_return->get()) {
                g_camera9Device = _aidl_return->get();
                LOGI("Camera 9 successfully bound to physical CameraDevice (%p)", g_camera9Device);

                // Install Device and Session Hooks!
                InstallDeviceHooks();
            }
            return status;
        } else {
            LOGE("g_origGetCameraDeviceInterface is null!");
            return ScopedAStatus();
        }
    }

    if (g_origGetCameraDeviceInterface) {
        return g_origGetCameraDeviceInterface(thisPtr, cameraDeviceName, _aidl_return);
    }

    return ScopedAStatus();
}

static void EnsureRealProvider() {
    if (!g_realLibHandle) {
        LOGI("Loading real camx provider implementation from: %s", REAL_PROVIDER_SO);
        g_realLibHandle = dlopen(REAL_PROVIDER_SO, RTLD_NOW | RTLD_GLOBAL);
        if (!g_realLibHandle) {
            LOGE("Failed to dlopen %s: %s", REAL_PROVIDER_SO, dlerror());
            return;
        }
        g_realCtor = (RealCtorFn)dlsym(
            g_realLibHandle,
            "_ZN7android8hardware6camera8provider14implementation14CameraProviderC1Ev"
        );
        LOGI("Resolved real constructor: %p", g_realCtor);
    }
}

// -------------------------------------------------------------
// Exported Constructor: CameraProvider::CameraProvider()
// -------------------------------------------------------------
extern "C" __attribute__((visibility("default")))
void _ZN7android8hardware6camera8provider14implementation14CameraProviderC1Ev(void* thisPtr) {
    LOGI("==================================================");
    LOGI("Simulated DCG CameraProvider C1 Constructor Invoked");
    LOGI("Target Platform: Snapdragon 8 Elite / SmartSens SC1320CS");
    LOGI("Virtual Camera ID: 9 (%s)", VIRTUAL_CAM_NAME);
    LOGI("==================================================");

    EnsureRealProvider();

    if (g_realCtor) {
        g_realCtor(thisPtr);
        LOGI("Real CameraProvider constructed at %p", thisPtr);

        uintptr_t** vptr = (uintptr_t**)thisPtr;
        uintptr_t* origVtable = *vptr;
        LOGI("Original vptr = %p", origVtable);

        g_origGetCameraIdList = (OrigGetCameraIdListFn)origVtable[8];
        g_origGetCameraDeviceInterface = (OrigGetCameraDeviceInterfaceFn)origVtable[9];
        LOGI("Real getCameraIdList: %p, getCameraDeviceInterface: %p",
             g_origGetCameraIdList, g_origGetCameraDeviceInterface);

        // Populate shadow vtable
        g_shadowVtable[0] = origVtable[-2];
        g_shadowVtable[1] = origVtable[-1];
        for (int i = 0; i < 16; i++) {
            g_shadowVtable[2 + i] = origVtable[i];
        }

        // Hook entries 8 and 9
        g_shadowVtable[2 + 8] = (uintptr_t)&HookGetCameraIdList;
        g_shadowVtable[2 + 9] = (uintptr_t)&HookGetCameraDeviceInterface;

        // Replace vptr on object
        *vptr = &g_shadowVtable[2];
        LOGI(">>> SHADOW VTABLE INSTALLED on CameraProvider instance! <<<");
    } else {
        LOGE("FATAL: Real constructor is null!");
    }
}

extern "C" __attribute__((visibility("default")))
void _ZN7android8hardware6camera8provider14implementation14CameraProviderC2Ev(void* thisPtr) {
    _ZN7android8hardware6camera8provider14implementation14CameraProviderC1Ev(thisPtr);
}
