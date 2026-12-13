// Regression for the vendor result-converter boundary, not a substitute for
// framework managed-request completion/accounting validation.
#define main asyncTransportRegressionMain
#include "async_capture_test.cpp"
#undef main
static std::set<std::pair<camera3_stream_t *, buffer_handle_t>> nativeLeases;
static int invalidPointers = 0, noBufferOutputs = 0, unknownOutputs = 0,
           ownedOutputs = 0, requestErrors = 0, shutterCount = 0;
static std::map<uint32_t, int> remaining = {
    {100, 2}, {101, 2}, {102, 2}, {103, 2}};
static void strictVendorResult(const camera3_callback_ops_t *,
                               const camera3_capture_result_t *result) {
  for (uint32_t i = 0; i < result->num_output_buffers; ++i) {
    const auto &output = result->output_buffers[i];
    assert(remaining.at(result->frame_number) > 0);
    --remaining.at(result->frame_number);
    // Confirmed donor branch: descriptor.buffer==nullptr emits bufferId=0
    // without calling popBufferId. A storage pointer containing NULL does not
    // take that branch and must not be used as the no-buffer encoding.
    if (!output.buffer) {
      assert(output.status == 1 && output.acquire_fence == -1 &&
             output.release_fence == -1);
      ++noBufferOutputs;
      continue;
    }
    auto handle = *output.buffer;
    if (!handle) {
      ++invalidPointers;
      continue;
    }
    if (nativeLeases.erase({output.stream, handle}) != 1) {
      ++unknownOutputs;
      continue;
    }
    ++ownedOutputs;
    if (output.release_fence >= 0)
      close(output.release_fence);
  }
}
static void strictVendorNotify(const camera3_callback_ops_t *,
                               const camera3_notify_msg_t *notify) {
  if (notify->type == 2)
    ++shutterCount;
  else if (notify->message.error.error_code == 2)
    ++requestErrors;
}
static void strictVendorReturn(const camera3_callback_ops_t *, uint32_t count,
                               const camera3_stream_buffer_t *const *buffers) {
  for (uint32_t i = 0; i < count; ++i) {
    auto b = buffers[i];
    assert(b && b->buffer && *b->buffer);
    assert(nativeLeases.erase({b->stream, *b->buffer}) == 1);
    if (b->release_fence >= 0)
      close(b->release_fence);
  }
}
int main() {
  camera3_device_ops_t ops{};
  ops.process_capture_request = fakeProcess;
  ops.flush = fakeFlush;
  camera3_device_t device{};
  device.ops = &ops;
  camera3_callback_ops_t callbacks{};
  auto context = std::make_shared<CaptureContext>();
  context->device = &device;
  context->originalOps = &ops;
  context->callbacks = &callbacks;
  context->originalCallbacks.process_capture_result = strictVendorResult;
  context->originalCallbacks.notify = strictVendorNotify;
  context->originalCallbacks.return_stream_buffers = strictVendorReturn;
  context->timing = {true, true, true, 33333333, 260468750, 15, 30};
  contexts[&device] = context;
  asyncStart(*context);
  camera3_stream_t raw{}, yuv{};
  raw.format = 32;
  raw.width = 2;
  raw.height = 2;
  raw.max_buffers = 4;
  yuv = raw;
  yuv.format = 35;
  buffer_handle_t empty = nullptr;
  camera3_stream_buffer_t requested[2] = {{&raw, &empty, 0, -1, -1},
                                          {&yuv, &empty, 0, -1, -1}};
  camera3_capture_request_t request{};
  request.num_output_buffers = 2;
  request.output_buffers = requested;
  auto settings = md.copy(nullptr);
  uint8_t ae = 0;
  int64_t exposure = 1000000, period = 66666666;
  md.put(settings, TAG_AE, &ae, 1);
  md.put(settings, TAG_EXPOSURE, &exposure, 1);
  md.put(settings, TAG_DURATION, &period, 1);
  request.settings = settings;
  dcg::Config disabled;
  std::string error;
  // No buffers were acquired for either stream before native flush completed.
  request.frame_number = 100;
  assert(asyncSubmit(*context, request, disabled, error) == 0);
  assert(flushHook(&device) == 0);
  settle(*context);
  // Only RAW was acquired/returned; YUV has no registered native buffer ID.
  request.frame_number = 101;
  assert(asyncSubmit(*context, request, disabled, error) == 0);
  const uint32_t internal = context->sequence - 1;
  native_handle_t realRaw{};
  buffer_handle_t handle = &realRaw;
  nativeLeases.insert({&raw, handle});
  int release = eventfd(1, EFD_CLOEXEC);
  assert(release >= 0);
  camera3_stream_buffer_t owned{&raw, &handle, 1, -1, release};
  camera3_capture_result_t partial{};
  partial.frame_number = internal;
  partial.num_output_buffers = 1;
  partial.output_buffers = &owned;
  resultHook(&callbacks, &partial);
  assert(flushHook(&device) == 0);
  settle(*context);
  assert(requestErrors == 2 && shutterCount == 0);
  assert(ownedOutputs == 1 && nativeLeases.empty());
  // Serial compatibility must retain every unacquired expected stream as ID 0.
  context->externalFrame = 102;
  context->expected = {{requested[0], nullptr}, {requested[1], nullptr}};
  context->buffers.clear();
  deliver(*context, true);
  context->externalFrame = 103;
  context->expected = {{requested[0], nullptr}, {requested[1], nullptr}};
  int serialFence = eventfd(1, EFD_CLOEXEC);
  assert(serialFence >= 0);
  native_handle_t serialRaw{};
  buffer_handle_t serialHandle = &serialRaw;
  nativeLeases.insert({&raw, serialHandle});
  camera3_stream_buffer_t serialOwned{&raw, &serialHandle, 1, -1, serialFence};
  context->buffers.push_back({serialOwned, serialHandle});
  deliver(*context, true);
  assert(fcntl(serialFence, F_GETFD) == -1 && errno == EBADF);
  assert(requestErrors == 4 && shutterCount == 0 && ownedOutputs == 2 &&
         nativeLeases.empty());
  for (auto outstanding : remaining)
    assert(outstanding.second == 0);
  assert(fcntl(release, F_GETFD) == -1 && errno == EBADF);
  asyncStop(*context);
  contexts.clear();
  md.free(settings);
  fprintf(stderr,
          "vendor boundary: invalid_pointer=%d no_buffer_id0=%d unknown=%d "
          "owned=%d request_errors=%d\n",
          invalidPointers, noBufferOutputs, unknownOutputs, ownedOutputs,
          requestErrors);
  assert(invalidPointers == 0 && unknownOutputs == 0 && noBufferOutputs == 6 &&
         "missing managed outputs need null descriptor.buffer, real leases "
         "need live handles");
  puts("vendor-converter branch regression passed: per-stream ID0 completion, "
       "live handles once, fences once; early-session lifetime barrier still "
       "required");
  return 0;
}
