#pragma once
#include <cstddef>
#include <cstdint>

struct native_handle_t { int version, numFds, numInts; int data[0]; };
using buffer_handle_t=const native_handle_t *;
struct camera_metadata_t;
struct CameraMetadataEntry {
    size_t index; uint32_t tag; uint8_t type; size_t count;
    union { uint8_t *u8; int32_t *i32; float *f; int64_t *i64; double *d; void *ptr; } data;
};
struct Camera3Stream {
    int type; uint32_t width,height; int format; uint32_t usage,max_buffers;
    void *priv; int data_space,rotation; const char *physical_id;
    int group_id; uint8_t unknown34[20]; uint64_t use_case;
    union { uint32_t buffer_size; int native_dynamic_range; };
    union { uint32_t unknown54; int native_color_space; };
    int color_space,override_format;
    uint64_t producer_usage; uint8_t unknown68[88]; uint32_t id,padding;
};
struct Camera3Buffer {
    Camera3Stream *stream; buffer_handle_t *buffer;
    int status,acquire_fence,release_fence; void *vendor_buffer;
};
struct NativeCamera3Buffer { Camera3Buffer value; int32_t buffer_type=-1; uint32_t reserved=0; };
struct NativeBufferRequest { Camera3Stream *stream; uint32_t count; };
struct NativeBufferReturn { Camera3Stream *stream; int status; uint32_t count; NativeCamera3Buffer *buffers; };
struct Camera3Request {
    uint32_t frame; const camera_metadata_t *settings;
    Camera3Buffer *input; uint32_t output_count; const Camera3Buffer *outputs;
    uint32_t physical_count; const char **physical_ids;
    const camera_metadata_t **physical_settings; uint8_t vendor[56];
};
struct Camera3Result {
    uint32_t frame; const camera_metadata_t *metadata;
    uint32_t output_count; const Camera3Buffer *outputs;
    const Camera3Buffer *input; uint32_t partial;
    uint32_t physical_count; const char **physical_ids;
    const camera_metadata_t **physical_metadata; uint8_t vendor[16];
};
struct Camera3Notify {
    int type;
    union {
        struct { uint32_t frame; Camera3Stream *stream; int code; } error;
        struct { uint32_t frame; uint64_t timestamp; } shutter;
        char generic[32];
    } message;
};
struct Camera3Callbacks {
    void (*result)(const Camera3Callbacks *,const Camera3Result *);
    void (*notify)(const Camera3Callbacks *,const Camera3Notify *);
    void *request_buffers,*return_buffers;
};
struct Camera3Configuration {
    uint32_t count; Camera3Stream **streams; uint32_t operation;
    const camera_metadata_t *session; uint64_t flags;
};
struct Camera3Device;
struct Camera3Ops {
    void *initialize;
    int (*configure)(const Camera3Device *,Camera3Configuration *);
    void *register_buffers,*default_settings,*default_physical_settings;
    int (*process)(const Camera3Device *,Camera3Request *);
    void *vendor_tags,*dump;
    int (*flush)(const Camera3Device *);
    void (*signal_flush)(const Camera3Device *,uint32_t,const Camera3Stream *const *);
    int (*reconfigure)(const Camera3Device *,const camera_metadata_t *,const camera_metadata_t *);
    void (*repeating_end)(const Camera3Device *,int32_t,uint32_t,const Camera3Stream *const *);
};
struct HardwareDevice {
    uint32_t tag,version; void *module; uint64_t reserved[12];
    int (*close)(HardwareDevice *);
};
struct Camera3Device { HardwareDevice common; Camera3Ops *ops; void *priv; };
static_assert(offsetof(Camera3Device,ops)==0x78);
static_assert(offsetof(Camera3Ops,configure)==8 && offsetof(Camera3Ops,process)==0x28 && offsetof(Camera3Ops,flush)==0x40);
static_assert(offsetof(Camera3Ops,signal_flush)==0x48 && offsetof(Camera3Ops,reconfigure)==0x50);
static_assert(offsetof(Camera3Ops,repeating_end)==0x58 && sizeof(Camera3Ops)==0x60);
static_assert(sizeof(Camera3Buffer)==40 && sizeof(Camera3Request)==120 && sizeof(Camera3Result)==80);
static_assert(sizeof(NativeCamera3Buffer)==48);
static_assert(offsetof(NativeCamera3Buffer,buffer_type)==40);
static_assert(sizeof(NativeBufferRequest)==16 && sizeof(NativeBufferReturn)==24);
static_assert(offsetof(Camera3Stream,use_case)==0x48 && offsetof(Camera3Stream,producer_usage)==0x60 && offsetof(Camera3Stream,id)==0xc0);
static_assert(sizeof(Camera3Stream)==0xc8 && sizeof(Camera3Configuration)==40);
static_assert(offsetof(Camera3Stream,native_dynamic_range)==0x50 && offsetof(Camera3Stream,native_color_space)==0x54);
