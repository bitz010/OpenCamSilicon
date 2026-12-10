#pragma once
#include <cstdint>

namespace x17 {
// Public API version encoding; deliberately works with pre-1.4 Vulkan headers.
constexpr uint32_t linear16_api_version(uint32_t major, uint32_t minor) noexcept {
    return (major << 22u) | (minor << 12u);
}
constexpr uint32_t kLinear16ProductionApi = linear16_api_version(1, 4);
constexpr uint32_t kLinear16HostFixtureApi = linear16_api_version(1, 3);
// Engineering scheduling bound, not an imaging/calibration parameter.
constexpr uint64_t kLinear16MaxWaitNs = 5000000000ULL;

struct VulkanLinear16Capabilities {
    uint32_t loader_api_version = 0;
    uint32_t requested_api_version = 0;
    uint32_t device_api_version = 0;
    uint32_t device_type = 0; // VkPhysicalDeviceType, without exposing Vulkan headers.
    uint32_t vendor_id = 0;
    uint32_t device_id = 0;
    uint32_t queue_family_index = 0;
    uint64_t noncoherent_atom_size = 0;
    bool host_fixture = false;
    bool all_host_memory_coherent = false;
    char device_name[256] = {};
    // A successful host dispatch, including Vulkan 1.4, is never phone acceptance.
};
} // namespace x17
