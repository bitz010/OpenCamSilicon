#pragma once
#include "../linear16/linear16.h"
#include "../linear16/vulkan_linear16.h"
#include <string>
namespace x17 {
// Camera9 adapter: persistent Vulkan resources, compact RAW16 view, no FP32 image.
class FusionGpu {
    VulkanLinear16 runner;
    VulkanLinear16View view{};
    std::string failure;
public:
    FusionGpu()=default;
    FusionGpu(const FusionGpu&)=delete;
    FusionGpu& operator=(const FusionGpu&)=delete;
    bool initialize(const Linear16Push& parameters,const char* shader_path);
    bool dispatch(const void* dcg,const void* lofic,const Linear16Push& parameters);
    const uint16_t* output() const { return view.pixels; }
    size_t output_samples() const { return view.samples; }
    const std::string& error() const { return failure; }
};
}
