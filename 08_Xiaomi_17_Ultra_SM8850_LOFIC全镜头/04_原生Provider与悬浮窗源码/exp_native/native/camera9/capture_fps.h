#pragma once
#include "capture.h"
#include "fps_policy.h"
#include <camera/NdkCameraMetadataTags.h>
#include <cstring>
#include <mutex>

namespace x17::fps {
template<class T> inline exposure::Field<T> read(const MetadataApi& api,const camera_metadata_t* metadata,
                                                 uint32_t tag,uint8_t type,std::size_t count=1) {
    CameraMetadataEntry entry{};
    if (api.find(metadata,tag,&entry)) return {};
    exposure::Field<T> field{true,entry.type==type && entry.count==count && entry.data.ptr,{}};
    if (field.valid) std::memcpy(&field.value,entry.data.ptr,sizeof(T));
    return field;
}

inline bool apply(const MetadataApi& api,camera_metadata_t* metadata,const CaptureConfiguration& config,
                  Source source=Source::Request,bool manual_template=false) {
    Input input;
    const auto ae=read<uint8_t>(api,metadata,ACAMERA_CONTROL_AE_MODE,0);
    const auto control=read<uint8_t>(api,metadata,ACAMERA_CONTROL_MODE,0);
    input.manual=manual_template || (ae.valid && ae.value==0) || (control.valid && control.value==0);
    const auto priority=config.tags.find("org.codeaurora.qcamera3.iso_exp_priority.select_priority");
    if (priority!=config.tags.end()) {
        const auto selector=read<int32_t>(api,metadata,priority->second,1);
        input.manual=input.manual || (selector.valid && (selector.value==0 || selector.value==1));
    }
    input.range=read<Range>(api,metadata,ACAMERA_CONTROL_AE_TARGET_FPS_RANGE,1,2);
    input.duration=read<int64_t>(api,metadata,ACAMERA_SENSOR_FRAME_DURATION,3);
    input.exposure_time=read<int64_t>(api,metadata,ACAMERA_SENSOR_EXPOSURE_TIME,3);
    const auto decision=decide(config.max_fps,source,input);
    return decision.valid &&
        (!decision.write_range || api.put(metadata,ACAMERA_CONTROL_AE_TARGET_FPS_RANGE,decision.range.data(),2)) &&
        (!decision.write_duration || api.put(metadata,ACAMERA_SENSOR_FRAME_DURATION,&decision.duration,1));
}

class TemplateCache {
public:
    using DefaultSettings=const camera_metadata_t* (*)(const Camera3Device*,int);

    explicit TemplateCache(const MetadataApi& api) : api_(api) {}
    ~TemplateCache() { for (auto* settings : entries_) if (settings) api_.release(settings); }
    TemplateCache(const TemplateCache&)=delete;
    TemplateCache& operator=(const TemplateCache&)=delete;

    const camera_metadata_t* get(DefaultSettings original,const Camera3Device* device,int type,
                                const CaptureConfiguration& config) {
        if (!original) return nullptr;
        // Pass through vendor template IDs. Standard templates are retained until close.
        if (type<1 || type>int(entries_.size())) return original(device,type);
        std::lock_guard<std::mutex> guard(mutex_);
        auto& cached=entries_[type-1];
        if (cached) return cached;
        const auto* stock=original(device,type);
        if (!stock) return nullptr;
        auto* copy=api_.copy(stock);
        constexpr int kManualTemplate=6;
        if (copy && !apply(api_,copy,config,Source::Template,type==kManualTemplate)) {
            api_.release(copy);
            return nullptr;
        }
        return cached=copy;
    }

private:
    const MetadataApi& api_;
    std::mutex mutex_;
    std::array<camera_metadata_t*,6> entries_{};
};
}
