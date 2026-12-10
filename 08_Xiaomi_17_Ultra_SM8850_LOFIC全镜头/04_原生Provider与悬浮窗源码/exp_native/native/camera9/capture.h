#pragma once
#include "metadata.h"
#include "gpu.h"
#include "../linear16/linear16.h"
#include "../sensor/lease.h"
#include <map>
#include <array>
#include <string>

namespace x17 {
struct CaptureConfiguration {
    X17GpuParameters parameters{};
    Linear16Push linear;
    uint32_t partial_count=1;
    int32_t max_fps=30;
    int64_t min_frame_duration_ns() const { return max_fps==60 ? 16666667 : 33333333; }
    uint32_t lofic_format() const {
        switch (parameters.stride_lofic) {
            case 5120: return 37;
            case 6144: return 38;
            case 7168: return 324;
        }
        return 0;
    }
    uint8_t cfa=0;
    std::map<std::string,uint32_t,std::less<>> tags;
    std::map<std::string,int32_t,std::less<>> tag_types;
    std::string shader_path;
    std::string gain_path;
    std::array<uint8_t,160> observed_routing{};
    bool use_observed_routing=false;
    bool runtime_alignment=false;
    sensor::Loader sensor_loader{};
    bool require_sensor_lease=false;
};
bool install_capture(void *session,const MetadataApi &metadata,const CaptureConfiguration &configuration);
}
