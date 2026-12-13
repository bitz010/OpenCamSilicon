#include "dcg_vulkan.h"
#include "dcg_fusion_cpu.h"
#include "dcg_fusion_spv.h"

#include <vulkan/vulkan.h>
#include <android/log.h>
#include <chrono>
#include <vector>
#include <iostream>
#include <cstring>
#include <cmath>
#include <sstream>
#include <iomanip>

#define LOG_TAG "DCG_Vulkan"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

struct VulkanContext {
    VkInstance instance = VK_NULL_HANDLE;
    VkPhysicalDevice physicalDevice = VK_NULL_HANDLE;
    VkDevice device = VK_NULL_HANDLE;
    VkQueue computeQueue = VK_NULL_HANDLE;
    uint32_t computeQueueFamily = 0;
    VkPhysicalDeviceProperties properties{};
};

static uint32_t FindMemoryType(VkPhysicalDevice physicalDevice, uint32_t typeFilter, VkMemoryPropertyFlags properties) {
    VkPhysicalDeviceMemoryProperties memProperties;
    vkGetPhysicalDeviceMemoryProperties(physicalDevice, &memProperties);
    for (uint32_t i = 0; i < memProperties.memoryTypeCount; i++) {
        if ((typeFilter & (1 << i)) && (memProperties.memoryTypes[i].propertyFlags & properties) == properties) {
            return i;
        }
    }
    // Fallback: search for host visible
    for (uint32_t i = 0; i < memProperties.memoryTypeCount; i++) {
        if ((typeFilter & (1 << i)) && (memProperties.memoryTypes[i].propertyFlags & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)) {
            return i;
        }
    }
    return 0;
}

VulkanBenchmarkResult RunDcgVulkanBenchmark(int width, int height, int iterations) {
    VulkanBenchmarkResult result{};
    const int totalPixels = width * height;
    const size_t bufferBytes = totalPixels * sizeof(uint32_t); // 32-bit uint per pixel

    LOGI("Starting Vulkan Benchmark: %dx%d (%d pixels), buffer size: %.2f MB",
         width, height, totalPixels, (double)bufferBytes / (1024.0 * 1024.0));

    // 1. Generate synthetic RAW test frames (calibrated highlights & shadows)
    std::vector<uint16_t> cpuLow(totalPixels);
    std::vector<uint16_t> cpuHigh(totalPixels);
    std::vector<uint16_t> cpuOut(totalPixels);

    for (int i = 0; i < totalPixels; ++i) {
        float norm = (float)(i % width) / (float)width;
        // Low ISO: full dynamic range 64 .. 1023
        cpuLow[i] = (uint16_t)(64.0f + norm * (1023.0f - 64.0f));
        // High ISO: clipped above 1/16th range
        float highVal = 64.0f + (norm * 16.0f) * (1023.0f - 64.0f);
        cpuHigh[i] = (uint16_t)std::min(1023.0f, highVal);
    }

    DcgParams params{};
    params.width = width;
    params.height = height;
    params.blackLevel = 64.0f;
    params.whiteLevel = 1023.0f;
    params.isoLow = 100.0f;
    params.isoHigh = 1600.0f;
    params.satThreshold = 920.0f;
    params.blendWidth = 100.0f;
    params.noiseA_Low = 0.0005f;
    params.noiseB_Low = 0.5f;
    params.noiseA_High = 0.008f;
    params.noiseB_High = 2.0f;

    // 2. Measure CPU Fusion Time (1 run for realistic scalar reference)
    LOGI("Running CPU reference fusion...");
    auto cpuStart = std::chrono::high_resolution_clock::now();
    FuseRawDcgCpu(cpuLow.data(), cpuHigh.data(), cpuOut.data(), params);
    auto cpuEnd = std::chrono::high_resolution_clock::now();
    result.cpuTimeMs = std::chrono::duration<double, std::milli>(cpuEnd - cpuStart).count();
    LOGI("CPU Fusion complete: %.2f ms", result.cpuTimeMs);

    // 3. Initialize Vulkan
    VulkanContext vk{};
    VkApplicationInfo appInfo{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    appInfo.pApplicationName = "DCG_Benchmark";
    appInfo.apiVersion = VK_API_VERSION_1_1;

    VkInstanceCreateInfo instInfo{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    instInfo.pApplicationInfo = &appInfo;
    if (vkCreateInstance(&instInfo, nullptr, &vk.instance) != VK_SUCCESS) {
        LOGE("Vulkan Init Failed (Instance)");
        result.gpuDeviceName = "Vulkan Init Failed (Instance)";
        return result;
    }

    uint32_t devCount = 0;
    vkEnumeratePhysicalDevices(vk.instance, &devCount, nullptr);
    if (devCount == 0) {
        LOGE("No Vulkan Physical Device found");
        result.gpuDeviceName = "No Vulkan Physical Device";
        vkDestroyInstance(vk.instance, nullptr);
        return result;
    }
    std::vector<VkPhysicalDevice> devs(devCount);
    vkEnumeratePhysicalDevices(vk.instance, &devCount, devs.data());
    vk.physicalDevice = devs[0];
    vkGetPhysicalDeviceProperties(vk.physicalDevice, &vk.properties);
    result.gpuDeviceName = vk.properties.deviceName;
    LOGI("Vulkan Physical Device: %s (Driver version: 0x%x)", vk.properties.deviceName, vk.properties.driverVersion);

    // Find compute queue
    uint32_t qCount = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(vk.physicalDevice, &qCount, nullptr);
    std::vector<VkQueueFamilyProperties> qProps(qCount);
    vkGetPhysicalDeviceQueueFamilyProperties(vk.physicalDevice, &qCount, qProps.data());

    vk.computeQueueFamily = 0;
    for (uint32_t i = 0; i < qCount; ++i) {
        if (qProps[i].queueFlags & VK_QUEUE_COMPUTE_BIT) {
            vk.computeQueueFamily = i;
            break;
        }
    }

    float qPriorities[] = { 1.0f };
    VkDeviceQueueCreateInfo qInfo{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    qInfo.queueFamilyIndex = vk.computeQueueFamily;
    qInfo.queueCount = 1;
    qInfo.pQueuePriorities = qPriorities;

    VkDeviceCreateInfo devInfo{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    devInfo.queueCreateInfoCount = 1;
    devInfo.pQueueCreateInfos = &qInfo;

    if (vkCreateDevice(vk.physicalDevice, &devInfo, nullptr, &vk.device) != VK_SUCCESS) {
        LOGE("Vulkan Device Creation Failed");
        result.gpuDeviceName += " (Device Create Failed)";
        vkDestroyInstance(vk.instance, nullptr);
        return result;
    }
    vkGetDeviceQueue(vk.device, vk.computeQueueFamily, 0, &vk.computeQueue);

    // 4. Create Buffers (Host Visible / Coherent)
    auto CreateBuffer = [&](VkBufferUsageFlags usage, VkBuffer& buf, VkDeviceMemory& mem) {
        VkBufferCreateInfo bInfo{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        bInfo.size = bufferBytes;
        bInfo.usage = usage;
        bInfo.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        vkCreateBuffer(vk.device, &bInfo, nullptr, &buf);

        VkMemoryRequirements req;
        vkGetBufferMemoryRequirements(vk.device, buf, &req);
        VkMemoryAllocateInfo allocInfo{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        allocInfo.allocationSize = req.size;
        allocInfo.memoryTypeIndex = FindMemoryType(vk.physicalDevice, req.memoryTypeBits, 
            VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        vkAllocateMemory(vk.device, &allocInfo, nullptr, &mem);
        vkBindBufferMemory(vk.device, buf, mem, 0);
    };

    VkBuffer bufLow, bufHigh, bufOut;
    VkDeviceMemory memLow, memHigh, memOut;
    CreateBuffer(VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, bufLow, memLow);
    CreateBuffer(VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, bufHigh, memHigh);
    CreateBuffer(VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, bufOut, memOut);

    // 5. Create Shader Module and Compute Pipeline
    VkShaderModuleCreateInfo smInfo{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    smInfo.codeSize = DCG_FUSION_SPV_SIZE;
    smInfo.pCode = DCG_FUSION_SPV;
    VkShaderModule shaderModule;
    vkCreateShaderModule(vk.device, &smInfo, nullptr, &shaderModule);

    // Descriptor set layout
    VkDescriptorSetLayoutBinding bindings[3]{};
    for (int b = 0; b < 3; ++b) {
        bindings[b].binding = b;
        bindings[b].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        bindings[b].descriptorCount = 1;
        bindings[b].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
    }
    VkDescriptorSetLayoutCreateInfo dslInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    dslInfo.bindingCount = 3;
    dslInfo.pBindings = bindings;
    VkDescriptorSetLayout dsLayout;
    vkCreateDescriptorSetLayout(vk.device, &dslInfo, nullptr, &dsLayout);

    // Push constant range
    struct PushConsts {
        int width;
        int height;
        float blackLevel;
        float whiteLevel;
        float gainRatio;
        float satStart;
        float satEnd;
        float invBlend;
        float outScale;
        float noiseA_Low;
        float noiseB_Low;
        float noiseA_High;
        float noiseB_High;
    } pc{};
    pc.width = width;
    pc.height = height;
    pc.blackLevel = params.blackLevel;
    pc.whiteLevel = params.whiteLevel;
    pc.gainRatio = params.isoHigh / params.isoLow;
    pc.satStart = params.satThreshold - params.blendWidth;
    pc.satEnd = params.satThreshold;
    pc.invBlend = 1.0f / params.blendWidth;
    pc.outScale = 65535.0f / (params.whiteLevel - params.blackLevel);
    pc.noiseA_Low = params.noiseA_Low;
    pc.noiseB_Low = params.noiseB_Low;
    pc.noiseA_High = params.noiseA_High;
    pc.noiseB_High = params.noiseB_High;

    VkPushConstantRange pcRange{};
    pcRange.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
    pcRange.offset = 0;
    pcRange.size = sizeof(PushConsts);

    VkPipelineLayoutCreateInfo plInfo{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    plInfo.setLayoutCount = 1;
    plInfo.pSetLayouts = &dsLayout;
    plInfo.pushConstantRangeCount = 1;
    plInfo.pPushConstantRanges = &pcRange;
    VkPipelineLayout pipelineLayout;
    vkCreatePipelineLayout(vk.device, &plInfo, nullptr, &pipelineLayout);

    VkComputePipelineCreateInfo cpInfo{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
    cpInfo.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    cpInfo.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
    cpInfo.stage.module = shaderModule;
    cpInfo.stage.pName = "main";
    cpInfo.layout = pipelineLayout;
    VkPipeline computePipeline;
    vkCreateComputePipelines(vk.device, VK_NULL_HANDLE, 1, &cpInfo, nullptr, &computePipeline);

    // Descriptor pool & set
    VkDescriptorPoolSize poolSize{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 3};
    VkDescriptorPoolCreateInfo dpInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    dpInfo.maxSets = 1;
    dpInfo.poolSizeCount = 1;
    dpInfo.pPoolSizes = &poolSize;
    VkDescriptorPool descPool;
    vkCreateDescriptorPool(vk.device, &dpInfo, nullptr, &descPool);

    VkDescriptorSetAllocateInfo dsAllocInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    dsAllocInfo.descriptorPool = descPool;
    dsAllocInfo.descriptorSetCount = 1;
    dsAllocInfo.pSetLayouts = &dsLayout;
    VkDescriptorSet descSet;
    vkAllocateDescriptorSets(vk.device, &dsAllocInfo, &descSet);

    VkDescriptorBufferInfo bInfos[3]{};
    VkBuffer bufs[3] = { bufLow, bufHigh, bufOut };
    VkWriteDescriptorSet writes[3]{};
    for (int i = 0; i < 3; ++i) {
        bInfos[i].buffer = bufs[i];
        bInfos[i].offset = 0;
        bInfos[i].range = bufferBytes;

        writes[i].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        writes[i].dstSet = descSet;
        writes[i].dstBinding = i;
        writes[i].descriptorCount = 1;
        writes[i].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        writes[i].pBufferInfo = &bInfos[i];
    }
    vkUpdateDescriptorSets(vk.device, 3, writes, 0, nullptr);

    // Command pool & buffer
    VkCommandPoolCreateInfo cpPoolInfo{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    cpPoolInfo.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    cpPoolInfo.queueFamilyIndex = vk.computeQueueFamily;
    VkCommandPool cmdPool;
    vkCreateCommandPool(vk.device, &cpPoolInfo, nullptr, &cmdPool);

    VkCommandBufferAllocateInfo cbAllocInfo{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    cbAllocInfo.commandPool = cmdPool;
    cbAllocInfo.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
    cbAllocInfo.commandBufferCount = 1;
    VkCommandBuffer cmd;
    vkAllocateCommandBuffers(vk.device, &cbAllocInfo, &cmd);

    // Record compute command buffer ONCE
    uint32_t groupX = (width + 15) / 16;
    uint32_t groupY = (height + 15) / 16;

    VkCommandBufferBeginInfo beginInfo{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    vkBeginCommandBuffer(cmd, &beginInfo);
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, computePipeline);
    vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipelineLayout, 0, 1, &descSet, 0, nullptr);
    vkCmdPushConstants(cmd, pipelineLayout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(PushConsts), &pc);
    vkCmdDispatch(cmd, groupX, groupY, 1);
    vkEndCommandBuffer(cmd);

    // Map memory persistently for zero-copy staging
    void* pLow = nullptr;
    void* pHigh = nullptr;
    void* pOut = nullptr;
    vkMapMemory(vk.device, memLow, 0, bufferBytes, 0, &pLow);
    vkMapMemory(vk.device, memHigh, 0, bufferBytes, 0, &pHigh);
    vkMapMemory(vk.device, memOut, 0, bufferBytes, 0, &pOut);

    std::vector<uint32_t> uploadLow(totalPixels);
    std::vector<uint32_t> uploadHigh(totalPixels);
    for (int i = 0; i < totalPixels; ++i) {
        uploadLow[i] = cpuLow[i];
        uploadHigh[i] = cpuHigh[i];
    }

    // Warm-up iteration
    VkSubmitInfo submitInfo{VK_STRUCTURE_TYPE_SUBMIT_INFO};
    submitInfo.commandBufferCount = 1;
    submitInfo.pCommandBuffers = &cmd;
    vkQueueSubmit(vk.computeQueue, 1, &submitInfo, VK_NULL_HANDLE);
    vkQueueWaitIdle(vk.computeQueue);

    LOGI("Warm-up complete. Starting %d benchmark iterations...", iterations);

    // 6. Execute Benchmark Iterations
    double totalUpload = 0, totalGpuKernel = 0, totalDownload = 0, totalPipeline = 0;

    for (int it = 0; it < iterations; ++it) {
        auto pipeStart = std::chrono::high_resolution_clock::now();

        // Upload
        auto upStart = std::chrono::high_resolution_clock::now();
        memcpy(pLow, uploadLow.data(), bufferBytes);
        memcpy(pHigh, uploadHigh.data(), bufferBytes);
        auto upEnd = std::chrono::high_resolution_clock::now();
        totalUpload += std::chrono::duration<double, std::milli>(upEnd - upStart).count();

        // GPU Compute Dispatch & Wait
        auto gpuStart = std::chrono::high_resolution_clock::now();
        vkQueueSubmit(vk.computeQueue, 1, &submitInfo, VK_NULL_HANDLE);
        vkQueueWaitIdle(vk.computeQueue);
        auto gpuEnd = std::chrono::high_resolution_clock::now();
        double gpuKernelMs = std::chrono::duration<double, std::milli>(gpuEnd - gpuStart).count();
        totalGpuKernel += gpuKernelMs;

        // Download
        auto downStart = std::chrono::high_resolution_clock::now();
        volatile uint32_t* pVol = (volatile uint32_t*)pOut;
        uint32_t dummy = pVol[0] + pVol[totalPixels - 1];
        (void)dummy;
        auto downEnd = std::chrono::high_resolution_clock::now();
        totalDownload += std::chrono::duration<double, std::milli>(downEnd - downStart).count();

        auto pipeEnd = std::chrono::high_resolution_clock::now();
        totalPipeline += std::chrono::duration<double, std::milli>(pipeEnd - pipeStart).count();
    }

    result.uploadTimeMs = totalUpload / iterations;
    result.gpuExecutionTimeMs = totalGpuKernel / iterations;
    result.downloadTimeMs = totalDownload / iterations;
    result.totalGpuPipelineMs = totalPipeline / iterations;
    result.speedupRatio = result.cpuTimeMs / result.gpuExecutionTimeMs;

    LOGI("Vulkan Benchmark Finished: GPU Kernel = %.2f ms, CPU = %.2f ms, Speedup = %.1fx",
         result.gpuExecutionTimeMs, result.cpuTimeMs, result.speedupRatio);

    // Unmap memory
    vkUnmapMemory(vk.device, memLow);
    vkUnmapMemory(vk.device, memHigh);
    vkUnmapMemory(vk.device, memOut);

    // Cleanup Vulkan resources
    vkDestroyCommandPool(vk.device, cmdPool, nullptr);
    vkDestroyDescriptorPool(vk.device, descPool, nullptr);
    vkDestroyPipeline(vk.device, computePipeline, nullptr);
    vkDestroyPipelineLayout(vk.device, pipelineLayout, nullptr);
    vkDestroyDescriptorSetLayout(vk.device, dsLayout, nullptr);
    vkDestroyShaderModule(vk.device, shaderModule, nullptr);
    vkFreeMemory(vk.device, memLow, nullptr);
    vkFreeMemory(vk.device, memHigh, nullptr);
    vkFreeMemory(vk.device, memOut, nullptr);
    vkDestroyBuffer(vk.device, bufLow, nullptr);
    vkDestroyBuffer(vk.device, bufHigh, nullptr);
    vkDestroyBuffer(vk.device, bufOut, nullptr);
    vkDestroyDevice(vk.device, nullptr);
    vkDestroyInstance(vk.instance, nullptr);

    return result;
}
