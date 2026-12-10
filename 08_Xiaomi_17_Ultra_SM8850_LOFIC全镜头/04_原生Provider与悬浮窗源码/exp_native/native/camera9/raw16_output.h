#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>
namespace x17 {
inline bool copy_raw16_rows(const uint16_t* source,size_t samples,void* destination,
                            size_t destination_bytes,uint32_t width,uint32_t height,size_t stride) {
    constexpr size_t limit=std::numeric_limits<size_t>::max();
    if (!source || !destination || !width || !height || size_t(width)>limit/2) return false;
    const size_t row=size_t(width)*2;
    if (stride<row || size_t(height)>limit/width || samples<size_t(width)*height ||
        size_t(height-1)>(limit-row)/stride) return false;
    const size_t end=size_t(height-1)*stride+row;
    if (size_t(width)*height>limit/2 || destination_bytes<end) return false;
    const size_t source_bytes=size_t(width)*height*2;
    const auto a=reinterpret_cast<uintptr_t>(source),b=reinterpret_cast<uintptr_t>(destination);
    if (a>UINTPTR_MAX-source_bytes || b>UINTPTR_MAX-end) return false;
    if (a==b && stride==row) return true;
    if (a<b+end && b<a+source_bytes) return false;
    if (stride==row) { std::memcpy(destination,source,source_bytes); return true; }
    for (uint32_t y=0;y<height;++y)
        std::memcpy(static_cast<uint8_t*>(destination)+size_t(y)*stride,source+size_t(y)*width,row);
    return true;
}
}
