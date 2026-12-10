#pragma once
#include "vulkan_capabilities.h"
#include <cstddef>
#include <cstdint>

namespace x17 {
struct Linear16Push; // Defined by the independent math owner in linear16.h.

enum class VulkanLinear16Status {
    ok, invalid_argument, unsupported, initialization_failed,
    not_initialized, busy, timeout, device_error
};
const char* vulkan_linear16_status_name(VulkanLinear16Status status) noexcept;

struct VulkanLinear16Config {
    uint32_t width = 0;
    uint32_t height = 0;
    uint32_t stride_raw14 = 0;
    uint32_t stride_raw10 = 0;
    const uint32_t* spirv = nullptr;
    size_t spirv_bytes = 0;
    bool host_fixture = false; // Explicit opt-in to request/check Vulkan 1.3.
    uint64_t fence_timeout_ns = 1000000000ULL; // Engineering default: one second.
};

// Borrowed GPU result after its fence has completed and memory is visible.
// Valid only until the next Process/ProcessView/Close call or destruction; the
// owner must finish copying/preview consumption before making any such call.
struct VulkanLinear16View { const uint16_t* pixels=nullptr; size_t samples=0; };

// Owned, single-threaded host-staging runner. No HAL, DMA-BUF or zero-copy claim.
// Initialize owns fixed-size persistent buffers, mappings, descriptor set, command
// buffer and fence. Process performs no application heap allocation; Vulkan driver
// internals are outside that guarantee. All calibration comes from Linear16Push.
class VulkanLinear16 final {
public:
    VulkanLinear16() noexcept;
    ~VulkanLinear16() noexcept;
    VulkanLinear16(const VulkanLinear16&) = delete;
    VulkanLinear16& operator=(const VulkanLinear16&) = delete;
    VulkanLinear16(VulkanLinear16&&) = delete;
    VulkanLinear16& operator=(VulkanLinear16&&) = delete;

    VulkanLinear16Status Initialize(const VulkanLinear16Config& config) noexcept;
    // Exact input sizes are stride*height (including caller row padding). Storage
    // allocation and descriptor ranges are round_up4; tail padding is zeroed.
    // Output capacity is in uint16_t samples, compact width*height, host-endian.
    // Output remains untouched on every non-ok result. Each success runs the GPU.
    VulkanLinear16Status Process(const void* raw14, size_t raw14_bytes,
                                 const void* raw10, size_t raw10_bytes,
                                 const Linear16Push& push,
                                 uint16_t* output, size_t output_samples) noexcept;
    // Same dispatch contract, without copying the mapped GPU output into an
    // additional host image. Failure resets view to empty; never exposes stale data.
    VulkanLinear16Status ProcessView(const void* raw14, size_t raw14_bytes,
                                     const void* raw10, size_t raw10_bytes,
                                     const Linear16Push& push,
                                     VulkanLinear16View& view) noexcept;
    // Timeout/device error keeps the submission and all resources alive. Drain
    // requests finite timeout_ns (zero polls); success discards that frame.
    // Driver timeout granularity/scheduling is not a hard realtime wall guarantee.
    VulkanLinear16Status Drain(uint64_t timeout_ns) noexcept;
    VulkanLinear16Status Close(uint64_t timeout_ns = 0) noexcept;
    VulkanLinear16Capabilities capabilities() const noexcept;
    const char* last_error() const noexcept;
    bool has_pending_submission() const noexcept;

private:
    struct State;
    State* state_ = nullptr;
    char error_[256] = {};
    VulkanLinear16Status Fail(VulkanLinear16Status, const char*, int32_t = 0) noexcept;
};
// Explicit Drain/Close waits are bounded. Destruction may block on queue idle
// if the submission fence cannot establish completion.
} // namespace x17
