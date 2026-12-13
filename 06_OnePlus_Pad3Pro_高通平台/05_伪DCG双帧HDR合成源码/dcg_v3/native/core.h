#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
namespace dcg {
struct Exposure { int32_t iso; int64_t ns; };
inline bool validPair(Exposure a, Exposure b) {
    return a.iso>0 && b.iso>0 && a.ns>0 && b.ns>0;
}
inline double exposureMultiplier(Exposure a, Exposure b) {
    return validPair(a,b) ? (double(b.iso)/a.iso)*(double(b.ns)/a.ns) : 0;
}
inline bool scaledExposureNs(int64_t ns,double ratio,int64_t& target) {
    target=0;
    if(ns<=0 || !std::isfinite(ratio) || ratio<.1 || ratio>10)return false;
    const long double scaled=static_cast<long double>(ns)*ratio;
    const long double rounded=std::floor(scaled+.5L);
    if(rounded<1 || rounded>=static_cast<long double>(INT64_MAX))return false;
    target=static_cast<int64_t>(rounded);return true;
}
inline bool validExposureRequest(int64_t ns, double ratio, int64_t limit) {
    int64_t target=0;
    return limit>0 && ns<=limit && scaledExposureNs(ns,ratio,target) && target<=limit;
}
inline float normalizeHigh(float value, float black, Exposure a, Exposure b) {
    double m=exposureMultiplier(a,b);
    return m>0 ? std::max(0.0f,value-black)/m : 0;
}
// Conservative linear reference, not a calibrated noise model. No DR claim.
// High-exposure saturation selects the low frame, never the clipped sample.
inline float fusePixel(float lo, float hi, float black, float /*white*/, float highBlack, float highWhite, Exposure a, Exposure b) {
    float l=std::max(0.0f,lo-black), h=normalizeHigh(hi,highBlack,a,b);
    float start=highBlack+(highWhite-highBlack)*0.85f, end=highBlack+(highWhite-highBlack)*0.97f;
    float t=std::clamp((hi-start)/(end-start),0.0f,1.0f);
    t=t*t*(3-2*t);
    // Disagreement rejects motion; CFA samples are never mixed across colours.
    float tolerance=std::max(8.0f,0.12f*std::max(l,h));
    if (std::abs(l-h)>tolerance) return l;
    return (1-t)*h+t*l;
}
inline float fusePixel(float lo,float hi,float black,float white,Exposure a,Exposure b){return fusePixel(lo,hi,black,white,black,white,a,b);}
}
