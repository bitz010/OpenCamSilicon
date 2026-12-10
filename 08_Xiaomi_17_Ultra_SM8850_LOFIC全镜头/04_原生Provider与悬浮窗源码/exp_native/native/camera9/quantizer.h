#pragma once
#include "../fusion/fusion.h"
#include <algorithm>
#include <cmath>
#include <cstdint>

namespace x17 {
struct LinearQuantizer {
    float radiance_per_code=0;
    static constexpr int black=4096;
    bool initialize(const X17FusionParameters &parameters) {
        double minimum=0,maximum=0;
        for (size_t phase=0;phase<4;++phase) {
            minimum=std::min(minimum,-double(parameters.black_dcg[phase])*parameters.scale_dcg[phase]);
            minimum=std::min(minimum,-double(parameters.black_lofic[phase])*parameters.scale_lofic[phase]);
            maximum=std::max(maximum,(16383.0-parameters.black_dcg[phase])*parameters.scale_dcg[phase]);
            maximum=std::max(maximum,(1023.0-parameters.black_lofic[phase])*parameters.scale_lofic[phase]);
        }
        double step=std::max(-minimum/black,maximum/(65535-black));
        if (!std::isfinite(step) || step<=0) return false;
        radiance_per_code=std::nextafter(float(step),INFINITY); return true;
    }
    uint16_t sample(float value,bool &clipped) const {
        double code=std::round(double(value)/radiance_per_code+black);
        clipped=!std::isfinite(code) || code<0 || code>65535;
        if (!std::isfinite(code) || code<0) return 0;
        return code>65535 ? 65535 : uint16_t(code);
    }
};
}
