#pragma once
#include "core.h"
#include <string>
namespace dcg {
bool fuseGpu(const uint16_t *low, const uint16_t *high, uint16_t *out,
             uint32_t width, uint32_t height, float black[4], float white,
             Exposure a, Exposure b, double *ms, std::string *error,
             const float *highBlack=nullptr, float highWhite=0);
}
