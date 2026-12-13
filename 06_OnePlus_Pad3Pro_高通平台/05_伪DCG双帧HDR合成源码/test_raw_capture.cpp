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

std::atomic<int> g_imagesReceived(0);
std::atomic<int> g_capturesCompleted(0);
std::mutex g_mutex;
std::condition_variable g_cv;
bool g_sessionReady = false;

void onSessionReady(void* context, ACameraCaptureSession* session) {
    std::cout << "[Session] onReady called!" << std::endl;
    std::lock_guard<std::mutex> lock(g_mutex);
    g_sessionReady = true;
    g_cv.notify_all();
}

void onSessionActive(void* context, ACameraCaptureSession* session) {
    std::cout << "[Session] onActive called!" << std::endl;
}

void onSessionClosed(void* context, ACameraCaptureSession* session) {
    std::cout << "[Session] onClosed called!" << std::endl;
}

void onImageAvailable(void* context, AImageReader* reader) {
    AImage* image = nullptr;
    media_status_t status = AImageReader_acquireNextImage(reader, &image);
    if (status == AMEDIA_OK && image) {
        int64_t ts = 0;
        AImage_getTimestamp(image, &ts);
        int32_t w = 0, h = 0, fmt = 0;
        AImage_getWidth(image, &w);
        AImage_getHeight(image, &h);
        AImage_getFormat(image, &fmt);
        int numPlanes = 0;
        AImage_getNumberOfPlanes(image, &numPlanes);
        int len = 0, rowStride = 0;
        uint8_t* data = nullptr;
        if (numPlanes > 0) {
            AImage_getPlaneData(image, 0, &data, &len);
            AImage_getPlaneRowStride(image, 0, &rowStride);
        }
        std::cout << "[ImageCallback] Frame #" << ++g_imagesReceived 
                  << " fmt=0x" << std::hex << fmt << std::dec << " " << w << "x" << h 
                  << " planes=" << numPlanes << " stride=" << rowStride 
                  << " len=" << len << " ts=" << ts << std::endl;
        AImage_delete(image);
    } else {
        std::cout << "[ImageCallback] acquire failed: " << status << std::endl;
    }
}

void onCaptureStarted(void* context, ACameraCaptureSession* session, const ACaptureRequest* request, int64_t timestamp) {
    std::cout << "[CaptureStarted] timestamp=" << timestamp << std::endl;
}

void onCaptureCompleted(void* context, ACameraCaptureSession* session, ACaptureRequest* request, const ACameraMetadata* result) {
    int count = ++g_capturesCompleted;
    int32_t iso = -1;
    int64_t expTime = -1;
    int64_t sensorTs = -1;
    ACameraMetadata_const_entry entry;
    if (ACameraMetadata_getConstEntry(result, ACAMERA_SENSOR_SENSITIVITY, &entry) == ACAMERA_OK) {
        iso = entry.data.i32[0];
    }
    if (ACameraMetadata_getConstEntry(result, ACAMERA_SENSOR_EXPOSURE_TIME, &entry) == ACAMERA_OK) {
        expTime = entry.data.i64[0];
    }
    if (ACameraMetadata_getConstEntry(result, ACAMERA_SENSOR_TIMESTAMP, &entry) == ACAMERA_OK) {
        sensorTs = entry.data.i64[0];
    }
    std::cout << "[CaptureCompleted] Frame #" << count 
              << " ISO=" << iso << " Exp=" << expTime << "ns (" << (expTime / 1e6) << "ms)" 
              << " SensorTS=" << sensorTs << std::endl;
}

void onCaptureFailed(void* context, ACameraCaptureSession* session, ACaptureRequest* request, ACameraCaptureFailure* failure) {
    std::cerr << "[CaptureFailed] frameNumber=" << failure->frameNumber 
              << " reason=" << failure->reason 
              << " sequenceId=" << failure->sequenceId << std::endl;
}

int main(int argc, char** argv) {
    const char* targetCamId = (argc > 1) ? argv[1] : "9";
    std::cout << "Targeting Camera ID: " << targetCamId << std::endl;

    ACameraManager* mgr = ACameraManager_create();
    ACameraDevice* device = nullptr;
    ACameraDevice_StateCallbacks devCallbacks = {
        .context = nullptr,
        .onDisconnected = [](void*, ACameraDevice*) { std::cout << "Device disconnected callback!" << std::endl; },
        .onError = [](void*, ACameraDevice*, int err) { std::cerr << "Device error callback: " << err << std::endl; }
    };
    camera_status_t openStatus = ACameraManager_openCamera(mgr, targetCamId, &devCallbacks, &device);
    if (openStatus != ACAMERA_OK || !device) {
        std::cerr << "Failed to open camera " << targetCamId << " status=" << openStatus << std::endl;
        return 1;
    }

    AImageReader* reader = nullptr;
    media_status_t mstatus = AImageReader_new(4160, 3120, AIMAGE_FORMAT_RAW16, 8, &reader);
    if (mstatus != AMEDIA_OK) {
        std::cerr << "Failed to create ImageReader: " << mstatus << std::endl;
        return 1;
    }

    AImageReader_ImageListener imgListener = {
        .context = nullptr,
        .onImageAvailable = onImageAvailable
    };
    AImageReader_setImageListener(reader, &imgListener);

    ANativeWindow* window = nullptr;
    AImageReader_getWindow(reader, &window);

    ACameraOutputTarget* outputTarget = nullptr;
    ACameraOutputTarget_create(window, &outputTarget);

    ACaptureSessionOutput* sessionOutput = nullptr;
    ACaptureSessionOutput_create(window, &sessionOutput);

    ACaptureSessionOutputContainer* container = nullptr;
    ACaptureSessionOutputContainer_create(&container);
    ACaptureSessionOutputContainer_add(container, sessionOutput);

    ACameraCaptureSession* session = nullptr;
    ACameraCaptureSession_stateCallbacks sessionCallbacks = {
        .context = nullptr,
        .onClosed = onSessionClosed,
        .onReady = onSessionReady,
        .onActive = onSessionActive
    };

    camera_status_t cstatus = ACameraDevice_createCaptureSession(device, container, &sessionCallbacks, &session);
    if (cstatus != ACAMERA_OK) {
        std::cerr << "Failed to create capture session: " << cstatus << std::endl;
        return 1;
    }

    // Wait for onReady
    std::cout << "Waiting for session onReady..." << std::endl;
    {
        std::unique_lock<std::mutex> lock(g_mutex);
        if (!g_sessionReady) {
            g_cv.wait_for(lock, std::chrono::seconds(3), []() { return g_sessionReady; });
        }
    }
    std::cout << "Session ready state: " << g_sessionReady << std::endl;

    ACaptureRequest* request = nullptr;
    cstatus = ACameraDevice_createCaptureRequest(device, TEMPLATE_PREVIEW, &request);
    std::cout << "createCaptureRequest TEMPLATE_PREVIEW status: " << cstatus << std::endl;
    ACaptureRequest_addTarget(request, outputTarget);

    uint8_t aeMode = ACAMERA_CONTROL_AE_MODE_OFF;
    ACaptureRequest_setEntry_u8(request, ACAMERA_CONTROL_AE_MODE, 1, &aeMode);
    
    int32_t iso = 100;
    int64_t exp = 33333333; // 33.3ms
    ACaptureRequest_setEntry_i32(request, ACAMERA_SENSOR_SENSITIVITY, 1, &iso);
    ACaptureRequest_setEntry_i64(request, ACAMERA_SENSOR_EXPOSURE_TIME, 1, &exp);

    ACameraCaptureSession_captureCallbacks captureCallbacks = {
        .context = nullptr,
        .onCaptureStarted = onCaptureStarted,
        .onCaptureProgressed = nullptr,
        .onCaptureCompleted = onCaptureCompleted,
        .onCaptureFailed = onCaptureFailed,
        .onCaptureSequenceCompleted = nullptr,
        .onCaptureSequenceAborted = nullptr,
        .onCaptureBufferLost = nullptr
    };

    std::cout << "Submitting 5 captures..." << std::endl;
    for (int i = 0; i < 5; ++i) {
        int seqId = -1;
        cstatus = ACameraCaptureSession_capture(session, &captureCallbacks, 1, &request, &seqId);
        std::cout << "Capture #" << i << " status=" << cstatus << " seqId=" << seqId << std::endl;
    }

    std::cout << "Waiting 5 seconds for frames..." << std::endl;
    for (int s = 0; s < 50; ++s) {
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        if (g_capturesCompleted >= 5 && g_imagesReceived >= 5) break;
    }

    ACameraCaptureSession_stopRepeating(session);
    ACameraCaptureSession_close(session);
    ACaptureRequest_free(request);
    ACaptureSessionOutputContainer_free(container);
    ACaptureSessionOutput_free(sessionOutput);
    ACameraOutputTarget_free(outputTarget);
    AImageReader_delete(reader);
    ACameraDevice_close(device);
    ACameraManager_delete(mgr);

    std::cout << "Summary: capturesCompleted=" << g_capturesCompleted.load()
              << ", imagesReceived=" << g_imagesReceived.load() << std::endl;
    return 0;
}
