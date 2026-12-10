#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace x17 {
inline int camera9_output_kind(int format,uint32_t width,uint32_t height) {
    if (format==32 && width==4096 && height==3072) return 0;
    if ((format==34 || format==35) && width==640 && height==480) return 1;
    return -1;
}
struct PreviewPlane {
    uint8_t *data;
    size_t row_stride,pixel_stride;
};
inline bool convert_camera9_yuv(const uint8_t *rgba,uint32_t width,uint32_t height,size_t row_stride,
                               const PreviewPlane *planes) {
    if (!rgba || !planes || !width || !height || width%2 || height%2 || row_stride<size_t(width)*4) return false;
    for (size_t index=0;index<3;++index) {
        size_t columns=index ? width/2 : width;
        if (!planes[index].data || !planes[index].pixel_stride
            || planes[index].row_stride<(columns-1)*planes[index].pixel_stride+1) return false;
    }
    auto byte=[](int value) { return uint8_t(std::clamp(value,0,255)); };
    for (uint32_t row=0;row<height;row+=2) for (uint32_t column=0;column<width;column+=2) {
        int red=0,green=0,blue=0;
        for (uint32_t phase=0;phase<4;++phase) {
            const auto pixel=rgba+size_t(row+phase/2)*row_stride+size_t(column+phase%2)*4;
            red+=pixel[0]; green+=pixel[1]; blue+=pixel[2];
            planes[0].data[size_t(row+phase/2)*planes[0].row_stride+size_t(column+phase%2)*planes[0].pixel_stride]
                =byte((77*pixel[0]+150*pixel[1]+29*pixel[2]+128)/256);
        }
        planes[1].data[size_t(row/2)*planes[1].row_stride+size_t(column/2)*planes[1].pixel_stride]
            =byte((-43*red-85*green+128*blue+131584)/1024);
        planes[2].data[size_t(row/2)*planes[2].row_stride+size_t(column/2)*planes[2].pixel_stride]
            =byte((128*red-107*green-21*blue+131584)/1024);
    }
    return true;
}
inline bool render_camera9_preview(const float *source,uint32_t source_width,uint32_t source_height,uint8_t cfa,
                                  void *destination,uint32_t width,uint32_t height,size_t row_stride) {
    if (!source || !destination || cfa>3 || !width || !height || source_width<2 || source_height<2
        || source_width%2 || source_height%2 || row_stride<size_t(width)*4) return false;
    const uint8_t colors[4][4]={{0,1,1,2},{1,0,2,1},{1,2,0,1},{2,1,1,0}};
    for (uint32_t row=0;row<height;++row) {
        auto output=static_cast<uint8_t *>(destination)+size_t(row)*row_stride;
        uint32_t source_row=uint32_t(uint64_t(row)*source_height/height)&~1u;
        for (uint32_t column=0;column<width;++column) {
            uint32_t source_column=uint32_t(uint64_t(column)*source_width/width)&~1u;
            size_t origin=size_t(source_row)*source_width+source_column;
            float rgb[3]{};
            for (uint32_t phase=0;phase<4;++phase) {
                float value=source[origin+(phase/2)*source_width+phase%2];
                if (!std::isfinite(value)) value=0;
                rgb[colors[cfa][phase]]+=std::max(0.0f,value)*(colors[cfa][phase]==1 ? 0.5f : 1.0f);
            }
            for (uint32_t color=0;color<3;++color)
                output[column*4+color]=uint8_t(std::lround(std::sqrt(std::min(rgb[color]/16384.0f,1.0f))*255.0f));
            output[column*4+3]=255;
        }
    }
    return true;
}
}
