#include <iostream>
#include <chrono>
#include <thread>
#include <atomic>
#include <camera/NdkCameraManager.h>
#include <camera/NdkCameraDevice.h>
#include <camera/NdkCameraCaptureSession.h>
#include <media/NdkImageReader.h>
#include <media/NdkImage.h>

std::atomic<int> g_yuvCount(0);
std::atomic<int> g_rawCount(0);
std::atomic<bool> g_running(true);

int main(int argc, char** argv) {
    const char* targetCamId = (argc > 1) ? argv[1] : "9";
    std::cout << "=== Camera2 Native Capture Test on Camera ID: " << targetCamId << " ===" << std::endl;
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

    // 1920x1080 YUV Reader
    AImageReader* yuvReader = nullptr;
    media_status_t ms = AImageReader_new(1920, 1080, AIMAGE_FORMAT_YUV_420_888, 8, &yuvReader);
    ANativeWindow* yuvWin = nullptr;
    AImageReader_getWindow(yuvReader, &yuvWin);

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

    uint8_t aeMode = ACAMERA_CONTROL_AE_MODE_OFF;
    ACaptureRequest_setEntry_u8(req, ACAMERA_CONTROL_AE_MODE, 1, &aeMode);
    int32_t iso = 100;
    int64_t exp = 5000000; // 5ms (1/200s)
    ACaptureRequest_setEntry_i32(req, ACAMERA_SENSOR_SENSITIVITY, 1, &iso);
    ACaptureRequest_setEntry_i64(req, ACAMERA_SENSOR_EXPOSURE_TIME, 1, &exp);

    int seq = 0;
    cs = ACameraCaptureSession_setRepeatingRequest(session, nullptr, 1, &req, &seq);
    std::cout << "setRepeatingRequest: " << cs << " (seq=" << seq << ")\n";

    // Consumer thread polling acquireNextImage
    std::thread readerThread([&]() {
        int pollCount = 0;
        while (g_running.load()) {
            AImage* img = nullptr;
            media_status_t stat = AImageReader_acquireNextImage(yuvReader, &img);
            if (stat == AMEDIA_OK && img) {
                int count = ++g_yuvCount;
                int64_t ts = 0;
                AImage_getTimestamp(img, &ts);
                int w = 0, h = 0;
                AImage_getWidth(img, &w);
                AImage_getHeight(img, &h);
                if (count == 1 || count % 30 == 0) {
                    std::cout << "[Consumer] Frame #" << count << " " << w << "x" << h << " ts=" << ts << "\n";
                }
                AImage_delete(img);
            } else {
                pollCount++;
                if (pollCount % 100 == 0 && g_yuvCount.load() == 0) {
                    std::cout << "[Polling...] " << pollCount << " attempts, stat=" << stat << "\n";
                }
                std::this_thread::sleep_for(std::chrono::milliseconds(10));
            }
        }
    });

    std::cout << "Streaming for 8 seconds...\n";
    std::this_thread::sleep_for(std::chrono::seconds(8));

    g_running = false;
    if (readerThread.joinable()) readerThread.join();

    std::cout << "Total frames received: " << g_yuvCount.load() << std::endl;

    ACameraCaptureSession_stopRepeating(session);
    ACameraCaptureSession_close(session);
    ACaptureRequest_free(req);
    ACameraOutputTarget_free(yuvTarget);
    ACaptureSessionOutput_free(yuvOutput);
    ACaptureSessionOutputContainer_free(container);
    AImageReader_delete(yuvReader);
    ACameraDevice_close(device);
    ACameraManager_delete(mgr);

    return 0;
}
