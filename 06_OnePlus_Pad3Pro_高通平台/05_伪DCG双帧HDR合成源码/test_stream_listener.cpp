#include <iostream>
#include <chrono>
#include <thread>
#include <atomic>
#include <camera/NdkCameraManager.h>
#include <camera/NdkCameraDevice.h>
#include <camera/NdkCameraCaptureSession.h>
#include <media/NdkImageReader.h>
#include <media/NdkImage.h>
#include <android/native_window.h>

std::atomic<int> g_yuvFrames(0);
std::atomic<int> g_results(0);

void onImageCallback(void* context, AImageReader* reader) {
    AImage* img = nullptr;
    media_status_t stat = AImageReader_acquireNextImage(reader, &img);
    if (stat == AMEDIA_OK && img) {
        int count = ++g_yuvFrames;
        int64_t ts = 0;
        AImage_getTimestamp(img, &ts);
        int w = 0, h = 0;
        AImage_getWidth(img, &w);
        AImage_getHeight(img, &h);
        if (count == 1 || count % 30 == 0) {
            std::cout << "[ImageCallback] Received frame #" << count 
                      << " (" << w << "x" << h << ") ts=" << ts << std::endl;
        }
        AImage_delete(img);
    } else {
        std::cerr << "[ImageCallback] acquireNextImage failed: " << stat << std::endl;
    }
}

void onCaptureCompleted(void* context, ACameraCaptureSession* session, ACaptureRequest* req, const ACameraMetadata* result) {
    int c = ++g_results;
    if (c == 1 || c % 30 == 0) {
        int32_t iso = -1;
        int64_t exp = -1;
        ACameraMetadata_const_entry entry;
        if (ACameraMetadata_getConstEntry(result, ACAMERA_SENSOR_SENSITIVITY, &entry) == ACAMERA_OK) {
            iso = entry.data.i32[0];
        }
        if (ACameraMetadata_getConstEntry(result, ACAMERA_SENSOR_EXPOSURE_TIME, &entry) == ACAMERA_OK) {
            exp = entry.data.i64[0];
        }
        std::cout << "[CaptureResult] Result #" << c << " ISO=" << iso << " Exp=" << exp << "ns\n";
    }
}

int main() {
    std::cout << "=== Camera2 Streaming with ImageListener ===\n";
    ACameraManager* mgr = ACameraManager_create();
    ACameraDevice* device = nullptr;
    ACameraDevice_StateCallbacks devCallbacks = {
        .context = nullptr,
        .onDisconnected = [](void*, ACameraDevice*) { std::cout << "Device disconnected\n"; },
        .onError = [](void*, ACameraDevice*, int err) { std::cerr << "Device error: " << err << "\n"; }
    };

    if (ACameraManager_openCamera(mgr, "0", &devCallbacks, &device) != ACAMERA_OK) {
        std::cerr << "Failed to open camera 0\n";
        return 1;
    }

    // 1920x1080 YUV
    AImageReader* yuvReader = nullptr;
    media_status_t ms = AImageReader_new(1920, 1080, AIMAGE_FORMAT_YUV_420_888, 8, &yuvReader);
    if (ms != AMEDIA_OK) {
        std::cerr << "AImageReader_new failed: " << ms << "\n";
        return 1;
    }

    AImageReader_ImageListener listener = {
        .context = nullptr,
        .onImageAvailable = onImageCallback
    };
    AImageReader_setImageListener(yuvReader, &listener);

    ANativeWindow* yuvWin = nullptr;
    AImageReader_getWindow(yuvReader, &yuvWin);
    ANativeWindow_acquire(yuvWin);

    ACaptureSessionOutputContainer* container = nullptr;
    ACaptureSessionOutputContainer_create(&container);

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

    ACameraOutputTarget* yuvTarget = nullptr;
    ACameraOutputTarget_create(yuvWin, &yuvTarget);

    ACaptureRequest* req = nullptr;
    ACameraDevice_createCaptureRequest(device, TEMPLATE_PREVIEW, &req);
    ACaptureRequest_addTarget(req, yuvTarget);

    ACameraCaptureSession_captureCallbacks capCallbacks = {
        .context = nullptr,
        .onCaptureStarted = [](void*, ACameraCaptureSession*, const ACaptureRequest*, int64_t) {},
        .onCaptureProgressed = nullptr,
        .onCaptureCompleted = onCaptureCompleted,
        .onCaptureFailed = [](void*, ACameraCaptureSession*, ACaptureRequest*, ACameraCaptureFailure* f) {
            std::cerr << "CaptureFailed frame=" << f->frameNumber << " reason=" << f->reason << "\n";
        },
        .onCaptureSequenceCompleted = nullptr,
        .onCaptureSequenceAborted = nullptr,
        .onCaptureBufferLost = nullptr
    };

    int seq = 0;
    cs = ACameraCaptureSession_setRepeatingRequest(session, &capCallbacks, 1, &req, &seq);
    std::cout << "setRepeatingRequest: " << cs << " (seq=" << seq << ")\n";

    std::cout << "Streaming for 5 seconds...\n";
    for (int i = 0; i < 50; ++i) {
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        if (g_yuvFrames.load() > 0 && i % 10 == 0) {
            std::cout << "Frames so far: " << g_yuvFrames.load() 
                      << ", Results so far: " << g_results.load() << std::endl;
        }
    }

    std::cout << "Finished 5 seconds. Total frames: " << g_yuvFrames.load() 
              << ", Total results: " << g_results.load() << std::endl;

    ACameraCaptureSession_stopRepeating(session);
    ACameraCaptureSession_close(session);
    ACaptureRequest_free(req);
    ACameraOutputTarget_free(yuvTarget);
    ACaptureSessionOutput_free(yuvOutput);
    ACaptureSessionOutputContainer_free(container);
    ANativeWindow_release(yuvWin);
    AImageReader_delete(yuvReader);
    ACameraDevice_close(device);
    ACameraManager_delete(mgr);

    return 0;
}
