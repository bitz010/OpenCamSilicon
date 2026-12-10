#include "gpu.h"
#include <cstdio>
#include <vector>
namespace x17 {
bool FusionGpu::initialize(const Linear16Push& parameters,const char* shader_path) {
    const char* why=nullptr;
    if (!shader_path || !validate_linear16_push(parameters,&why)) {
        failure=why ? why : "Missing shader path"; return false;
    }
    FILE* file=fopen(shader_path,"rb");
    if (!file) { failure="Cannot open linear16 shader"; return false; }
    bool okay=!fseek(file,0,SEEK_END);
    long length=okay ? ftell(file) : -1;
    okay=okay && length>=20 && length<=4*1024*1024 && !(length%4) && !fseek(file,0,SEEK_SET);
    std::vector<uint32_t> words(okay ? size_t(length)/4 : 0);
    if (okay) okay=fread(words.data(),1,size_t(length),file)==size_t(length) && fgetc(file)==EOF;
    fclose(file);
    if (!okay || words[0]!=0x07230203u) { failure="Invalid linear16 SPIR-V"; return false; }
    const auto& p=parameters.input;
    VulkanLinear16Config cfg{};
    cfg.width=p.width; cfg.height=p.height;
    cfg.stride_raw14=p.stride_dcg; cfg.stride_raw10=p.stride_lofic;
    cfg.spirv=words.data(); cfg.spirv_bytes=words.size()*sizeof(uint32_t);
    // Production requires Vulkan 1.4; no host fixture fallback in Camera9.
    auto result=runner.Initialize(cfg);
    if (result!=VulkanLinear16Status::ok) { failure=runner.last_error(); return false; }
    view={}; failure.clear(); return true;
}
bool FusionGpu::dispatch(const void* dcg,const void* lofic,const Linear16Push& parameters) {
    const auto& p=parameters.input;
    if (!validate_linear16_push(parameters)) { failure="Invalid locked input layout"; return false; }
    auto result=runner.ProcessView(dcg,linear16_input_span(p.width,p.height,p.stride_dcg,14),
                                  lofic,linear16_input_span(p.width,p.height,p.stride_lofic,linear16_lofic_bits(parameters)),
                                  parameters,view);
    if (result!=VulkanLinear16Status::ok) { failure=runner.last_error(); return false; }
    return true;
}
}
