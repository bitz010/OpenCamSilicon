#pragma once
#include <stdint.h>

typedef struct {
    float black_dcg[4];
    float black_lofic[4];
    float scale_dcg[4];
    float scale_lofic[4];
    float transition_start[4];
    float transition_end[4];
} X17FusionParameters;

int x17_fuse_sample(uint16_t dcg, uint16_t lofic, uint32_t phase,
                    const X17FusionParameters *parameters, float *radiance);
int x17_quantize_linear(float radiance, float radiance_per_code, float black_code,
                         uint16_t *output);
