// Offsets/sizes independently recovered from the SHA-pinned vendor ELF.
// See audit/2026-10-19/vendor-camera3-abi.md; not generic AOSP expectations.
#include "../native/abi.h"
static_assert(offsetof(camera3_device_ops_t,process_capture_request)==0x28);
static_assert(offsetof(camera3_device_ops_t,flush)==0x40);
static_assert(sizeof(camera3_capture_request_t)==0x78);
static_assert(sizeof(camera3_capture_result_t)==0x50);
static_assert(sizeof(camera3_stream_buffer_t)==0x28);
static_assert(offsetof(camera3_stream_t,priv)==0x18);
static_assert(offsetof(camera3_stream_t,data_space)==0x20);
static_assert(offsetof(camera3_stream_t,producer_usage)==0x60);
int main(){}
