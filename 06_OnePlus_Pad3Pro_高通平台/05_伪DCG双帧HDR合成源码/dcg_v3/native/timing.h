#pragma once
#include "abi.h"
#include <algorithm>
#include <cstdint>
#include <limits>
#include <mutex>
#include <string>
#include <vector>
namespace dcg {
struct NativeStreamTiming {
  int format;
  uint32_t width, height;
  int64_t minNs;
};
struct SessionTiming {
  bool known = false, hasRaw = false, fixed15 = false;
  int64_t nativeMinNs = 0, maximumNs = 0;
  int32_t sourceFpsMin = 0, sourceFpsMax = 0;
};
class TimingCatalog {
  std::mutex mutex;
  std::vector<NativeStreamTiming> entries;
  bool fixed15 = false;
  int32_t sourceFpsMin = 0, sourceFpsMax = 0;
  std::vector<std::pair<int32_t, int32_t>> nativeFpsRanges;

public:
  void replace(std::vector<NativeStreamTiming> values, bool hasFixed15,
               std::vector<std::pair<int32_t, int32_t>> ranges = {}) {
    std::lock_guard<std::mutex> lock(mutex);
    entries = std::move(values);
    fixed15 = hasFixed15;
    nativeFpsRanges = std::move(ranges);
    sourceFpsMin = 0;
    sourceFpsMax = 0;
    for (auto range : nativeFpsRanges) {
      if (range.first <= 0 || range.second < range.first)
        continue;
      if (range.second > sourceFpsMax ||
          (range.second == sourceFpsMax && range.first < sourceFpsMin)) {
        sourceFpsMin = range.first;
        sourceFpsMax = range.second;
      }
    }
  }
  std::vector<std::pair<int32_t, int32_t>> snapshotRanges() {
    std::lock_guard<std::mutex> lock(mutex);
    return nativeFpsRanges;
  }
  SessionTiming configure(const camera3_stream_configuration_t &config,
                          int64_t maximum) {
    std::lock_guard<std::mutex> lock(mutex);
    SessionTiming result;
    result.maximumNs = maximum;
    result.fixed15 = fixed15;
    result.sourceFpsMin = sourceFpsMin;
    result.sourceFpsMax = sourceFpsMax;
    result.known = config.num_streams > 0 && config.streams && maximum > 0;
    if (!result.known)
      return result;
    for (uint32_t i = 0; i < config.num_streams; ++i) {
      auto stream = config.streams[i];
      if (!stream) {
        result.known = false;
        continue;
      }
      result.hasRaw |= stream->format == 32;
      auto found = std::find_if(entries.begin(), entries.end(),
                                [&](const NativeStreamTiming &value) {
                                  return value.format == stream->format &&
                                         value.width == stream->width &&
                                         value.height == stream->height;
                                });
      if (found == entries.end() || found->minNs <= 0) {
        result.known = false;
        continue;
      }
      result.nativeMinNs = std::max(result.nativeMinNs, found->minNs);
    }
    if (result.nativeMinNs <= 0 || result.nativeMinNs > maximum ||
        (result.hasRaw && result.nativeMinNs > maximum / 2))
      result.known = false;
    // Native RAW minimum duration describes manual sensor cadence independently
    // of the vendor global AE range. This exact mode was measured at60fps.
    if(result.known && result.hasRaw)result.sourceFpsMax=std::max(result.sourceFpsMax,int32_t(1000000000LL/std::max<int64_t>(1,result.nativeMinNs-2)));
    return result;
  }
};
struct RequestTiming {
  bool enforce = false, paired = false, fixed15 = false;
  bool virtualFixed15 = false;
  int32_t sourceFpsMin = 0, sourceFpsMax = 0;
  int32_t lowFps = 0, highFps = 0, virtualFps = 15;
  int64_t lowNs = 0, highNs = 0, minimumOutputNs = 0;
};
inline bool addDurations(int64_t low, int64_t high, int64_t maximum,
                         int64_t &output, std::string &error) {
  if (low <= 0 || high <= 0) {
    error = "actual phase duration metadata missing or invalid";
    return false;
  }
  if (low > std::numeric_limits<int64_t>::max() - high) {
    error = "actual phase duration overflow";
    return false;
  }
  output = low + high;
  if (maximum <= 0 || output > maximum) {
    error = "actual output duration exceeds published maximum";
    return false;
  }
  return true;
}
// Device evidence: this CamX applies range.max even with AE off. Dynamic
// fixed 30/20/10 fps source requests have been measured; select a lower integer
// cadence for longer periods and check its quantized budget against frameMax.
inline bool sourceCadence(int64_t desired, int32_t maximumFps, int32_t &fps,
                          int64_t &quantized, std::string &error) {
  if (desired <= 0 || maximumFps <= 0) {
    error = "native fps limit unavailable";
    return false;
  }
  const int64_t adjusted = std::max<int64_t>(1, desired - 2);
  const int64_t selected =
      std::min<int64_t>(maximumFps, 1000000000LL / adjusted);
  if (selected <= 0) {
    error = "requested native cadence unsupported";
    return false;
  }
  fps = int32_t(selected);
  quantized = (1000000000LL + selected - 1) / selected;
  return true;
}
inline bool planTiming(const SessionTiming &session, bool raw, bool wantPair,
                       bool manual, int64_t external, int64_t lowExposure,
                       int64_t highExposure, RequestTiming &plan,
                       std::string &error) {
  plan = {};
  error.clear();
  plan.fixed15 = !manual && session.fixed15;
  plan.virtualFixed15 = session.fixed15;
  if(session.known && session.nativeMinNs>0)plan.virtualFps=int32_t(1000000000LL/std::max<int64_t>(1,2*session.nativeMinNs-2));
  if (!raw)
    return true;
  if (!session.known || session.nativeMinNs <= 0 || session.maximumNs <= 0 ||
      session.nativeMinNs > session.maximumNs / 2) {
    error = "native configured stream timing unavailable";
    return false;
  }
  if (external < 0) {
    error = "negative external frame duration";
    return false;
  }
  if (!manual && !session.fixed15) {
    error = "native fixed 15 fps AE mode unavailable";
    return false;
  }
  const int64_t minimum = session.nativeMinNs * 2;
  // AE ignores SENSOR_FRAME_DURATION; fixed 15 fps supplies the conservative
  // cadence.
  const int64_t period = manual ? std::max(external, minimum) : minimum;
  plan.virtualFps=manual?std::min(plan.virtualFps,int32_t(1000000000LL/std::max<int64_t>(1,period-2))):15;
  plan.enforce = true;
  plan.paired = wantPair && manual;
  plan.minimumOutputNs = period;
  if (plan.paired) {
    if (session.sourceFpsMin <= 0 ||
        session.sourceFpsMax < session.sourceFpsMin) {
      error = "native AE fps range unavailable for paired capture";
      return false;
    }
    plan.sourceFpsMin = session.sourceFpsMin;
    plan.sourceFpsMax = session.sourceFpsMax;
    const int64_t half = period / 2 + period % 2;
    plan.lowNs = std::max({session.nativeMinNs, half, lowExposure});
    plan.highNs = std::max({session.nativeMinNs, half, highExposure});
    int64_t total = 0, lowQuantized = 0, highQuantized = 0;
    if (!addDurations(plan.lowNs, plan.highNs, session.maximumNs, total,
                      error) ||
        !sourceCadence(plan.lowNs, session.sourceFpsMax, plan.lowFps,
                       lowQuantized, error) ||
        !sourceCadence(plan.highNs, session.sourceFpsMax, plan.highFps,
                       highQuantized, error))
      return false;
    return addDurations(lowQuantized, highQuantized, session.maximumNs, total,
                        error);
  }
  plan.fixed15 = session.fixed15;
  plan.lowNs = std::max(period, manual ? lowExposure : int64_t(0));
  plan.minimumOutputNs = plan.lowNs;
  if (plan.lowNs > session.maximumNs) {
    error = "single output duration exceeds published maximum";
    return false;
  }
  if (manual) {
    int64_t quantized = 0;
    if (!sourceCadence(plan.lowNs, session.sourceFpsMax, plan.lowFps, quantized,
                       error))
      return false;
    if (quantized > session.maximumNs) {
      error = "quantized native period exceeds published maximum";
      return false;
    }
  }
  return true;
}
inline bool actualTiming(const RequestTiming &plan, int64_t low, int64_t high,
                         int64_t maximum, int64_t &output, std::string &error) {
  if (!plan.enforce) {
    output = low;
    return true;
  }
  if (plan.paired) {
    if (!addDurations(low, high, maximum, output, error))
      return false;
  } else {
    output = low;
    if (low <= 0 || maximum <= 0 || low > maximum) {
      error = "actual single duration missing or exceeds published maximum";
      return false;
    }
  }
  // A two-nanosecond tolerance covers ceil(P/2) and integer sensor-period
  // rounding.
  if (output < plan.minimumOutputNs && plan.minimumOutputNs - output > 2) {
    error = "actual output duration below virtual requested minimum";
    return false;
  }
  return true;
}
} // namespace dcg
