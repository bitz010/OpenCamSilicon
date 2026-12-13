#pragma once
#include "timing.h"
// Only the virtual device calls the mutation branch. Original metadata and
// native timing entries remain separate, so repeated characteristic queries
// never scale twice.
static bool patchVirtualTiming(bool virtualCamera,
                               const camera_metadata_t *original,
                               camera_metadata_t *copy, uint32_t minimumTag,
                               uint32_t fpsTag, dcg::TimingCatalog &catalog,
                               std::string &error) {
  if (!virtualCamera)
    return true;
  camera_metadata_entry_t entry{};
  std::vector<dcg::NativeStreamTiming> native;
  std::vector<int64_t> durations;
  if (md.find(original, minimumTag, &entry) != 0 || entry.type != 3 ||
      entry.count % 4) {
    error = "native minimum duration table unavailable";
    return false;
  }
  durations.assign(entry.data.i64, entry.data.i64 + entry.count);
  for (size_t i = 0; i < durations.size(); i += 4) {
    native.push_back({int(durations[i]), uint32_t(durations[i + 1]),
                      uint32_t(durations[i + 2]), durations[i + 3]});
    if (durations[i] == 32 && durations[i + 3] > 0) {
      if (durations[i + 3] > std::numeric_limits<int64_t>::max() / 2) {
        error = "RAW minimum duration overflow";
        return false;
      }
      durations[i + 3] *= 2;
    }
  }
  bool fixed15 = false;
  std::vector<std::pair<int32_t, int32_t>> ranges;
  if (md.find(original, fpsTag, &entry) == 0 && entry.type == 1 &&
      entry.count % 2 == 0) {
    for (size_t i = 0; i < entry.count; i += 2) {
      fixed15 |= entry.data.i32[i] == 15 && entry.data.i32[i + 1] == 15;
      ranges.push_back({entry.data.i32[i], entry.data.i32[i + 1]});
    }
  }
  if (!md.put(copy, minimumTag, durations.data(), durations.size())) {
    error = "virtual minimum duration update failed";
    return false;
  }
  if (fixed15) {
    int32_t fastest=15;for(const auto& stream:native)if(stream.format==32&&stream.minNs>0)fastest=std::max(fastest,int32_t(1000000000LL/std::max<int64_t>(1,2*stream.minNs-2)));
    std::vector<int32_t> range={15,15};if(fastest>15){range.insert(range.end(),{15,fastest,fastest,fastest});}
    if (!md.put(copy, fpsTag, range.data(), range.size())) {
      error = "virtual AE fps range update failed";
      return false;
    }
  }
  catalog.replace(std::move(native), fixed15, std::move(ranges));
  return true;
}
// BURST_CAPTURE makes StreamConfigurationMap classify outputs slower than 20fps
// as high-resolution-only. Camera9's paired RAW cannot promise that capability.
// Reprocessing, high-speed sessions and physical-settings routing are also not
// implemented by this adapter. Keep every other native capability byte intact.
static bool
patchVirtualCapabilities(bool virtualCamera, const camera_metadata_t *original,
                         camera_metadata_t *copy, uint32_t capabilitiesTag,
                         uint32_t levelTag, uint32_t streamsTag,
                         uint32_t maxInputsTag, std::string &error) {
  if (!virtualCamera)
    return true;
  camera_metadata_entry_t entry{};
  if (md.find(original, capabilitiesTag, &entry) != 0 || entry.type != 0 ||
      !entry.count) {
    error = "native capabilities unavailable";
    return false;
  }
  std::vector<uint8_t> capabilities;
  for (size_t i = 0; i < entry.count; ++i) {
    const uint8_t capability = entry.data.u8[i];
    // AOSP request.availableCapabilities wire values. Some reprocessing/high
    // speed enum names are deliberately absent from the public NDK header.
    switch (capability) {
    case 4:  // PRIVATE_REPROCESSING
    case 6:  // BURST_CAPTURE
    case 7:  // YUV_REPROCESSING
    case 9:  // CONSTRAINED_HIGH_SPEED_VIDEO
    case 11: // LOGICAL_MULTI_CAMERA
      break;
    default:
      capabilities.push_back(capability);
      break;
    }
  }
  if (capabilities.empty()) {
    error = "no supported virtual capabilities remain";
    return false;
  }
  if (md.find(original, streamsTag, &entry) != 0 || entry.type != 1 ||
      entry.count % 4) {
    error = "native stream configuration table unavailable";
    return false;
  }
  std::vector<int32_t> outputs;
  for (size_t i = 0; i < entry.count; i += 4) {
    if (entry.data.i32[i + 3] == 0)
      outputs.insert(outputs.end(), entry.data.i32 + i, entry.data.i32 + i + 4);
    else if (entry.data.i32[i + 3] != 1) {
      error = "invalid native stream direction";
      return false;
    }
  }
  const uint8_t limited = 0;
  if (!md.put(copy, capabilitiesTag, capabilities.data(),
              capabilities.size()) ||
      !md.put(copy, levelTag, &limited, 1) ||
      !md.put(copy, streamsTag, outputs.data(), outputs.size())) {
    error = "virtual capability metadata update failed";
    return false;
  }
  if (maxInputsTag && md.find(original, maxInputsTag, &entry) == 0) {
    if (entry.type != 1 || entry.count != 1) {
      error = "invalid native maximum input stream count";
      return false;
    }
    const int32_t zero = 0;
    if (!md.put(copy, maxInputsTag, &zero, 1)) {
      error = "virtual input stream count update failed";
      return false;
    }
  }
  return true;
}
static bool timingManual(const camera_metadata_t *settings) {
  return md.value<uint8_t>(settings, TAG_CONTROL_MODE, 1) == 0 ||
         md.value<uint8_t>(settings, TAG_AE, 1) == 0;
}
// SENSOR_FRAME_DURATION controls manual cadence. A fixed AE range is only a
// fallback when duration is absent; templates may retain an old AE range.
static int64_t requestedOutputPeriod(const camera_metadata_t* settings) {
  int64_t period=md.value<int64_t>(settings,TAG_DURATION,0);
  if(period!=0)return period;
  camera_metadata_entry_t fps{};
  if(md.find(settings,TAG_AE_FPS,&fps)==0&&fps.type==1&&fps.count==2&&
     fps.data.i32[0]>0&&fps.data.i32[0]==fps.data.i32[1]){
    const int64_t fpsPeriod=(1000000000LL+fps.data.i32[1]-1)/fps.data.i32[1];
    if(fpsPeriod>period&&fpsPeriod-period>2)period=fpsPeriod;
  }
  return period;
}
static bool safetyPhasePeriod(const dcg::SessionTiming& session,
                              const camera_metadata_t* settings,
                              int64_t& phase,std::string& error) {
  dcg::RequestTiming plan;
  if(!dcg::planTiming(session,true,true,true,requestedOutputPeriod(settings),
                      0,0,plan,error))return false;
  phase=std::min(plan.lowNs,plan.highNs);
  return true;
}
static bool putTimingSettings(camera_metadata_t *settings,
                              const dcg::RequestTiming &timing, bool high) {
  if (timing.enforce && timing.lowFps > 0) {
    const int32_t selected = high ? timing.highFps : timing.lowFps;
    int32_t fps[2] = {selected, selected};
    if (!md.put(settings, TAG_AE_FPS, fps, 2))
      return false;
  } else if (timing.fixed15) {
    int32_t fps[2] = {15, 15};
    if (!md.put(settings, TAG_AE_FPS, fps, 2))
      return false;
  }
  if (timing.enforce) {
    int64_t duration = high ? timing.highNs : timing.lowNs;
    if (!md.put(settings, TAG_DURATION, &duration, 1))
      return false;
  }
  return true;
}

// Native phase settings can use 30fps to supply a virtual 15fps pair. The
// framework receives only the virtual range advertised in characteristics.
static bool putVirtualTimingResult(camera_metadata_t *metadata,
                                   const dcg::RequestTiming &timing) {
  if (!timing.virtualFixed15)
    return true;
  const int32_t fps[2] = {timing.virtualFps, timing.virtualFps};
  return md.put(metadata, TAG_AE_FPS, fps, 2);
}
