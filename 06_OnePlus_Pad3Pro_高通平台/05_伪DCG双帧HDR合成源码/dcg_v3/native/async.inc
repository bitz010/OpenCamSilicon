// Managed camera3 completion pipeline. Native submission stays on the caller's
// thread: the donor's private request tail is borrowed only during that call.
#include <deque>
#include <functional>
#include <limits>
#include <set>
#include <thread>

#ifndef DCG_ASYNC_MAX_PAIRS
#define DCG_ASYNC_MAX_PAIRS 2
#endif
static_assert(DCG_ASYNC_MAX_PAIRS >= 1 && DCG_ASYNC_MAX_PAIRS <= 4,
              "DCG_ASYNC_MAX_PAIRS must be between 1 and 4");

#ifndef DCG_ASYNC_LEASE_CREDITS
#define DCG_ASYNC_LEASE_CREDITS 0
#endif
static_assert(DCG_ASYNC_LEASE_CREDITS == 0 || DCG_ASYNC_LEASE_CREDITS == 1,
              "DCG_ASYNC_LEASE_CREDITS must be 0 or 1");

struct AsyncPhase {
  uint32_t frame = 0;
  camera_metadata_t *settings = nullptr;
  camera_metadata_t *metadata = nullptr;
  std::vector<ReturnedBuffer> expected;
  std::vector<ReturnedBuffer> buffers;
  std::set<uint32_t> partials;
  camera3_capture_result_t resultTemplate{};
  bool submitting = true, accepted = false, rejected = false;
  bool finalMetadata = false, hasShutter = false, failed = false;
  bool hardwareDrained = false, buffersTaken = false, sealed = false;
  std::string failure;
  std::set<camera3_stream_t *> received;
  uint64_t shutter = 0;
  ~AsyncPhase() {
    if (settings)
      md.free(settings);
    if (metadata)
      md.free(metadata);
    for (auto &b : buffers)
      if (b.descriptor.release_fence >= 0)
        close(b.descriptor.release_fence);
  }
  bool outputsReady() const {
    return buffersTaken || buffers.size() == expected.size();
  }
  bool ready() const {
    return !submitting && (rejected || hardwareDrained ||
                           (accepted && outputsReady() &&
                            (failed || (finalMetadata && hasShutter))));
  }
};
struct AsyncPair {
  uint32_t external = 0;
  uint64_t generation = 0;
  dcg::Config config;
  dcg::SafeInput safety;
  dcg::RequestTiming timing;
  int64_t maximumDurationNs = 0;
  int firstIso = 0;
  std::shared_ptr<AsyncPhase> low, high;
  std::vector<uint16_t> lowPixels;
  bool enhance = false, cancelled = false, lowDone = false;
  bool cancellationFault = false;
#if DCG_ASYNC_LEASE_CREDITS
  camera3_stream_t *creditStream = nullptr;
#endif
  bool submissionDone = false, delivering = false, delivered = false;
  std::string failure, diagnostic;
  std::chrono::steady_clock::time_point admitted =
      std::chrono::steady_clock::now();
};
struct AsyncSession {
  std::mutex mutex;
  std::condition_variable changed;
  std::deque<std::shared_ptr<AsyncPair>> pairs;
  std::map<uint32_t, std::shared_ptr<AsyncPhase>> frames;
  std::map<uint32_t, std::vector<buffer_handle_t>> retired;
  std::deque<ReturnedBuffer> orphans;
  std::map<uint32_t,std::set<buffer_handle_t>> orphanTokens;
  std::thread worker;
  uint64_t generation = 0;
  bool flushing = false, stopping = false, fatal = false, busy = false;
  bool deviceErrorPending = false, deviceErrorSent = false;
  bool orphanReturnBusy = false;
  // No detached worker may outlive the device or its framework callbacks.
  ~AsyncSession() {
    if (worker.joinable())
      std::terminate();
  }
};
static bool asyncManaged(const camera3_capture_request_t &request) {
  if (!request.num_output_buffers || !request.output_buffers)
    return false;
  std::set<camera3_stream_t *> streams;
  for (uint32_t i = 0; i < request.num_output_buffers; ++i) {
    const auto &b = request.output_buffers[i];
    if (!b.stream || (b.buffer && *b.buffer) || b.acquire_fence >= 0 ||
        !streams.insert(b.stream).second)
      return false;
  }
  return true;
}
#if DCG_ASYNC_LEASE_CREDITS
// Credits are limited to the validated one-stream RAW path. Mixing streams or
// a RAW+YUV request falls back to the original strict pair/window accounting.
static camera3_stream_t *
asyncCreditStream(const camera3_capture_request_t &request, bool enhance) {
  if (!enhance || request.num_output_buffers != 1 || !asyncManaged(request) ||
      request.output_buffers[0].stream->format != 32)
    return nullptr;
  return request.output_buffers[0].stream;
}
static bool asyncCreditWindow(const AsyncSession &session,
                              const AsyncPair &incoming) {
  if (!incoming.creditStream)
    return false;
  for (const auto &pair : session.pairs)
    if (pair->creditStream != incoming.creditStream)
      return false;
  return true;
}
// Caller holds session.mutex. Every queued high keeps one credit until its
// framework result callback has returned and the pair is removed from the
// queue.
static size_t asyncReservedCredits(const AsyncSession &session) {
  size_t used = 0;
  for (const auto &pair : session.pairs)
    used += 1 + (pair->lowDone ? 0 : 1);
  return used;
}
#endif
static void asyncReturn(CaptureContext &c,std::vector<ReturnedBuffer>& buffers){
  std::vector<camera3_stream_buffer_t> values;values.reserve(buffers.size());
  for(auto& b:buffers){auto descriptor=captureResultDescriptor(b,true);if(b.identity)values.push_back(descriptor);}
  std::vector<const camera3_stream_buffer_t*> pointers;pointers.reserve(values.size());
  for(auto& descriptor:values)pointers.push_back(&descriptor);
  if(!pointers.empty())c.originalCallbacks.return_stream_buffers(c.callbacks,pointers.size(),pointers.data());
  for(auto& b:buffers)b.descriptor.release_fence=-1;
  buffers.clear();
}
static int asyncRawIndex(const std::vector<ReturnedBuffer> &buffers) {
  int index = -1;
  for (size_t i = 0; i < buffers.size(); ++i)
    if (buffers[i].descriptor.stream &&
        buffers[i].descriptor.stream->format == 32) {
      if (index >= 0)
        return -2;
      index = int(i);
    }
  return index;
}
static bool asyncRead(std::vector<ReturnedBuffer> &buffers, int index,
                      std::vector<uint16_t> &pixels, std::string &error) {
  if (index < 0) {
    error = "exactly one RAW_SENSOR output required";
    return false;
  }
  auto &b = buffers[index];
  RawBuffer mapped;
  if(!b.mappingHandle()){error=b.failure.empty()?"owned RAW mapping unavailable":b.failure;return false;}
  if (!mapped.open(b.descriptor, b.mappingHandle(), false, error))
    return false;
  mapped.read(pixels);
  return mapped.finish(error);
}
static dcg::Exposure asyncActual(const AsyncPhase &phase) {
  return {md.value<int32_t>(phase.metadata, TAG_ISO, 0),
          md.value<int64_t>(phase.metadata, TAG_EXPOSURE, 0)};
}
static void asyncCalibration(const AsyncPhase &phase, float black[4],
                             float &white) {
  memcpy(black, nativeBlack, sizeof(float) * 4);
  camera_metadata_entry_t entry{};
  if (md.find(phase.metadata, TAG_DYNAMIC_BLACK, &entry) == 0 &&
      entry.count == 4)
    memcpy(black, entry.data.f, sizeof(float) * 4);
  white = md.value<int32_t>(phase.metadata, TAG_DYNAMIC_WHITE,
                            int32_t(nativeWhite));
}
static void asyncEvidence(const AsyncPair &pair,
                          const std::vector<uint16_t> &high,
                          const std::vector<uint16_t> &fused,
                          const camera3_stream_t &stream,
                          dcg::Exposure lowExposure, dcg::Exposure highExposure,
                          const float lowBlack[4], float lowWhite,
                          const float highBlack[4], float highWhite) {
#ifndef DCG_ASYNC_HOST_TEST
  if (access("/data/vendor/camera/dcg/capture_evidence", F_OK) != 0)
    return;
  auto save = [](const char *name, const std::vector<uint16_t> &pixels) {
    std::string path = std::string("/data/vendor/camera/dcg/") + name;
    FILE *f = fopen(path.c_str(), "wb");
    if (!f)
      return false;
    bool ok = fwrite(pixels.data(), sizeof(uint16_t), pixels.size(), f) ==
              pixels.size();
    return fclose(f) == 0 && ok;
  };
  bool ok = save("evidence-low.raw16", pair.lowPixels) &&
            save("evidence-high.raw16", high) &&
            save("evidence-fused.raw16", fused);
  FILE *f = fopen("/data/vendor/camera/dcg/evidence.txt", "w");
  if (f) {
    fprintf(f,
            "width=%u height=%u low_iso=%d low_ns=%lld high_iso=%d "
            "high_ns=%lld low_black=%g,%g,%g,%g high_black=%g,%g,%g,%g "
            "low_white=%g high_white=%g low_frame=%u high_frame=%u external=%u "
            "timestamp=%llu files_ok=%d\n",
            stream.width, stream.height, lowExposure.iso,
            (long long)lowExposure.ns, highExposure.iso,
            (long long)highExposure.ns, lowBlack[0], lowBlack[1], lowBlack[2],
            lowBlack[3], highBlack[0], highBlack[1], highBlack[2], highBlack[3],
            lowWhite, highWhite, pair.low->frame, pair.high->frame,
            pair.external, (unsigned long long)pair.high->shutter, ok);
    fclose(f);
  }
  unlink("/data/vendor/camera/dcg/capture_evidence");
#endif
}
static bool asyncTransform(CaptureContext &c, AsyncPair &pair,
                           std::vector<ReturnedBuffer> &outputs,
                           camera_metadata_t *&metadata, double &elapsed) {
  const auto &phase = *(pair.enhance ? pair.high : pair.low);
  auto lowExposure = asyncActual(*pair.low);
  const int index = asyncRawIndex(outputs);
  metadata = md.copy(pair.low->metadata);
  if (!metadata) {
    pair.failure = "output metadata allocation failed";
    return false;
  }
  if (!putVirtualTimingResult(metadata, pair.timing)) {
    pair.failure = "virtual fps result update failed";
    return false;
  }
  if (pair.timing.enforce) {
    int64_t duration = 0;
    if (!dcg::actualTiming(
            pair.timing, md.value<int64_t>(pair.low->metadata, TAG_DURATION, 0),
            pair.high ? md.value<int64_t>(pair.high->metadata, TAG_DURATION, 0)
                      : 0,
            pair.maximumDurationNs, duration, pair.failure) ||
        !md.put(metadata, TAG_DURATION, &duration, 1))
      return false;
  }
  if (index == -1)
    return true; // Non-RAW requests share ordered frame mapping.
  if (index < 0) {
    pair.failure = "multiple RAW outputs unsupported";
    return false;
  }
  float lowBlack[4], lowWhite;
  asyncCalibration(*pair.low, lowBlack, lowWhite);
#if DCG_REUSE_RAW_SCRATCH
  auto& pixels=c.rawHighScratch;
  auto& fused=c.rawFusedScratch;
#else
  std::vector<uint16_t> pixels, fused;
#endif
  auto stream = outputs[index].descriptor.stream;
  if (pair.enhance) {
    auto highExposure = asyncActual(*pair.high);
    const double ratio =
        lowExposure.ns > 0 ? double(highExposure.ns) / lowExposure.ns : 0;
    if (!dcg::validPair(lowExposure, highExposure) ||
        lowExposure.iso != pair.firstIso ||
        highExposure.iso != pair.config.isoHigh ||
        std::abs(ratio / (double(pair.safety.secondNs)/pair.safety.appliedNs) - 1) > 0.05) {
      pair.failure =
          "actual CaptureResult exposure/ISO did not match the requested pair";
      return false;
    }
    if (!dcg::verifyActualShutters(pair.safety,lowExposure.ns,highExposure.ns,pair.failure))return false;
    if (!asyncRead(outputs, index, pixels, pair.failure))
      return false;
    if (pixels.size() != pair.lowPixels.size()) {
      pair.failure = "RAW pair dimensions differ";
      return false;
    }
    float highBlack[4], highWhite;
    asyncCalibration(*pair.high, highBlack, highWhite);
    fused.resize(pixels.size());
    if (!dcg::fuseGpu(pair.lowPixels.data(), pixels.data(), fused.data(),
                      stream->width, stream->height, lowBlack, lowWhite,
                      lowExposure, highExposure, &elapsed, &pair.failure,
                      highBlack, highWhite))
      return false;
    LOG("async pair external=%u low_frame=%u low_iso=%d low_ns=%lld "
        "low_ts=%llu high_frame=%u high_iso=%d high_ns=%lld high_ts=%llu "
        "gpu_ms=%g",
        pair.external, pair.low->frame, lowExposure.iso,
        (long long)lowExposure.ns, (unsigned long long)pair.low->shutter,
        pair.high->frame, highExposure.iso, (long long)highExposure.ns,
        (unsigned long long)pair.high->shutter, elapsed);
    asyncEvidence(pair, pixels, fused, *stream, lowExposure, highExposure,
                  lowBlack, lowWhite, highBlack, highWhite);
  } else {
    if (!asyncRead(outputs, index, pixels, pair.failure))
      return false;
    if (lowWhite <= *std::max_element(lowBlack, lowBlack + 4)) {
      pair.failure = "invalid native black/white calibration";
      return false;
    }
    fused.resize(pixels.size());
    for (size_t i = 0; i < pixels.size(); ++i) {
      float black =
          lowBlack[((i / stream->width) % 2) * 2 + (i % stream->width) % 2];
      fused[i] = uint16_t(
          std::clamp((pixels[i] - black) / (lowWhite - black) * 65535.f, 0.f,
                     65535.f) +
          .5f);
    }
  }
  RawBuffer mapped;
  auto &output = outputs[index];
  if(!output.mappingHandle()){pair.failure=output.failure.empty()?"owned RAW mapping unavailable":output.failure;return false;}
  if (!mapped.open(output.descriptor, output.mappingHandle(), true, pair.failure))
    return false;
  mapped.write(fused);
  if (!mapped.finish(pair.failure))
    return false;
  float black[4] = {};
  int32_t white = 65535;
  int64_t timestamp = phase.shutter;
  return md.put(metadata, TAG_DYNAMIC_BLACK, black, 4) &&
         md.put(metadata, TAG_DYNAMIC_WHITE, &white, 1) &&
         md.put(metadata, TAG_ISO, &lowExposure.iso, 1) &&
         md.put(metadata, TAG_EXPOSURE, &lowExposure.ns, 1) &&
         md.put(metadata, TAG_TIMESTAMP, &timestamp, 1);
}
static void asyncDeliver(CaptureContext &c,
                         const std::shared_ptr<AsyncPair> &pair,
                         std::vector<ReturnedBuffer> &outputs) {
  auto &session = *c.async;
  camera_metadata_t *metadata = nullptr;
  double elapsed = 0;
  bool error, normalCancellation = false;
  {
    std::lock_guard<std::mutex> l(session.mutex);
    if(pair->failure.empty()){
      if(!pair->low->failure.empty())pair->failure=pair->low->failure;
      else if(pair->high&&!pair->high->failure.empty())pair->failure=pair->high->failure;
    }
    error = pair->cancelled || !pair->failure.empty() || pair->low->failed ||
            (pair->high && pair->high->failed);
  }
#if DCG_PROFILE_STAGES
  const auto transformBegin=DcgProfileClock::now();
#endif
  if (!error && !asyncTransform(c, *pair, outputs, metadata, elapsed))
    error = true;
#if DCG_PROFILE_STAGES
  const double transformMs=dcgProfileMilliseconds(transformBegin);
#endif
  {
    std::lock_guard<std::mutex> l(session.mutex);
    error = error || pair->cancelled;
    normalCancellation = pair->cancelled && !pair->cancellationFault &&
                         pair->failure.empty() && !session.fatal;
    pair->delivering = true; // Only this worker owns the terminal transition.
  }
  auto &phase = *(pair->enhance ? pair->high : pair->low);
  if (error) {
    camera3_notify_msg_t notify{};
    notify.type = 1;
    notify.message.error.frame_number = pair->external;
    notify.message.error.error_code = 2;
    c.originalCallbacks.notify(c.callbacks, &notify);
    // Keep every expected stream so framework buffer counts reach zero.
    // Missing streams use the donor's descriptor.buffer==nullptr -> ID 0
    // branch.
    for (auto &expected : phase.expected) {
      auto found = std::find_if(
          outputs.begin(), outputs.end(), [&](const ReturnedBuffer &b) {
            return b.descriptor.stream == expected.descriptor.stream;
          });
      if (found == outputs.end()) {
        auto missing = expected;
        missing.descriptor.buffer = nullptr;
        missing.descriptor.acquire_fence = -1;
        missing.descriptor.release_fence = -1;
        outputs.push_back(missing);
      }
    }
  } else {
    camera3_notify_msg_t notify{};
    notify.type = 2;
    notify.message.shutter.frame_number = pair->external;
    notify.message.shutter.timestamp = phase.shutter;
    c.originalCallbacks.notify(c.callbacks, &notify);
  }
  std::vector<camera3_stream_buffer_t> descriptors;
  for (auto &b : outputs)
    descriptors.push_back(captureResultDescriptor(b, error));
  auto result = phase.resultTemplate;
  result.frame_number = pair->external;
  result.result = error ? nullptr : metadata;
  result.input_buffer = nullptr;
  result.num_physcam_metadata = 0;
  result.physcam_ids = nullptr;
  result.physcam_metadata = nullptr;
  result.partial_result = error ? 0 : partialCount;
  result.num_output_buffers = descriptors.size();
  result.output_buffers = descriptors.data();
#if DCG_PROFILE_STAGES
  const auto resultCallbackBegin=DcgProfileClock::now();
#endif
  c.originalCallbacks.process_capture_result(c.callbacks, &result);
#if DCG_PROFILE_STAGES
  const double resultCallbackMs=dcgProfileMilliseconds(resultCallbackBegin);
#endif
  LOG("async deliver external=%u error=%d at_ms=%llu", pair->external, error,
      (unsigned long long)dcg::boottimeMs());
  for (auto &b : outputs)
    b.descriptor.release_fence = -1;
  if (metadata)
    md.free(metadata);
  // Status is written only after actual delivery; synthetic harness disables
  // it.
#if DCG_PROFILE_STAGES
  const auto telemetryBegin=DcgProfileClock::now();
#endif
  if (!error && pair->enhance) {
    ++c.fusedFrames;
    captureState("fused", "", pair->config, asyncActual(*pair->low),
                 asyncActual(*pair->high), elapsed, c.fusedFrames,
                 captureOutputFps(c, pair->high->shutter),&pair->safety);
  } else if (error && normalCancellation) {
    captureState("idle", "", pair->config, asyncActual(*pair->low),
                 pair->high ? asyncActual(*pair->high) : dcg::Exposure{}, 0,
                 c.fusedFrames,0,pair->enhance?&pair->safety:nullptr);
  } else
    captureState(error ? "error" : "bypass",
                 error
                     ? (pair->failure.empty() ? "capture cancelled or HAL error"
                                              : pair->failure)
                     : pair->diagnostic,
                 pair->config, asyncActual(*pair->low),
                 pair->high ? asyncActual(*pair->high) : dcg::Exposure{}, 0,
                 c.fusedFrames,0,pair->enhance?&pair->safety:nullptr);
#if DCG_PROFILE_STAGES
  LOG("dcg profile deliver external=%u transform_ms=%.3f result_callback_ms=%.3f telemetry_ms=%.3f",pair->external,transformMs,resultCallbackMs,dcgProfileMilliseconds(telemetryBegin));
#endif
}
static void asyncCancel(CaptureContext &c, bool fault = false);
static void asyncFlushed(CaptureContext &c, bool success);
static void asyncWorker(CaptureContext *context) {
  auto &c = *context;
  auto &session = *c.async;
  std::unique_lock<std::mutex> lock(session.mutex);
  for (;;) {
    bool actionable =
        session.changed.wait_for(lock, std::chrono::milliseconds(100), [&] {
          if (session.stopping || session.deviceErrorPending ||
              !session.orphans.empty())
            return true;
          for (auto &pair : session.pairs) {
            if (pair->enhance && !pair->lowDone && !pair->low->submitting &&
                (pair->low->outputsReady() || pair->low->hardwareDrained ||
                 pair->low->rejected))
              return true;
          }
          return !session.pairs.empty() &&
                 session.pairs.front()->submissionDone &&
                 (!session.pairs.front()->enhance ||
                  session.pairs.front()->lowDone) &&
                 session.pairs.front()->low->ready() &&
                 (!session.pairs.front()->high ||
                  session.pairs.front()->high->ready());
        });
    if (!actionable) {
      bool expired = !session.pairs.empty() && !session.flushing &&
                     (session.fatal || std::chrono::steady_clock::now() -
                                               session.pairs.front()->admitted >
                                           std::chrono::seconds(5));
      if (expired) {
        lock.unlock();
        // Never wait on a framework submission while completion needs to run.
        std::unique_lock<std::mutex> gate(c.requests, std::try_to_lock);
        if (gate.owns_lock()) {
          asyncCancel(c, true);
          int ret = c.originalOps->flush(c.device);
          asyncFlushed(c, ret == 0);
          if (ret) {
            std::lock_guard<std::mutex> guard(c.mutex);
            c.terminalFailure = true;
          } else {
            std::lock_guard<std::mutex> guard(session.mutex);
            session.flushing = false;
          }
        }
        lock.lock();
      }
      continue;
    }
    if (session.deviceErrorPending) {
      session.deviceErrorPending = false;
      session.deviceErrorSent = true;
      session.busy = true;
      lock.unlock();
      camera3_notify_msg_t notify{};
      notify.type = 1;
      notify.message.error.error_code = 1;
      c.originalCallbacks.notify(c.callbacks, &notify);
      lock.lock();
      session.busy = false;
      session.changed.notify_all();
      continue;
    }
    if (!session.orphans.empty()) {
      std::vector<ReturnedBuffer> orphan;
      while (!session.orphans.empty()) {
        orphan.push_back(session.orphans.front());
        session.orphans.pop_front();
      }
      session.busy = true;
      session.orphanReturnBusy = true;
      lock.unlock();
      asyncReturn(c, orphan);
      lock.lock();
      session.orphanReturnBusy = false;
      session.busy = false;
      session.changed.notify_all();
      continue;
    }
    std::shared_ptr<AsyncPair> lowJob;
    for (auto &pair : session.pairs) {
      if (pair->enhance && !pair->lowDone && !pair->low->submitting &&
          (pair->low->outputsReady() || pair->low->hardwareDrained ||
           pair->low->rejected)) {
        lowJob = pair;
        break;
      }
    }
    if (lowJob) {
      std::vector<ReturnedBuffer> low;
      low.swap(lowJob->low->buffers);
      lowJob->low->buffersTaken = true;
      session.busy = true;
      bool read =
          !lowJob->cancelled && !lowJob->low->failed && !lowJob->low->rejected;
      lock.unlock();
#if DCG_PROFILE_STAGES
      const auto lowReadReturnBegin=DcgProfileClock::now();
#endif
      std::string failure;
      if (read) {
#if DCG_REUSE_RAW_SCRATCH
        if(!c.rawLowScratchPool.empty()) {
          lowJob->lowPixels.swap(c.rawLowScratchPool.back());
          c.rawLowScratchPool.pop_back();
        }
#endif
        asyncRead(low, asyncRawIndex(low), lowJob->lowPixels, failure);
      }
      asyncReturn(c, low);
#if DCG_PROFILE_STAGES
      LOG("dcg profile low external=%u read_return_ms=%.3f",lowJob->external,dcgProfileMilliseconds(lowReadReturnBegin));
#endif
      LOG("async low_return external=%u internal=%u at_ms=%llu",
          lowJob->external, lowJob->low->frame,
          (unsigned long long)dcg::boottimeMs());
      lock.lock();
      if (!failure.empty())
        lowJob->failure = failure;
      // asyncReturn has completed synchronously and transferred every fence.
      // Only now can admission reuse this low phase's reserved credit.
      lowJob->lowDone = true;
      session.busy = false;
      session.changed.notify_all();
      continue;
    }
    if (session.pairs.empty()) {
      if (session.stopping)
        break;
      continue;
    }
    auto pair = session.pairs.front();
    if (!pair->submissionDone || (pair->enhance && !pair->lowDone) ||
        !pair->low->ready() || (pair->high && !pair->high->ready()))
      continue;
    auto phase = pair->enhance ? pair->high : pair->low;
    pair->low->sealed = true;
    if (pair->high)
      pair->high->sealed = true;
    std::vector<ReturnedBuffer> outputs;
    outputs.swap(phase->buffers);
    phase->buffersTaken = true;
    session.busy = true;
    lock.unlock();
    asyncDeliver(c, pair, outputs);
#if DCG_REUSE_RAW_SCRATCH
    // GPU execution, mapper access, and the framework result callback have all
    // returned. Only now can a later pair reuse the reference RAW storage.
    if(!pair->lowPixels.empty()&&c.rawLowScratchPool.size()<2)
      c.rawLowScratchPool.emplace_back(std::move(pair->lowPixels));
#endif
    lock.lock();
    pair->delivered = true;
    for (auto phaseToRetire : {pair->low, pair->high})
      if (phaseToRetire) {
        auto &handles = session.retired[phaseToRetire->frame];
        for (auto &expected : phaseToRetire->expected)
          handles.push_back(expected.handle);
        auto extra=session.orphanTokens.find(phaseToRetire->frame);
        if(extra!=session.orphanTokens.end()){handles.insert(handles.end(),extra->second.begin(),extra->second.end());session.orphanTokens.erase(extra);}
        session.frames.erase(phaseToRetire->frame);
      }
    while (session.retired.size() > 256)
      session.retired.erase(session.retired.begin());
    session.pairs.pop_front();
    session.busy = false;
    session.changed.notify_all();
  }
}
static void asyncStart(CaptureContext &c) {
  c.async = std::make_shared<AsyncSession>();
  c.async->worker = std::thread(asyncWorker, &c);
}
static void asyncDrain(CaptureContext &c) {
  if (!c.async)
    return;
  std::unique_lock<std::mutex> l(c.async->mutex);
  c.async->changed.wait(l, [&] {
    return c.async->pairs.empty() && c.async->orphans.empty() &&
           !c.async->deviceErrorPending && !c.async->busy;
  });
}
static void asyncStop(CaptureContext &c) {
  if (!c.async)
    return;
  asyncDrain(c);
  {
    std::lock_guard<std::mutex> l(c.async->mutex);
    c.async->stopping = true;
    c.async->changed.notify_all();
  }
  if (c.async->worker.joinable())
    c.async->worker.join();
}
static void asyncIdentityFailure(AsyncSession& session){
  session.fatal=true;
  if(!session.deviceErrorSent)session.deviceErrorPending=true;
  for(auto& pair:session.pairs){pair->cancelled=true;pair->cancellationFault=true;}
}
static bool asyncResult(CaptureContext &c,
                        const camera3_capture_result_t &result) {
  if (!c.async)
    return false;
  auto &session = *c.async;
  std::lock_guard<std::mutex> l(session.mutex);
  auto found = session.frames.find(result.frame_number);
  if (found == session.frames.end()) {
    auto retired=session.retired.find(result.frame_number);
    if(retired==session.retired.end())return false;
    for(uint32_t i=0;i<result.num_output_buffers;++i){const auto& descriptor=result.output_buffers[i];const auto token=descriptor.buffer?*descriptor.buffer:nullptr;
      if(!token||std::find(retired->second.begin(),retired->second.end(),token)!=retired->second.end()){if(descriptor.release_fence>=0)close(descriptor.release_fence);continue;}
      retired->second.push_back(token);
      session.orphans.push_back(retainResult(c,descriptor,token));
      if(!session.orphans.back().identity)asyncIdentityFailure(session);
    }
    session.changed.notify_all();return true;
  }
  auto &phase = *found->second;
  if (!phase.sealed)
    memcpy(phase.resultTemplate.vendor_extension, result.vendor_extension,
           sizeof(result.vendor_extension));
  if (result.result && !phase.sealed) {
    if (!result.partial_result ||
        !phase.partials.insert(result.partial_result).second ||
        result.partial_result > uint32_t(partialCount))
      phase.failed = true;
    else if (!md.merge(phase.metadata, result.result))
      phase.failed = true;
    if (result.partial_result >= uint32_t(partialCount))
      phase.finalMetadata = true;
  }
  for (uint32_t i = 0; i < result.num_output_buffers; ++i) {
    const auto &descriptor = result.output_buffers[i];
    auto expected =
        std::find_if(phase.expected.begin(), phase.expected.end(),
                     [&](const ReturnedBuffer &b) {
                       return b.descriptor.stream == descriptor.stream;
                     });
    const auto handle = descriptor.buffer ? *descriptor.buffer : nullptr;
    if (expected == phase.expected.end() || phase.buffersTaken ||
        phase.sealed || phase.received.count(descriptor.stream)) {
      phase.failed = true;
      if (expected != phase.expected.end() && expected->handle == handle) {
        if (descriptor.release_fence >= 0)
          close(descriptor.release_fence);
      } else if(handle&&session.orphanTokens[result.frame_number].insert(handle).second){
        session.orphans.push_back(retainResult(c,descriptor,handle));
        if(!session.orphans.back().identity)asyncIdentityFailure(session);
      } else if(descriptor.release_fence>=0)close(descriptor.release_fence);
      continue;
    }
    phase.received.insert(descriptor.stream);
    expected->handle = handle;
    phase.buffers.push_back(retainResult(c,descriptor,handle));
    auto& captured=phase.buffers.back();
    if (descriptor.status || !captured.identity || !captured.mappingHandle()){
      phase.failed=true;phase.failure=captured.failure.empty()?"HAL returned buffer error or no owned mapping":captured.failure;
      if(handle&&!captured.identity)asyncIdentityFailure(session);
    }
  }
  session.changed.notify_all();
  return true;
}
static bool asyncNotify(CaptureContext &c, const camera3_notify_msg_t &notify) {
  if (!c.async)
    return false;
  auto &session = *c.async;
  std::lock_guard<std::mutex> l(session.mutex);
  if (notify.type == 1 && notify.message.error.error_code == 1) {
    session.fatal = true;
    if (!session.deviceErrorSent)
      session.deviceErrorPending = true;
    for (auto &pair : session.pairs) {
      pair->cancelled = true;
      pair->cancellationFault = true;
    }
    session.changed.notify_all();
    return true;
  }
  const uint32_t frame = notify.type == 2 ? notify.message.shutter.frame_number
                                          : notify.message.error.frame_number;
  auto found = session.frames.find(frame);
  if (found == session.frames.end())
    return session.retired.count(frame) != 0;
  auto &phase = *found->second;
  if (phase.sealed)
    return true;
  if (notify.type == 2) {
    if (phase.hasShutter)
      phase.failed = true;
    phase.hasShutter = true;
    phase.shutter = notify.message.shutter.timestamp;
  } else
    phase.failed = true;
  session.changed.notify_all();
  return true;
}
static void asyncCancel(CaptureContext &c, bool fault) {
  if (!c.async)
    return;
  std::lock_guard<std::mutex> l(c.async->mutex);
  c.async->flushing = true;
  ++c.async->generation;
  for (auto &pair : c.async->pairs) {
    if (!pair->delivering) {
      // Native request/buffer errors generated after a normal flush begins are
      // cancellation acknowledgements. Preserve faults observed before it.
      pair->cancellationFault =
          pair->cancellationFault || fault ||
          (!pair->cancelled &&
           (pair->low->failed || (pair->high && pair->high->failed) ||
            !pair->failure.empty()));
      pair->cancelled = true;
    }
  }
  c.async->changed.notify_all();
}
static void asyncFlushed(CaptureContext &c, bool success) {
  if (!c.async)
    return;
  std::lock_guard<std::mutex> l(c.async->mutex);
  if (success)
    for (auto &item : c.async->frames)
      item.second->hardwareDrained = true;
  else
    c.async->fatal = true;
  c.async->changed.notify_all();
}
static int asyncSubmit(CaptureContext &c,
                       const camera3_capture_request_t &request,
                       const dcg::Config &config, std::string error) {
  if(c.cppInstalled&&!c.cppBarrier.admissionAllowed())return -EBUSY;
  if (!c.async || !asyncManaged(request) ||
      !c.originalCallbacks.return_stream_buffers)
    return -EINVAL;
  if (request.input_buffer || request.num_physcam_settings)
    return -EINVAL;
  auto &session = *c.async;
  int rawCount = 0;
  // Hardware acceptance remains the donor's responsibility. The added slots
  // account only for configured virtual RAW retention; max_buffers still caps
  // every framework lease and no native buffer-limit check is bypassed.
  size_t phaseBudget = size_t(DCG_ASYNC_MAX_PAIRS) * 2 +
                       c.retainedRaw.allowance(request);
  for (uint32_t i = 0; i < request.num_output_buffers; ++i) {
    auto stream = request.output_buffers[i].stream;
    rawCount += stream->format == 32;
    phaseBudget = std::min(phaseBudget, size_t(stream->max_buffers));
  }
  bool enhance = config.enabled && rawCount == 1;
  auto pair = std::make_shared<AsyncPair>();
  pair->config = config;
  pair->external = request.frame_number;
  std::unique_lock<std::mutex> l(session.mutex);
  if (session.fatal)
    return -ENODEV;
  if (session.flushing || session.stopping)
    return -EBUSY;
  const uint64_t admissionGeneration = session.generation;
  const camera_metadata_t *inherited =
      request.settings ? request.settings : c.lastSettings;
  if (!inherited)
    return -EINVAL;
  std::unique_ptr<camera_metadata_t, void (*)(camera_metadata_t *)>
      savedSettings(md.copy(inherited), md.free);
  if (!savedSettings)
    return -ENOMEM;
  const bool manual = timingManual(savedSettings.get());
  enhance = enhance && manual;
  if (config.enabled && rawCount == 1 && !manual)
    error = "AE enabled; single-exposure bypass";
  int64_t t = md.value<int64_t>(savedSettings.get(), TAG_EXPOSURE, 0),highExposure=0;
  int firstIso=0;
  if (enhance && (config.isoHigh < isoMin || config.isoHigh > isoMax)) {
    error = "requested second ISO exceeds sensor range";
    enhance = false;
  }
  if(enhance){
    int64_t phasePeriod=0;if(!safetyPhasePeriod(c.timing,savedSettings.get(),phasePeriod,error))return -EINVAL;
    if(!dcg::limitManualInput(config,md.value<int32_t>(savedSettings.get(),TAG_ISO,0),t,isoMin,isoMax,exposureMin,exposureMax,phasePeriod,pair->safety,error))return -EINVAL;
    firstIso=pair->safety.appliedIso;t=pair->safety.appliedNs;highExposure=pair->safety.secondNs;
  }
  std::string timingError;
  if (!dcg::planTiming(c.timing, rawCount > 0, enhance, manual,
                       requestedOutputPeriod(savedSettings.get()),
                       t, highExposure, pair->timing, timingError))
    return -EINVAL;
  pair->maximumDurationNs = c.timing.maximumNs;
  pair->firstIso=firstIso;
  pair->enhance = enhance;
#if DCG_ASYNC_LEASE_CREDITS
  pair->creditStream = asyncCreditStream(request, enhance);
#endif
  pair->diagnostic = error;
  const size_t cost = enhance ? 2 : 1;
  if (phaseBudget < cost)
    return -ENOSPC;
  auto capacity = [&] {
    // Unexpected leases are outside the pair reservation ledger. Do not add
    // captures until both the queued batch and its synchronous return drain.
    if (!session.orphans.empty() || session.orphanReturnBusy)
      return false;
#if DCG_ASYNC_LEASE_CREDITS
    if (asyncCreditWindow(session, *pair)) {
      const size_t used = asyncReservedCredits(session);
      if (used > phaseBudget || session.pairs.size() > phaseBudget) {
        LOG("ERROR async credit invariant used=%zu budget=%zu pairs=%zu", used,
            phaseBudget, session.pairs.size());
        return false;
      }
      return cost == 2 && session.pairs.size() < phaseBudget &&
             used + 2 <= phaseBudget;
    }
#endif
    size_t used = 0;
    for (auto &queued : session.pairs)
      used += queued->enhance ? 2 : 1;
    return session.pairs.size() < size_t(DCG_ASYNC_MAX_PAIRS) &&
           used + cost <= phaseBudget;
  };
#ifdef DCG_ASYNC_HOST_CAPACITY_WAIT
  DCG_ASYNC_HOST_CAPACITY_WAIT(request.frame_number);
#endif
  if (!session.changed.wait_for(l, std::chrono::seconds(5), [&] {
        return session.flushing || session.stopping || session.fatal ||
               session.generation != admissionGeneration || capacity();
      }))
    return -EBUSY;
  if (session.flushing || session.stopping || session.fatal ||
      session.generation != admissionGeneration)
    return -EBUSY;
  if (c.sequence > std::numeric_limits<uint32_t>::max() - cost)
    return -EOVERFLOW;
  auto makePhase = [&](bool high) {
    auto phase = std::make_shared<AsyncPhase>();
    phase->frame = c.sequence++;
    phase->settings = md.copy(savedSettings.get());
    phase->metadata = md.copy(nullptr);
    if (!phase->settings || !phase->metadata)
      return std::shared_ptr<AsyncPhase>{};
    if (!putTimingSettings(phase->settings, pair->timing, high))
      return std::shared_ptr<AsyncPhase>{};
    if (enhance) {
      uint8_t ae = 0;
      int iso = high ? config.isoHigh : firstIso;
      int64_t exposure = high ? highExposure : t;
      if (!md.put(phase->settings, TAG_AE, &ae, 1) ||
          !md.put(phase->settings, TAG_ISO, &iso, 1) ||
          !md.put(phase->settings, TAG_EXPOSURE, &exposure, 1))
        return std::shared_ptr<AsyncPhase>{};
    }
    for (uint32_t i = 0; i < request.num_output_buffers; ++i)
      phase->expected.push_back({request.output_buffers[i], nullptr});
    return phase;
  };
  pair->low = makePhase(false);
  if (enhance)
    pair->high = makePhase(true);
  if (!pair->low || (enhance && !pair->high))
    return -ENOMEM;
  pair->generation = session.generation;
  session.frames[pair->low->frame] = pair->low;
  if (pair->high)
    session.frames[pair->high->frame] = pair->high;
  session.pairs.push_back(pair);
#if DCG_ASYNC_LEASE_CREDITS
  if (asyncCreditWindow(session, *pair)) {
    LOG("async credits admitted external=%u used=%zu budget=%zu pairs=%zu "
        "object_limit=%zu",
        pair->external, asyncReservedCredits(session), phaseBudget,
        session.pairs.size(), phaseBudget);
  }
#endif
  l.unlock();
  bool accepted = false;
  for (auto phase : {pair->low, pair->high})
    if (phase) {
      {
        std::lock_guard<std::mutex> guard(session.mutex);
        if (session.flushing || session.fatal || pair->cancelled) {
          phase->submitting = false;
          phase->rejected = true;
          pair->cancelled = true;
          session.changed.notify_all();
          continue;
        }
      }
      std::vector<buffer_handle_t> handles(request.num_output_buffers, nullptr);
      std::vector<camera3_stream_buffer_t> outputs;
      for (uint32_t i = 0; i < request.num_output_buffers; ++i) {
        auto b = request.output_buffers[i];
        b.buffer = &handles[i];
        b.acquire_fence = -1;
        b.release_fence = -1;
        outputs.push_back(b);
      }
      auto native = request;
      native.frame_number = phase->frame;
      native.settings = phase->settings;
      native.output_buffers = outputs.data();
      const uint64_t submitMs = dcg::boottimeMs();
      int ret = c.originalOps->process_capture_request(c.device, &native);
      LOG("async submit external=%u internal=%u phase=%s ret=%d begin_ms=%llu "
          "end_ms=%llu",
          pair->external, phase->frame, phase == pair->low ? "low" : "high",
          ret, (unsigned long long)submitMs,
          (unsigned long long)dcg::boottimeMs());
      {
        std::lock_guard<std::mutex> guard(session.mutex);
        phase->submitting = false;
        phase->accepted = ret == 0;
        phase->rejected = ret != 0;
        if (ret) {
          phase->failed = true;
          pair->failure =
              "HAL rejected internal request: " + std::to_string(ret);
        } else
          accepted = true;
        session.changed.notify_all();
      }
      if (ret) {
        if (phase == pair->low && pair->high) {
          std::lock_guard<std::mutex> guard(session.mutex);
          pair->high->submitting = false;
          pair->high->rejected = true;
        }
        break;
      }
    }
  l.lock();
  pair->submissionDone = true;
  if (!accepted && pair->low->buffers.empty() &&
      (!pair->high || pair->high->buffers.empty())) {
    session.frames.erase(pair->low->frame);
    if (pair->high)
      session.frames.erase(pair->high->frame);
    auto found = std::find(session.pairs.begin(), session.pairs.end(), pair);
    if (found != session.pairs.end())
      session.pairs.erase(found);
    session.changed.notify_all();
    return -EINVAL;
  }
  if (c.lastSettings)
    md.free(c.lastSettings);
  c.lastSettings = savedSettings.release();
  session.changed.notify_all();
  return 0;
}
