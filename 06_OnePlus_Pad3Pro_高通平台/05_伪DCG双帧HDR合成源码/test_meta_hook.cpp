#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <dlfcn.h>
#include <string.h>
#include <vector>
#include <string>
#include <memory>
#include <sys/mman.h>
#include <unistd.h>

struct ScopedAStatus {
    void* astatus;
    ScopedAStatus() : astatus(nullptr) {}
    ~ScopedAStatus() {}
};

struct CameraMetadataAidl {
    std::vector<uint8_t> metadata;
};

static_assert(sizeof(CameraMetadataAidl) == 24, "CameraMetadataAidl size must be 24 bytes");

// camera_metadata definitions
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

#define ANDROID_SENSOR_INFO_WHITE_LEVEL 0x1001b
#define ANDROID_SENSOR_BLACK_LEVEL_PATTERN 0x10017
#define ANDROID_SCALER_AVAILABLE_STREAM_CONFIGURATIONS 0xd000a

int main() {
    printf("[*] Starting test_meta_hook...\n");

    void* libmeta = dlopen("/vendor/lib64/libcamera_metadata.so", RTLD_NOW);
    if (!libmeta) {
        printf("[-] Failed to open libcamera_metadata.so: %s\n", dlerror());
        return 1;
    }
    auto fnFind = (find_camera_metadata_entry_fn)dlsym(libmeta, "find_camera_metadata_entry");
    auto fnUpdate = (update_camera_metadata_entry_fn)dlsym(libmeta, "update_camera_metadata_entry");
    printf("[+] libcamera_metadata loaded: fnFind=%p, fnUpdate=%p\n", fnFind, fnUpdate);

    void* devHandle = dlopen("/vendor/lib64/camx.device-impl.so", RTLD_NOW | RTLD_GLOBAL);
    if (!devHandle) {
        printf("[-] Failed to open camx.device-impl.so: %s\n", dlerror());
        return 1;
    }
    uintptr_t* devVtable = (uintptr_t*)dlsym(devHandle, "_ZTVN7android8hardware6camera6device14implementation12CameraDeviceE");
    printf("[+] devVtable symbol = %p\n", devVtable);
    if (devVtable) {
        printf("[+] devVtable[0] (offset-to-top) = 0x%lx\n", devVtable[0]);
        printf("[+] devVtable[1] (rtti) = 0x%lx\n", devVtable[1]);
        printf("[+] devVtable[2] (destructor) = 0x%lx\n", devVtable[2]);
        printf("[+] devVtable[2+6] (getCameraCharacteristics) = 0x%lx\n", devVtable[2+6]);
        printf("[+] devVtable[2+10] (open) = 0x%lx\n", devVtable[2+10]);
    }

    uintptr_t* sessVtable = (uintptr_t*)dlsym(devHandle, "_ZTVN7android8hardware6camera6device14implementation19CameraDeviceSessionE");
    printf("[+] sessVtable symbol = %p\n", sessVtable);
    if (sessVtable) {
        printf("[+] sessVtable[2+7] (configureStreams) = 0x%lx\n", sessVtable[2+7]);
        printf("[+] sessVtable[2+13] (processCaptureRequest) = 0x%lx\n", sessVtable[2+13]);
    }

    // Test hooking devVtable[2+6]
    typedef ScopedAStatus (*GetCameraCharacteristicsFn)(void* thisPtr, CameraMetadataAidl* _aidl_return);
    static GetCameraCharacteristicsFn origGetCharacteristics = (GetCameraCharacteristicsFn)devVtable[2+6];
    printf("[+] Original getCameraCharacteristics: %p\n", origGetCharacteristics);

    uintptr_t pageStart = ((uintptr_t)devVtable) & ~0xFFF;
    printf("[*] Testing mprotect on page 0x%lx...\n", pageStart);
    int ret = mprotect((void*)pageStart, 0x2000, PROT_READ | PROT_WRITE);
    if (ret == 0) {
        printf("[+] mprotect PROT_READ|PROT_WRITE succeeded!\n");
        // Install a dummy hook or keep it writable
    } else {
        perror("[-] mprotect failed");
    }

    return 0;
}
