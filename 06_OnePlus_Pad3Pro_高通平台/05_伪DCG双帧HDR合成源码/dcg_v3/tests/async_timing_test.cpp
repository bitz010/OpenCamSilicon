// Reuse the synthetic transport only; this never opens a device or writes
// status.
#define main asyncTransportRegressionMain
#include "async_capture_test.cpp"
#undef main
static void emitTiming(const std::shared_ptr<CaptureContext> &c, uint32_t frame,
                       const camera_metadata_t *settings,
                       camera3_stream_t &stream, buffer_handle_t handle,
                       int64_t overrideDuration = -1) {
  auto metadata = md.copy(settings);
  camera_metadata_entry_t sourceRange{};
  if (md.find(settings, TAG_AE_FPS, &sourceRange) == 0 &&
      sourceRange.count == 2 && sourceRange.data.i32[1] > 0) {
    const int64_t ceilingPeriod = 1000000000LL / sourceRange.data.i32[1];
    int64_t actual = ceilingPeriod;
    md.put(metadata, TAG_DURATION, &actual, 1);
  }
  if (overrideDuration == 0)
    metadata->entries.erase(TAG_DURATION);
  else if (overrideDuration > 0)
    md.put(metadata, TAG_DURATION, &overrideDuration, 1);
  camera3_notify_msg_t shutter{};
  shutter.type = 2;
  shutter.message.shutter.frame_number = frame;
  shutter.message.shutter.timestamp = 1000000 + frame;
  notifyHook(c->callbacks, &shutter);
  camera3_stream_buffer_t buffer{&stream, &handle, 0, -1, -1};
  camera3_capture_result_t result{};
  result.frame_number = frame;
  result.result = metadata;
  result.partial_result = 2;
  result.num_output_buffers = 1;
  result.output_buffers = &buffer;
  resultHook(c->callbacks, &result);
  md.free(metadata);
}
static void emitPhase(const std::shared_ptr<CaptureContext> &c, uint32_t frame,
                      camera3_stream_t &stream, buffer_handle_t handle,
                      int64_t overrideDuration = -1) {
  camera_metadata_t *metadata;
  {
    std::lock_guard<std::mutex> lock(c->async->mutex);
    metadata = md.copy(c->async->frames.at(frame)->settings);
  }
  emitTiming(c, frame, metadata, stream, handle, overrideDuration);
  md.free(metadata);
}
static int fakeTimingConfigure(const camera3_device_t *,
                               camera3_stream_configuration_t *) {
  return 0;
}
int main() {
  camera3_device_ops_t ops{};
  ops.process_capture_request = fakeProcess;
  ops.flush = fakeFlush;
  ops.configure_streams = fakeTimingConfigure;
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
  c->timing = {true, true, true, 33333333, 1000000000, 15, 30};
  asyncStart(*c);
  camera3_stream_t stream{};
  stream.format = 32;
  stream.width = 2;
  stream.height = 2;
  stream.max_buffers = 4;
  buffer_handle_t nullHandle = nullptr;
  camera3_stream_buffer_t output{&stream, &nullHandle, 0, -1, -1};
  camera3_capture_request_t request{};
  request.num_output_buffers = 1;
  request.output_buffers = &output;
  camera3_stream_t preview = stream;
  preview.format = 35;
  camera3_stream_t *configuredStreams[] = {&stream, &preview};
  camera3_stream_configuration_t configuration{};
  configuration.num_streams = 2;
  configuration.streams = configuredStreams;
  frameMax = 1000000000;
  nativeTimings.replace({{32, 2, 2, 33333333}, {35, 2, 2, 40000000}}, true,
                        {{15, 15}, {30, 30}, {15, 30}});
  assert(configureHook(&dev, &configuration) == 0 && c->timing.known &&
         c->timing.nativeMinNs == 40000000);
  configuration.num_streams = 1;
  assert(configureHook(&dev, &configuration) == 0 &&
         c->timing.nativeMinNs == 33333333);
  native_handle_t handles[32]{};
  auto settings = md.copy(nullptr);
  uint8_t ae = 0;
  int64_t exposure = 1000000, period = 66666666;
  md.put(settings, TAG_AE, &ae, 1);
  md.put(settings, TAG_EXPOSURE, &exposure, 1);
  md.put(settings, TAG_DURATION, &period, 1);
  int32_t requestedFps[] = {15, 15};
  md.put(settings, TAG_AE_FPS, requestedFps, 2);
  request.settings = settings;
  dcg::Config config;config.isoLow=100;
  config.enabled = true;
  std::string error;
  auto finishPair = [&](uint32_t frame, int64_t low = -1, int64_t high = -1) {
    emitPhase(c, frame, stream, &handles[frame % 32], low);
    emitPhase(c, frame + 1, stream, &handles[(frame + 1) % 32], high);
    settle(*c);
  };
  request.frame_number = 1;
  assert(asyncSubmit(*c, request, config, error) == 0);
  assert(md.value<int64_t>(settingsPointers[0], TAG_DURATION, 0) == 33333333);
  assert(md.value<int64_t>(settingsPointers[1], TAG_DURATION, 0) == 33333333);
  finishPair(0);
  assert(!seen.back().error && seen.back().duration == 66666666);
  assert(seen.back().fpsMin == 15 && seen.back().fpsMax == 15);
  period = 100000000;
  md.put(settings, TAG_DURATION, &period, 1);
  request.frame_number = 2;
  assert(asyncSubmit(*c, request, config, error) == 0);
  assert(md.value<int64_t>(settingsPointers[2], TAG_DURATION, 0) == 50000000);
  assert(md.value<int64_t>(settingsPointers[3], TAG_DURATION, 0) == 50000000);
  period = 200000000;
  md.put(settings, TAG_DURATION, &period, 1);
  finishPair(2);
  assert(seen.back().duration == 100000000);
  request.settings = nullptr;
  request.frame_number = 3;
  assert(asyncSubmit(*c, request, config, error) == 0);
  assert(md.value<int64_t>(settingsPointers[4], TAG_DURATION, 0) == 50000000);
  assert(md.value<int64_t>(c->lastSettings, TAG_DURATION, 0) == 100000000);
  finishPair(4);
  assert(seen.back().duration == 100000000);
  // AE stays enabled and receives the donor's supported fixed 15 fps range.
  ae = 1;
  md.put(settings, TAG_AE, &ae, 1);
  request.settings = settings;
  request.frame_number = 4;
  assert(asyncSubmit(*c, request, config, error) == 0);
  assert(submitted.back() == 6 &&
         md.value<uint8_t>(settingsPointers[6], TAG_AE, 0) == 1);
  camera_metadata_entry_t fps{};
  assert(md.find(settingsPointers[6], TAG_AE_FPS, &fps) == 0 &&
         fps.count == 2 && fps.data.i32[0] == 15 && fps.data.i32[1] == 15);
  emitPhase(c, 6, stream, &handles[6]);
  settle(*c);
  assert(!seen.back().error && seen.back().duration == 66666666 &&
         c->fusedFrames == 3);
  assert(c->outputTimestamps.size() == 3);
  config.enabled = false;
  ae = 0;
  period = 100000000;
  md.put(settings, TAG_AE, &ae, 1);
  md.put(settings, TAG_DURATION, &period, 1);
  request.frame_number = 5;
  assert(asyncSubmit(*c, request, config, error) == 0);
  assert(md.value<int64_t>(settingsPointers[7], TAG_DURATION, 0) == 100000000);
  emitPhase(c, 7, stream, &handles[7]);
  settle(*c);
  assert(!seen.back().error && seen.back().duration == 100000000);
  config.enabled = true;
  c->timing.known = false;
  request.frame_number = 6;
  assert(asyncSubmit(*c, request, config, error) == -EINVAL);
  assert(c->sequence == 8 &&
         md.value<int64_t>(c->lastSettings, TAG_DURATION, 0) == 100000000);
  c->timing.known = true;
  request.frame_number = 7;
  assert(asyncSubmit(*c, request, config, error) == 0);
  finishPair(8, 0);
  assert(seen.back().error && c->fusedFrames == 3);
  request.frame_number = 8;
  assert(asyncSubmit(*c, request, config, error) == 0);
  finishPair(10, std::numeric_limits<int64_t>::max(), 1);
  assert(seen.back().error);
  request.frame_number = 9;
  assert(asyncSubmit(*c, request, config, error) == 0);
  finishPair(12, 600000000, 600000000);
  assert(seen.back().error);
  request.frame_number = 10;
  assert(asyncSubmit(*c, request, config, error) == 0);
  finishPair(14, 33333333, 33333333);
  assert(seen.back().error);
  // Explicit handles exercise the existing serial fallback with identical
  // timing.
  buffer_handle_t explicitHandle = &handles[20];
  camera3_stream_buffer_t explicitOutput{&stream, &explicitHandle, 0, -1, -1};
  request.output_buffers = &explicitOutput;
  hostConfig = config;
  duringSubmit = [&](camera3_capture_request_t *native) {
    emitTiming(c, native->frame_number, native->settings, stream,
               *native->output_buffers[0].buffer);
  };
  request.frame_number = 11;
  assert(processHook(&dev, &request) == 0);
  settle(*c);
  assert(!seen.back().error && seen.back().duration == 100000000 &&
         c->fusedFrames == 4);
  assert(md.value<int64_t>(c->lastSettings, TAG_DURATION, 0) == 100000000);
  assert(submittedDurations[16] == 50000000 &&
         submittedDurations[17] == 50000000);
  hostConfig.enabled = false;
  ae = 1;
  period = 200000000;
  md.put(settings, TAG_AE, &ae, 1);
  md.put(settings, TAG_DURATION, &period, 1);
  request.frame_number = 12;
  assert(processHook(&dev, &request) == 0);
  assert(!seen.back().error && seen.back().duration == 66666666);
  duringSubmit = {};
  // Unsafe long exposure is limited before the two-phase timing plan. Odd
  // external periods still use the same contract through callbacks.
  request.output_buffers = &output;
  request.frame_number = 13;
  ae = 0;
  period = 66666666;
  exposure = 20000000;
  md.put(settings, TAG_AE, &ae, 1);
  md.put(settings, TAG_DURATION, &period, 1);
  md.put(settings, TAG_EXPOSURE, &exposure, 1);
  uint32_t first = c->sequence;
  assert(asyncSubmit(*c, request, config, error) == 0);
  assert(submittedDurations[submittedDurations.size() - 2] == 33333333 &&
         submittedDurations.back() == 33333333);
  assert(md.value<int64_t>(settingsPointers[first],TAG_EXPOSURE,0)<=8308333);
  assert(md.value<int64_t>(settingsPointers[first+1],TAG_EXPOSURE,0)<=33233333);
  assert(md.value<int64_t>(c->lastSettings,TAG_EXPOSURE,0)==20000000);
  finishPair(first);
  assert(!seen.back().error && seen.back().duration == 66666666);
  period = 100000001;
  exposure = 1000000;
  md.put(settings, TAG_DURATION, &period, 1);
  md.put(settings, TAG_EXPOSURE, &exposure, 1);
  request.frame_number = 14;
  first = c->sequence;
  assert(asyncSubmit(*c, request, config, error) == 0);
  assert(submittedDurations[submittedDurations.size() - 2] == 50000001 &&
         submittedDurations.back() == 50000001);
  finishPair(first);
  assert(!seen.back().error && seen.back().duration == 100000000);
  ae = 1;
  md.put(settings, TAG_AE, &ae, 1);
  request.frame_number = 15;
  first = c->sequence;
  assert(asyncSubmit(*c, request, config, error) == 0);
  emitPhase(c, first, stream, &handles[first % 32], 33333333);
  settle(*c);
  assert(seen.back().error);
  assert(c->outputTimestamps.size() == 6);
  assert(configureHook(&dev, &configuration) == 0 &&
         c->outputTimestamps.empty());
  // Camera2 owns ISO1; ISO2 may be lower, and fractional T2 rounds safely.
  config.enabled=true;config.isoLow=0;config.isoHigh=100;config.ratio=.333333;
  ae=0;int clientIso=500;exposure=1000002;period=66666666;
  md.put(settings,TAG_AE,&ae,1);md.put(settings,TAG_ISO,&clientIso,1);
  md.put(settings,TAG_EXPOSURE,&exposure,1);md.put(settings,TAG_DURATION,&period,1);
  request.frame_number=16;first=c->sequence;
  assert(asyncSubmit(*c,request,config,error)==0);
  assert(md.value<int32_t>(settingsPointers[first],TAG_ISO,0)==500);
  assert(md.value<int32_t>(settingsPointers[first+1],TAG_ISO,0)==100);
  assert(md.value<int64_t>(settingsPointers[first+1],TAG_EXPOSURE,0)==333334);
  finishPair(first);assert(!seen.back().error);
  c->timing.nativeMinNs=16666667;c->timing.sourceFpsMax=60;
  period=33333333;md.put(settings,TAG_DURATION,&period,1);
  request.frame_number=17;first=c->sequence;
  assert(asyncSubmit(*c,request,config,error)==0);
  camera_metadata_entry_t source60{};assert(md.find(settingsPointers[first],TAG_AE_FPS,&source60)==0&&source60.data.i32[1]==60);
  finishPair(first);assert(!seen.back().error&&seen.back().fpsMax==30);
  asyncStop(*c);
  contexts.clear();
  md.free(settings);
  puts("async timing integration passed: 15fps contract, 100ms split, saved "
       "external inheritance, AE/off bypass, actual duration "
       "missing/overflow/limit, synchronous parity");
}
