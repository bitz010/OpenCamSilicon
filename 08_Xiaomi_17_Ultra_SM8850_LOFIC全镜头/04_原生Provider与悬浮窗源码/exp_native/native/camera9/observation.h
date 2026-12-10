#pragma once
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
namespace x17 {
// Software state only. Control-word equality is not a per-frame sensor packet
// acknowledgement, measured analog gain or physical register readback.
inline int format_observation(char* destination,size_t capacity,uint32_t frame,int64_t sensor_ns,
                             bool lease,bool runtime_alignment,bool calibrated,uint32_t black,float step,
                             uint32_t dcg_q8=4096,uint32_t lofic_q8=256,bool gain_control_word_matched=false,
                             const char* gain_source_state="unknown",int gain_source_errno=0){
    if(!destination||!capacity||sensor_ns<0||black>=65535||!std::isfinite(step)||step<=0||
       dcg_q8<256||dcg_q8>4096||lofic_q8<256||lofic_q8>4096)return -1;
    if(!gain_source_state || gain_source_errno<0 || gain_source_errno>4095 ||
       (std::strcmp(gain_source_state,"unknown") && std::strcmp(gain_source_state,"loaded") &&
        std::strcmp(gain_source_state,"missing") && std::strcmp(gain_source_state,"invalid") &&
        std::strcmp(gain_source_state,"unreadable")))return -1;
    const char* calibration=runtime_alignment?(calibrated?"runtime-paired":"dcg-only-uncalibrated"):"configured-profile";
    const int n=std::snprintf(destination,capacity,
        "{\"schema\":1,\"frame\":%u,\"sensorNs\":%lld,\"sensorLease\":%s,\"dcgQ8\":%u,\"loficQ8\":%u,\"gainControlWordMatched\":%s,\"dcgRequested\":%.10g,\"loficMinimumRequested\":%.10g,\"physicalReadback\":false,\"gainSourceState\":\"%s\",\"gainSourceErrno\":%d,\"calibration\":\"%s\",\"outputBlack\":%u,\"white\":65535,\"radiancePerCode\":%.9g}\n",
        frame,static_cast<long long>(sensor_ns),lease?"true":"false",dcg_q8,lofic_q8,gain_control_word_matched?"true":"false",
        double(dcg_q8)/256.0,double(lofic_q8)/256.0,gain_source_state,gain_source_errno,calibration,black,step);
    return n>0&&size_t(n)<capacity?n:-1;
}
}
