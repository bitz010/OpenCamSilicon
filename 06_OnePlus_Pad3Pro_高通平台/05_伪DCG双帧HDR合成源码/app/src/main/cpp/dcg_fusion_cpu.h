#ifndef DCG_FUSION_CPU_H
#define DCG_FUSION_CPU_H

#include <cstdint>
#include <vector>
#include <algorithm>
#include <cmath>

struct DcgParams {
    int width;
    int height;
    float blackLevel;      // e.g. 64.0f (10-bit)
    float whiteLevel;      // e.g. 1023.0f (10-bit)
    float isoLow;          // 100.0f
    float isoHigh;         // 1600.0f
    float satThreshold;    // 920.0f (in 10-bit space)
    float blendWidth;      // 100.0f (transition zone)
    float noiseA_Low;      // Read noise / shot noise model parameters
    float noiseB_Low;
    float noiseA_High;
    float noiseB_High;
};

// High-performance CPU reference implementation
inline void FuseRawDcgCpu(
    const uint16_t* rawLow,
    const uint16_t* rawHigh,
    uint16_t* rawOut,
    const DcgParams& params) 
{
    const int totalPixels = params.width * params.height;
    const float gainRatio = params.isoHigh / params.isoLow; // 16.0f
    const float black = params.blackLevel;
    const float satStart = params.satThreshold - params.blendWidth;
    const float satEnd = params.satThreshold;
    const float invBlend = 1.0f / params.blendWidth;

    // Normalization scale to output 16-bit linear domain [0, 65535]
    // Saturation point maps to 65535
    const float outScale = 65535.0f / (params.whiteLevel - black);

    for (int i = 0; i < totalPixels; ++i) {
        float valLow = std::max(0.0f, (float)rawLow[i] - black);
        float valHigh = std::max(0.0f, (float)rawHigh[i] - black);

        // High ISO equivalent value of low ISO
        float valLowInHighSpace = valLow * gainRatio;

        float fusedVal;
        if (valLow >= satEnd) {
            // Saturated region: strictly use Low ISO to prevent highlight clipping
            fusedVal = valLow;
        } else if (valLow <= satStart) {
            // Shadow / mid-tone region: Optimal noise-weighted combination
            // Variance model: var = a * val + b
            float varLow = (params.noiseA_Low * valLow + params.noiseB_Low) * (gainRatio * gainRatio);
            float varHigh = params.noiseA_High * valHigh + params.noiseB_High;
            float wLow = 1.0f / std::max(1e-4f, varLow);
            float wHigh = 1.0f / std::max(1e-4f, varHigh);
            float wSum = wLow + wHigh;

            float blendedInHighSpace = (wHigh * valHigh + wLow * valLowInHighSpace) / wSum;
            fusedVal = blendedInHighSpace / gainRatio;
        } else {
            // Transition zone: smooth Hermite interpolation
            float t = (valLow - satStart) * invBlend;
            float smooth = t * t * (3.0f - 2.0f * t);

            float varLow = (params.noiseA_Low * valLow + params.noiseB_Low) * (gainRatio * gainRatio);
            float varHigh = params.noiseA_High * valHigh + params.noiseB_High;
            float wLow = 1.0f / std::max(1e-4f, varLow);
            float wHigh = 1.0f / std::max(1e-4f, varHigh);
            float wSum = wLow + wHigh;
            float shadowFused = ((wHigh * valHigh + wLow * valLowInHighSpace) / wSum) / gainRatio;

            fusedVal = (1.0f - smooth) * shadowFused + smooth * valLow;
        }

        // Quantize to 16-bit linear container
        float finalOut = fusedVal * outScale;
        rawOut[i] = (uint16_t)std::min(65535.0f, std::max(0.0f, finalOut));
    }
}

#endif // DCG_FUSION_CPU_H
