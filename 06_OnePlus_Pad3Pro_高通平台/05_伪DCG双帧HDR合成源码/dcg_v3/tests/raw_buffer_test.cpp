// Isolated gralloc test. Allocates synthetic RAW16; never opens a camera.
#include "../native/buffer.h"
#include <android/hardware_buffer.h>
#include <climits>
#include <cstdio>
int main() {
  auto lib = dlopen("libnativewindow.so", RTLD_NOW);
  auto getHandle = (buffer_handle_t (*)(AHardwareBuffer *))dlsym(
      lib, "AHardwareBuffer_getNativeHandle");
  if (!getHandle) {
    puts("native handle export unavailable");
    return 1;
  }
  for (auto size : {std::pair<uint32_t, uint32_t>{37, 29}, {4160, 3120}}) {
    AHardwareBuffer_Desc d{};
    d.width = size.first;
    d.height = size.second;
    d.layers = 1;
    d.format = 32;
    d.usage = 0x33;
    AHardwareBuffer *allocation = nullptr;
    int ret = AHardwareBuffer_allocate(&d, &allocation);
    if (ret) {
      std::printf("RAW16 allocation failed %d\n", ret);
      return 2;
    }
    AHardwareBuffer_describe(allocation, &d);
    camera3_stream_t stream{};
    stream.width = d.width;
    stream.height = d.height;
    stream.format = 32;
    stream.usage = d.usage;
    buffer_handle_t handle = getHandle(allocation);
    camera3_stream_buffer_t buffer{&stream, &handle, 0, -1, -1};
    std::vector<uint16_t> expected(size_t(d.width) * d.height);
    for (size_t i = 0; i < expected.size(); i++)
      expected[i] = uint16_t(i * 17);
    std::string error;
    {
      RawBuffer mapped;
      if (!mapped.open(buffer, handle, true, error)) {
        std::printf("write open: %s\n", error.c_str());
        return 3;
      }
      mapped.write(expected);
      if (!mapped.finish(error)) {
        std::printf("write finish: %s\n", error.c_str());
        return 4;
      }
    }
    {
      RawBuffer mapped;
      std::vector<uint16_t> got;
      if (!mapped.open(buffer, handle, false, error)) {
        std::printf("read open: %s\n", error.c_str());
        return 5;
      }
      mapped.read(got);
      if (!mapped.finish(error) || got != expected) {
        std::printf("roundtrip mismatch: %s\n", error.c_str());
        return 6;
      }
    }
    stream.format = 37;
    {
      RawBuffer mapped;
      if (mapped.open(buffer, handle, false, error) || error.empty())
        return 7;
    }
    stream.format = 32;
    stream.width++;
    {
      RawBuffer mapped;
      if (mapped.open(buffer, handle, false, error) || error.empty())
        return 8;
    }
    stream.width--;
    buffer.release_fence = INT_MAX;
    {
      RawBuffer mapped;
      if (mapped.open(buffer, handle, false, error) ||
          error != "RAW producer fence wait failed or timed out" ||
          buffer.release_fence != INT_MAX)
        return 9;
    }
    buffer.release_fence = -1;
    std::printf("SYNTHETIC RAW16 %ux%u stride=%u roundtrip and negative "
                "format/dimension/fence checks PASS\n",
                d.width, d.height, d.stride);
    AHardwareBuffer_release(allocation);
  }
  dlclose(lib);
  return 0;
}
