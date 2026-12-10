#pragma once
#include "../linear16/linear16.h"
#include <array>
#include <algorithm>
#include <cmath>
#include <cstdint>
namespace x17 {
// Estimate a transfer from unmodified sparse same-frame samples. No RAW NR.
// Admission limits are engineering guards, not sensor specifications.
struct AlignmentReport { bool calibrated=false,updated=false; uint32_t samples=0; };
struct SignalAlignment {
    bool valid=false; int32_t iso=-1; uint32_t frames=0;
    std::array<float,4> scales{},black{};
    void reset(){*this=SignalAlignment{};}
};
namespace alignment_detail {
struct Point { double x,y; };
inline bool fit(const Point* points,size_t n,double black_dcg,uint32_t lofic_bits,float& scale,float& black){
    if(n<32)return false;
    const double bit_scale=(lofic_bits==14u)?16.0:(lofic_bits==12u)?4.0:1.0;
    double slope=0,intercept=0,cut=1e30;
    for(unsigned pass=0;pass<3;++pass){
        double sx=0,sy=0,sxx=0,sxy=0;size_t used=0;
        for(size_t i=0;i<n;++i){auto p=points[i];if(pass&&std::abs(p.y-(slope*p.x+intercept))>cut)continue;sx+=p.x;sy+=p.y;sxx+=p.x*p.x;sxy+=p.x*p.y;++used;}
        if(used<32)return false;double variance=sxx-sx*sx/used;if(variance<64.*bit_scale*bit_scale*used)return false;
        const double next=(sxy-sx*sy/used)/variance,offset=(sy-next*sx)/used;
        if(!std::isfinite(next)||next<0.25||next>8192||!std::isfinite(offset))return false;
        slope=next;intercept=offset;double error=0;
        for(size_t i=0;i<n;++i){double e=points[i].y-(slope*points[i].x+intercept);if(pass&&std::abs(e)>cut)continue;error+=e*e;}
        double rms=std::sqrt(error/used);if(!std::isfinite(rms))return false;cut=std::max(8.,3.*rms);
        if(pass==2&&rms>std::max(32.,slope*2.))return false;
    }
    double estimated=(black_dcg-intercept)/slope;
    if(!std::isfinite(estimated)||estimated<32.*bit_scale||estimated>96.*bit_scale)return false;
    scale=float(slope);black=float(estimated);return true;
}
}
inline bool align_paired_linear16(const void* dcg,size_t dcg_bytes,const void* lofic,size_t lofic_bytes,
                                  int32_t iso,SignalAlignment& state,Linear16Push& output,AlignmentReport* report=nullptr){
    if(report)*report={};
    if(!dcg||!lofic||!validate_linear16_push(output))return false;
    const auto& layout=output.input;
    const uint32_t lofic_bits=linear16_lofic_bits(output);
    const double bit_scale=(lofic_bits==14u)?16.0:(lofic_bits==12u)?4.0:1.0;
    const auto unpack_l=(lofic_bits==14u)?linear16_unpack14:(lofic_bits==12u)?linear16_unpack12:linear16_unpack10;
    if(uint64_t(layout.stride_dcg)*layout.height>dcg_bytes||uint64_t(layout.stride_lofic)*layout.height>lofic_bytes)return false;
    if(state.iso!=iso){state.reset();state.iso=iso;}
    bool update=state.frames<3||state.frames%30==0;++state.frames;
    if(update){
        std::array<std::array<alignment_detail::Point,512>,4> points{};std::array<size_t,4> counts{};
        const auto* a=static_cast<const uint8_t*>(dcg);const auto* b=static_cast<const uint8_t*>(lofic);
        const uint32_t nx=std::min(128u,layout.width/2),ny=std::min(64u,layout.height/2);
        const double l_lo=68.0*bit_scale, l_hi=900.0*bit_scale;
        for(uint32_t j=0;j<ny;++j)for(uint32_t i=0;i<nx;++i){
            uint32_t x=2*((uint64_t(2*i+1)*(layout.width/2))/(2*nx)),y=2*((uint64_t(2*j+1)*(layout.height/2))/(2*ny));
            for(unsigned k=0;k<4;++k){const auto yy=y+k/2,xx=x+k%2;double d=linear16_unpack14(a+size_t(yy)*layout.stride_dcg,xx),l=unpack_l(b+size_t(yy)*layout.stride_lofic,xx);
                if(d>layout.fusion.black_dcg[k]+512&&d<14000&&l>l_lo&&l<l_hi&&counts[k]<points[k].size())points[k][counts[k]++]={l,d};}
        }
        bool okay=true;std::array<float,4> scales{},black{};
        for(unsigned k=0;k<4;++k)okay=alignment_detail::fit(points[k].data(),counts[k],layout.fusion.black_dcg[k],lofic_bits,scales[k],black[k])&&okay;
        if(okay){state.valid=true;state.scales=scales;state.black=black;if(report){report->updated=true;report->samples=uint32_t(*std::min_element(counts.begin(),counts.end()));}}
    }
    auto parameters=output.input;
    if(state.valid)for(unsigned k=0;k<4;++k){parameters.fusion.scale_dcg[k]=1;parameters.fusion.scale_lofic[k]=state.scales[k];parameters.fusion.black_lofic[k]=state.black[k];}
    Linear16Push next{};if(!make_linear16_push(parameters,output.output_black,next))return false;
    output=next;if(report)report->calibrated=state.valid;return true;
}
}
