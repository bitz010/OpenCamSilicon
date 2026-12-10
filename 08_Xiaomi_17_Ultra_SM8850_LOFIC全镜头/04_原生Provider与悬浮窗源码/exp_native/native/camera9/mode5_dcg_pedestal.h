#pragma once
#include <cmath>
#include <cstdint>

namespace x17 {
// OS4 mode5 packed RAW14, BGGR raster phase order [B,Gb,Gr,R].
// Caller must already validate/bind the frame's source mode, CFA and metadata.
// Independent empirical pedestal mapping recovered from the project's v39 fix.
// No ISO or analog/digital/ISP unity gate; no gain/LOFIC/NR/output-code change.
// Read source metadata into a copy. Never rewrite the donor's metadata in place.
inline bool select_os4_mode5_dcg_black(uint32_t sensor_mode,
                                     const float *source_black,
                                     float *effective_black,
                                     bool *aligned = nullptr) {
    if (aligned) *aligned = false;
    if (!source_black || !effective_black) return false;
    float b[4];
    for (unsigned i = 0; i != 4; ++i) {
        b[i] = source_black[i];
        if (!std::isfinite(b[i]) || b[i] < 0.0f || b[i] >= 16383.0f)
            return false;
    }
    const bool match = sensor_mode == 5 &&
        b[0] == 1024.5f && b[1] == 1024.0f &&
        b[2] == 1024.0f && b[3] == 1024.5f;
    for (unsigned i = 0; i != 4; ++i)
        effective_black[i] = match ? 1024.0f : b[i];
    if (aligned) *aligned = match;
    return true;
}
} // namespace x17
