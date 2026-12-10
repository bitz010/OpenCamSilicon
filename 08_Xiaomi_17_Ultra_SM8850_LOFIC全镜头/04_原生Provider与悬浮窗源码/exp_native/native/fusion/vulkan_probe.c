#include "vulkan_engine.h"
#include <vulkan/vulkan.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef X17GpuParameters PushParameters;

_Static_assert(sizeof(PushParameters) == 112, "push parameter layout");

static void require(int condition, const char *stage) {
    if (!condition) { fprintf(stderr, "failure=%s\n", stage); exit(5); }
}

static void checked(VkResult result, const char *stage) {
    if (result != VK_SUCCESS) { fprintf(stderr, "stage=%s VkResult=%d\n", stage, result); exit(6); }
}

static double milliseconds(void) {
    struct timespec timestamp;
    clock_gettime(CLOCK_MONOTONIC, &timestamp);
    return timestamp.tv_sec * 1000.0 + timestamp.tv_nsec / 1e6;
}

static int64_t boot_nanoseconds(void) {
    struct timespec timestamp;
    require(!clock_gettime(CLOCK_BOOTTIME, &timestamp), "boot clock");
    return (int64_t) timestamp.tv_sec * 1000000000LL + timestamp.tv_nsec;
}

static void read_exact(const char *path, void *target, size_t bytes) {
    FILE *file = fopen(path, "rb");
    require(file && fread(target, 1, bytes, file) == bytes && fgetc(file) == EOF, path);
    fclose(file);
}

static uint16_t dcg_sample(const uint8_t *packed, uint32_t column) {
    const uint8_t *group = packed + column / 4 * 7;
    uint32_t tails = group[4] | (group[5] << 8) | (group[6] << 16);
    return (group[column % 4] << 6) | ((tails >> (6 * (column % 4))) & 63);
}

static uint16_t lofic_sample(const uint8_t *packed, uint32_t column) {
    const uint8_t *group = packed + column / 4 * 5;
    return (group[column % 4] << 2) | ((group[4] >> (2 * (column % 4))) & 3);
}

int x17_vulkan_process(const X17GpuParameters *given, const char *shader_path,
                       int iterations, void *context, X17GpuSource source,
                       X17GpuConsumer consumer) {
    int64_t setup_begin_boot_ns = boot_nanoseconds();
    require(given && shader_path && source && consumer, "GPU callback parameters");
    PushParameters parameters = *given;
    require(parameters.width > 0 && parameters.width <= 8192 && parameters.width % 4 == 0
        && parameters.height > 0 && parameters.height <= 6144
        && parameters.stride_dcg >= parameters.width / 4 * 7 && parameters.stride_dcg % 4 == 0
        && parameters.stride_lofic >= parameters.width / 4 * 5 && parameters.stride_lofic % 4 == 0, "dimensions");
    for (uint32_t phase = 0; phase < 4; ++phase) {
        float ignored;
        require(!x17_fuse_sample(0, 0, phase, &parameters.fusion, &ignored), "parameter validation");
    }
    require(iterations > 0 && iterations <= 600, "iterations");
    VkApplicationInfo application = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "x17-unaccepted-raw-numeric-probe", .apiVersion = VK_API_VERSION_1_1};
    VkInstanceCreateInfo instance_info = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &application};
    VkInstance instance;
    checked(vkCreateInstance(&instance_info, NULL, &instance), "instance");
    uint32_t count = 0;
    checked(vkEnumeratePhysicalDevices(instance, &count, NULL), "physical_count");
    require(count > 0 && count <= 16, "physical device count");
    VkPhysicalDevice physical_devices[16];
    checked(vkEnumeratePhysicalDevices(instance, &count, physical_devices), "physical_devices");
    VkPhysicalDevice physical = physical_devices[0];
    VkPhysicalDeviceProperties properties;
    vkGetPhysicalDeviceProperties(physical, &properties);
    printf("{\"kind\":\"gpu\",\"name\":\"%s\",\"api\":%u,\"driver\":%u,\"numeric_test_only\":true,\"calibration_accepted\":false}\n", properties.deviceName, properties.apiVersion, properties.driverVersion);
    uint32_t extension_count = 0;
    checked(vkEnumerateDeviceExtensionProperties(physical, NULL, &extension_count, NULL), "extension_count");
    VkExtensionProperties *extensions = calloc(extension_count, sizeof(*extensions));
    require(extensions != NULL, "extensions allocation");
    checked(vkEnumerateDeviceExtensionProperties(physical, NULL, &extension_count, extensions), "extensions");
    for (uint32_t index = 0; index < extension_count; ++index)
        if (strstr(extensions[index].extensionName, "external_memory") || strstr(extensions[index].extensionName, "external_semaphore"))
            printf("{\"kind\":\"extension\",\"name\":\"%s\"}\n", extensions[index].extensionName);
    free(extensions);
    uint32_t family_count = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &family_count, NULL);
    require(family_count > 0 && family_count <= 32, "queue count");
    VkQueueFamilyProperties families[32];
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &family_count, families);
    uint32_t family = 0;
    while (family < family_count && !(families[family].queueFlags & VK_QUEUE_COMPUTE_BIT)) ++family;
    require(family < family_count, "compute queue");
    uint32_t timestamp_bits = families[family].timestampValidBits;
    printf("{\"kind\":\"gpu_clock\",\"timestamp_valid_bits\":%u,\"timestamp_period_ns\":%.9g}\n", timestamp_bits, properties.limits.timestampPeriod);
    float priority = 1;
    VkDeviceQueueCreateInfo queue_info = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = family, .queueCount = 1, .pQueuePriorities = &priority};
    VkDeviceCreateInfo device_info = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1, .pQueueCreateInfos = &queue_info};
    VkDevice device;
    checked(vkCreateDevice(physical, &device_info, NULL, &device), "device");
    VkQueue queue;
    vkGetDeviceQueue(device, family, 0, &queue);
    VkQueryPool query_pool = VK_NULL_HANDLE;
    if (timestamp_bits) {
        VkQueryPoolCreateInfo query_info = {.sType = VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO, .queryType = VK_QUERY_TYPE_TIMESTAMP, .queryCount = 2};
        checked(vkCreateQueryPool(device, &query_info, NULL, &query_pool), "timestamp query pool");
    }
    size_t pixels = (size_t) parameters.width * parameters.height;
    VkDeviceSize sizes[3] = {(VkDeviceSize) parameters.stride_dcg * parameters.height,
                             (VkDeviceSize) parameters.stride_lofic * parameters.height, pixels * sizeof(float)};
    require((pixels + 255) / 256 <= properties.limits.maxComputeWorkGroupCount[0]
        && sizeof(parameters) <= properties.limits.maxPushConstantsSize
        && sizes[2] <= properties.limits.maxStorageBufferRange, "compute resource limits");
    VkBuffer buffers[3];
    VkDeviceMemory memories[3];
    void *mapped[3];
    VkPhysicalDeviceMemoryProperties memory_properties;
    vkGetPhysicalDeviceMemoryProperties(physical, &memory_properties);
    for (int index = 0; index < 3; ++index) {
        VkBufferCreateInfo buffer_info = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = sizes[index], .usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, .sharingMode = VK_SHARING_MODE_EXCLUSIVE};
        checked(vkCreateBuffer(device, &buffer_info, NULL, &buffers[index]), "buffer");
        VkMemoryRequirements requirements;
        vkGetBufferMemoryRequirements(device, buffers[index], &requirements);
        uint32_t memory_type = 0;
        VkMemoryPropertyFlags desired = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
        while (memory_type < memory_properties.memoryTypeCount
            && (!(requirements.memoryTypeBits & (1u << memory_type)) || (memory_properties.memoryTypes[memory_type].propertyFlags & desired) != desired)) ++memory_type;
        require(memory_type < memory_properties.memoryTypeCount, "host coherent memory");
        VkMemoryAllocateInfo allocation = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = requirements.size, .memoryTypeIndex = memory_type};
        checked(vkAllocateMemory(device, &allocation, NULL, &memories[index]), "memory");
        checked(vkBindBufferMemory(device, buffers[index], memories[index], 0), "bind");
        checked(vkMapMemory(device, memories[index], 0, sizes[index], 0, &mapped[index]), "map");
        printf("{\"kind\":\"allocation\",\"index\":%d,\"bytes\":%llu,\"type\":%u,\"flags\":%u}\n", index, (unsigned long long) sizes[index], memory_type, memory_properties.memoryTypes[memory_type].propertyFlags);
    }
    VkDescriptorSetLayoutBinding bindings[3];
    for (uint32_t index = 0; index < 3; ++index)
        bindings[index] = (VkDescriptorSetLayoutBinding){.binding = index, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .descriptorCount = 1, .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT};
    VkDescriptorSetLayoutCreateInfo set_layout_info = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, .bindingCount = 3, .pBindings = bindings};
    VkDescriptorSetLayout set_layout;
    checked(vkCreateDescriptorSetLayout(device, &set_layout_info, NULL, &set_layout), "descriptor layout");
    VkPushConstantRange push_range = {.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT, .offset = 0, .size = sizeof(parameters)};
    VkPipelineLayoutCreateInfo layout_info = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = 1, .pSetLayouts = &set_layout, .pushConstantRangeCount = 1, .pPushConstantRanges = &push_range};
    VkPipelineLayout layout;
    checked(vkCreatePipelineLayout(device, &layout_info, NULL, &layout), "pipeline layout");
    FILE *shader_file = fopen(shader_path, "rb");
    require(shader_file && !fseek(shader_file, 0, SEEK_END), "shader open");
    long shader_size = ftell(shader_file);
    fclose(shader_file);
    require(shader_size > 0 && shader_size <= 1048576 && shader_size % 4 == 0, "shader size");
    uint32_t *shader_bytes = malloc(shader_size);
    require(shader_bytes != NULL, "shader allocation");
    read_exact(shader_path, shader_bytes, shader_size);
    VkShaderModuleCreateInfo shader_info = {.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = shader_size, .pCode = shader_bytes};
    VkShaderModule shader;
    checked(vkCreateShaderModule(device, &shader_info, NULL, &shader), "shader");
    free(shader_bytes);
    VkComputePipelineCreateInfo pipeline_info = {.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO, .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_COMPUTE_BIT, .module = shader, .pName = "main"}, .layout = layout};
    VkPipeline pipeline;
    checked(vkCreateComputePipelines(device, VK_NULL_HANDLE, 1, &pipeline_info, NULL, &pipeline), "pipeline");
    VkDescriptorPoolSize pool_size = {.type = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .descriptorCount = 3};
    VkDescriptorPoolCreateInfo pool_info = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, .maxSets = 1, .poolSizeCount = 1, .pPoolSizes = &pool_size};
    VkDescriptorPool descriptor_pool;
    checked(vkCreateDescriptorPool(device, &pool_info, NULL, &descriptor_pool), "descriptor pool");
    VkDescriptorSetAllocateInfo set_info = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, .descriptorPool = descriptor_pool, .descriptorSetCount = 1, .pSetLayouts = &set_layout};
    VkDescriptorSet set;
    checked(vkAllocateDescriptorSets(device, &set_info, &set), "descriptor set");
    VkDescriptorBufferInfo buffer_infos[3];
    VkWriteDescriptorSet writes[3];
    for (uint32_t index = 0; index < 3; ++index) {
        buffer_infos[index] = (VkDescriptorBufferInfo){.buffer = buffers[index], .offset = 0, .range = sizes[index]};
        writes[index] = (VkWriteDescriptorSet){.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .dstBinding = index, .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo = &buffer_infos[index]};
    }
    vkUpdateDescriptorSets(device, 3, writes, 0, NULL);
    VkCommandPoolCreateInfo command_pool_info = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .queueFamilyIndex = family};
    VkCommandPool command_pool;
    checked(vkCreateCommandPool(device, &command_pool_info, NULL, &command_pool), "command pool");
    VkCommandBufferAllocateInfo command_info = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = command_pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1};
    VkCommandBuffer command;
    checked(vkAllocateCommandBuffers(device, &command_info, &command), "command");
    VkCommandBufferBeginInfo begin = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    checked(vkBeginCommandBuffer(command, &begin), "begin");
    VkMemoryBarrier input_barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER, .srcAccessMask = VK_ACCESS_HOST_WRITE_BIT, .dstAccessMask = VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT};
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_HOST_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 1, &input_barrier, 0, NULL, 0, NULL);
    vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
    vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1, &set, 0, NULL);
    vkCmdPushConstants(command, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(parameters), &parameters);
    if (query_pool) {
        vkCmdResetQueryPool(command, query_pool, 0, 2);
        vkCmdWriteTimestamp(command, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, query_pool, 0);
    }
    vkCmdDispatch(command, (pixels + 255) / 256, 1, 1);
    VkMemoryBarrier output_barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER, .srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &output_barrier, 0, NULL, 0, NULL);
    if (query_pool) vkCmdWriteTimestamp(command, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, query_pool, 1);
    checked(vkEndCommandBuffer(command), "end");
    VkFenceCreateInfo fence_info = {.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VkFence fence;
    checked(vkCreateFence(device, &fence_info, NULL, &fence), "fence");
    VkSubmitInfo submission = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &command};
    printf("{\"kind\":\"gpu_setup\",\"begin_boot_ns\":%lld,\"ready_boot_ns\":%lld}\n", (long long) setup_begin_boot_ns, (long long) boot_nanoseconds());
    int outcome = 0;
    for (int index = 0; index < iterations; ++index) {
        double source_start = milliseconds();
        int ready = source(context, mapped[0], sizes[0], mapped[1], sizes[1]);
        double source_ms = milliseconds() - source_start;
        if (ready <= 0) { outcome = ready < 0 ? 8 : 0; break; }
        checked(vkResetFences(device, 1, &fence), "reset fence");
        double start = milliseconds();
        int64_t submit_boot_ns = boot_nanoseconds();
        checked(vkQueueSubmit(queue, 1, &submission, fence), "submit");
        checked(vkWaitForFences(device, 1, &fence, VK_TRUE, 2000000000ULL), "wait");
        int64_t fence_boot_ns = boot_nanoseconds();
        double compute_ms = milliseconds() - start;
        double gpu_elapsed_ns = -1;
        if (query_pool) {
            uint64_t gpu_ticks[2];
            checked(vkGetQueryPoolResults(device, query_pool, 0, 2, sizeof(gpu_ticks), gpu_ticks, sizeof(uint64_t), VK_QUERY_RESULT_64_BIT), "timestamp query results");
            uint64_t elapsed = gpu_ticks[1] - gpu_ticks[0];
            if (timestamp_bits < 64) elapsed &= (1ULL << timestamp_bits) - 1;
            gpu_elapsed_ns = (double) elapsed * properties.limits.timestampPeriod;
        }
        printf("{\"kind\":\"dispatch\",\"index\":%d,\"submit_wait_ms\":%.6f,\"source_ms\":%.6f,\"submit_boot_ns\":%lld,\"fence_boot_ns\":%lld,\"gpu_elapsed_ns\":%.3f}\n",
               index, compute_ms, source_ms, (long long) submit_boot_ns, (long long) fence_boot_ns, gpu_elapsed_ns);
        double consumer_start = milliseconds();
        outcome = consumer(context, mapped[2], pixels, compute_ms);
        printf("{\"kind\":\"consumer_timing\",\"index\":%d,\"consumer_ms\":%.6f}\n", index, milliseconds() - consumer_start);
        if (outcome) break;
    }
    checked(vkDeviceWaitIdle(device), "idle");
    vkDestroyFence(device, fence, NULL);
    if (query_pool) vkDestroyQueryPool(device, query_pool, NULL);
    vkDestroyCommandPool(device, command_pool, NULL);
    vkDestroyDescriptorPool(device, descriptor_pool, NULL);
    vkDestroyPipeline(device, pipeline, NULL);
    vkDestroyShaderModule(device, shader, NULL);
    vkDestroyPipelineLayout(device, layout, NULL);
    vkDestroyDescriptorSetLayout(device, set_layout, NULL);
    for (int index = 0; index < 3; ++index) {
        vkUnmapMemory(device, memories[index]);
        vkDestroyBuffer(device, buffers[index], NULL);
        vkFreeMemory(device, memories[index], NULL);
    }
    vkDestroyDevice(device, NULL);
    vkDestroyInstance(instance, NULL);
    return outcome;
}

#ifndef X17_GPU_ENGINE_ONLY
typedef struct {
    PushParameters parameters;
    const char *input_dcg;
    const char *input_lofic;
    const char *output_path;
    void *dcg_bytes;
    void *lofic_bytes;
    int received;
    int iterations;
} NumericContext;

static int numeric_source(void *opaque, void *dcg, size_t dcg_size, void *lofic, size_t lofic_size) {
    NumericContext *context = opaque;
    if (!context->received) {
        read_exact(context->input_dcg, dcg, dcg_size);
        read_exact(context->input_lofic, lofic, lofic_size);
    }
    context->dcg_bytes = dcg;
    context->lofic_bytes = lofic;
    return 1;
}

static int numeric_consumer(void *opaque, const float *output, size_t pixels, double compute_ms) {
    NumericContext *context = opaque;
    if (++context->received < context->iterations) return 0;
    PushParameters parameters = context->parameters;
    double maximum_error = 0;
    double squared_error = 0;
    float minimum = INFINITY, maximum = -INFINITY;
    uint64_t above16 = 0, negative = 0;
    for (uint32_t row = 0; row < parameters.height; ++row) {
        for (uint32_t column = 0; column < parameters.width; ++column) {
            uint16_t dcg = dcg_sample((uint8_t *) context->dcg_bytes + row * parameters.stride_dcg, column);
            uint16_t lofic = lofic_sample((uint8_t *) context->lofic_bytes + row * parameters.stride_lofic, column);
            float reference;
            require(!x17_fuse_sample(dcg, lofic, (row % 2) * 2 + column % 2, &parameters.fusion, &reference), "reference");
            float value = output[(size_t) row * parameters.width + column];
            require(isfinite(value), "finite output");
            double error = fabs((double) value - reference);
            if (error > maximum_error) maximum_error = error;
            squared_error += error * error;
            minimum = fminf(minimum, value);
            maximum = fmaxf(maximum, value);
            above16 += value > 65535;
            negative += value < 0;
        }
    }
    size_t output_bytes = pixels * sizeof(float);
    FILE *output_file = fopen(context->output_path, "wbx");
    require(output_file && fwrite(output, 1, output_bytes, output_file) == output_bytes && !fclose(output_file), "write float output");
    printf("{\"kind\":\"numeric_result\",\"pixels\":%llu,\"max_abs_error\":%.9g,\"rmse\":%.9g,\"min\":%.9g,\"max\":%.9g,\"above65535\":%llu,\"negative\":%llu,\"float_output_bytes\":%llu,\"calibration_accepted\":false,\"continuous_capture\":false}\n", (unsigned long long) pixels, maximum_error, sqrt(squared_error / pixels), minimum, maximum, (unsigned long long) above16, (unsigned long long) negative, (unsigned long long) output_bytes);
    return maximum_error <= 0.1 ? 0 : 7;
}

int main(int argc, char **argv, char **environment) {
    if (argc != 8 || strcmp(argv[7], "ALLOW_UNCALIBRATED_NUMERIC_TEST")) return 2;
    setvbuf(stdout, NULL, _IOLBF, 0);
    NumericContext context = {.input_dcg = argv[2], .input_lofic = argv[3], .output_path = argv[5], .iterations = atoi(argv[6])};
    read_exact(argv[1], &context.parameters, sizeof(context.parameters));
    require(context.iterations > 0 && context.iterations <= 100, "numeric iterations");
    return x17_vulkan_process(&context.parameters, argv[4], context.iterations, &context, numeric_source, numeric_consumer);
}
#endif
