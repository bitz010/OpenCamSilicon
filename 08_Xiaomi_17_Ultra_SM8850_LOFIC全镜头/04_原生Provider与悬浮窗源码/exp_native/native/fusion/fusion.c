#include "fusion.h"
#include <math.h>
#include <stddef.h>

int x17_fuse_sample(uint16_t dcg, uint16_t lofic, uint32_t phase,
                    const X17FusionParameters *parameters, float *radiance) {
    if (!parameters || !radiance || phase > 3 || dcg > 16383 || lofic > 1023) return -1;
    float black_dcg = parameters->black_dcg[phase];
    float black_lofic = parameters->black_lofic[phase];
    float scale_dcg = parameters->scale_dcg[phase];
    float scale_lofic = parameters->scale_lofic[phase];
    float start = parameters->transition_start[phase];
    float end = parameters->transition_end[phase];
    if (!isfinite(black_dcg) || !isfinite(black_lofic) || !isfinite(scale_dcg)
        || !isfinite(scale_lofic) || !isfinite(start) || !isfinite(end)
        || scale_dcg <= 0 || scale_lofic <= 0 || start < 0 || start >= end || end > 16383) return -1;
    float weight = fminf(1, fmaxf(0, (dcg - start) / (end - start)));
    weight = weight * weight * (3 - 2 * weight);
    float dcg_radiance = (dcg - black_dcg) * scale_dcg;
    float lofic_radiance = (lofic - black_lofic) * scale_lofic;
    *radiance = dcg_radiance + weight * (lofic_radiance - dcg_radiance);
    return isfinite(*radiance) ? 0 : -1;
}

int x17_quantize_linear(float radiance, float radiance_per_code, float black_code,
                         uint16_t *output) {
    if (!output || !isfinite(radiance) || !isfinite(radiance_per_code)
        || !isfinite(black_code) || radiance_per_code <= 0 || black_code < 0 || black_code > 65535) return -1;
    double code = (double) radiance / radiance_per_code + black_code;
    if (!isfinite(code)) return -1;
    int clipped = code < 0 || code > 65535;
    *output = (uint16_t) floor(fmin(65535, fmax(0, code)) + 0.5);
    return clipped;
}
