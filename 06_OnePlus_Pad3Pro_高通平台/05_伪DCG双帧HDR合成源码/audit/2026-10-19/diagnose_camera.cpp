#include <iostream>
#include <chrono>
#include <thread>
#include <atomic>
#include <vector>
#include <camera/NdkCameraManager.h>
#include <camera/NdkCameraDevice.h>
#include <camera/NdkCameraCaptureSession.h>
#include <media/NdkImageReader.h>
#include <media/NdkImage.h>
#include <android/native_window.h>
#include <android/hardware_buffer.h>

std::atomic<int> g_rawCount(0);
std::atomic<int> g_yuvCount(0);
std::atomic<int> g_resultCount(0);

void onRawAvailable(void*, AImageReader* reader) {
    AImage* img = nullptr;
    media_status_t ms = AImageReader_acquireNextImage(reader, &img);
    if (ms == AMEDIA_OK && img) {
        int c = ++g_rawCount;
        int64_t ts = 0;
        AImage_getTimestamp(img, &ts);
        int w = 0, h = 0, fmt = 0;
        AImage_getWidth(img, &w);
        AImage_getHeight(img, &h);
        AImage_getFormat(img, &fmt);
        int numPlanes = 0;
        AImage_getNumberOfPlanes(img, &numPlanes);
        int len = 0, stride = 0;
        uint8_t* data = nullptr;
        if (numPlanes > 0) {
            AImage_getPlaneData(img, 0, &data, &len);
            AImage_getPlaneRowStride(img, 0, &stride);
        }
        std::cout << ">>> [RAW10 Received] #" << c 
                  << " " << w << "x" << h << " stride=" << stride 
                  << " bytes=" << len << " ts=" << ts << std::endl;
        AImage_delete(img);
    }
}

void onYuvAvailable(void*, AImageReader* reader) {
    AImage* img = nullptr;
    if (AImageReader_acquireNextImage(reader, &img) == AMEDIA_OK && img) {
        int c = ++g_yuvCount;
        if (c == 1 || c % 30 == 0) {
            std::cout << "[YUV Frame] #" << c << std::endl;
        }
        AImage_delete(img);
    }
}

void onCaptureCompleted(void*, ACameraCaptureSession*, ACaptureRequest*, const ACameraMetadata* result) {
    int c = ++g_resultCount;
    int32_t iso = 0;
    int64_t exp = 0;
    ACameraMetadata_const_entry entry;
    if (ACameraMetadata_getConstEntry(result, ACAMERA_SENSOR_SENSITIVITY, &entry) == ACAMERA_OK) {
        iso = entry.data.i32[0];
    }
    if (ACameraMetadata_getConstEntry(result, ACAMERA_SENSOR_EXPOSURE_TIME, &entry) == ACAMERA_OK) {
        exp = entry.data.i64[0];
    }
    if (c == 1 || c % 30 == 0 || g_rawCount.load() > 0) {
        std::cout << "[CaptureResult] #" << c << " ISO=" << iso << " exp=" << (exp / 1e6) << "ms\n";
    }
}

int main(int argc, char** argv) {
    const char* targetCamId = (argc > 1) ? argv[1] : "9";
    std::cout << "=== Camera2 MotionCam-Matching Configuration Test on Camera ID: " << targetCamId << " ===" << std::endl;
    ACameraManager* mgr = ACameraManager_create();
    ACameraDevice* device = nullptr;
    ACameraDevice_StateCallbacks devCallbacks = {
        .context = nullptr,
        .onDisconnected = [](void*, ACameraDevice*) { std::cout << "Device disconnected\n"; },
        .onError = [](void*, ACameraDevice*, int err) { std::cerr << "Device error: " << err << "\n"; }
    };
    if (ACameraManager_openCamera(mgr, targetCamId, &devCallbacks, &device) != ACAMERA_OK) {
        std::cerr << "Failed to open camera " << targetCamId << "\n";
        return 1;
    }

    // Usage: 0x20003 (AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN | AHARDWAREBUFFER_USAGE_CAMERA_OUTPUT)
    uint64_t rawUsage = 0x20003ULL;
    uint64_t yuvUsage = 0x20002ULL;

    AImageReader* rawReader = nullptr;
    media_status_t ms = AImageReader_newWithUsage(4160, 3120, AIMAGE_FORMAT_RAW10, rawUsage, 16, &rawReader);
    if (ms != AMEDIA_OK) {
        std::cerr << "rawReader newWithUsage failed: " << ms << "\n";
        return 1;
    }
    AImageReader_ImageListener rawListener = { .context = nullptr, .onImageAvailable = onRawAvailable };
    AImageReader_setImageListener(rawReader, &rawListener);
    ANativeWindow* rawWin = nullptr;
    AImageReader_getWindow(rawReader, &rawWin);
    ANativeWindow_acquire(rawWin);

    AImageReader* yuvReader = nullptr;
    ms = AImageReader_newWithUsage(640, 480, AIMAGE_FORMAT_YUV_420_888, yuvUsage, 4, &yuvReader);
    if (ms != AMEDIA_OK) {
        std::cerr << "yuvReader newWithUsage failed: " << ms << "\n";
        return 1;
    }
    AImageReader_ImageListener yuvListener = { .context = nullptr, .onImageAvailable = onYuvAvailable };
    AImageReader_setImageListener(yuvReader, &yuvListener);
    ANativeWindow* yuvWin = nullptr;
    AImageReader_getWindow(yuvReader, &yuvWin);
    ANativeWindow_acquire(yuvWin);

    ACaptureSessionOutputContainer* container = nullptr;
    ACaptureSessionOutputContainer_create(&container);

    ACaptureSessionOutput* rawOutput = nullptr;
    ACaptureSessionOutput_create(rawWin, &rawOutput);
    if (argc < 3) ACaptureSessionOutputContainer_add(container, rawOutput);

    ACaptureSessionOutput* yuvOutput = nullptr;
    ACaptureSessionOutput_create(yuvWin, &yuvOutput);
    ACaptureSessionOutputContainer_add(container, yuvOutput);

    ACameraCaptureSession* session = nullptr;
    ACameraCaptureSession_stateCallbacks sessionCallbacks = {
        .context = nullptr,
        .onClosed = [](void*, ACameraCaptureSession*) { std::cout << "[Session] Closed\n"; },
        .onReady = [](void*, ACameraCaptureSession*) { std::cout << "[Session] Ready\n"; },
        .onActive = [](void*, ACameraCaptureSession*) { std::cout << "[Session] Active\n"; }
    };

    camera_status_t cs = ACameraDevice_createCaptureSession(device, container, &sessionCallbacks, &session);
    std::cout << "createCaptureSession: " << cs << std::endl;

    ACameraOutputTarget* rawTarget = nullptr;
    ACameraOutputTarget_create(rawWin, &rawTarget);

    ACameraOutputTarget* yuvTarget = nullptr;
    ACameraOutputTarget_create(yuvWin, &yuvTarget);

    ACaptureRequest* req = nullptr;
    ACameraDevice_createCaptureRequest(device, TEMPLATE_PREVIEW, &req);
    if (argc < 3) ACaptureRequest_addTarget(req, rawTarget);
    ACaptureRequest_addTarget(req, yuvTarget);

    uint8_t aeMode = ACAMERA_CONTROL_AE_MODE_ON;
    ACaptureRequest_setEntry_u8(req, ACAMERA_CONTROL_AE_MODE, 1, &aeMode);
    int32_t iso = 100;
    int64_t exp = 5000000; // 5.0ms (1/200s)
    ACaptureRequest_setEntry_i32(req, ACAMERA_SENSOR_SENSITIVITY, 1, &iso);
    ACaptureRequest_setEntry_i64(req, ACAMERA_SENSOR_EXPOSURE_TIME, 1, &exp);

    ACameraCaptureSession_captureCallbacks capCallbacks = {
        .context = nullptr,
        .onCaptureStarted = [](void*, ACameraCaptureSession*, const ACaptureRequest*, int64_t ts) {
            std::cout << "STARTED ts=" << ts << std::endl;
        },
        .onCaptureProgressed = nullptr,
        .onCaptureCompleted = onCaptureCompleted,
        .onCaptureFailed = [](void*, ACameraCaptureSession*, ACaptureRequest*, ACameraCaptureFailure* f) { std::cerr << "FAILED frame=" << f->frameNumber << " reason=" << f->reason << " seq=" << f->sequenceId << std::endl; },
        .onCaptureSequenceCompleted = nullptr,
        .onCaptureSequenceAborted = [](void*, ACameraCaptureSession*, int id) { std::cerr << "ABORTED seq=" << id << std::endl; },
        .onCaptureBufferLost = [](void*, ACameraCaptureSession*, ACaptureRequest*, ANativeWindow*, int64_t frame) { std::cerr << "BUFFER LOST frame=" << frame << std::endl; }
    };

    int seq = 0;
    cs = ACameraCaptureSession_setRepeatingRequest(session, &capCallbacks, 1, &req, &seq);
    std::cout << "setRepeatingRequest: " << cs << " (seq=" << seq << ")\n";

    std::cout << "Streaming for 4 seconds...\n";
    for (int i = 0; i < 40; ++i) {
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        if (g_rawCount.load() >= 5) {
            std::cout << "Successfully captured " << g_rawCount.load() << " RAW frames! Test verified!\n";
            break;
        }
    }

    std::cout << "Final count: RAW=" << g_rawCount.load() 
              << ", YUV=" << g_yuvCount.load() 
              << ", Results=" << g_resultCount.load() << std::endl;

    ACameraCaptureSession_stopRepeating(session);
    ACameraCaptureSession_close(session);
    ACaptureRequest_free(req);
    ACameraOutputTarget_free(rawTarget);
    ACameraOutputTarget_free(yuvTarget);
    ACaptureSessionOutput_free(rawOutput);
    ACaptureSessionOutput_free(yuvOutput);
    ACaptureSessionOutputContainer_free(container);
    ANativeWindow_release(rawWin);
    ANativeWindow_release(yuvWin);
    AImageReader_delete(rawReader);
    AImageReader_delete(yuvReader);
    ACameraDevice_close(device);
    ACameraManager_delete(mgr);

    return 0;
}

