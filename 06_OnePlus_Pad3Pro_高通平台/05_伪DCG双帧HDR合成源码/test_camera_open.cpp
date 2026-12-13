#include <iostream>
#include <chrono>
#include <thread>
#include <camera/NdkCameraManager.h>
#include <camera/NdkCameraDevice.h>
#include <camera/NdkCameraMetadata.h>

void onDisconnected(void* context, ACameraDevice* device) {
    std::cout << "Camera disconnected" << std::endl;
}

void onError(void* context, ACameraDevice* device, int error) {
    std::cout << "Camera error: " << error << std::endl;
}

int main() {
    std::cout << "=== Camera2 NDK Device Enumeration & Open Test ===" << std::endl;
    ACameraManager* mgr = ACameraManager_create();
    if (!mgr) {
        std::cerr << "Failed to create ACameraManager" << std::endl;
        return 1;
    }

    ACameraIdList* idList = nullptr;
    camera_status_t status = ACameraManager_getCameraIdList(mgr, &idList);
    std::cout << "ACameraManager_getCameraIdList status: " << status << std::endl;
    if (status == ACAMERA_OK && idList) {
        std::cout << "Discovered " << idList->numCameras << " camera devices:" << std::endl;
        for (int i = 0; i < idList->numCameras; i++) {
            std::cout << "  [" << i << "] Camera ID: \"" << idList->cameraIds[i] << "\"" << std::endl;
        }
    }

    std::cout << "\nAttempting to open Virtual Camera ID \"9\"..." << std::endl;
    ACameraDevice_StateCallbacks callbacks = {
        .context = nullptr,
        .onDisconnected = onDisconnected,
        .onError = onError
    };

    ACameraDevice* device = nullptr;
    status = ACameraManager_openCamera(mgr, "9", &callbacks, &device);
    std::cout << "ACameraManager_openCamera(\"9\") status: " << status << std::endl;
    if (status == ACAMERA_OK && device) {
        std::cout << "SUCCESS: Virtual Camera ID \"9\" opened cleanly via standard Camera2 NDK API!" << std::endl;
        std::this_thread::sleep_for(std::chrono::milliseconds(500));
        ACameraDevice_close(device);
        std::cout << "Camera 9 closed." << std::endl;
    } else {
        std::cerr << "Failed to open Camera 9: status = " << status << std::endl;
    }

    if (idList) {
        ACameraManager_deleteCameraIdList(idList);
    }
    ACameraManager_delete(mgr);
    return 0;
}
