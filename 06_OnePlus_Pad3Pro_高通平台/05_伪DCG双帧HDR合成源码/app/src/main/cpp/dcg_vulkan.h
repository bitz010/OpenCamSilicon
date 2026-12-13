#pragma once

#include <string>

struct VulkanBenchmarkResult {
    double cpuTimeMs;
    double gpuExecutionTimeMs;
    double uploadTimeMs;
    double downloadTimeMs;
    double totalGpuPipelineMs;
    double speedupRatio;
    std::string gpuDeviceName;
};

VulkanBenchmarkResult RunDcgVulkanBenchmark(int width, int height, int iterations);
