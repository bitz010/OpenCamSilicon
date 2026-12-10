#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <cstring>
#include "preview.h"

namespace x17 {
// Optional per-frame color metadata, copied by the caller from a matching result.
// Gains: [R, G_even_row, G_odd_row, B]. CCM: row-major camera RGB -> linear
// preview RGB. Do not pass a DNG calibration/forward matrix as this transform.
// Both flags default off; unity/identity are display fallbacks, not calibration.
struct LinearPreviewColor {
    bool apply_wb=false;
    float wb_rg_gb_b[4]{1,1,1,1};
    bool apply_ccm=false;
    float camera_to_preview[9]{1,0,0,0,1,0,0,0,1};
};

// Explicit alternative to encoded-white normalization, using the linear
// encoder's radiance units. 16384 is the early preview's display reference.
struct LinearPreviewDisplay {
    float radiance_per_code=0;
    float reference_radiance=16384.0f;
    // Optional HDR highlight-only common-guide inverse (decoded knee & width in radiance units; 0 = linear).
    float hdr_knee=0.0f;
    float hdr_width=0.0f;
};

namespace linear_preview_detail {
inline bool reject(const char** why,const char* text) noexcept {
    if(why) *why=text;
    return false;
}
inline bool address_span(const void* data,size_t bytes) noexcept {
    return bytes<=std::numeric_limits<uintptr_t>::max()-reinterpret_cast<uintptr_t>(data);
}
inline bool overlaps(const void* a,size_t an,const void* b,size_t bn) noexcept {
    const auto aa=reinterpret_cast<uintptr_t>(a),bb=reinterpret_cast<uintptr_t>(b);
    return aa<=bb ? bb-aa<an : aa-bb<bn;
}
}

// Compact, row-major, host-readable uint16 RAW16 -> smaller RGBA8888.
// source_pixels is an element capacity, destination_bytes a byte capacity;
// row_stride is the destination byte stride. Source has no row padding.
// CFA = Android Bayer enum: 0 RGGB, 1 GRBG, 2 GBRG, 3 BGGR, relative to
// source[0]. No rotation/mirroring/crop is applied. Stream rotation must remain
// zero; sensor/display orientation is handled outside this pixel conversion.
// Each output samples the top-left even-aligned 2x2 cell at the early preview's
// floor(out_coordinate * source_size / output_size) position. Upscaling beyond
// one output per Bayer cell is rejected. This is point sampling, not an
// anti-aliased resizer or a full demosaic.
//
// With display==nullptr normalize (code-black)/(white-black). With an explicit
// LinearPreviewDisplay normalize (code-black)*radiance_per_code/reference_radiance
// to preserve the early preview's 16384-radiance brightness reference. Apply WB
// then CCM, clip display RGB, and apply the early sqrt display transfer. The sqrt
// affects only this RGBA preview, never the linear RAW16 source or its metadata.
// Negative black-subtracted values are clipped for display; source stays intact.
// All validation finishes before the first destination write. Padding stays
// untouched. Caller supplies both buffers; no heap allocation, frame-sized
// temporary, I/O, mutable cache, or hidden color calibration is used.
inline bool render_camera9_linear_preview(
    const uint16_t* source,size_t source_pixels,
    uint32_t source_width,uint32_t source_height,uint8_t cfa,
    uint32_t black,uint32_t white,
    uint8_t* destination,size_t destination_bytes,
    uint32_t width,uint32_t height,size_t row_stride,
    const LinearPreviewColor* color=nullptr,
    const LinearPreviewDisplay* display=nullptr,const char** why=nullptr) noexcept {
    using namespace linear_preview_detail;
    if(why) *why=nullptr;
    if(!source||!destination) return reject(why,"null preview buffer");
    if(reinterpret_cast<uintptr_t>(source)%alignof(uint16_t))
        return reject(why,"unaligned RAW16 source");
    if(source_width<2||source_height<2||source_width%2||source_height%2||cfa>3)
        return reject(why,"invalid Bayer dimensions or CFA");
    if(!width||!height||width>source_width/2||height>source_height/2)
        return reject(why,"preview must fit the Bayer-cell grid");
    if(white>65535||black>=white)
        return reject(why,"invalid explicit RAW16 black/white levels");
    const uint64_t pixels=uint64_t(source_width)*source_height;
    if(pixels>std::numeric_limits<size_t>::max()/sizeof(uint16_t)||pixels>source_pixels)
        return reject(why,"RAW16 source capacity is too small or overflows");
    const uint64_t active_row=uint64_t(width)*4;
    if(active_row>std::numeric_limits<size_t>::max()||row_stride<active_row)
        return reject(why,"RGBA row stride is too small or overflows");
    if(size_t(height-1)>(std::numeric_limits<size_t>::max()-size_t(active_row))/row_stride)
        return reject(why,"RGBA buffer extent overflows");
    const size_t required=(size_t(height)-1)*row_stride+size_t(active_row);
    const size_t source_bytes=size_t(pixels)*sizeof(uint16_t);
    if(required>destination_bytes||!address_span(source,source_bytes)||!address_span(destination,required))
        return reject(why,"preview buffer capacity or address range is invalid");
    if(overlaps(source,source_bytes,destination,required))
        return reject(why,"RAW16 and RGBA storage overlap");

    // Snapshot small metadata before writes so it is stable for this render.
    const LinearPreviewColor options=color?*color:LinearPreviewColor{};
    if(options.apply_wb) for(float v:options.wb_rg_gb_b)
        if(!std::isfinite(v)||v<=0) return reject(why,"white-balance gains must be finite and positive");
    if(options.apply_ccm) for(float v:options.camera_to_preview)
        if(!std::isfinite(v)) return reject(why,"color matrix must be finite");

    // Phase -> R / green on even row / green on odd row / B.
    constexpr uint8_t band[4][4]={{0,1,2,3},{1,0,3,2},{1,3,0,2},{3,1,2,0}};
    float coefficients[3][4]{};
    double normalization=1.0/(double(white)-black);
    if(display) {
        const LinearPreviewDisplay scale=*display;
        if(!std::isfinite(scale.radiance_per_code)||scale.radiance_per_code<=0
            ||!std::isfinite(scale.reference_radiance)||scale.reference_radiance<=0)
            return reject(why,"radiance display scale must be finite and positive");
        normalization=double(scale.radiance_per_code)/scale.reference_radiance;
    }
    if(normalization>std::numeric_limits<float>::max())
        return reject(why,"radiance display normalization overflows");
    const float code_to_display=float(normalization);
    if(!std::isfinite(code_to_display)||code_to_display<=0)
        return reject(why,"radiance display normalization underflows");
    const double maximum_normalized=(65535.0-black)*code_to_display;
    if(maximum_normalized>double(std::numeric_limits<float>::max())/4.0)
        return reject(why,"radiance display values exceed finite float arithmetic");
    for(unsigned channel=0;channel<3;++channel) {
        double absolute_sum=0;
        for(unsigned phase=0;phase<4;++phase) {
            const unsigned b=band[cfa][phase],sensor_channel=b==0?0:b==3?2:1;
            const double gain=options.apply_wb?options.wb_rg_gb_b[b]:1.0;
            const double matrix=options.apply_ccm?options.camera_to_preview[channel*3+sensor_channel]
                                                   :(channel==sensor_channel?1.0:0.0);
            const double coefficient=matrix*gain*(sensor_channel==1?0.5:1.0);
            absolute_sum+=std::abs(coefficient);
            // Four-term float accumulation retains conservative overflow headroom.
            // This is an arithmetic guard, not a camera calibration/gain limit.
            if(std::abs(coefficient)>double(std::numeric_limits<float>::max())/4.0
                ||absolute_sum*maximum_normalized>double(std::numeric_limits<float>::max())/4.0)
                return reject(why,"color transform exceeds finite float arithmetic");
            coefficients[channel][phase]=float(coefficient);
        }
    }
    const bool invert_hdr=display && display->hdr_width>0.0f && display->hdr_knee>0.0f
                          && std::isfinite(display->hdr_knee) && std::isfinite(display->hdr_width);
    const float hdr_knee=invert_hdr ? display->hdr_knee : 0.0f;
    const float hdr_width=invert_hdr ? display->hdr_width : 0.0f;
    const float hdr_rad_per_code=invert_hdr ? display->radiance_per_code : 1.0f;
    const float inv_ref_rad=invert_hdr ? (1.0f/display->reference_radiance) : code_to_display;
    for(uint32_t y=0;y<height;++y) {
        const uint32_t source_y=uint32_t(uint64_t(y)*source_height/height)&~1u;
        uint8_t* row=destination+size_t(y)*row_stride;
        for(uint32_t x=0;x<width;++x) {
            const uint32_t source_x=uint32_t(uint64_t(x)*source_width/width)&~1u;
            const size_t origin=size_t(source_y)*source_width+source_x;
            float values[4];
            if(invert_hdr) {
                float rad[4]={
                    float(std::max(0,int(source[origin])-int(black)))*hdr_rad_per_code,
                    float(std::max(0,int(source[origin+1])-int(black)))*hdr_rad_per_code,
                    float(std::max(0,int(source[origin+source_width])-int(black)))*hdr_rad_per_code,
                    float(std::max(0,int(source[origin+source_width+1])-int(black)))*hdr_rad_per_code};
                const float guide=std::max(std::max(rad[0],rad[1]),std::max(rad[2],rad[3]));
                float cell_gain=1.0f;
                if(guide>hdr_knee) {
                    const float exponent=std::min((guide-hdr_knee)/hdr_width,12.0f);
                    const float inv_guide=hdr_knee+hdr_width*std::expm1(exponent);
                    cell_gain=inv_guide/guide;
                }
                const float scale=cell_gain*inv_ref_rad;
                for(unsigned phase=0;phase<4;++phase) values[phase]=rad[phase]*scale;
            } else {
                values[0]=float(std::max(0,int(source[origin])-int(black)))*code_to_display;
                values[1]=float(std::max(0,int(source[origin+1])-int(black)))*code_to_display;
                values[2]=float(std::max(0,int(source[origin+source_width])-int(black)))*code_to_display;
                values[3]=float(std::max(0,int(source[origin+source_width+1])-int(black)))*code_to_display;
            }
            for(unsigned channel=0;channel<3;++channel) {
                float value=0;
                for(unsigned phase=0;phase<4;++phase) value+=coefficients[channel][phase]*values[phase];
                row[size_t(x)*4+channel]=uint8_t(std::lround(std::sqrt(std::clamp(value,0.0f,1.0f))*255.0f));
            }
            row[size_t(x)*4+3]=255;
        }
    }
    return true;
}
}

namespace x17 {
// Scatter a tight Y + U + V 4:2:0 cache without color conversion or allocation.
// planes and plane_bytes each contain exactly 3 entries. Capacities are the
// caller's guaranteed mapped byte extents, measured from each plane data pointer.
// The helper can validate supplied extents but cannot discover AHB allocation size.
// Supports pixel strides 1/2, padded rows, and adjacent interleaved U/V views
// (either UV or VU order, equal row strides). Other overlapping destinations are
// rejected. Source must not overlap any destination span. All layouts/capacities
// are validated before any destination pixel is written; padding is untouched.
inline bool copy_tight_i420_to_planes(
    const uint8_t* source,size_t source_bytes,uint32_t width,uint32_t height,
    const PreviewPlane* planes,const size_t* plane_bytes,const char** why=nullptr) noexcept {
    using namespace linear_preview_detail;
    if(why) *why=nullptr;
    if(!source||!planes||!plane_bytes) return reject(why,"null I420 scatter input");
    if(!width||!height||width%2||height%2) return reject(why,"I420 dimensions must be positive and even");
    const uint64_t luma64=uint64_t(width)*height;
    if(luma64>std::numeric_limits<size_t>::max()) return reject(why,"I420 luma extent overflows");
    const size_t luma=size_t(luma64),chroma=luma/4;
    if(luma>std::numeric_limits<size_t>::max()-2*chroma) return reject(why,"I420 total extent overflows");
    const size_t required=luma+2*chroma;
    if(source_bytes<required||!address_span(source,required)) return reject(why,"I420 source capacity is invalid");
    const PreviewPlane target[3]={planes[0],planes[1],planes[2]};
    const size_t capacities[3]={plane_bytes[0],plane_bytes[1],plane_bytes[2]};
    size_t spans[3]{};
    for(unsigned p=0;p<3;++p) {
        const size_t columns=p?width/2:width,rows=p?height/2:height;
        const auto& plane=target[p];
        if(!plane.data||(plane.pixel_stride!=1&&plane.pixel_stride!=2))
            return reject(why,"I420 destination pointer or pixel stride is invalid");
        if(columns-1>(std::numeric_limits<size_t>::max()-1)/plane.pixel_stride)
            return reject(why,"I420 destination row extent overflows");
        const size_t active=(columns-1)*plane.pixel_stride+1;
        if(plane.row_stride<active) return reject(why,"I420 destination row stride is too small");
        if(rows-1>(std::numeric_limits<size_t>::max()-active)/plane.row_stride)
            return reject(why,"I420 destination plane extent overflows");
        spans[p]=(rows-1)*plane.row_stride+active;
        if(spans[p]>capacities[p]||!address_span(plane.data,spans[p]))
            return reject(why,"I420 destination capacity or address range is invalid");
        if(overlaps(source,required,plane.data,spans[p]))
            return reject(why,"I420 cache aliases destination storage");
    }
    if(overlaps(target[0].data,spans[0],target[1].data,spans[1])
        ||overlaps(target[0].data,spans[0],target[2].data,spans[2]))
        return reject(why,"I420 luma and chroma destinations overlap");
    if(overlaps(target[1].data,spans[1],target[2].data,spans[2])) {
        const auto u=reinterpret_cast<uintptr_t>(target[1].data),v=reinterpret_cast<uintptr_t>(target[2].data);
        const auto distance=u<=v?v-u:u-v;
        if(distance!=1||target[1].pixel_stride!=2||target[2].pixel_stride!=2
            ||target[1].row_stride!=target[2].row_stride||target[1].row_stride<size_t(width))
            return reject(why,"overlapping chroma planes are not valid adjacent UV/VU views");
    }
    const size_t offsets[3]={0,luma,luma+chroma};
    for(unsigned p=0;p<3;++p) {
        const size_t columns=p?width/2:width,rows=p?height/2:height;
        const auto& plane=target[p];
        for(size_t row=0;row<rows;++row) {
            const uint8_t* input=source+offsets[p]+row*columns;
            uint8_t* output=plane.data+row*plane.row_stride;
            if(plane.pixel_stride==1) std::memcpy(output,input,columns);
            else for(size_t col=0;col<columns;++col) output[col*2]=input[col];
        }
    }
    return true;
}
}
