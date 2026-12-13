#include <iostream>
#include <camera/NdkCameraManager.h>
#include <camera/NdkCameraMetadata.h>
#include <camera/NdkCameraDevice.h>

int main() {
    ACameraManager* mgr = ACameraManager_create();
    if (!mgr) {
        std::cerr << "Failed to create ACameraManager" << std::endl;
        return 1;
    }

    ACameraIdList* idList = nullptr;
    camera_status_t status = ACameraManager_getCameraIdList(mgr, &idList);
    if (status != ACAMERA_OK) {
        std::cerr << "ACameraManager_getCameraIdList failed: " << status << std::endl;
        ACameraManager_delete(mgr);
        return 1;
    }

    std::cout << "Camera count: " << idList->numCameras << std::endl;
    for (int i = 0; i < idList->numCameras; ++i) {
        const char* id = idList->cameraIds[i];
        std::cout << "Found camera ID: " << id << std::endl;
        ACameraMetadata* chars = nullptr;
        status = ACameraManager_getCameraCharacteristics(mgr, id, &chars);
        if (status == ACAMERA_OK) {
            ACameraMetadata_const_entry entry;
            if (ACameraMetadata_getConstEntry(chars, ACAMERA_SENSOR_INFO_PIXEL_ARRAY_SIZE, &entry) == ACAMERA_OK) {
                std::cout << "  Camera " << id << " pixelArraySize: " << entry.data.i32[0] << "x" << entry.data.i32[1] << std::endl;
            }
            ACameraMetadata_free(chars);
        } else {
            std::cerr << "  Failed to get characteristics: " << status << std::endl;
        }
    }

    ACameraManager_deleteCameraIdList(idList);
    ACameraManager_delete(mgr);
    return 0;
}
