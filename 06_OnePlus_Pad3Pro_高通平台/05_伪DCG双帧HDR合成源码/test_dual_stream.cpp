#include <iostream>
#include <chrono>
#include <thread>
#include <atomic>
#include <mutex>
#include <condition_variable>
#include <camera/NdkCameraManager.h>
#include <camera/NdkCameraDevice.h>
#include <camera/NdkCameraCaptureSession.h>
#include <media/NdkImageReader.h>
#include <media/NdkImage.h>

std::atomic<int> g_yuvCount(0);
std::atomic<int> g_rawCount(0);
std::atomic<int> g_captureCompletedCount(0);
std::mutex g_mutex;
std::condition_variable g_cv;
bool g_ready = false;

void onYuvAvailable(void*, AImageReader* reader) {
    AImage* image = nullptr;
    if (AImageReader_acquireLatestImage(reader, &image) == AMEDIA_OK && image) {
        int c = ++g_yuvCount;
        if (c % 10 == 0) {
            std::cout << "[YUV] Received frame #" << c << std::endl;
        }
        AImage_delete(image);
    }
}

void onRawAvailable(void*, AImageReader* reader) {
    AImage* image = nullptr;
    if (AImageReader_acquireNextImage(reader, &image) == AMEDIA_OK && image) {
        int64_t ts = 0;
        AImage_getTimestamp(image, &ts);
        int w = 0, h = 0, fmt = 0;
        AImage_getWidth(image, &w);
        AImage_getHeight(image, &h);
        AImage_getFormat(image, &fmt);
        int numPlanes = 0;
        AImage_getNumberOfPlanes(image, &numPlanes);
        int len = 0, stride = 0;
        uint8_t* data = nullptr;
        if (numPlanes > 0) {
            AImage_getPlaneData(image, 0, &data, &len);
            AImage_getPlaneRowStride(image, 0, &stride);
        }
        int c = ++g_rawCount;
        std::cout << ">>> [RAW Frame Received] #" << c 
                  << " fmt=0x" << std::hex << fmt << std::dec
                  << " " << w << "x" << h << " stride=" << stride 
                  << " len=" << len << " ts=" << ts << std::endl;
        AImage_delete(image);
    }
}

void onCaptureCompleted(void*, ACameraCaptureSession*, ACaptureRequest*, const ACameraMetadata* result) {
    int c = ++g_captureCompletedCount;
    int32_t iso = 0;
    int64_t exp = 0;
    ACameraMetadata_const_entry entry;
    if (ACameraMetadata_getConstEntry(result, ACAMERA_SENSOR_SENSITIVITY, &entry) == ACAMERA_OK) {
        iso = entry.data.i32[0];
    }
    if (ACameraMetadata_getConstEntry(result, ACAMERA_SENSOR_EXPOSURE_TIME, &entry) == ACAMERA_OK) {
        exp = entry.data.i64[0];
    }
    if (c % 10 == 0 || g_rawCount.load() > 0) {
        std::cout << "[CaptureResult] count=" << c << " ISO=" << iso << " exp=" << exp << std::endl;
    }
}

int main(int argc, char** argv) {
    const char* targetCamId = (argc > 1) ? argv[1] : "9";
    std::cout << "Testing Dual Stream on Camera ID: " << targetCamId << std::endl;

    ACameraManager* mgr = ACameraManager_create();
    ACameraDevice* device = nullptr;
    ACameraDevice_StateCallbacks devCallbacks = {
        .context = nullptr,
        .onDisconnected = [](void*, ACameraDevice*) { std::cout << "Device disconnected!" << std::endl; },
        .onError = [](void*, ACameraDevice*, int err) { std::cerr << "Device error: " << err << std::endl; }
    };
    if (ACameraManager_openCamera(mgr, targetCamId, &devCallbacks, &device) != ACAMERA_OK) {
        std::cerr << "Failed to open camera " << targetCamId << std::endl;
        return 1;
    }

    // YUV Reader (1920x1080)
    AImageReader* yuvReader = nullptr;
    AImageReader_new(1920, 1080, AIMAGE_FORMAT_YUV_420_888, 4, &yuvReader);
    AImageReader_ImageListener yuvListener = { .context = nullptr, .onImageAvailable = onYuvAvailable };
    AImageReader_setImageListener(yuvReader, &yuvListener);
    ANativeWindow* yuvWin = nullptr;
    AImageReader_getWindow(yuvReader, &yuvWin);

    // RAW Reader (4160x3120, RAW10 = 0x25)
    AImageReader* rawReader = nullptr;
    AImageReader_new(4160, 3120, AIMAGE_FORMAT_RAW10, 4, &rawReader);
    AImageReader_ImageListener rawListener = { .context = nullptr, .onImageAvailable = onRawAvailable };
    AImageReader_setImageListener(rawReader, &rawListener);
    ANativeWindow* rawWin = nullptr;
    AImageReader_getWindow(rawReader, &rawWin);

    ACaptureSessionOutputContainer* container = nullptr;
    ACaptureSessionOutputContainer_create(&container);

    ACaptureSessionOutput* yuvOutput = nullptr;
    ACaptureSessionOutput_create(yuvWin, &yuvOutput);
    ACaptureSessionOutputContainer_add(container, yuvOutput);

    ACaptureSessionOutput* rawOutput = nullptr;
    ACaptureSessionOutput_create(rawWin, &rawOutput);
    ACaptureSessionOutputContainer_add(container, rawOutput);

    ACameraCaptureSession* session = nullptr;
    ACameraCaptureSession_stateCallbacks sessionCallbacks = {
        .context = nullptr,
        .onClosed = [](void*, ACameraCaptureSession*) {},
        .onReady = [](void*, ACameraCaptureSession*) {
            std::cout << "[Session] onReady!" << std::endl;
            std::lock_guard<std::mutex> lock(g_mutex);
            g_ready = true;
            g_cv.notify_all();
        },
        .onActive = [](void*, ACameraCaptureSession*) {
            std::cout << "[Session] onActive!" << std::endl;
        }
    };

    camera_status_t status = ACameraDevice_createCaptureSession(device, container, &sessionCallbacks, &session);
    std::cout << "createCaptureSession: " << status << std::endl;

    {
        std::unique_lock<std::mutex> lock(g_mutex);
        if (!g_ready) {
            g_cv.wait_for(lock, std::chrono::seconds(3), []() { return g_ready; });
        }
    }

    // Set up repeating preview on YUV
    ACameraOutputTarget* yuvTarget = nullptr;
    ACameraOutputTarget_create(yuvWin, &yuvTarget);
    ACaptureRequest* previewReq = nullptr;
    ACameraDevice_createCaptureRequest(device, TEMPLATE_PREVIEW, &previewReq);
    ACaptureRequest_addTarget(previewReq, yuvTarget);

    ACameraCaptureSession_captureCallbacks cb = {
        .context = nullptr,
        .onCaptureStarted = nullptr,
        .onCaptureProgressed = nullptr,
        .onCaptureCompleted = onCaptureCompleted,
        .onCaptureFailed = nullptr,
        .onCaptureSequenceCompleted = nullptr,
        .onCaptureSequenceAborted = nullptr,
        .onCaptureBufferLost = nullptr
    };

    int seq = 0;
    status = ACameraCaptureSession_setRepeatingRequest(session, &cb, 1, &previewReq, &seq);
    std::cout << "setRepeatingRequest (YUV preview): " << status << std::endl;

    // Let preview run for 1 second to stabilize 3A
    std::this_thread::sleep_for(std::chrono::milliseconds(1000));
    std::cout << "YUV frames received after 1s: " << g_yuvCount.load() << std::endl;

    // Now submit RAW capture request (both YUV and RAW targets)
    ACameraOutputTarget* rawTarget = nullptr;
    ACameraOutputTarget_create(rawWin, &rawTarget);

    ACaptureRequest* rawReq = nullptr;
    ACameraDevice_createCaptureRequest(device, TEMPLATE_STILL_CAPTURE, &rawReq);
    ACaptureRequest_addTarget(rawReq, yuvTarget);
    ACaptureRequest_addTarget(rawReq, rawTarget);

    uint8_t aeMode = ACAMERA_CONTROL_AE_MODE_OFF;
    ACaptureRequest_setEntry_u8(rawReq, ACAMERA_CONTROL_AE_MODE, 1, &aeMode);
    int32_t iso100 = 100;
    int64_t exp33 = 33333333; // 33.3ms
    ACaptureRequest_setEntry_i32(rawReq, ACAMERA_SENSOR_SENSITIVITY, 1, &iso100);
    ACaptureRequest_setEntry_i64(rawReq, ACAMERA_SENSOR_EXPOSURE_TIME, 1, &exp33);

    std::cout << "Submitting 3 RAW captures at ISO 100..." << std::endl;
    for (int i = 0; i < 3; ++i) {
        int capSeq = -1;
        status = ACameraCaptureSession_capture(session, &cb, 1, &rawReq, &capSeq);
        std::cout << "RAW capture #" << i << " status=" << status << " seq=" << capSeq << std::endl;
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }

    // Wait for RAW frames
    for (int i = 0; i < 20; ++i) {
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        if (g_rawCount.load() >= 3) break;
    }

    std::cout << "Final stats: YUV frames=" << g_yuvCount.load() 
              << ", RAW frames=" << g_rawCount.load() << std::endl;

    ACameraCaptureSession_stopRepeating(session);
    ACameraCaptureSession_close(session);
    ACaptureRequest_free(rawReq);
    ACaptureRequest_free(previewReq);
    ACameraOutputTarget_free(rawTarget);
    ACameraOutputTarget_free(yuvTarget);
    ACaptureSessionOutput_free(rawOutput);
    ACaptureSessionOutput_free(yuvOutput);
    ACaptureSessionOutputContainer_free(container);
    AImageReader_delete(rawReader);
    AImageReader_delete(yuvReader);
    ACameraDevice_close(device);
    ACameraManager_delete(mgr);

    return 0;
}
