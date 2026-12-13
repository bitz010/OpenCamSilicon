#pragma once
#include "abi.h"
#include <android/rect.h>
#include <cerrno>
#include <cstring>
#include <chrono>
#include <dlfcn.h>
#include <limits>
#include <poll.h>
#include <string>
#include <unistd.h>
#include <vector>
// Stable-C v5 ABI prefix from AOSP
// hardware/interfaces/graphics/mapper/stable-c/
// include/android/hardware/graphics/mapper/IMapper.h (Apache-2.0).
// Only the version-covered prefix is accessed; no vendor C++ ABI is used.
// ABI:
// https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/main/graphics/mapper/stable-c/include/android/hardware/graphics/mapper/IMapper.h
// Metadata IDs and wire format:
// graphics/common/aidl/android/hardware/graphics/common/StandardMetadataType.aidl;
// plane height ordering verified against
// frameworks/native/libs/gralloc/types/Gralloc4.cpp.
namespace dcgmapper {
enum StandardMetadata : int64_t {
  WIDTH = 3,
  HEIGHT = 4,
  LAYER_COUNT = 5,
  PIXEL_FORMAT_REQUESTED = 6,
  PIXEL_FORMAT_MODIFIER = 8,
  ALLOCATION_SIZE = 10,
  PLANE_LAYOUTS = 15,
  STRIDE = 23
};
struct Type {
  const char *name;
  int64_t value;
};
struct V5 {
  int32_t (*importBuffer)(const native_handle_t *, buffer_handle_t *);
  int32_t (*freeBuffer)(buffer_handle_t);
  int32_t (*getTransportSize)(buffer_handle_t, uint32_t *, uint32_t *);
  int32_t (*lock)(buffer_handle_t, uint64_t, ARect, int, void **);
  int32_t (*unlock)(buffer_handle_t, int *);
  int32_t (*flushLockedBuffer)(buffer_handle_t);
  int32_t (*rereadLockedBuffer)(buffer_handle_t);
  int32_t (*getMetadata)(buffer_handle_t, Type, void *, size_t);
  int32_t (*getStandardMetadata)(buffer_handle_t, int64_t, void *, size_t);
};
struct Mapper {
  alignas(alignof(max_align_t)) uint32_t version;
  V5 v5;
};
struct Reader {
  const std::vector<uint8_t> &bytes;
  size_t pos = 0;
  template <class T> bool take(T &v) {
    if (pos > bytes.size() || sizeof(T) > bytes.size() - pos)
      return false;
    memcpy(&v, bytes.data() + pos, sizeof(T));
    pos += sizeof(T);
    return true;
  }
  bool string(std::string &s) {
    uint64_t n;
    if (!take(n) || n > bytes.size() - pos)
      return false;
    s.assign((const char *)bytes.data() + pos, size_t(n));
    pos += size_t(n);
    return true;
  }
  bool header(int64_t type) {
    std::string name;
    int64_t id;
    return string(name) && take(id) &&
           name == "android.hardware.graphics.common.StandardMetadataType" &&
           id == type;
  }
  bool end() const { return pos == bytes.size(); }
};
inline bool waitFence(int fence,int timeoutMs=3000) {
  const auto deadline=std::chrono::steady_clock::now()+std::chrono::milliseconds(timeoutMs);
  pollfd p{fence,POLLIN,0};
  for(;;){
    auto left=std::chrono::duration_cast<std::chrono::milliseconds>(deadline-std::chrono::steady_clock::now()).count();
    int r=poll(&p,1,int(std::max<int64_t>(0,left)));
    if(r>=0)return r==1&&(p.revents&POLLIN);
    if(errno!=EINTR||std::chrono::steady_clock::now()>=deadline)return false;
  }
}
} // namespace dcgmapper
class RawBuffer {

  dcgmapper::Mapper *mapper = nullptr;
  buffer_handle_t imported = nullptr;
  void *pixels = nullptr;
  camera3_stream_buffer_t* owner = nullptr;
  uint32_t width = 0, height = 0;
  uint64_t offset = 0, stride = 0;
  bool metadata(int64_t type, std::vector<uint8_t> &bytes, std::string &error) {
    int32_t n = mapper->v5.getStandardMetadata(imported, type, nullptr, 0);
    if (n <= 0 || n > 65536) {
      error = "mapper metadata unavailable: " + std::to_string(type) + " (" +
              std::to_string(n) + ")";
      return false;
    }
    bytes.resize(n);
    if (mapper->v5.getStandardMetadata(imported, type, bytes.data(),
                                       bytes.size()) != n) {
      error = "mapper metadata size changed";
      return false;
    }
    return true;
  }
  template <class T> bool scalar(int64_t type, T &value, std::string &error) {
    std::vector<uint8_t> bytes;
    if (!metadata(type, bytes, error))
      return false;
    dcgmapper::Reader r{bytes};
    if (!r.header(type) || !r.take(value) || !r.end()) {
      error = "invalid mapper scalar metadata " + std::to_string(type);
      return false;
    }
    return true;
  }

public:
  RawBuffer() = default;
  RawBuffer(const RawBuffer &) = delete;
  ~RawBuffer() {
    std::string ignored;
    finish(ignored);
    if (imported && mapper)
      mapper->v5.freeBuffer(imported);
  }
  bool finish(std::string &error) {
    if (!pixels)
      return true;
    int fence = -1;
    int32_t ret = mapper->v5.unlock(imported, &fence);
    pixels = nullptr;
    // unlock's fence is producer completion. Transfer it to the camera
    // descriptor so the framework (or the next internal lock) waits for it.
    if(owner&&fence>=0){if(owner->release_fence>=0)close(owner->release_fence);owner->release_fence=fence;}
    else if(fence>=0)close(fence);
    if(ret){error="mapper unlock failed: "+std::to_string(ret);return false;}
    return true;
  }
  bool open(camera3_stream_buffer_t &b, buffer_handle_t handle,
            bool write, std::string &error) {
    if (imported || !b.stream || b.stream->format != 32 || !handle ||
        b.status || !b.stream->width || !b.stream->height) {
      error = "single valid RAW_SENSOR mapper buffer required";
      return false;
    }
    // Keep the stable-C implementation loaded once for the process lifetime.
    struct Factory {
      void *library = nullptr;
      dcgmapper::Mapper *value = nullptr;
      int32_t status = -7;
      std::string failure;
      Factory() {
        library =
            dlopen("/vendor/lib64/hw/mapper.qti.so", RTLD_NOW | RTLD_LOCAL);
        if (!library) {
          const char *why = dlerror();
          failure = why ? why : "unknown dlopen error";
          return;
        }
        auto load = (int32_t (*)(dcgmapper::Mapper **))dlsym(
            library, "AIMapper_loadIMapper");
        if (load)
          status = load(&value);
      }
    };
    static Factory factory;
    mapper = factory.value;
    int32_t ret = factory.status;
    if (ret || !mapper || mapper->version < 5 || !mapper->v5.importBuffer ||
        !mapper->v5.freeBuffer || !mapper->v5.lock || !mapper->v5.unlock ||
        !mapper->v5.getStandardMetadata) {
      error = "stable-C AIMapper v5 unavailable: " + std::to_string(ret) + " " +
              factory.failure;
      return false;
    }
    ret = mapper->v5.importBuffer(handle, &imported);
    if (ret || !imported) {
      error = "mapper import failed: " + std::to_string(ret);
      return false;
    }
    uint64_t w = 0, h = 0, layers = 0, allocation = 0, modifier = 0;
    int32_t format = 0;
    uint32_t stridePixels = 0;
    if (!scalar(dcgmapper::WIDTH, w, error) ||
        !scalar(dcgmapper::HEIGHT, h, error) ||
        !scalar(dcgmapper::LAYER_COUNT, layers, error) ||
        !scalar(dcgmapper::PIXEL_FORMAT_REQUESTED, format, error) ||
        !scalar(dcgmapper::PIXEL_FORMAT_MODIFIER, modifier, error) ||
        !scalar(dcgmapper::ALLOCATION_SIZE, allocation, error) ||
        !scalar(dcgmapper::STRIDE, stridePixels, error))
      return false;
    if (w != b.stream->width || h != b.stream->height || layers != 1 ||
        format != 32 || modifier != 0 || stridePixels < w || w > INT32_MAX ||
        h > INT32_MAX) {
      error = "mapper RAW16 dimensions/format/modifier rejected";
      return false;
    }
    width = uint32_t(w);
    height = uint32_t(h);
    std::vector<uint8_t> bytes;
    if (!metadata(dcgmapper::PLANE_LAYOUTS, bytes, error))
      return false;
    dcgmapper::Reader r{bytes};
    int64_t count = 0, components = 0;
    if (!r.header(dcgmapper::PLANE_LAYOUTS) || !r.take(count) || count != 1 ||
        !r.take(components) || components < 0 || components > 16) {
      error = "mapper RAW16 requires one plane";
      return false;
    }
    for (int64_t i = 0; i < components; i++) {
      std::string name;
      int64_t type, bitOffset, bits;
      if (!r.string(name) || !r.take(type) || !r.take(bitOffset) ||
          !r.take(bits) || bitOffset < 0 || bits < 0 || bitOffset > 16 ||
          bits > 16 - bitOffset) {
        error = "invalid RAW16 plane component";
        return false;
      }
    }
    int64_t off, increment, row, pw, ph, total, hs, vs;
    if (!r.take(off) || !r.take(increment) || !r.take(row) || !r.take(pw) ||
        !r.take(ph) || !r.take(total) || !r.take(hs) || !r.take(vs) ||
        !r.end() || off < 0 || increment != 16 || row < int64_t(w * 2) ||
        pw < int64_t(w) || ph < int64_t(h) || total < 0 || hs != 1 || vs != 1 ||
        uint64_t(row) != uint64_t(stridePixels) * 2) {
      error = "unsupported RAW16 plane layout";
      return false;
    }
    offset = uint64_t(off);
    stride = uint64_t(row);
    if (offset > allocation || w * 2 > allocation - offset ||
        (h - 1) > (allocation - offset - w * 2) / stride) {
      error = "RAW16 plane size overflow";
      return false;
    }
    uint64_t need = stride * (h - 1) + w * 2;
    if (offset > allocation || need > allocation - offset ||
        need > uint64_t(total) || allocation > SIZE_MAX) {
      error = "RAW16 plane exceeds mapper allocation";
      return false;
    }
    // Bound the wait before calling lock. Keep the original fence owned by
    // the descriptor on failure so error return never discards synchronization.
    if(b.release_fence>=0&&!dcgmapper::waitFence(b.release_fence)){
      error="RAW producer fence wait failed or timed out";return false;
    }
    owner=&b;
    int fence=-1;
    ARect region{0, 0, int32_t(width), int32_t(height)};
    ret = mapper->v5.lock(imported, write ? 0x33 : 0x3, region, fence, &pixels);
    if (ret || !pixels) {
      error = "mapper RAW16 lock failed: " + std::to_string(ret);
      return false;
    }
    return true;
  }
  void read(std::vector<uint16_t> &out) {
    out.resize(size_t(width) * height);
    for (uint32_t y = 0; y < height; y++)
      memcpy(out.data() + size_t(y) * width,
             (const char *)pixels + offset + size_t(y) * stride,
             size_t(width) * 2);
  }
  void write(const std::vector<uint16_t> &in) {
    for (uint32_t y = 0; y < height; y++)
      memcpy((char *)pixels + offset + size_t(y) * stride,
             in.data() + size_t(y) * width, size_t(width) * 2);
  }
};
