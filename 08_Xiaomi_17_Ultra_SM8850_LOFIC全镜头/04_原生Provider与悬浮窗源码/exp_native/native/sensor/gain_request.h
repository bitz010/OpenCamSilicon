#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <limits>

namespace x17 { namespace sensor {
struct GainRequest { std::uint32_t dcg_q8=4096,lofic_q8=256; };
inline constexpr std::uint64_t kDefaultGainPair=0x3f80000041800000ULL;
static_assert(sizeof(float)==4 && std::numeric_limits<float>::is_iec559);
inline std::uint64_t encode_gain_request(const GainRequest& r) noexcept {
    const float dcg=std::clamp(r.dcg_q8,256u,4096u)/256.f;
    const float lofic=std::clamp(r.lofic_q8,256u,1024u)/256.f;
    std::uint32_t low,high;
    std::memcpy(&low,&dcg,sizeof(low));
    std::memcpy(&high,&lofic,sizeof(high));
    return std::uint64_t(high)<<32 | low;
}
inline bool decode_gain_request(std::uint64_t word,GainRequest& out) noexcept {
    const std::uint32_t low=word, high=word>>32;
    float dcg,lofic;
    std::memcpy(&dcg,&low,sizeof(dcg));
    std::memcpy(&lofic,&high,sizeof(lofic));
    if (!(dcg>=1.f && dcg<=16.f && lofic>=1.f && lofic<=4.f)) return false;
    out={std::uint32_t(dcg*256.f),std::uint32_t(lofic*256.f)};
    return true;
}
}} // namespace x17::sensor
