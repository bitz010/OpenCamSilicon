#include "vulkan_linear16.h"
#include "linear16.h"
#include <vulkan/vulkan.h>
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <limits>
#include <new>
#include <vector>

namespace x17 {
namespace {
using Status = VulkanLinear16Status;
constexpr VkDeviceSize round4(VkDeviceSize n) noexcept { return (n + 3u) & ~VkDeviceSize(3u); }
bool supports_api(uint32_t actual, uint32_t requested) noexcept {
    // Reject a nonzero Vulkan variant rather than ordering unlike variants.
    return (actual >> 29u) == 0 && (actual & ~4095u) >= requested;
}
struct Buffer {
    VkBuffer handle = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    void* mapped = nullptr;
    VkDeviceSize range = 0;
    bool coherent = false;
};
}

struct VulkanLinear16::State {
    VkInstance instance = VK_NULL_HANDLE;
    VkPhysicalDevice physical = VK_NULL_HANDLE;
    VkDevice device = VK_NULL_HANDLE;
    VkQueue queue = VK_NULL_HANDLE;
    VkDescriptorSetLayout set_layout = VK_NULL_HANDLE;
    VkPipelineLayout pipeline_layout = VK_NULL_HANDLE;
    VkShaderModule shader = VK_NULL_HANDLE;
    VkPipeline pipeline = VK_NULL_HANDLE;
    VkDescriptorPool descriptor_pool = VK_NULL_HANDLE;
    VkDescriptorSet descriptor_set = VK_NULL_HANDLE;
    VkCommandPool command_pool = VK_NULL_HANDLE;
    VkCommandBuffer command = VK_NULL_HANDLE;
    VkFence fence = VK_NULL_HANDLE;
    Buffer buffers[3];
    VulkanLinear16Config config{};
    VulkanLinear16Capabilities caps{};
    VkPhysicalDeviceMemoryProperties memory{};
    VkDeviceSize max_storage_range = 0;
    size_t pixels = 0;
    uint32_t groups = 0;
    bool ready = false;
    bool pending = false;
    bool poisoned = false;

    void destroy_buffer(Buffer& b) noexcept {
        if (b.mapped) vkUnmapMemory(device, b.memory);
        if (b.handle) vkDestroyBuffer(device, b.handle, nullptr);
        if (b.memory) vkFreeMemory(device, b.memory, nullptr);
        b = {};
    }
    void bind_buffer(uint32_t binding) noexcept {
        VkDescriptorBufferInfo info{buffers[binding].handle, 0, buffers[binding].range};
        VkWriteDescriptorSet write{};
        write.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        write.dstSet = descriptor_set;
        write.dstBinding = binding;
        write.descriptorCount = 1;
        write.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        write.pBufferInfo = &info;
        vkUpdateDescriptorSets(device, 1, &write, 0, nullptr);
    }
    VkResult reserve_input(uint32_t binding, VkDeviceSize bytes) noexcept {
        auto& buffer = buffers[binding];
        const auto capacity = round4(bytes);
        if (capacity <= buffer.range) return VK_SUCCESS;
        if (capacity > max_storage_range) return VK_ERROR_FEATURE_NOT_PRESENT;
        Buffer replacement{};
        const auto result = make_buffer(replacement, capacity, memory);
        if (result != VK_SUCCESS) { destroy_buffer(replacement); return result; }
        auto previous = buffer;
        buffer = replacement;
        bind_buffer(binding);
        destroy_buffer(previous);
        caps.all_host_memory_coherent = buffers[0].coherent && buffers[1].coherent && buffers[2].coherent;
        return VK_SUCCESS;
    }

    // Only called when no submission can still use these resources.
    void destroy() noexcept {
        if (pending) return;
        if (device) {
            if (fence) vkDestroyFence(device, fence, nullptr);
            if (command_pool) vkDestroyCommandPool(device, command_pool, nullptr);
            if (pipeline) vkDestroyPipeline(device, pipeline, nullptr);
            if (shader) vkDestroyShaderModule(device, shader, nullptr);
            if (pipeline_layout) vkDestroyPipelineLayout(device, pipeline_layout, nullptr);
            if (descriptor_pool) vkDestroyDescriptorPool(device, descriptor_pool, nullptr);
            if (set_layout) vkDestroyDescriptorSetLayout(device, set_layout, nullptr);
            for (auto& b : buffers) destroy_buffer(b);
            vkDestroyDevice(device, nullptr);
        }
        if (instance) vkDestroyInstance(instance, nullptr);
    }

    VkResult make_buffer(Buffer& b, VkDeviceSize bytes,
                         const VkPhysicalDeviceMemoryProperties& memory) noexcept {
        b.range = bytes;
        VkBufferCreateInfo create{};
        create.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO;
        create.size = bytes;
        create.usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
        create.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        VkResult result = vkCreateBuffer(device, &create, nullptr, &b.handle);
        if (result != VK_SUCCESS) return result;
        VkMemoryRequirements req{};
        vkGetBufferMemoryRequirements(device, b.handle, &req);
        uint32_t index = UINT32_MAX;
        for (uint32_t i = 0; i < memory.memoryTypeCount; ++i) {
            auto flags = memory.memoryTypes[i].propertyFlags;
            if (!(req.memoryTypeBits & (1u << i)) || !(flags & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)) continue;
            if (index == UINT32_MAX) index = i;
            if (flags & VK_MEMORY_PROPERTY_HOST_COHERENT_BIT) { index = i; break; }
        }
        if (index == UINT32_MAX) return VK_ERROR_FEATURE_NOT_PRESENT;
        b.coherent = (memory.memoryTypes[index].propertyFlags & VK_MEMORY_PROPERTY_HOST_COHERENT_BIT) != 0;
        VkMemoryAllocateInfo allocation{};
        allocation.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO;
        allocation.allocationSize = req.size;
        allocation.memoryTypeIndex = index;
        result = vkAllocateMemory(device, &allocation, nullptr, &b.memory);
        if (result != VK_SUCCESS) return result;
        result = vkBindBufferMemory(device, b.handle, b.memory, 0);
        if (result != VK_SUCCESS) return result;
        return vkMapMemory(device, b.memory, 0, VK_WHOLE_SIZE, 0, &b.mapped);
    }
    VkResult sync_memory(Buffer& b, bool invalidate) noexcept {
        if (b.coherent) return VK_SUCCESS;
        // Map/flush the whole allocation: offset zero and VK_WHOLE_SIZE satisfy
        // nonCoherentAtomSize without accidentally extending past allocationSize.
        VkMappedMemoryRange range{};
        range.sType = VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE;
        range.memory = b.memory;
        range.size = VK_WHOLE_SIZE;
        return invalidate ? vkInvalidateMappedMemoryRanges(device, 1, &range)
                          : vkFlushMappedMemoryRanges(device, 1, &range);
    }
};

const char* vulkan_linear16_status_name(Status s) noexcept {
    switch (s) {
    case Status::ok: return "ok";
    case Status::invalid_argument: return "invalid_argument";
    case Status::unsupported: return "unsupported";
    case Status::initialization_failed: return "initialization_failed";
    case Status::not_initialized: return "not_initialized";
    case Status::busy: return "busy";
    case Status::timeout: return "timeout";
    case Status::device_error: return "device_error";
    }
    return "unknown";
}
VulkanLinear16::VulkanLinear16() noexcept = default;
VulkanLinear16::~VulkanLinear16() noexcept {
    if (Close(0) == Status::ok) return;
    // The fence may never signal after a failed submit. At teardown, wait on the
    // queue itself before destroying the objects it can reference.
    const VkResult result = vkQueueWaitIdle(state_->queue);
    if (result != VK_SUCCESS && result != VK_ERROR_DEVICE_LOST) {
        std::fprintf(stderr, "VulkanLinear16 teardown: vkQueueWaitIdle failed (%d), resources retained\n", int(result));
        return;
    }
    state_->pending = false;
    (void)Close(0);
}
Status VulkanLinear16::Fail(Status s, const char* message, int32_t result) noexcept {
    std::snprintf(error_, sizeof error_, "%s (VkResult=%d)", message, result);
    return s;
}
const char* VulkanLinear16::last_error() const noexcept { return error_; }
bool VulkanLinear16::has_pending_submission() const noexcept { return state_ && state_->pending; }
VulkanLinear16Capabilities VulkanLinear16::capabilities() const noexcept {
    return state_ ? state_->caps : VulkanLinear16Capabilities{};
}

Status VulkanLinear16::Initialize(const VulkanLinear16Config& c) noexcept {
    if (state_) return Fail(Status::busy, "Close the existing runner before Initialize");
    const uint64_t pixels = uint64_t(c.width) * c.height;
    const uint64_t bytes14 = uint64_t(c.stride_raw14) * c.height;
    const uint64_t bytes10 = uint64_t(c.stride_raw10) * c.height;
    if (!c.width || !c.height || c.width % 4 || c.height % 2 ||
        pixels > UINT32_MAX / 2 || uint64_t(c.stride_raw14) < uint64_t(c.width / 4) * 7 ||
        uint64_t(c.stride_raw10) < uint64_t(c.width / 4) * 5 ||
        bytes14 > UINT32_MAX - 3u || bytes10 > UINT32_MAX - 3u ||
        pixels * 2 > SIZE_MAX || round4(bytes14) > SIZE_MAX || round4(bytes10) > SIZE_MAX ||
        !c.spirv || reinterpret_cast<uintptr_t>(c.spirv) % alignof(uint32_t) ||
        c.spirv_bytes < 20 || c.spirv_bytes % 4 || c.spirv[0] != 0x07230203u ||
        !c.fence_timeout_ns || c.fence_timeout_ns > kLinear16MaxWaitNs)
        return Fail(Status::invalid_argument, "Invalid dimensions, strides, SPIR-V or finite timeout");
    const uint16_t endian = 1;
    if (*reinterpret_cast<const uint8_t*>(&endian) != 1)
        return Fail(Status::unsupported, "This host-staging RAW16 ABI requires little endian");
    state_ = new (std::nothrow) State;
    if (!state_) return Fail(Status::initialization_failed, "State allocation failed");
    auto abort_init = [&](Status status, const char* message, VkResult result = VK_SUCCESS) {
        state_->destroy(); delete state_; state_ = nullptr;
        return Fail(status, message, result);
    };
    auto& s = *state_;
    s.config = c;
    // SPIR-V consumed synchronously by vkCreateShaderModule; no borrowed pointer
    // is used after Initialize. Calibration is never captured during initialization.
    s.config.spirv = nullptr; s.config.spirv_bytes = 0;
    s.pixels = size_t(pixels);
    s.groups = uint32_t((pixels / 4u + 127u) / 128u);
    s.caps.host_fixture = c.host_fixture;
    s.caps.requested_api_version = c.host_fixture ? kLinear16HostFixtureApi : kLinear16ProductionApi;
    auto enumerate_version = reinterpret_cast<PFN_vkEnumerateInstanceVersion>(
        vkGetInstanceProcAddr(VK_NULL_HANDLE, "vkEnumerateInstanceVersion"));
    s.caps.loader_api_version = VK_API_VERSION_1_0;
    VkResult result = enumerate_version ? enumerate_version(&s.caps.loader_api_version) : VK_SUCCESS;
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkEnumerateInstanceVersion", result);
    if (!supports_api(s.caps.loader_api_version, s.caps.requested_api_version))
        return abort_init(Status::unsupported, c.host_fixture ? "Host fixture requires Vulkan loader 1.3" : "Production requires Vulkan loader 1.4; no fallback");
    VkApplicationInfo app{}; app.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO;
    app.pApplicationName = "x17 independent linear16 host staging";
    app.apiVersion = s.caps.requested_api_version;
    VkInstanceCreateInfo instance{}; instance.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
    instance.pApplicationInfo = &app;
    result = vkCreateInstance(&instance, nullptr, &s.instance);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkCreateInstance at requested API", result);
    try {
        uint32_t count = 0;
        result = vkEnumeratePhysicalDevices(s.instance, &count, nullptr);
        if (result != VK_SUCCESS || !count) return abort_init(Status::unsupported, "No Vulkan physical devices", result);
        std::vector<VkPhysicalDevice> devices(count);
        result = vkEnumeratePhysicalDevices(s.instance, &count, devices.data());
        if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "Physical device enumeration changed/failed", result);
        int best = -1;
        for (uint32_t i = 0; i < count; ++i) {
            VkPhysicalDeviceProperties p{}; vkGetPhysicalDeviceProperties(devices[i], &p);
            const auto& l = p.limits;
            if (!supports_api(p.apiVersion, s.caps.requested_api_version) ||
                l.maxPushConstantsSize < sizeof(Linear16Push) || l.maxComputeWorkGroupInvocations < 128 ||
                l.maxComputeWorkGroupSize[0] < 128 || l.maxComputeWorkGroupCount[0] < s.groups ||
                l.maxPerStageDescriptorStorageBuffers < 3 || l.maxDescriptorSetStorageBuffers < 3 ||
                round4(bytes14) > l.maxStorageBufferRange || round4(bytes10) > l.maxStorageBufferRange ||
                pixels * 2 > l.maxStorageBufferRange) continue;
            VkPhysicalDeviceVulkan13Features features13{}; features13.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES;
            VkPhysicalDeviceFeatures2 features{}; features.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2;
            features.pNext = &features13; vkGetPhysicalDeviceFeatures2(devices[i], &features);
            if (!features13.maintenance4) continue; // Supports SPIR-V LocalSizeId as well as literal LocalSize.
            uint32_t queues = 0; vkGetPhysicalDeviceQueueFamilyProperties(devices[i], &queues, nullptr);
            std::vector<VkQueueFamilyProperties> families(queues);
            vkGetPhysicalDeviceQueueFamilyProperties(devices[i], &queues, families.data());
            for (uint32_t q = 0; q < queues; ++q) {
                if (!families[q].queueCount || !(families[q].queueFlags & VK_QUEUE_COMPUTE_BIT)) continue;
                const int score = p.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ? 3 :
                    p.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU ? 2 : 1;
                if (score <= best) break;
                best = score; s.physical = devices[i];
                s.caps.device_api_version = p.apiVersion; s.caps.device_type = p.deviceType;
                s.caps.vendor_id = p.vendorID; s.caps.device_id = p.deviceID;
                s.caps.queue_family_index = q; s.caps.noncoherent_atom_size = l.nonCoherentAtomSize;
                std::snprintf(s.caps.device_name, sizeof s.caps.device_name, "%s", p.deviceName);
                break;
            }
        }
    } catch (...) { return abort_init(Status::initialization_failed, "Enumeration allocation failed"); }
    if (!s.physical) return abort_init(Status::unsupported, c.host_fixture ?
        "No physical device satisfies Vulkan 1.3 host fixture/compute limits" :
        "No physical device satisfies Vulkan 1.4 production/compute limits; no fallback");
    const float priority = 1.f;
    VkDeviceQueueCreateInfo queue{}; queue.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO;
    queue.queueFamilyIndex = s.caps.queue_family_index; queue.queueCount = 1; queue.pQueuePriorities = &priority;
    VkPhysicalDeviceVulkan13Features enabled{}; enabled.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES;
    enabled.maintenance4 = VK_TRUE;
    VkDeviceCreateInfo device{}; device.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO;
    device.pNext = &enabled; device.queueCreateInfoCount = 1; device.pQueueCreateInfos = &queue;
    result = vkCreateDevice(s.physical, &device, nullptr, &s.device);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkCreateDevice", result);
    vkGetDeviceQueue(s.device, s.caps.queue_family_index, 0, &s.queue);
    vkGetPhysicalDeviceMemoryProperties(s.physical, &s.memory);
    VkPhysicalDeviceProperties physical_properties{};
    vkGetPhysicalDeviceProperties(s.physical, &physical_properties);
    s.max_storage_range = physical_properties.limits.maxStorageBufferRange;
    const VkDeviceSize sizes[] = {round4(bytes14), round4(bytes10), pixels * 2};
    s.caps.all_host_memory_coherent = true;
    for (size_t i = 0; i < 3; ++i) {
        result = s.make_buffer(s.buffers[i], sizes[i], s.memory);
        if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "Persistent host-visible storage buffer", result);
        s.caps.all_host_memory_coherent &= s.buffers[i].coherent;
    }
    VkDescriptorSetLayoutBinding bindings[3]{};
    for (uint32_t i = 0; i < 3; ++i) {
        bindings[i].binding = i; bindings[i].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        bindings[i].descriptorCount = 1; bindings[i].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
    }
    VkDescriptorSetLayoutCreateInfo layout{}; layout.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    layout.bindingCount = 3; layout.pBindings = bindings;
    result = vkCreateDescriptorSetLayout(s.device, &layout, nullptr, &s.set_layout);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkCreateDescriptorSetLayout", result);
    VkPushConstantRange push_range{}; push_range.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT; push_range.size = sizeof(Linear16Push);
    VkPipelineLayoutCreateInfo pl{}; pl.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    pl.setLayoutCount = 1; pl.pSetLayouts = &s.set_layout; pl.pushConstantRangeCount = 1; pl.pPushConstantRanges = &push_range;
    result = vkCreatePipelineLayout(s.device, &pl, nullptr, &s.pipeline_layout);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkCreatePipelineLayout", result);
    VkShaderModuleCreateInfo sm{}; sm.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO; sm.codeSize = c.spirv_bytes; sm.pCode = c.spirv;
    result = vkCreateShaderModule(s.device, &sm, nullptr, &s.shader);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkCreateShaderModule", result);
    VkComputePipelineCreateInfo pc{}; pc.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO;
    pc.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    pc.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT; pc.stage.module = s.shader; pc.stage.pName = "main"; pc.layout = s.pipeline_layout;
    result = vkCreateComputePipelines(s.device, VK_NULL_HANDLE, 1, &pc, nullptr, &s.pipeline);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkCreateComputePipelines(main)", result);
    VkDescriptorPoolSize pool_size{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 3};
    VkDescriptorPoolCreateInfo dp{}; dp.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
    dp.maxSets = 1; dp.poolSizeCount = 1; dp.pPoolSizes = &pool_size;
    result = vkCreateDescriptorPool(s.device, &dp, nullptr, &s.descriptor_pool);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkCreateDescriptorPool", result);
    VkDescriptorSetAllocateInfo ds{}; ds.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
    ds.descriptorPool = s.descriptor_pool; ds.descriptorSetCount = 1; ds.pSetLayouts = &s.set_layout;
    result = vkAllocateDescriptorSets(s.device, &ds, &s.descriptor_set);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkAllocateDescriptorSets", result);
    for (uint32_t i = 0; i < 3; ++i) s.bind_buffer(i);
    VkCommandPoolCreateInfo cp{}; cp.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO;
    cp.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT; cp.queueFamilyIndex = s.caps.queue_family_index;
    result = vkCreateCommandPool(s.device, &cp, nullptr, &s.command_pool);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkCreateCommandPool", result);
    VkCommandBufferAllocateInfo cb{}; cb.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO;
    cb.commandPool = s.command_pool; cb.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY; cb.commandBufferCount = 1;
    result = vkAllocateCommandBuffers(s.device, &cb, &s.command);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkAllocateCommandBuffers", result);
    VkFenceCreateInfo fc{}; fc.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO;
    result = vkCreateFence(s.device, &fc, nullptr, &s.fence);
    if (result != VK_SUCCESS) return abort_init(Status::initialization_failed, "vkCreateFence", result);
    s.ready = true; error_[0] = '\0'; return Status::ok;
}

Status VulkanLinear16::Drain(uint64_t timeout_ns) noexcept {
    if (!state_ || !state_->ready) return Fail(Status::not_initialized, "Runner is not initialized");
    if (timeout_ns > kLinear16MaxWaitNs) return Fail(Status::invalid_argument, "Fence wait exceeds finite limit");
    auto& s = *state_;
    if (!s.pending) { error_[0] = '\0'; return Status::ok; }
    VkResult result = vkWaitForFences(s.device, 1, &s.fence, VK_TRUE, timeout_ns);
    if (result == VK_TIMEOUT) return Fail(Status::timeout, "Fence timed out; submission/resources retained", result);
    if (result != VK_SUCCESS) { s.poisoned = true; return Fail(Status::device_error, "Fence failed; submission/resources retained", result); }
    s.pending = false; error_[0] = '\0'; return Status::ok;
}
Status VulkanLinear16::Close(uint64_t timeout_ns) noexcept {
    if (timeout_ns > kLinear16MaxWaitNs) return Fail(Status::invalid_argument, "Close wait exceeds finite limit");
    if (!state_) { error_[0] = '\0'; return Status::ok; }
    if (state_->pending) {
        const Status status = Drain(timeout_ns);
        if (status != Status::ok) return status; // No resource destruction on uncertain completion.
    }
    state_->destroy(); delete state_; state_ = nullptr; error_[0] = '\0'; return Status::ok;
}
Status VulkanLinear16::Process(const void* raw14, size_t bytes14, const void* raw10, size_t bytes10,
                               const Linear16Push& push, uint16_t* output, size_t output_samples) noexcept {
    if (!state_ || !state_->ready) return Fail(Status::not_initialized, "Runner is not initialized");
    if (!output || output_samples < state_->pixels)
        return Fail(Status::invalid_argument, "Output capacity mismatch");
    VulkanLinear16View view{};
    const Status status=ProcessView(raw14,bytes14,raw10,bytes10,push,view);
    if (status != Status::ok) return status;
    std::memcpy(output,view.pixels,view.samples*sizeof(uint16_t));
    return Status::ok;
}
Status VulkanLinear16::ProcessView(const void* raw14, size_t bytes14, const void* raw10, size_t bytes10,
                                   const Linear16Push& push, VulkanLinear16View& view) noexcept {
    view={};
    if (!state_ || !state_->ready) return Fail(Status::not_initialized, "Runner is not initialized");
    auto& s = *state_;
    if (s.pending) return Fail(Status::busy, "Drain pending submission before reusing buffers");
    if (s.poisoned) return Fail(Status::device_error, "Close poisoned runner before reuse");
    const char* reason = nullptr;
    if (!raw14 || !raw10 || push.input.width != s.config.width || push.input.height != s.config.height)
        return Fail(Status::invalid_argument, "Missing input or geometry mismatch");
    if (!validate_linear16_push(push, &reason)) return Fail(Status::invalid_argument, reason ? reason : "Invalid linear calibration");
    const auto& p = push.input;
    const size_t spans[] = {
        size_t(linear16_input_span(p.width,p.height,p.stride_dcg,14)),
        size_t(linear16_input_span(p.width,p.height,p.stride_lofic,linear16_lofic_bits(push)))
    };
    if (bytes14 < spans[0] || bytes10 < spans[1])
        return Fail(Status::invalid_argument, "Packed input ends before the final pixel");
    VkResult result = vkResetCommandBuffer(s.command, 0);
    if (result != VK_SUCCESS) { s.poisoned = true; return Fail(Status::device_error, "vkResetCommandBuffer", result); }
    const void* inputs[] = {raw14, raw10};
    for (uint32_t i = 0; i < 2; ++i) {
        const auto grown = s.reserve_input(i, spans[i]);
        if (grown != VK_SUCCESS) return Fail(Status::initialization_failed, "Padded input storage buffer", grown);
        auto& b = s.buffers[i];
        std::memcpy(b.mapped, inputs[i], spans[i]);
        std::memset(static_cast<uint8_t*>(b.mapped) + spans[i], 0, size_t(round4(spans[i])) - spans[i]);
        VkResult result = s.sync_memory(b, false);
        if (result != VK_SUCCESS) { s.poisoned = true; return Fail(Status::device_error, "Flush input memory", result); }
    }
    VkCommandBufferBeginInfo begin{}; begin.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO;
    begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    result = vkBeginCommandBuffer(s.command, &begin);
    if (result != VK_SUCCESS) { s.poisoned = true; return Fail(Status::device_error, "vkBeginCommandBuffer", result); }
    VkMemoryBarrier upload{}; upload.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER;
    upload.srcAccessMask = VK_ACCESS_HOST_WRITE_BIT; upload.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
    vkCmdPipelineBarrier(s.command, VK_PIPELINE_STAGE_HOST_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 1, &upload, 0, nullptr, 0, nullptr);
    vkCmdBindPipeline(s.command, VK_PIPELINE_BIND_POINT_COMPUTE, s.pipeline);
    vkCmdBindDescriptorSets(s.command, VK_PIPELINE_BIND_POINT_COMPUTE, s.pipeline_layout, 0, 1, &s.descriptor_set, 0, nullptr);
    // Re-record the CURRENT frame's full 128-byte ABI, including the explicit LOFIC bit depth.
    vkCmdPushConstants(s.command, s.pipeline_layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof push, &push);
    vkCmdDispatch(s.command, s.groups, 1, 1);
    VkMemoryBarrier download{}; download.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER;
    download.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT; download.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(s.command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &download, 0, nullptr, 0, nullptr);
    result = vkEndCommandBuffer(s.command);
    if (result != VK_SUCCESS) { s.poisoned = true; return Fail(Status::device_error, "vkEndCommandBuffer", result); }
    result = vkResetFences(s.device, 1, &s.fence);
    if (result != VK_SUCCESS) { s.poisoned = true; return Fail(Status::device_error, "vkResetFences", result); }
    VkSubmitInfo submit{}; submit.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO;
    submit.commandBufferCount = 1; submit.pCommandBuffers = &s.command;
    // A failed submit can leave uncertain queue state. Keep resources until
    // completion is established or teardown waits on the queue.
    s.pending = true;
    result = vkQueueSubmit(s.queue, 1, &submit, s.fence);
    if (result != VK_SUCCESS) { s.poisoned = true; return Fail(Status::device_error, "vkQueueSubmit; resources retained", result); }
    const Status waited = Drain(s.config.fence_timeout_ns);
    if (waited != Status::ok) return waited;
    result = s.sync_memory(s.buffers[2], true);
    if (result != VK_SUCCESS) { s.poisoned = true; return Fail(Status::device_error, "Invalidate output memory", result); }
    view={static_cast<const uint16_t*>(s.buffers[2].mapped),s.pixels};
    error_[0] = '\0'; return Status::ok;
}
} // namespace x17
