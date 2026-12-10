#pragma once
#include "metadata.h"
#include <android/log.h>
#include <cstdio>
#include <cstring>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <unistd.h>

namespace x17_reference {
using OpenFunction=int (*)(const void *,const char *,HardwareDevice **);
struct Device {
    Camera3Ops original{},shadow{};
    const Camera3Callbacks *callbacks=nullptr;
    Camera3Callbacks callback_shadow{};
    int (*close)(HardwareDevice *)=nullptr;
    unsigned configurations=0,requests=0,buffer_requests=0;
};
inline std::mutex mutex;
inline std::map<const Camera3Device *,std::shared_ptr<Device>> devices;
inline std::map<const Camera3Callbacks *,std::weak_ptr<Device>> callback_devices;
inline OpenFunction original_open=nullptr;
inline const x17::MetadataApi *metadata=nullptr;
inline std::shared_ptr<Device> find(const Camera3Device *device) {
    std::lock_guard<std::mutex> guard(mutex);
    auto found=devices.find(device); return found==devices.end() ? nullptr : found->second;
}
inline void save(const std::string &name,const void *data,size_t bytes) {
    if (!data || !bytes || bytes>8*1024*1024) return;
    std::string path="/data/vendor/camera/x17-camera9/reference/"+std::to_string(getpid())+"-"+name;
    FILE *file=fopen(path.c_str(),"wbx");
    bool okay=file && fwrite(data,1,bytes,file)==bytes;
    if (file) fclose(file);
    __android_log_print(ANDROID_LOG_INFO,"X17_CAMERA9","reference saved=%d bytes=%zu path=%s",int(okay),bytes,path.c_str());
}
inline void save_metadata(const std::string &name,const camera_metadata_t *value) {
    if (value) save(name+".metadata",value,metadata->size(value));
}
inline std::shared_ptr<Device> find(const Camera3Callbacks *callbacks) {
    std::lock_guard<std::mutex> guard(mutex);
    auto found=callback_devices.find(callbacks);
    return found==callback_devices.end() ? nullptr : found->second.lock();
}
inline void result(const Camera3Callbacks *callbacks,const Camera3Result *value) {
    auto context=find(callbacks); if (context) context->callbacks->result(context->callbacks,value);
}
inline void notify(const Camera3Callbacks *callbacks,const Camera3Notify *value) {
    auto context=find(callbacks); if (context) context->callbacks->notify(context->callbacks,value);
}
inline int request_buffers(const Camera3Callbacks *callbacks,uint32_t count,const NativeBufferRequest *requests,uint32_t *returned,NativeBufferReturn *outputs) {
    auto context=find(callbacks); if (!context) return 3;
    auto original=reinterpret_cast<int (*)(const Camera3Callbacks *,uint32_t,const NativeBufferRequest *,uint32_t *,NativeBufferReturn *)>(context->callbacks->request_buffers);
    int status=original(context->callbacks,count,requests,returned,outputs);
    unsigned observation=context->buffer_requests++;
    if (observation<6 && returned && outputs && *returned<=count) for (unsigned stream=0;stream<*returned;++stream) {
        const auto &value=outputs[stream];
        std::string prefix="buffer-request-"+std::to_string(observation)+"-stream-"+std::to_string(stream);
        save(prefix+".return",&value,sizeof(value));
        if (value.buffers && value.count<=16) for (unsigned index=0;index<value.count;++index) {
            const auto &buffer=value.buffers[index]; std::string name=prefix+"-"+std::to_string(index);
            save(name+".buffer",&buffer,sizeof(buffer));
            if (buffer.value.buffer && *buffer.value.buffer) {
                auto handle=*buffer.value.buffer;
                if (handle->version==12 && handle->numFds>=0 && handle->numFds<32 && handle->numInts>=0 && handle->numInts<512)
                    save(name+".handle",handle,12+4*(handle->numFds+handle->numInts));
            }
        }
    }
    return status;
}
inline void return_buffers(const Camera3Callbacks *callbacks,uint32_t count,const NativeCamera3Buffer *const *buffers) {
    auto context=find(callbacks); if (!context) return;
    auto original=reinterpret_cast<void (*)(const Camera3Callbacks *,uint32_t,const NativeCamera3Buffer *const *)>(context->callbacks->return_buffers);
    original(context->callbacks,count,buffers);
}
inline int initialize(const Camera3Device *device,const Camera3Callbacks *callbacks) {
    auto context=find(device); if (!context || !callbacks) return -19;
    context->callbacks=callbacks; context->callback_shadow=*callbacks;
    context->callback_shadow.result=&result; context->callback_shadow.notify=&notify;
    if (callbacks->request_buffers) context->callback_shadow.request_buffers=reinterpret_cast<void *>(&request_buffers);
    if (callbacks->return_buffers) context->callback_shadow.return_buffers=reinterpret_cast<void *>(&return_buffers);
    { std::lock_guard<std::mutex> guard(mutex); callback_devices[&context->callback_shadow]=context; }
    auto original=reinterpret_cast<int (*)(const Camera3Device *,const Camera3Callbacks *)>(context->original.initialize);
    return original(device,&context->callback_shadow);
}
inline int configure(const Camera3Device *device,Camera3Configuration *configuration) {
    auto context=find(device); if (!context) return -19;
    unsigned index=context->configurations++;
    std::string prefix="config-"+std::to_string(index);
    if (configuration && configuration->count<=16 && index<4) {
        save(prefix+".bin",configuration,sizeof(*configuration)); save_metadata(prefix,configuration->session);
        for (unsigned stream=0;stream<configuration->count;++stream) {
            auto value=configuration->streams[stream];
            save(prefix+"-stream-"+std::to_string(stream)+".bin",value,sizeof(Camera3Stream));
            if (value && value->physical_id) save(prefix+"-stream-"+std::to_string(stream)+".physical",value->physical_id,strnlen(value->physical_id,32)+1);
        }
    }
    return context->original.configure(device,configuration);
}
inline int process(const Camera3Device *device,Camera3Request *request) {
    auto context=find(device); if (!context) return -19;
    if (request && context->requests++<3) {
        std::string prefix="frame-"+std::to_string(request->frame);
        save(prefix+".bin",request,sizeof(*request)); save_metadata(prefix,request->settings);
        if (request->outputs && request->output_count<=16) save(prefix+"-buffers.bin",request->outputs,sizeof(NativeCamera3Buffer)*request->output_count);
        if (request->physical_ids && request->physical_settings && request->physical_count<=16) for (unsigned physical=0;physical<request->physical_count;++physical) {
            save_metadata(prefix+"-physical-"+std::to_string(physical),request->physical_settings[physical]);
            __android_log_print(ANDROID_LOG_INFO,"X17_CAMERA9","reference physical frame=%u index=%u id=%s",request->frame,physical,request->physical_ids[physical]);
        }
    }
    return context->original.process(device,request);
}
inline int close(HardwareDevice *hardware) {
    auto device=reinterpret_cast<Camera3Device *>(hardware); auto context=find(device); if (!context) return -19;
    device->ops=&context->original; device->common.close=context->close;
    int status=context->close(hardware);
    std::lock_guard<std::mutex> guard(mutex); callback_devices.erase(&context->callback_shadow); devices.erase(device); return status;
}
inline int open(const void *module,const char *name,HardwareDevice **hardware) {
    int status=original_open(module,name,hardware);
    if (!status && hardware && *hardware) {
        auto device=reinterpret_cast<Camera3Device *>(*hardware);
        auto context=std::make_shared<Device>(); context->original=*device->ops; context->shadow=context->original; context->close=device->common.close;
        context->shadow.initialize=reinterpret_cast<void *>(&initialize); context->shadow.configure=&configure; context->shadow.process=&process;
        { std::lock_guard<std::mutex> guard(mutex); devices[device]=context; }
        device->ops=&context->shadow; device->common.close=&close;
        __android_log_print(ANDROID_LOG_INFO,"X17_CAMERA9","reference observing native device=%p id=%s",device,name);
    }
    return status;
}
}
