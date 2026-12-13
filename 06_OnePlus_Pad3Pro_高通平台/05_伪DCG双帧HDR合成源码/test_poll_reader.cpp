#include <iostream>
#include <chrono>
#include <thread>
#include <atomic>
#include <camera/NdkCameraManager.h>
#include <camera/NdkCameraDevice.h>
#include <camera/NdkCameraCaptureSession.h>
#include <media/NdkImageReader.h>
#include <media/NdkImage.h>

int main() {
    ACameraManager* mgr = ACameraManager_create();
    ACameraDevice* device = nullptr;
    ACameraDevice_StateCallbacks devCallbacks = {
        .context = nullptr,
        .onDisconnected = [](void*, ACameraDevice*) {},
        .onError = [](void*, ACameraDevice*, int err) { std::cerr << "Device error: " << err << std::endl; }
    };
    if (ACameraManager_openCamera(mgr, "0", &devCallbacks, &device) != ACAMERA_OK) {
        std::cerr << "Failed to open camera 0" << std::endl;
        return 1;
    }

    // YUV Reader (1920x1080)
    AImageReader* yuvReader = nullptr;
    AImageReader_new(1920, 1080, AIMAGE_FORMAT_YUV_420_888, 8, &yuvReader);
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
        .onClosed = [](void*, ACameraCaptureSession*) {},
        .onReady = [](void*, ACameraCaptureSession*) {},
        .onActive = [](void*, ACameraCaptureSession*) {}
    };

    camera_status_t status = ACameraDevice_createCaptureSession(device, container, &sessionCallbacks, &session);
    std::cout << "createCaptureSession: " << status << std::endl;

    ACameraOutputTarget* yuvTarget = nullptr;
    ACameraOutputTarget_create(yuvWin, &yuvTarget);
    ACaptureRequest* previewReq = nullptr;
    ACameraDevice_createCaptureRequest(device, TEMPLATE_PREVIEW, &previewReq);
    ACaptureRequest_addTarget(previewReq, yuvTarget);

    int seq = 0;
    status = ACameraCaptureSession_setRepeatingRequest(session, nullptr, 1, &previewReq, &seq);
    std::cout << "setRepeatingRequest: " << status << std::endl;

    std::cout << "Polling AImageReader_acquireNextImage for 3 seconds..." << std::endl;
    int received = 0;
    for (int i = 0; i < 60; ++i) {
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        AImage* img = nullptr;
        media_status_t mstat = AImageReader_acquireNextImage(yuvReader, &img);
        if (mstat == AMEDIA_OK && img) {
            received++;
            int64_t ts = 0;
            AImage_getTimestamp(img, &ts);
            int w = 0, h = 0;
            AImage_getWidth(img, &w);
            AImage_getHeight(img, &h);
            if (received <= 5 || received % 10 == 0) {
                std::cout << "Received image #" << received << " " << w << "x" << h << " ts=" << ts << std::endl;
            }
            AImage_delete(img);
        }
    }

    std::cout << "Total polled images: " << received << std::endl;

    ACameraCaptureSession_stopRepeating(session);
    ACameraCaptureSession_close(session);
    ACaptureRequest_free(previewReq);
    ACameraOutputTarget_free(yuvTarget);
    ACaptureSessionOutput_free(yuvOutput);
    ACaptureSessionOutputContainer_free(container);
    AImageReader_delete(yuvReader);
    ACameraDevice_close(device);
    ACameraManager_delete(mgr);

    return 0;
}
