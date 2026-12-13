// Host-only synthetic transport. No camera, metadata library, or status writes.
#include "../native/abi.h"
#include <atomic>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
struct camera_metadata {
  std::map<uint32_t, std::vector<uint8_t>> entries;
};
enum {
  TAG_AE = 1,
  TAG_EXPOSURE,
  TAG_DURATION,
  TAG_ISO,
  TAG_TIMESTAMP,
  TAG_DYNAMIC_BLACK,
  TAG_DYNAMIC_WHITE,
  TAG_CONTROL_MODE,
  TAG_AE_FPS,
  TAG_MIN_DURATIONS,
  TAG_FPS_AVAILABLE
};
struct FakeMetadata {
  camera_metadata_t *copy(const camera_metadata_t *p) {
    return p ? new camera_metadata(*p) : new camera_metadata;
  }
  static void free(camera_metadata_t *p) { delete p; }
  int find(const camera_metadata_t *p, uint32_t tag,
           camera_metadata_entry_t *e) {
    if (!p)
      return -1;
    auto i = p->entries.find(tag);
    if (i == p->entries.end())
      return -1;
    e->data.ptr = (void *)i->second.data();
    size_t element = sizeof(int32_t);
    e->type = 1;
    if (tag == TAG_MIN_DURATIONS || tag == TAG_EXPOSURE ||
        tag == TAG_DURATION || tag == TAG_TIMESTAMP) {
      element = sizeof(int64_t);
      e->type = 3;
    } else if (tag == TAG_AE || tag == TAG_CONTROL_MODE) {
      element = sizeof(uint8_t);
      e->type = 0;
    } else if (tag == TAG_DYNAMIC_BLACK) {
      element = sizeof(float);
      e->type = 2;
    }
    e->count = i->second.size() / element;
    return 0;
  }
  template <class T>
  bool put(camera_metadata_t *p, uint32_t tag, const T *data, size_t n) {
    if (!p)
      return false;
    auto b = (const uint8_t *)data;
    p->entries[tag] = {b, b + sizeof(T) * n};
    return true;
  }
  template <class T>
  T value(const camera_metadata_t *p, uint32_t tag, T fallback) {
    camera_metadata_entry_t e{};
    return find(p, tag, &e) == 0 ? *reinterpret_cast<T *>(e.data.ptr)
                                 : fallback;
  }
  bool merge(camera_metadata_t *p, const camera_metadata_t *from) {
    for (auto &e : from->entries)
      p->entries[e.first] = e.second;
    return true;
  }
} md;
#ifndef LOG
#define LOG(...) ((void)0)
#endif
#define DCG_ASYNC_HOST_TEST 1
static std::mutex statusMutex;
static std::vector<std::pair<std::string, std::string>> hostStatuses;
static void hostState(const std::string &state, const std::string &error) {
  std::lock_guard<std::mutex> l(statusMutex);
  hostStatuses.push_back({state, error});
}
static std::pair<std::string, std::string> lastHostState() {
  std::lock_guard<std::mutex> l(statusMutex);
  assert(!hostStatuses.empty());
  return hostStatuses.back();
}
#define DCG_ASYNC_HOST_STATE(state, error) hostState(state, error)
static float nativeBlack[4] = {}, nativeWhite = 4095;
static int partialCount = 2;
static int64_t exposureMin = 1, exposureMax = 100000000, frameMax = 100000000;
static int isoMin = 100, isoMax = 1600;
#include <poll.h>
#include <sys/eventfd.h>
#include <sys/mman.h>
#include <unistd.h>
class RawBuffer {
  buffer_handle_t handle=nullptr;
public:
  bool open(const camera3_stream_buffer_t &, buffer_handle_t value, bool,
            std::string &) {handle=value;return true;}
  void read(std::vector<uint16_t> &p) {
#ifdef DCG_ASYNC_HOST_RAW_READ
    DCG_ASYNC_HOST_RAW_READ(handle,p);
#else
    p = {100, 200, 300, 400};
#endif
  }
  void write(const std::vector<uint16_t> &p) {
#ifdef DCG_ASYNC_HOST_RAW_WRITE
    DCG_ASYNC_HOST_RAW_WRITE(handle,p);
#endif
  }
  bool finish(std::string &) { return true; }
};
#include "../native/runtime.h"
#include "../native/timing.h"
static dcg::Config hostConfig;
#define DCG_ASYNC_HOST_CONFIG() hostConfig
static dcg::TimingCatalog nativeTimings;
#include "../native/capture.inc"
namespace dcg {
bool fuseGpu(const uint16_t *low, const uint16_t *high, uint16_t *out, uint32_t w,
             uint32_t h, float[4], float, Exposure, Exposure, double *ms,
             std::string *, const float *, float) {
#ifdef DCG_ASYNC_HOST_BEFORE_GPU
  DCG_ASYNC_HOST_BEFORE_GPU(low,high,out,w,h);
#endif
#ifdef DCG_ASYNC_HOST_GPU_PIXEL
  for(size_t i=0;i<size_t(w)*h;++i)out[i]=DCG_ASYNC_HOST_GPU_PIXEL(low[i],high[i]);
#else
  std::copy(low, low + w * h, out);
#endif
  *ms = 1;
  return true;
}
} // namespace dcg
struct Seen {
  uint32_t frame;
  bool error;
  buffer_handle_t handle;
  int64_t duration;
  int32_t fpsMin = 0, fpsMax = 0;
};
static std::mutex observedMutex;
static std::vector<Seen> seen;
static std::vector<uint32_t> shutters;
static std::vector<buffer_handle_t> leases;
static std::vector<uint32_t> submitted;
static std::atomic<int> reject{-1};
static std::atomic<int> returns{0};
static std::atomic<int> flushCode{0}, closeCode{0}, closeCalls{0};
static std::function<void(camera3_capture_request_t *)> duringSubmit;
static std::function<void()> duringFlush;
static std::vector<const camera_metadata_t *> settingsPointers;
static std::vector<int64_t> submittedDurations;
static int fakeProcess(const camera3_device_t *,
                       camera3_capture_request_t *request) {
  submitted.push_back(request->frame_number);
  settingsPointers.push_back(request->settings);
  submittedDurations.push_back(
      md.value<int64_t>(request->settings, TAG_DURATION, 0));
  if (duringSubmit)
    duringSubmit(request);
  return reject == int(request->frame_number) ? -EINVAL : 0;
}
static int fakeFlush(const camera3_device_t *) {
  if (duringFlush)
    duringFlush();
  return flushCode;
}
static int fakeClose(hw_device_t *) {
  ++closeCalls;
  return closeCode;
}
static void frameworkResult(const camera3_callback_ops_t *,
                            const camera3_capture_result_t *result) {
  std::lock_guard<std::mutex> l(observedMutex);
  assert(result->num_output_buffers == 1);
  auto &b = result->output_buffers[0];
  camera_metadata_entry_t fps{};
  const bool hasFps =
      md.find(result->result, TAG_AE_FPS, &fps) == 0 && fps.count == 2;
  seen.push_back({result->frame_number, b.status != 0,
                  b.buffer ? *b.buffer : nullptr,
                  md.value<int64_t>(result->result, TAG_DURATION, 0),
                  hasFps ? fps.data.i32[0] : 0, hasFps ? fps.data.i32[1] : 0});
  if (b.release_fence >= 0)
    close(b.release_fence);
}
static void frameworkNotify(const camera3_callback_ops_t *,
                            const camera3_notify_msg_t *n) {
  std::lock_guard<std::mutex> l(observedMutex);
  if (n->type == 2)
    shutters.push_back(n->message.shutter.frame_number);
}
static void frameworkReturn(const camera3_callback_ops_t *, uint32_t n,
                            const camera3_stream_buffer_t *const *b) {
  std::lock_guard<std::mutex> l(observedMutex);
  for (uint32_t i = 0; i < n; ++i) {
    assert(b[i]->buffer && *b[i]->buffer);
    leases.push_back(*b[i]->buffer);
    if (b[i]->release_fence >= 0)
      close(b[i]->release_fence);
  }
  returns += n;
}
static void complete(const std::shared_ptr<CaptureContext> &c, uint32_t frame,
                     camera3_stream_t &stream, buffer_handle_t handle,
                     bool final = true) {
  camera3_notify_msg_t shutter{};
  shutter.type = 2;
  shutter.message.shutter.frame_number = frame;
  shutter.message.shutter.timestamp = 1000000 + frame;
  notifyHook(c->callbacks, &shutter);
  auto m = md.copy(nullptr);
  int iso = (frame % 2) ? 1600 : 100;
  int64_t ns = (frame % 2) ? 4000000 : 1000000;
  md.put(m, TAG_ISO, &iso, 1);
  md.put(m, TAG_EXPOSURE, &ns, 1);
  int64_t duration = 33333333;
  {
    std::lock_guard<std::mutex> lock(c->async->mutex);
    auto phase = c->async->frames.find(frame);
    if (phase != c->async->frames.end())
      duration =
          md.value<int64_t>(phase->second->settings, TAG_DURATION, duration);
  }
  md.put(m, TAG_DURATION, &duration, 1);
  camera3_stream_buffer_t b{&stream, &handle, 0, -1, -1};
  camera3_capture_result_t r{};
  r.frame_number = frame;
  r.result = m;
  r.partial_result = final ? 2 : 1;
  r.output_buffers = &b;
  r.num_output_buffers = 1;
  resultHook(c->callbacks, &r);
  md.free(m);
}
static void settle(CaptureContext &c) { asyncDrain(c); }
static void waitCount(size_t n) {
  for (int i = 0; i < 2000; ++i) {
    {
      std::lock_guard<std::mutex> l(observedMutex);
      if (seen.size() >= n)
        return;
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
  assert(false && "completion deadline");
}
int main() {
  CaptureContext cadence;
  assert(captureOutputFps(cadence, 1000000000) == 0);
  double measured = 0;
  for (uint64_t i = 1; i < 60; ++i)
    measured = captureOutputFps(cadence, 1000000000 + i * 66666667);
  assert(cadence.outputTimestamps.size() == 30 &&
         std::abs(measured - 15) < 0.000001);
  assert(captureOutputFps(cadence, cadence.outputTimestamps.back()) == 0 &&
         cadence.outputTimestamps.size() == 1);
  assert(captureOutputFps(cadence, 0) == 0 && cadence.outputTimestamps.empty());
  auto characteristics = md.copy(nullptr);
  int64_t minimums[] = {32, 1920, 1080, 33333333, 35, 1920, 1080, 40000000};
  int32_t fps[] = {15, 15, 15, 30, 30, 30};
  md.put(characteristics, TAG_MIN_DURATIONS, minimums, 8);
  md.put(characteristics, TAG_FPS_AVAILABLE, fps, 6);
  auto physical = md.copy(characteristics);
  std::string metadataError;
  assert(patchVirtualTiming(false, characteristics, physical, TAG_MIN_DURATIONS,
                            TAG_FPS_AVAILABLE, nativeTimings, metadataError));
  assert(physical->entries == characteristics->entries);
  auto virtualCharacteristics = md.copy(characteristics);
  assert(patchVirtualTiming(true, characteristics, virtualCharacteristics,
                            TAG_MIN_DURATIONS, TAG_FPS_AVAILABLE, nativeTimings,
                            metadataError));
  camera_metadata_entry_t timingEntry{};
  assert(md.find(virtualCharacteristics, TAG_MIN_DURATIONS, &timingEntry) == 0);
  assert(timingEntry.data.i64[3] == 66666666 &&
         timingEntry.data.i64[7] == 40000000);
  assert(md.find(characteristics, TAG_MIN_DURATIONS, &timingEntry) == 0 &&
         timingEntry.data.i64[3] == 33333333);
  assert(md.find(virtualCharacteristics, TAG_FPS_AVAILABLE, &timingEntry) ==
             0 &&
         timingEntry.count == 2 && timingEntry.data.i32[0] == 15 &&
         timingEntry.data.i32[1] == 15);
  md.free(characteristics);
  md.free(physical);
  md.free(virtualCharacteristics);
  camera3_device_ops_t ops{};
  ops.process_capture_request = fakeProcess;
  ops.flush = fakeFlush;
  camera3_device_t dev{};
  dev.ops = &ops;
  camera3_callback_ops_t callbacks{};
  auto c = std::make_shared<CaptureContext>();
  c->device = &dev;
  c->originalOps = &ops;
  c->callbacks = &callbacks;
  c->originalCallbacks.process_capture_result = frameworkResult;
  c->originalCallbacks.notify = frameworkNotify;
  c->originalCallbacks.return_stream_buffers = frameworkReturn;
  contexts[&dev] = c;
  c->timing.known = true;
  c->timing.nativeMinNs = 33333333;
  c->timing.maximumNs = frameMax;
  c->timing.hasRaw = true;
  c->timing.fixed15 = true;
  c->timing.sourceFpsMin = 15;
  c->timing.sourceFpsMax = 30;
  asyncStart(*c);
  camera3_stream_t stream{};
  stream.format = 32;
  stream.width = 2;
  stream.height = 2;
  stream.max_buffers = 4;
  buffer_handle_t nullHandle = nullptr;
  camera3_stream_buffer_t b{&stream, &nullHandle, 0, -1, -1};
  camera3_capture_request_t request{};
  request.num_output_buffers = 1;
  request.output_buffers = &b;
  auto settings = md.copy(nullptr);
  int64_t ns = 1000000;
  md.put(settings, TAG_EXPOSURE, &ns, 1);
  uint8_t aeOff = 0;
  md.put(settings, TAG_AE, &aeOff, 1);
  request.settings = settings;
  dcg::Config config;
  config.enabled = true;
  config.ratio = 4;
  config.isoLow = 100;
  config.isoHigh = 1600;
  std::string error;
  request.frame_number = 50;
  assert(asyncSubmit(*c, request, config, error) == 0);
  request.frame_number = 90;
  request.settings = nullptr;
  assert(asyncSubmit(*c, request, config, error) == 0);
  assert((submitted == std::vector<uint32_t>{0, 1, 2, 3}));
  assert(md.value<int64_t>(settingsPointers[0], TAG_DURATION, 0) == 33333333);
  assert(md.value<int64_t>(settingsPointers[1], TAG_DURATION, 0) == 33333333);
  assert(settingsPointers[0] != settingsPointers[1] &&
         settingsPointers[0] != settingsPointers[2]);
  assert(md.value<int64_t>(settingsPointers[0], TAG_EXPOSURE, 0) == 1000000);
  assert(md.value<int64_t>(settingsPointers[1], TAG_EXPOSURE, 0) == 4000000);
  native_handle_t handles[8]{};
  // Cross-pair interleaving; second pair cannot overtake first externally.
  complete(c, 2, stream, &handles[2]);
  complete(c, 3, stream, &handles[3]);
  complete(c, 1, stream, &handles[1]);
  std::this_thread::sleep_for(std::chrono::milliseconds(20));
  {
    std::lock_guard<std::mutex> l(observedMutex);
    assert(seen.empty());
  }
  complete(c, 0, stream, &handles[0]);
  waitCount(2);
  settle(*c);
  assert(returns == 2);
  {
    std::lock_guard<std::mutex> l(observedMutex);
    assert(seen[0].frame == 50 && seen[1].frame == 90);
    assert(!seen[0].error && !seen[1].error);
    assert(seen[0].duration == 66666666 && seen[1].duration == 66666666);
    assert(seen[0].handle == &handles[1] && seen[1].handle == &handles[3]);
    assert((shutters == std::vector<uint32_t>{50, 90}));
  }
  // One terminal cancellation and one return per internal low lease.
  request.frame_number = 100;
  assert(asyncSubmit(*c, request, config, error) == 0);
  complete(c, 4, stream, &handles[4]);
  complete(c, 5, stream, &handles[5], false);
  duringFlush = [&] {
    camera3_notify_msg_t cancelled{};
    cancelled.type = 1;
    cancelled.message.error.frame_number = 5;
    cancelled.message.error.error_code = 2;
    notifyHook(&callbacks, &cancelled);
  };
  assert(flushHook(&dev) == 0);
  duringFlush = {};
  waitCount(3);
  assert(returns == 3);
  assert(seen[2].error);
  assert(lastHostState().first == "idle" && lastHostState().second.empty());
  assert(c->async->frames.empty() && c->async->pairs.empty());
  // The second native submit may fail after ownership of the first was
  // accepted.
  reject = 7;
  request.frame_number = 110;
  assert(asyncSubmit(*c, request, config, error) == 0);
  complete(c, 6, stream, &handles[6]);
  waitCount(4);
  settle(*c);
  assert(returns == 4 && seen[3].error);
  assert(lastHostState().first == "error");
  assert(c->async->frames.empty());
  // Callbacks can occur inside native process before its return value is known.
  reject = -1;
  duringSubmit = [&](camera3_capture_request_t *submittedRequest) {
    complete(c, submittedRequest->frame_number, stream,
             &handles[submittedRequest->frame_number % 8]);
  };
  request.frame_number = 120;
  assert(asyncSubmit(*c, request, config, error) == 0);
  duringSubmit = {};
  waitCount(5);
  settle(*c);
  assert(seen[4].frame == 120 && !seen[4].error && returns == 5);
  // A duplicate result owns only its duplicate fence, never a second lease.
  auto duplicateFence = eventfd(1, EFD_CLOEXEC);
  buffer_handle_t duplicateHandle = &handles[1];
  camera3_stream_buffer_t duplicateBuffer{&stream, &duplicateHandle, 0, -1,
                                          duplicateFence};
  camera3_capture_result_t duplicate{};
  duplicate.frame_number = 9;
  duplicate.num_output_buffers = 1;
  duplicate.output_buffers = &duplicateBuffer;
  resultHook(&callbacks, &duplicate);
  assert(fcntl(duplicateFence, F_GETFD) == -1 && errno == EBADF);
  assert(returns == 5);
  // Disabled RAW remains a normalized one-phase request; non-RAW shares
  // ordering.
  config.enabled = false;
  request.frame_number = 130;
  assert(asyncSubmit(*c, request, config, error) == 0);
  assert(submitted.back() == 10);
  complete(c, 10, stream, &handles[2]);
  waitCount(6);
  settle(*c);
  assert(!seen[5].error);
  stream.format = 35;
  request.frame_number = 140;
  assert(asyncSubmit(*c, request, config, error) == 0);
  assert(submitted.back() == 11);
  complete(c, 11, stream, &handles[3]);
  waitCount(7);
  settle(*c);
  assert(!seen[6].error);
  // max_buffers limits native phases; cancellation wakes a blocked admission.
  stream.format = 32;
  stream.max_buffers = 2;
  config.enabled = true;
  request.frame_number = 150;
  assert(asyncSubmit(*c, request, config, error) == 0);
  std::atomic<int> admission{999};
  std::thread blocked([&] {
    auto next = request;
    next.frame_number = 160;
    admission = asyncSubmit(*c, next, config, error);
  });
  std::this_thread::sleep_for(std::chrono::milliseconds(25));
  assert(admission == 999);
  asyncCancel(*c);
  blocked.join();
  assert(admission == -EBUSY);
  assert(flushHook(&dev) == 0);
  waitCount(8);
  settle(*c);
  assert(seen[7].error);
  // First-submit rejection transfers no ownership and emits no external
  // terminal.
  reject = c->sequence;
  request.frame_number = 170;
  request.settings = settings;
  int64_t refusedNs = 2000000;
  md.put(settings, TAG_EXPOSURE, &refusedNs, 1);
  assert(asyncSubmit(*c, request, config, error) == -EINVAL);
  settle(*c);
  assert(seen.size() == 8);
  assert(md.value<int64_t>(c->lastSettings, TAG_EXPOSURE, 0) == 1000000);
  request.settings = nullptr;
  reject = -1;
  // A missing final result triggers recovery without blocking native callbacks.
  request.frame_number = 175;
  assert(asyncSubmit(*c, request, config, error) == 0);
  {
    std::lock_guard<std::mutex> l(c->async->mutex);
    c->async->pairs.front()->admitted -= std::chrono::seconds(6);
  }
  waitCount(9);
  settle(*c);
  assert(seen[8].error);
  assert(lastHostState().first == "error");
  // Serial fallback must not hold the native submission gate while waiting for
  // an earlier managed request whose final metadata never arrives.
  config.enabled = false;
  request.frame_number = 176;
  assert(asyncSubmit(*c, request, config, error) == 0);
  buffer_handle_t explicitHandle = &handles[0];
  camera3_stream_buffer_t explicitBuffer{&stream, &explicitHandle, 0, -1, -1};
  auto fallback = request;
  fallback.frame_number = 177;
  fallback.output_buffers = &explicitBuffer;
  std::atomic<bool> fallbackEntered{false}, fallbackDone{false};
  std::atomic<int> fallbackResult{999};
  std::thread switching([&] {
    fallbackEntered = true;
    fallbackResult = processHook(&dev, &fallback);
    fallbackDone = true;
  });
  while (!fallbackEntered)
    std::this_thread::yield();
  std::this_thread::sleep_for(std::chrono::milliseconds(25));
  assert(!fallbackDone);
  {
    std::lock_guard<std::mutex> l(c->async->mutex);
    assert(c->async->pairs.size() == 1);
    c->async->pairs.front()->admitted -= std::chrono::seconds(6);
  }
  for (int i = 0; i < 2000 && !fallbackDone; ++i)
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  assert(fallbackDone && "serial drain blocked the completion recovery gate");
  switching.join();
  assert(fallbackResult == -EBUSY);
  waitCount(10);
  settle(*c);
  assert(seen[9].frame == 176 && seen[9].error);
  // An external flush must also pass the gate while fallback is waiting.
  request.frame_number = 178;
  assert(asyncSubmit(*c, request, config, error) == 0);
  fallback.frame_number = 179;
  fallbackDone = false;
  fallbackEntered = false;
  fallbackResult = 999;
  std::thread switchingForFlush([&] {
    fallbackEntered = true;
    fallbackResult = processHook(&dev, &fallback);
    fallbackDone = true;
  });
  while (!fallbackEntered)
    std::this_thread::yield();
  std::this_thread::sleep_for(std::chrono::milliseconds(25));
  std::atomic<bool> flushDone{false};
  std::atomic<int> concurrentFlushResult{999};
  std::thread externalFlush([&] {
    concurrentFlushResult = flushHook(&dev);
    flushDone = true;
  });
  for (int i = 0; i < 2000 && (!fallbackDone || !flushDone); ++i)
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  assert(fallbackDone && flushDone &&
         "external flush blocked behind serial drain");
  switchingForFlush.join();
  externalFlush.join();
  assert(concurrentFlushResult == 0 && fallbackResult == -EBUSY);
  waitCount(11);
  settle(*c);
  assert(seen[10].frame == 178 && seen[10].error);
  config.enabled = true;
  // Failed flush retains maps and refuses capture until confirmed native close.
  request.frame_number = 180;
  assert(asyncSubmit(*c, request, config, error) == 0);
  uint32_t pending = c->sequence - 2;
  fallback.frame_number = 181;
  fallbackDone = false;
  fallbackEntered = false;
  fallbackResult = 999;
  std::thread switchingForFailedFlush([&] {
    fallbackEntered = true;
    fallbackResult = processHook(&dev, &fallback);
    fallbackDone = true;
  });
  while (!fallbackEntered)
    std::this_thread::yield();
  std::this_thread::sleep_for(std::chrono::milliseconds(25));
  flushCode = -EIO;
  assert(flushHook(&dev) == -EIO);
  for (int i = 0; i < 2000 && !fallbackDone; ++i)
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  assert(fallbackDone && "unaccepted fallback must reject after failed flush");
  switchingForFailedFlush.join();
  assert(fallbackResult == -ENODEV);
  assert(c->terminalFailure && !c->async->frames.empty());
  assert(asyncSubmit(*c, request, config, error) == -ENODEV);
  assert(closeHook(&dev.common) == -EIO);
  assert(contexts.count(&dev) == 1);
  complete(c, pending, stream, &handles[4]);
  complete(c, pending + 1, stream, &handles[5]);
  waitCount(12);
  settle(*c);
  assert(seen[11].error);
  flushCode = 0;
  c->originalClose = fakeClose;
  closeCode = -EIO;
  assert(closeHook(&dev.common) == -EIO);
  assert(contexts.count(&dev) == 1 && c->async->worker.joinable());
  closeCode = 0;
  assert(closeHook(&dev.common) == 0);
  assert(contexts.empty() && !c->async->worker.joinable());
  assert(closeCalls == 2);
  md.free(settings);
  puts("async synthetic tests passed: interleaving, two pairs, "
       "callback-before-return, 2:1 mapping, null settings ownership, "
       "lease/fence balance, cancellation, backpressure, rejection, deadline "
       "recovery, serial transition/flush recovery, normal-stop status, failed "
       "flush/close retention, ordered terminal delivery");
  return 0;
}
