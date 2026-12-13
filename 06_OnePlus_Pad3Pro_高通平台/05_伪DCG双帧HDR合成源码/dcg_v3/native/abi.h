#pragma once
// SHA-pinned OPD2513 vendor ABI. AOSP prefixes are extended by this firmware.
// Evidence: audit/2026-10-19/vendor-camera3-abi.md. Unknown fields stay opaque.
#include <cstdint>
#include <cstddef>
struct native_handle_t { int version,numFds,numInts; int data[0]; };
struct camera_metadata;
using camera_metadata_t=camera_metadata;
struct camera_metadata_entry_t {
    size_t index; uint32_t tag; uint8_t type; size_t count;
    union { uint8_t* u8; int32_t* i32; float* f; int64_t* i64; double* d; void* ptr; } data;
};
struct camera3_stream_t {
    int stream_type; uint32_t width,height; int format; uint32_t usage,max_buffers;
    void* priv; int data_space,rotation; uint8_t vendor40[56];
    uint64_t producer_usage; // session convertToAidl loads offset 0x60
    // Only this prefix is accessed; the vendor owns the full stream allocation.
};
using buffer_handle_t=const native_handle_t*;
struct camera3_stream_buffer_t {
    camera3_stream_t* stream; buffer_handle_t* buffer; int status,acquire_fence,release_fence;
    void* vendor_buffer; // opaque borrowed value at 0x20; preserve across requests/results
};
struct camera3_capture_request_t {
    uint32_t frame_number; const camera_metadata_t* settings;
    camera3_stream_buffer_t* input_buffer; uint32_t num_output_buffers;
    const camera3_stream_buffer_t* output_buffers;
    uint32_t num_physcam_settings; const char** physcam_id;
    const camera_metadata_t** physcam_settings;
    uint8_t vendor_extension[56]; // vendor converter consumes through offset 0x70
};
struct camera3_capture_result_t {
    uint32_t frame_number; const camera_metadata_t* result;
    uint32_t num_output_buffers; const camera3_stream_buffer_t* output_buffers;
    const camera3_stream_buffer_t* input_buffer; uint32_t partial_result;
    uint32_t num_physcam_metadata; const char** physcam_ids;
    const camera_metadata_t** physcam_metadata;
    uint8_t vendor_extension[16];
};
struct camera3_notify_msg_t {
    int type;
    union {
        struct { uint32_t frame_number; camera3_stream_t* error_stream; int error_code; } error;
        struct { uint32_t frame_number; uint64_t timestamp; } shutter;
        char generic[32];
    } message;
};
struct camera3_buffer_request_t {camera3_stream_t* stream;uint32_t num_buffers_requested;};
struct camera3_stream_buffer_ret_t {camera3_stream_t* stream;int status;uint32_t num_output_buffers;camera3_stream_buffer_t* output_buffers;};
static_assert(sizeof(camera3_buffer_request_t)==16&&sizeof(camera3_stream_buffer_ret_t)==24);
struct camera3_callback_ops_t {
    void (*process_capture_result)(const camera3_callback_ops_t*,const camera3_capture_result_t*);
    void (*notify)(const camera3_callback_ops_t*,const camera3_notify_msg_t*);
    void* request_stream_buffers;
    void (*return_stream_buffers)(const camera3_callback_ops_t*,uint32_t,const camera3_stream_buffer_t* const*);
};
struct camera3_device_t;
struct camera3_stream_configuration_t {
    uint32_t num_streams; camera3_stream_t** streams;
    uint32_t operation_mode; const camera_metadata_t* session_parameters;
};
struct camera3_device_ops_t {
    void* initialize; int (*configure_streams)(const camera3_device_t*,camera3_stream_configuration_t*); void* register_stream_buffers;
    void* construct_default_request_settings;
    void* construct_default_physical_request_settings; // vendor-inserted slot 4
    int (*process_capture_request)(const camera3_device_t*,camera3_capture_request_t*);
    void* get_metadata_vendor_tag_ops; void* dump;
    int (*flush)(const camera3_device_t*);
    // Prefix ends at flush. The original ops allocation and unknown tail are retained.
};
struct hw_device_t {
    uint32_t tag,version; void* module; uint64_t reserved[12]; int (*close)(hw_device_t*);
};
struct camera3_device_t { hw_device_t common; camera3_device_ops_t* ops; void* priv; };
static_assert(sizeof(hw_device_t)==120);
static_assert(offsetof(camera3_device_t,ops)==120);
static_assert(offsetof(camera3_stream_t,priv)==24);
static_assert(offsetof(camera3_stream_t,producer_usage)==96);
static_assert(offsetof(camera3_device_ops_t,process_capture_request)==40);
static_assert(offsetof(camera3_device_ops_t,flush)==64);
static_assert(sizeof(camera3_stream_buffer_t)==40);
static_assert(sizeof(camera3_capture_request_t)==120);
static_assert(sizeof(camera3_capture_result_t)==80);
