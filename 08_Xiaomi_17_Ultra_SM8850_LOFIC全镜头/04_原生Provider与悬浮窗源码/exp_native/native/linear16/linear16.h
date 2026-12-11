#pragma once
#include "../fusion/vulkan_engine.h"
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>

namespace x17 {
inline constexpr uint32_t linear16_white=65535;
inline constexpr uint32_t linear16_dcg_only=1; // Explicit uncalibrated fallback, not a fused HDR claim.
inline constexpr uint32_t linear16_hdr_nonlinear=2; // Uncompressed DCG shadows + Full-ISO highlight-only C1 log curve.
// Signal scales map black-subtracted samples to one radiometric domain.
// They are not requests to change sensor analog or conversion gain.
struct alignas(16) Linear16Push {
    X17GpuParameters input{};
    float radiance_per_code=0;
    uint32_t output_black=1024;
    // Linear mode: reserved[0]=flags, reserved[1]=explicit LOFIC bits (10/12/14).
    // HDR nonlinear mode (bit 1 set): reserved[0]=flags|(bits<<8), reserved[1]=knee_codes|(width_codes<<16).
    uint32_t reserved[2]{};
};
static_assert(sizeof(Linear16Push)==128);
static_assert(offsetof(Linear16Push,radiance_per_code)==112);
static_assert(offsetof(Linear16Push,output_black)==116);
inline bool linear16_reject(const char **why,const char *message){if(why)*why=message;return false;}
inline uint32_t linear16_lofic_bits(const X17GpuParameters &p){
    const uint64_t groups=p.width/4;
    if(p.stride_lofic>=groups*7)return 14;
    if(p.stride_lofic>=groups*6)return 12;
    return 10;
}
inline uint32_t linear16_lofic_bits(const Linear16Push &p){
    if(p.reserved[0]&linear16_hdr_nonlinear){
        return (p.reserved[0]>>8)&0xFFu;
    }
    return p.reserved[1] ? p.reserved[1] : linear16_lofic_bits(p.input);
}
inline uint64_t linear16_row_bytes(uint32_t width,uint32_t bits){
    return uint64_t(width/4)*(bits/2);
}
inline uint64_t linear16_input_span(uint32_t width,uint32_t height,uint32_t stride,uint32_t bits){
    return uint64_t(height-1)*stride+linear16_row_bytes(width,bits);
}
inline bool validate_linear16_input(const X17GpuParameters &p,const char **why=nullptr,uint32_t bits=0){
    if(why)*why=nullptr;
    if(!p.width||!p.height||p.width%4||p.height%2)return linear16_reject(why,"width must be a multiple of4; height must be even");
    if(!bits)bits=linear16_lofic_bits(p);
    if(bits!=10 && bits!=12 && bits!=14)return linear16_reject(why,"invalid LOFIC bit depth");
    const uint32_t max_lofic=(1u<<bits)-1;
    const uint64_t n=uint64_t(p.width)*p.height;
    if(n>std::numeric_limits<uint32_t>::max()/2)return linear16_reject(why,"RAW16 output exceeds32-bit shader indexing");
    if(uint64_t(p.stride_dcg)<uint64_t(p.width)/4*7||uint64_t(p.stride_lofic)<linear16_row_bytes(p.width,bits))return linear16_reject(why,"packed input row stride too small");
    if(uint64_t(p.stride_dcg)*p.height>std::numeric_limits<uint32_t>::max()-3u||uint64_t(p.stride_lofic)*p.height>std::numeric_limits<uint32_t>::max()-3u)return linear16_reject(why,"packed input exceeds32-bit shader indexing");
    const auto &f=p.fusion;
    for(unsigned i=0;i<4;++i){
        if(!std::isfinite(f.black_dcg[i])||f.black_dcg[i]<0||f.black_dcg[i]>16383||!std::isfinite(f.black_lofic[i])||f.black_lofic[i]<0||f.black_lofic[i]>max_lofic)return linear16_reject(why,"invalid input black levels");
        if(!std::isfinite(f.scale_dcg[i])||f.scale_dcg[i]<=0||!std::isfinite(f.scale_lofic[i])||f.scale_lofic[i]<=0||!std::isfinite(16383.f*f.scale_dcg[i])||!std::isfinite(float(max_lofic)*f.scale_lofic[i]))return linear16_reject(why,"invalid radiometric scale");
        if(16383.0*double(f.scale_dcg[i])+max_lofic*double(f.scale_lofic[i])>double(std::numeric_limits<float>::max()))return linear16_reject(why,"blend intermediate would overflow");
        if(!std::isfinite(f.transition_start[i])||!std::isfinite(f.transition_end[i])||f.transition_start[i]<0||f.transition_start[i]>=f.transition_end[i]||f.transition_end[i]>16383)return linear16_reject(why,"invalid DCG transition bounds");
    }
    return true;
}
inline bool validate_linear16_push(const Linear16Push &p,const char **why=nullptr){
    const uint32_t bits=linear16_lofic_bits(p);
    if((p.reserved[0]&linear16_hdr_nonlinear) && bits!=10 && bits!=12 && bits!=14)
        return linear16_reject(why,"HDR nonlinear push requires explicit LOFIC bit depth (10/12/14)");
    if(!validate_linear16_input(p.input,why,bits))return false;
    if(!p.output_black||p.output_black>=linear16_white)return linear16_reject(why,"output black must leave signed-noise and highlight code space");
    if(!std::isfinite(p.radiance_per_code)||p.radiance_per_code<=0)return linear16_reject(why,"invalid common linear code step");
    const uint32_t allowed=linear16_dcg_only|linear16_hdr_nonlinear|0xFF00u;
    if(p.reserved[0]&~allowed)return linear16_reject(why,"unknown processing flag");
    const uint32_t max_lofic=(1u<<bits)-1;
    for(unsigned i=0;i<4;++i){
        const float a=16383.f*p.input.fusion.scale_dcg[i]/p.radiance_per_code;
        const float b=float(max_lofic)*p.input.fusion.scale_lofic[i]/p.radiance_per_code;
        if(!std::isfinite(a)||!std::isfinite(b))return linear16_reject(why,"code conversion would overflow");
    }
    return true;
}
inline bool make_linear16_push(const X17GpuParameters &input,uint32_t black,Linear16Push &out,const char **why=nullptr){
    if(!validate_linear16_input(input,why))return false;
    if(!black||black>=linear16_white)return linear16_reject(why,"invalid output black");
    const uint32_t bits=linear16_lofic_bits(input);
    const uint32_t max_lofic=(1u<<bits)-1;
    double low=0,high=0;
    for(unsigned i=0;i<4;++i){
        low=std::min(low,-double(input.fusion.black_dcg[i])*input.fusion.scale_dcg[i]);
        high=std::max(high,(16383.-input.fusion.black_dcg[i])*input.fusion.scale_dcg[i]);
        high=std::max(high,(double(max_lofic)-input.fusion.black_lofic[i])*input.fusion.scale_lofic[i]);
    }
    // OV50X DCG16 measured read-noise-matched linear quantization (Option 2):
    // Avoids the integer +-1 ADU quantization resonance at step=1.85 (~0.55..0.70-stop penalty);
    // starts at step=1.500 ADU/code at ISO 50 (0.55 + 0.95*g, capped at 12.0), halving shadow noise
    // loss to <= 0.25 stops while preserving +2.66 EV (6.30x DCG) linear highlights at ISO 50
    // and 50.4x DCG at ISO 800.
    const double g=std::clamp(high/192448.0,1.0,16.0);
    const double step_cap=std::min(0.55+0.95*g,12.0);
    const double raw_step=std::max(-low/black,high/(linear16_white-black));
    const double step=std::min(raw_step,step_cap);
    Linear16Push p{};p.input=input;p.output_black=black;p.reserved[1]=bits;
    p.radiance_per_code=std::nextafter(float(step),std::numeric_limits<float>::infinity());
    if(!validate_linear16_push(p,why))return false;
    out=p;return true;
}
inline bool make_hdr_nonlinear_push(const X17GpuParameters &input,uint32_t black,Linear16Push &out,
                                    double *out_knee=nullptr,double *out_width=nullptr,
                                    double *out_merge_start=nullptr,double *out_merge_end=nullptr,
                                    const char **why=nullptr){
    if(!validate_linear16_input(input,why))return false;
    if(!black||black>=linear16_white)return linear16_reject(why,"invalid output black");
    const uint32_t bits=linear16_lofic_bits(input);
    const uint32_t max_lofic=(1u<<bits)-1;
    double white_dcg=16383.0;
    double full_raw=0.0;
    for(unsigned i=0;i<4;++i){
        const double w_i=(16383.0-double(input.fusion.black_dcg[i]))*double(input.fusion.scale_dcg[i]);
        white_dcg=std::min(white_dcg,w_i);
        full_raw=std::max(full_raw,(double(max_lofic)-double(input.fusion.black_lofic[i]))*double(input.fusion.scale_lofic[i]));
    }
    if(white_dcg<=100.0)return linear16_reject(why,"invalid DCG white");
    full_raw=std::max(full_raw,white_dcg);
    const double dr_raw=std::max(1.0,full_raw/white_dcg);
    // Full-ISO true-HDR natural-highlight curve (ISO 50..797/800, g=1..16):
    // - Anchored at ISO 50 (g=1): ref_mult=3.00x, knee_ratio=0.62 (knee=1.86x DCG), full=13.14x DCG.
    // - As ISO rises toward 800 (g=16, u=log2(g)/4 in [0,1]):
    //   * ref_mult = 3.0 * g^0.30 (3.00x -> 6.89x DCG) keeps high-ISO shadows +2.3..+2.9 EV brighter
    //     than Pure Linear (preserving true HDR low-light usability with <= 0.02-stop shadow loss).
    //   * knee_ratio = 0.62 - 0.22 * u (0.62 -> 0.40, knee=1.86x..2.76x DCG) opens extra highlight
    //     headroom for the +4 extra stops of high-ISO LOFIC dynamic range (full_eff = dr_raw up to 210x DCG)
    //     while keeping normalized shoulder width (~6800 codes) constant and 0..1.86x+ DCG 1:1 linear.
    const double g=std::clamp(dr_raw/13.136,1.0,16.0);
    const double t=(g-1.0)/(g+5.0);
    const double u=std::clamp(std::log2(g)*0.25,0.0,1.0);
    const double ref_mult=std::min(3.0*std::pow(g,0.30),dr_raw);
    const double signal_ref=white_dcg*ref_mult;
    const double full_eff=dr_raw*white_dcg;
    const double knee_ratio=0.62-0.22*u;
    const double knee=signal_ref*knee_ratio;
    const double merge_start=std::min(12000.0+3000.0*t,15500.0);
    const double merge_end=std::min(15000.0+1200.0*t,16250.0);

    // Solve knee + width * log1p((full_eff - knee) / width) == signal_ref via 64-step bisection
    double tone_width=0.0;
    const double avail=signal_ref-knee;
    const double span=full_eff-knee;
    if(full_eff>signal_ref+1e-4 && avail>1.0 && span>avail){
        double hi=span;
        while(hi*std::log1p(span/hi)<avail && hi<1e12) hi*=2.0;
        double lo=0.0;
        for(int it=0;it<64;++it){
            const double mid=0.5*(lo+hi);
            if(mid<=0.0){lo=mid;break;}
            if(mid*std::log1p(span/mid)<avail) lo=mid; else hi=mid;
        }
        tone_width=0.5*(lo+hi);
    }

    Linear16Push p{};p.input=input;p.output_black=black;
    for(unsigned i=0;i<4;++i){
        p.input.fusion.transition_start[i]=float(merge_start);
        p.input.fusion.transition_end[i]=float(merge_end);
    }
    // Scale-invariant code-space packing (knee_codes ~ 39997, width_codes ~ 6809 at every ISO; never overflows uint16)
    const double step=signal_ref/double(linear16_white-black);
    p.radiance_per_code=float(step);
    const uint32_t knee_codes=uint32_t(std::clamp(std::llround(knee/step),1LL,65535LL));
    const uint32_t width_codes=uint32_t(std::clamp(std::llround(tone_width/step),0LL,65535LL));
    p.reserved[0]=linear16_hdr_nonlinear|((bits&0xFFu)<<8);
    p.reserved[1]=(knee_codes&0xFFFFu)|((width_codes&0xFFFFu)<<16);
    if(!validate_linear16_push(p,why))return false;
    out=p;
    if(out_knee)*out_knee=double(knee_codes)*double(p.radiance_per_code);
    if(out_width)*out_width=double(width_codes)*double(p.radiance_per_code);
    if(out_merge_start)*out_merge_start=merge_start;
    if(out_merge_end)*out_merge_end=merge_end;
    return true;
}
inline uint16_t quantize_linear16(float radiance,const Linear16Push &p){
    const float code=radiance/p.radiance_per_code+float(p.output_black);
    if(!std::isfinite(code))return code>0?uint16_t(linear16_white):0;
    return uint16_t(std::floor(std::clamp(code,0.f,float(linear16_white))+.5f));
}
inline bool fuse_linear16_cell(const uint16_t *dcg,const uint16_t *lofic,const Linear16Push &p,uint16_t *out){
    if(!dcg||!lofic||!out||!validate_linear16_push(p))return false;
    const auto &f=p.input.fusion;float t=0;
    const uint32_t max_lofic=(1u<<linear16_lofic_bits(p))-1;
    for(unsigned i=0;i<4;++i){
        if(dcg[i]>16383||lofic[i]>max_lofic)return false;
        t=std::max(t,std::clamp((float(dcg[i])-f.transition_start[i])/(f.transition_end[i]-f.transition_start[i]),0.f,1.f));
    }
    const float weight=(p.reserved[0]&linear16_dcg_only)?0.f:t*t*(3.f-2.f*t);
    float s[4];
    float guide=0.f;
    for(unsigned i=0;i<4;++i){
        const float a=(float(dcg[i])-f.black_dcg[i])*f.scale_dcg[i];
        const float b=(float(lofic[i])-f.black_lofic[i])*f.scale_lofic[i];
        s[i]=(a+weight*(b-a))/p.radiance_per_code;
        guide=std::max(guide,s[i]);
    }
    if(p.reserved[0]&linear16_hdr_nonlinear){
        const float knee_c=float(p.reserved[1]&0xFFFFu);
        const float width_c=float(p.reserved[1]>>16);
        if(width_c>0.f && guide>knee_c){
            const float gain=(knee_c+width_c*std::log1p((guide-knee_c)/width_c))/guide;
            for(unsigned i=0;i<4;++i) s[i]*=gain;
        }
    }
    for(unsigned i=0;i<4;++i){
        const float code=s[i]+float(p.output_black);
        out[i]=(!std::isfinite(code)) ? (code>0?uint16_t(linear16_white):0)
                                      : uint16_t(std::floor(std::clamp(code,0.f,float(linear16_white))+.5f));
    }
    return true;
}
inline uint16_t linear16_unpack14(const uint8_t *row,uint32_t x){
    const uint8_t *g=row+(x/4)*7;const unsigned lane=x&3;
    const uint32_t tail=uint32_t(g[4])|(uint32_t(g[5])<<8)|(uint32_t(g[6])<<16);
    return uint16_t((uint16_t(g[lane])<<6)|((tail>>(lane*6))&63));
}
inline uint16_t linear16_unpack10(const uint8_t *row,uint32_t x){
    const uint8_t *g=row+(x/4)*5;const unsigned lane=x&3;
    return uint16_t((uint16_t(g[lane])<<2)|((g[4]>>(lane*2))&3));
}
inline uint16_t linear16_unpack12(const uint8_t *row,uint32_t x){
    const uint8_t *g=row+(x/2)*3;const unsigned lane=x&1;
    return uint16_t((uint16_t(g[lane])<<4)|((g[2]>>(lane*4))&15));
}
inline bool fuse_linear16_packed(const uint8_t *dcg,size_t dcg_bytes,const uint8_t *lofic,size_t lofic_bytes,const Linear16Push &p,uint16_t *out,size_t output_pixels){
    if(!dcg||!lofic||!out||!validate_linear16_push(p))return false;
    const auto &v=p.input;
    const uint32_t bits=linear16_lofic_bits(p);
    const auto unpack_lofic=bits==14 ? linear16_unpack14 : bits==12 ? linear16_unpack12 : linear16_unpack10;
    if(linear16_input_span(v.width,v.height,v.stride_dcg,14)>dcg_bytes||
       linear16_input_span(v.width,v.height,v.stride_lofic,bits)>lofic_bytes||uint64_t(v.width)*v.height>output_pixels)return false;
    const auto overlaps=[](const void *a,size_t an,const void *b,size_t bn){auto av=reinterpret_cast<uintptr_t>(a),bv=reinterpret_cast<uintptr_t>(b);return av<=bv?bv-av<an:av-bv<bn;};
    const size_t output_bytes=size_t(v.width)*v.height*2;
    if(overlaps(out,output_bytes,dcg,dcg_bytes)||overlaps(out,output_bytes,lofic,lofic_bytes))return false;
    for(uint32_t y=0;y<v.height;y+=2)for(uint32_t x=0;x<v.width;x+=2){
        uint16_t a[4],b[4],result[4];
        for(unsigned phase=0;phase<4;++phase){const uint32_t yy=y+phase/2,xx=x+phase%2;a[phase]=linear16_unpack14(dcg+size_t(yy)*v.stride_dcg,xx);b[phase]=unpack_lofic(lofic+size_t(yy)*v.stride_lofic,xx);}
        if(!fuse_linear16_cell(a,b,p,result))return false;
        const size_t pos=size_t(y)*v.width+x;out[pos]=result[0];out[pos+1]=result[1];out[pos+v.width]=result[2];out[pos+v.width+1]=result[3];
    }
    return true;
}
}
