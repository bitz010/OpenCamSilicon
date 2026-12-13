// Host metadata contract regression; no framework camera or device access.
#include "../native/abi.h"
#include <cassert>
#include <cstdint>
#include <iostream>
#include <map>
#include <string>
#include <type_traits>
#include <vector>
struct Value {
  uint8_t type;
  std::vector<uint8_t> bytes;
  bool operator==(const Value &other) const {
    return type == other.type && bytes == other.bytes;
  }
};
struct camera_metadata {
  std::map<uint32_t, Value> entries;
};
enum {
  TAG_AE = 1,
  TAG_CONTROL_MODE,
  TAG_AE_FPS,
  TAG_DURATION,
  TAG_MINIMUM,
  TAG_FPS,
  TAG_CAPABILITIES,
  TAG_LEVEL,
  TAG_STREAMS,
  TAG_MAX_INPUTS
};
struct Metadata {
  camera_metadata_t *copy(const camera_metadata_t *source) {
    return source ? new camera_metadata(*source) : new camera_metadata;
  }
  void free(camera_metadata_t *metadata) { delete metadata; }
  int find(const camera_metadata_t *metadata, uint32_t tag,
           camera_metadata_entry_t *entry) {
    if (!metadata)
      return -1;
    auto found = metadata->entries.find(tag);
    if (found == metadata->entries.end())
      return -1;
    auto &value = found->second;
    entry->type = value.type;
    entry->data.ptr = (void *)value.bytes.data();
    entry->count = value.bytes.size() / (value.type == 3   ? 8
                                         : value.type == 1 ? 4
                                                           : 1);
    return 0;
  }
  template <class T>
  bool put(camera_metadata_t *metadata, uint32_t tag, const T *data,
           size_t count) {
    uint8_t type = std::is_same<T, uint8_t>::value   ? 0
                   : std::is_same<T, int64_t>::value ? 3
                                                     : 1;
    auto bytes = (const uint8_t *)data;
    metadata->entries[tag] = {
        type, std::vector<uint8_t>(bytes, bytes + count * sizeof(T))};
    return true;
  }
  template <class T>
  T value(const camera_metadata_t *metadata, uint32_t tag, T fallback) {
    camera_metadata_entry_t entry{};
    return find(metadata, tag, &entry) == 0 && entry.count
               ? *reinterpret_cast<const T *>(entry.data.ptr)
               : fallback;
  }
} md;
#include "../native/timing_metadata.inc"
int main() {
  auto native = md.copy(nullptr);
  uint8_t capabilities[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 55};
  uint8_t level = 3;
  int32_t streams[] = {32, 1920, 1080, 0, 35, 1920, 1080, 0,
                       35, 1920, 1080, 1, 34, 1920, 1080, 1};
  int32_t inputs = 1;
  int64_t minimum[] = {32, 1920, 1080, 33333333, 35, 1920, 1080, 33333333};
  int32_t fps[] = {15, 15, 15, 30, 30, 30};
  md.put(native, TAG_CAPABILITIES, capabilities, 14);
  md.put(native, TAG_LEVEL, &level, 1);
  md.put(native, TAG_STREAMS, streams, 16);
  md.put(native, TAG_MAX_INPUTS, &inputs, 1);
  md.put(native, TAG_MINIMUM, minimum, 8);
  md.put(native, TAG_FPS, fps, 6);
  auto original = native->entries;
  auto physical = md.copy(native);
  std::string error;
  dcg::TimingCatalog catalog;
  assert(patchVirtualTiming(false, native, physical, TAG_MINIMUM, TAG_FPS,
                            catalog, error));
  assert(patchVirtualCapabilities(false, native, physical, TAG_CAPABILITIES,
                                  TAG_LEVEL, TAG_STREAMS, TAG_MAX_INPUTS,
                                  error));
  assert(physical->entries == original);
  auto virtualMetadata = md.copy(native);
  assert(patchVirtualTiming(true, native, virtualMetadata, TAG_MINIMUM, TAG_FPS,
                            catalog, error));
  assert(patchVirtualCapabilities(true, native, virtualMetadata,
                                  TAG_CAPABILITIES, TAG_LEVEL, TAG_STREAMS,
                                  TAG_MAX_INPUTS, error));
  assert(native->entries == original);
  camera_metadata_entry_t entry{};
  assert(md.find(virtualMetadata, TAG_MINIMUM, &entry) == 0 &&
         entry.data.i64[3] == 66666666);
  assert(md.find(virtualMetadata, TAG_CAPABILITIES, &entry) == 0);
  std::vector<uint8_t> expected = {0, 1, 2, 3, 5, 8, 10, 12, 55};
  assert(entry.count == expected.size());
  assert(std::vector<uint8_t>(entry.data.u8, entry.data.u8 + entry.count) ==
         expected);
  assert(md.value<uint8_t>(virtualMetadata, TAG_LEVEL, 99) == 0);
  assert(md.find(virtualMetadata, TAG_STREAMS, &entry) == 0 &&
         entry.count == 8);
  assert(entry.data.i32[0] == 32 && entry.data.i32[3] == 0 &&
         entry.data.i32[4] == 35 && entry.data.i32[7] == 0);
  assert(md.value<int32_t>(virtualMetadata, TAG_MAX_INPUTS, -1) == 0);
  // Capability filtering must not alter the native timing catalog.
  camera3_stream_t raw{};
  raw.format = 32;
  raw.width = 1920;
  raw.height = 1080;
  camera3_stream_t *list[] = {&raw};
  camera3_stream_configuration_t configuration{};
  configuration.num_streams = 1;
  configuration.streams = list;
  assert(catalog.configure(configuration, 1000000000).nativeMinNs == 33333333);
  auto sourceTiming = catalog.configure(configuration, 1000000000);
  assert(sourceTiming.sourceFpsMin == 15 && sourceTiming.sourceFpsMax == 30 &&
         catalog.snapshotRanges().size() == 3);
  // Reapplying to the native source is stable; absent flags are not invented.
  auto repeated = md.copy(native);
  assert(patchVirtualTiming(true, native, repeated, TAG_MINIMUM, TAG_FPS,
                            catalog, error));
  assert(patchVirtualCapabilities(true, native, repeated, TAG_CAPABILITIES,
                                  TAG_LEVEL, TAG_STREAMS, TAG_MAX_INPUTS,
                                  error));
  assert(repeated->entries == virtualMetadata->entries);
  auto fastNative=md.copy(native),fastVirtual=md.copy(native);
  const int64_t fastDurations[]={32,1920,1080,16666667,35,640,480,33333333};
  md.put(fastNative,TAG_MINIMUM,fastDurations,8);
  assert(patchVirtualTiming(true,fastNative,fastVirtual,TAG_MINIMUM,TAG_FPS,catalog,error));
  assert(md.find(fastVirtual,TAG_MINIMUM,&entry)==0&&entry.data.i64[3]==33333334);
  assert(md.find(fastVirtual,TAG_FPS,&entry)==0&&entry.count==6&&entry.data.i32[5]==30);
  assert(md.find(fastNative,TAG_FPS,&entry)==0&&entry.data.i32[entry.count-1]==30);
  md.free(fastNative);md.free(fastVirtual);
  md.free(repeated);
  md.free(native);
  md.free(physical);
  md.free(virtualMetadata);
  std::cout << "metadata contract passed: truthful 15fps RAW minimum, LIMITED "
               "level, supported capabilities retained, "
               "BURST/reprocessing/high-speed/logical removed, output-only "
               "streams, zero inputs, physical/native timing preserved\n";
}
