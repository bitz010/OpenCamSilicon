#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace x17 {

// Hardware-calibrated OV50X Mode 5 (DCG RAW14 + LOFIC RAW10/12/14) radiometric alignment.
// Exact constants recovered from OS4 v84 provider (make_los_calibration / los_register_gain).
struct Ov50xRatioResult {
    float ratios[4]{};       // BGGR [B, Gb, Gr, R] scale_lofic relative to scale_dcg = 1.0
    double main_gain = 1.0;  // mainAnalog * mainDigital
    double target_gain = 1.0;// quantized targetAnalog * targetDigital
    double exp_ratio = 1.0;  // (main_lines + 0.252085298284) / (target_lines + 1.0485076482)
};

inline constexpr double kOv50xLineNs = 30681.42;
inline constexpr double kOv50xRegGainOffset = 0.76955;
inline constexpr double kOv50xMainLineOffset = 0.252085298284;
inline constexpr double kOv50xTargetLineOffset = 1.0485076482;
inline constexpr double kOv50xBaseRatio10[4] = {
    210.382629395, // B
    210.139328003, // Gb
    210.060211182, // Gr
    208.663772583, // R
};

// Matches OV50X gain register quantization (los_register_gain @ 0x7addc).
inline double ov50x_register_gain(float target_analog, double target_lines) noexcept {
    double g = (double(target_analog) * target_lines) / (target_lines + kOv50xRegGainOffset);
    double step_inv = 8.0;
    if (g <= 2.0) step_inv = 128.0;
    else if (g <= 4.0) step_inv = 64.0;
    else if (g <= 8.0) step_inv = 32.0;
    else if (g <= 16.0) step_inv = 16.0;
    g = std::floor(g * step_inv + 1e-6) / step_inv;
    if (g > 15.9375) g = 15.9375;
    if (g < 1.0) g = 1.0;
    return g;
}

// Parse Xiaomi 80-byte (0x50) `xiaomi.hdr.stg.exposureInfo` vendor tag and compute
// exact per-phase scale_lofic[4] for 10/12/14-bit LOFIC in 14-bit DCG units.
inline bool compute_ov50x_exposure_ratios(const void *data, size_t bytes,
                                          uint32_t lofic_bits,
                                          Ov50xRatioResult &out) noexcept {
    if (!data || bytes != 0x50) return false;
    if (lofic_bits != 10 && lofic_bits != 12 && lofic_bits != 14) return false;

    const auto *p = static_cast<const uint8_t *>(data);
    float main_analog = 0.f, main_digital = 0.f, target_analog = 0.f, target_digital = 0.f;
    int64_t main_exp_ns = 0, target_exp_ns = 0;
    std::memcpy(&main_analog, p + 0x00, 4);
    std::memcpy(&main_digital, p + 0x04, 4);
    std::memcpy(&main_exp_ns, p + 0x10, 8);
    std::memcpy(&target_analog, p + 0x30, 4);
    std::memcpy(&target_digital, p + 0x34, 4);
    std::memcpy(&target_exp_ns, p + 0x40, 8);

    auto ok_gain = [](float v, float lo, float hi) noexcept {
        return std::isfinite(v) && v >= lo && v <= hi;
    };
    if (!ok_gain(main_analog, 1e-3f, 256.f) || !ok_gain(main_digital, 1e-3f, 256.f) ||
        !ok_gain(target_analog, 1.0f, 4.0f) || !ok_gain(target_digital, 1.0f, 256.f)) {
        return false;
    }
    if (main_exp_ns <= 0 || target_exp_ns <= 0 ||
        main_exp_ns > 10000000000LL || target_exp_ns > 10000000000LL) {
        return false;
    }

    // Single-exposure LOFIC (OS4 Mode 5): both DCG and LOFIC integrate for main_exp_ns
    // (verified from v84 make_los_port_calibration @ 0x775c8 & 0x776a4, which stores [x0+0x10]
    // into both main_exp_ns and target_exp_ns; [x0+0x40] is only range-validated).
    const double lines = std::max(1.0, std::round(double(main_exp_ns) / kOv50xLineNs));
    const double eff_target_analog = ov50x_register_gain(target_analog, lines);
    const double main_total = double(main_analog) * double(main_digital);
    const double target_total = eff_target_analog * double(target_digital);
    if (!(main_total > 0.0) || !(target_total > 0.0)) return false;

    const double exp_ratio = (lines + kOv50xMainLineOffset) / (lines + kOv50xTargetLineOffset);
    const double r_exp = (main_total / target_total) * exp_ratio;
    if (!std::isfinite(r_exp) || r_exp <= 0.0 || r_exp > 1024.0) return false;

    const double bit_div = (lofic_bits == 14) ? 16.0 : (lofic_bits == 12) ? 4.0 : 1.0;
    for (unsigned k = 0; k < 4; ++k) {
        const double r = r_exp * kOv50xBaseRatio10[k] / bit_div;
        if (!std::isfinite(r) || r <= 0.0 || r > 262144.0) return false;
        out.ratios[k] = static_cast<float>(r);
    }
    out.main_gain = main_total;
    out.target_gain = target_total;
    out.exp_ratio = exp_ratio;
    return true;
}

} // namespace x17
