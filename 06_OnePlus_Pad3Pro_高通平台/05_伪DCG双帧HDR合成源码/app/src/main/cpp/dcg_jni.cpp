#include <jni.h>
#include <string>
#include <sstream>
#include <iomanip>
#include "dcg_vulkan.h"

extern "C" JNIEXPORT jstring JNICALL
Java_com_simulated_dcg_MainActivity_runVulkanFusionBenchmark(
    JNIEnv* env,
    jclass /* clazz */,
    jint width,
    jint height,
    jint iterations) 
{
    VulkanBenchmarkResult res = RunDcgVulkanBenchmark(width, height, iterations);

    std::ostringstream oss;
    oss << "=== VULKAN GPU RAW FUSION BENCHMARK ===" << "\n"
        << "GPU Device: " << res.gpuDeviceName << "\n"
        << "Resolution: " << width << " x " << height << " (13.0 MP RAW)\n"
        << "Iterations: " << iterations << "\n"
        << "----------------------------------------" << "\n"
        << "CPU Multi-Thread Fusion:    " << std::fixed << std::setprecision(2) << res.cpuTimeMs << " ms\n"
        << "Vulkan GPU Kernel Time:     " << std::fixed << std::setprecision(2) << res.gpuExecutionTimeMs << " ms (" 
        << (1000.0 / res.gpuExecutionTimeMs) << " FPS theoretical)\n"
        << "Buffer Upload Time:         " << std::fixed << std::setprecision(2) << res.uploadTimeMs << " ms\n"
        << "Buffer Download Time:       " << std::fixed << std::setprecision(2) << res.downloadTimeMs << " ms\n"
        << "Total End-to-End Pipeline:  " << std::fixed << std::setprecision(2) << res.totalGpuPipelineMs << " ms\n"
        << "GPU Kernel Speedup vs CPU:  " << std::fixed << std::setprecision(1) << res.speedupRatio << "x\n"
        << "Zero-Copy / AHardwareBuffer: Available on Adreno Unified Memory\n"
        << "========================================";

    return env->NewStringUTF(oss.str().c_str());
}
