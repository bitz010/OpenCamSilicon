#pragma once
#include "exposure_control.h"
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>

namespace x17::fps {
using Range=std::array<int32_t,2>;
enum class Source { Template, Session, Request };
inline constexpr std::array<int32_t,8> kRanges{15,30,30,30,30,60,60,60};
constexpr std::size_t range_value_count(int32_t max_fps) { return max_fps==60 ? 8 : 4; }
constexpr int64_t min_duration_ns(int32_t max_fps) { return max_fps==60 ? 16666667 : 33333333; }

constexpr bool supports(int32_t max_fps,Range range) {
    for (std::size_t i=0;i<range_value_count(max_fps);i+=2) {
        if (range[0]==kRanges[i] && range[1]==kRanges[i+1]) return true;
    }
    return false;
}

struct Input {
    exposure::Field<Range> range;
    exposure::Field<int64_t> duration;
    exposure::Field<int64_t> exposure_time;
    bool manual=false;
};
struct Decision {
    bool valid=true;
    bool write_range=false;
    bool write_duration=false;
    Range range{};
    int64_t duration=0;
};

inline Decision decide(int32_t max_fps,Source source,const Input& input) {
    Decision result;
    const bool from_template=source==Source::Template;
    const bool supported=input.range.valid && supports(max_fps,input.range.value);
    if (input.range.present && !supported && !from_template) {
        result.valid=false;
        return result;
    }
    const auto minimum=min_duration_ns(max_fps);
    if (input.manual) {
        // Frame duration may be extended to fit the requested manual exposure.
        const auto exposure=input.exposure_time.valid ? input.exposure_time.value : 0;
        const auto floor=std::max(minimum,exposure);
        if ((input.duration.valid && input.duration.value<floor) ||
            (!input.duration.valid && exposure>0)) {
            result.write_duration=true;
            result.duration=floor;
        }
        if (from_template && input.range.present && !supported) {
            result.write_range=true;
            result.range={max_fps,max_fps};
        }
        return result;
    }

    // A valid explicit client range wins. Automatic 60 fps templates promote
    // donor 30 fps defaults, and missing automatic ranges use the profile default.
    result.range={30,max_fps};
    result.write_range=!supported || (from_template && max_fps==60 && input.range.value[1]==30);
    if (!result.write_range) result.range=input.range.value;
    const auto target_duration=min_duration_ns(result.range[1]);
    if ((max_fps==60 && result.range[1]==60 && (from_template || !input.range.present)) ||
        (input.duration.valid && input.duration.value>0 && input.duration.value<target_duration)) {
        result.write_duration=true;
        result.duration=target_duration;
    }
    return result;
}
}
