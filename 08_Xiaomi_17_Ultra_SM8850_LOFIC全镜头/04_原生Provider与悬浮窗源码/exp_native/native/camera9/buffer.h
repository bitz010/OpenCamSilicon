#pragma once
#include "camera3_abi.h"
#include <android/hardware_buffer.h>
#include <dlfcn.h>
#include <unistd.h>

namespace x17 {
struct HardwareBufferApi {
    const native_handle_t *(*handle)(const AHardwareBuffer *)=nullptr;
    int (*import)(const AHardwareBuffer_Desc *,const native_handle_t *,int,AHardwareBuffer **)=nullptr;
    bool load() {
        void *library=dlopen("libnativewindow.so",RTLD_NOW|RTLD_LOCAL);
        if (!library) return false;
        handle=reinterpret_cast<decltype(handle)>(dlsym(library,"AHardwareBuffer_getNativeHandle"));
        import=reinterpret_cast<decltype(import)>(dlsym(library,"AHardwareBuffer_createFromHandle"));
        return handle && import;
    }
};
class BufferMapping {
    AHardwareBuffer *buffer=nullptr;
    bool locked=false;
public:
    void *pixels=nullptr;
    int last_status=0;
    int32_t bytes_per_pixel=0,bytes_per_stride=0;
    AHardwareBuffer_Planes planes{};
    BufferMapping()=default;
    BufferMapping(const BufferMapping &)=delete;
    ~BufferMapping() { if (locked) AHardwareBuffer_unlock(buffer,nullptr); if (buffer) AHardwareBuffer_release(buffer); }
    bool lock(AHardwareBuffer *source,uint64_t usage,int fence) {
        if (!source || buffer) return false;
        AHardwareBuffer_acquire(source); buffer=source;
        int result=AHardwareBuffer_lockAndGetInfo(buffer,usage,fence,nullptr,&pixels,&bytes_per_pixel,&bytes_per_stride); last_status=result;
        if (fence>=0) close(fence);
        locked=result==0; return locked && pixels;
    }
    bool imported(const HardwareBufferApi &api,buffer_handle_t handle,uint64_t usage,int fence,
                  uint32_t format=32,uint32_t width=4096,uint32_t height=3072,int pixel_size=2) {
        if (!handle || buffer) return false;
        AHardwareBuffer_Desc descriptor{};
        descriptor.width=width; descriptor.height=height; descriptor.layers=1; descriptor.format=format;
        descriptor.usage=usage; descriptor.stride=width;
        AHardwareBuffer *temporary=nullptr;
        last_status=api.import(&descriptor,handle,3,&temporary);
        if (last_status) { if (fence>=0) close(fence); return false; }
        bool result=lock(temporary,AHARDWAREBUFFER_USAGE_CPU_WRITE_RARELY,fence);
        AHardwareBuffer_release(temporary);
        return result && bytes_per_pixel==pixel_size && bytes_per_stride>=int(width)*pixel_size;
    }
    bool finish(int *fence) {
        if (!locked) return false;
        last_status=AHardwareBuffer_unlock(buffer,fence); locked=false; pixels=nullptr; return last_status==0;
    }
    bool imported_planes(const HardwareBufferApi &api,buffer_handle_t handle,uint64_t usage,int fence,
                         uint32_t width,uint32_t height) {
        if (!handle || buffer) { if (fence>=0) close(fence); return false; }
        AHardwareBuffer_Desc descriptor{};
        descriptor.width=width; descriptor.height=height; descriptor.layers=1;
        descriptor.format=AHARDWAREBUFFER_FORMAT_Y8Cb8Cr8_420; descriptor.usage=usage; descriptor.stride=width;
        last_status=api.import(&descriptor,handle,3,&buffer);
        if (!last_status && buffer) {
            last_status=AHardwareBuffer_lockPlanes(buffer,AHARDWAREBUFFER_USAGE_CPU_WRITE_RARELY,fence,nullptr,&planes);
            locked=last_status==0;
        }
        if (fence>=0) close(fence);
        return locked && planes.planeCount==3;
    }
};
// Complete both read mappings even when the first unlock reports an error.
// A successful frame requires both mapper operations to succeed.
inline bool finish_raw_inputs(BufferMapping &dcg,BufferMapping &lofic) {
    const bool first=dcg.finish(nullptr);
    const bool second=lofic.finish(nullptr);
    return first && second;
}
}
