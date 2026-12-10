#pragma once
#include "linear16.h"
#include <climits>

namespace x17 {
// Encoded common18 signal:0..262143. Only the final RAW16 is stored.
inline constexpr uint32_t integer18_white=262143;
inline constexpr int32_t integer18_one=4096; // Q12 calibration coefficient precision.
inline constexpr uint32_t integer18_weight_one=262144; // Q18 handover coordinate/weight.
struct alignas(16) Integer18Push {
 uint32_t width=0,height=0,stride_dcg=0,stride_lofic=0;
 int32_t offset_dcg_q12[4]{},offset_lofic_q12[4]{};
 int32_t gain_dcg_q12[4]{},gain_lofic_q12[4]{};
 int32_t transition_start[4]{},transition_end[4]{};
 uint32_t output_black18=16384,mode=0,reserved[2]{};
};
static_assert(sizeof(Integer18Push)==128);
static_assert(offsetof(Integer18Push,offset_dcg_q12)==16);
static_assert(offsetof(Integer18Push,gain_dcg_q12)==48);
static_assert(offsetof(Integer18Push,transition_start)==80);
static_assert(offsetof(Integer18Push,output_black18)==112);
// Half-up for signed values without overflow or implementation-defined shifts.
inline int32_t round_q12(int32_t value){
 const int32_t q=value/integer18_one,r=value%integer18_one;
 return q+(r>=2048?1:(r< -2048?-1:0));
}
inline uint16_t quantize_integer18(uint32_t encoded){
 return uint16_t(std::min(linear16_white,(std::min(encoded,integer18_white)+2u)>>2u));
}
inline bool validate_integer18_push(const Integer18Push& p,const char** why=nullptr){
 if(why)*why=nullptr;
 if(!p.width||!p.height||p.width%4||p.height%2||uint64_t(p.width)*p.height>UINT32_MAX/2u)return linear16_reject(why,"invalid integer18 output geometry");
 if(uint64_t(p.stride_dcg)<uint64_t(p.width)/4*7||uint64_t(p.stride_lofic)<uint64_t(p.width)/4*5||uint64_t(p.stride_dcg)*p.height>UINT32_MAX-3u||uint64_t(p.stride_lofic)*p.height>UINT32_MAX-3u)return linear16_reject(why,"invalid integer18 packed strides");
 if(!p.output_black18||p.output_black18>=integer18_white||p.output_black18%4||(p.mode&~linear16_dcg_only)||p.reserved[0]||p.reserved[1])return linear16_reject(why,"invalid integer18 output pedestal or mode");
 for(unsigned i=0;i<4;++i){
  if(p.transition_start[i]<0||p.transition_start[i]>=p.transition_end[i]||p.transition_end[i]>16383)return linear16_reject(why,"invalid integer18 handover");
  const int32_t gains[2]={p.gain_dcg_q12[i],p.gain_lofic_q12[i]},offsets[2]={p.offset_dcg_q12[i],p.offset_lofic_q12[i]};
  const int32_t maxima[2]={16383,1023};
  for(unsigned branch=0;branch<2;++branch){
   const int64_t product=int64_t(maxima[branch])*gains[branch];
   if(gains[branch]<=0||offsets[branch]<0||product>INT32_MAX)return linear16_reject(why,"integer18 coefficient product exceeds signed32-bit bound");
   const int64_t lo=-int64_t(offsets[branch]),hi=product-offsets[branch];
   if(lo<INT32_MIN||hi>INT32_MAX||round_q12(int32_t(lo))< -int32_t(integer18_white)||round_q12(int32_t(hi))>int32_t(integer18_white))return linear16_reject(why,"integer18 blend exceeds signed18-bit difference bound");
  }
 }
 return true;
}
// Calibrations are host metadata. No floating point enters the GPU push ABI.
// Each coefficient maps one input code to normalized common18 signal units.
inline bool make_integer18_push(const Linear16Push& source,Integer18Push& out,const char** why=nullptr){
 if(!validate_linear16_push(source,why))return false;
 Integer18Push p{};p.width=source.input.width;p.height=source.input.height;p.stride_dcg=source.input.stride_dcg;p.stride_lofic=source.input.stride_lofic;
 p.output_black18=source.output_black*4u;p.mode=source.reserved[0];
 const auto& f=source.input.fusion;
 for(unsigned i=0;i<4;++i){
  if(std::floor(f.transition_start[i])!=f.transition_start[i]||std::floor(f.transition_end[i])!=f.transition_end[i])return linear16_reject(why,"integer18 requires integer RAW14 transition codes");
  p.transition_start[i]=int32_t(f.transition_start[i]);p.transition_end[i]=int32_t(f.transition_end[i]);
  const double scales[2]={f.scale_dcg[i],f.scale_lofic[i]},blacks[2]={f.black_dcg[i],f.black_lofic[i]};
  for(unsigned branch=0;branch<2;++branch){
   const double gain=std::floor(scales[branch]*4.0/source.radiance_per_code*integer18_one+0.5);
   const double offset=std::floor(blacks[branch]*gain+0.5);
   if(!std::isfinite(gain)||gain<1||gain>INT32_MAX||!std::isfinite(offset)||offset<0||offset>INT32_MAX)return linear16_reject(why,"unrepresentable integer18 coefficient");
   if(branch==0){p.gain_dcg_q12[i]=int32_t(gain);p.offset_dcg_q12[i]=int32_t(offset);}else{p.gain_lofic_q12[i]=int32_t(gain);p.offset_lofic_q12[i]=int32_t(offset);}
  }
 }
 if(!validate_integer18_push(p,why))return false;
 out=p;return true;
}
inline int32_t integer18_smooth_weight(uint32_t t){
 t=std::min(t,integer18_weight_one);
 const uint64_t numerator=uint64_t(t)*t*(3*integer18_weight_one-2*t);
 return int32_t((numerator+(uint64_t(1)<<35))>>36);
}
inline int32_t integer18_weight(const uint16_t* dcg,const Integer18Push& p){
 if(p.mode&linear16_dcg_only)return 0;
 uint32_t t=0;
 for(unsigned i=0;i<4;++i){const int32_t start=p.transition_start[i],end=p.transition_end[i];const uint32_t position=uint32_t(std::clamp(int32_t(dcg[i])-start,0,end-start));t=std::max(t,position*integer18_weight_one/uint32_t(end-start));}
 return integer18_smooth_weight(t);
}
inline int32_t round_blend18(int64_t value){
 const int64_t half=integer18_weight_one/2;
 return int32_t(value>=0?(value+half)/integer18_weight_one:-((-value+half-1)/integer18_weight_one));
}
inline bool fuse_integer18_cell(const uint16_t* dcg,const uint16_t* lofic,const Integer18Push& p,uint16_t* out,int32_t* encoded18=nullptr){
 if(!dcg||!lofic||!out||!validate_integer18_push(p))return false;
 for(unsigned i=0;i<4;++i)if(dcg[i]>16383||lofic[i]>1023)return false;
 const int32_t weight=integer18_weight(dcg,p);
 uint16_t result[4];int32_t common[4];
 for(unsigned i=0;i<4;++i){
  const int32_t a=round_q12(int32_t(dcg[i])*p.gain_dcg_q12[i]-p.offset_dcg_q12[i]);
  const int32_t b=round_q12(int32_t(lofic[i])*p.gain_lofic_q12[i]-p.offset_lofic_q12[i]);
  const int32_t signal=a+round_blend18(int64_t(b-a)*weight);
  common[i]=std::clamp(signal+int32_t(p.output_black18),0,int32_t(integer18_white));
  result[i]=quantize_integer18(uint32_t(common[i]));
 }
 std::copy(result,result+4,out);if(encoded18)std::copy(common,common+4,encoded18);return true;
}
inline bool fuse_integer18_packed(const uint8_t* dcg,size_t dcg_bytes,const uint8_t* lofic,size_t lofic_bytes,const Linear16Push& source,uint16_t* out,size_t output_pixels){
 Integer18Push p{};if(!dcg||!lofic||!out||!make_integer18_push(source,p))return false;
 if(uint64_t(p.stride_dcg)*p.height>dcg_bytes||uint64_t(p.stride_lofic)*p.height>lofic_bytes||uint64_t(p.width)*p.height>output_pixels)return false;
 const auto overlaps=[](const void*a,size_t an,const void*b,size_t bn){auto av=reinterpret_cast<uintptr_t>(a),bv=reinterpret_cast<uintptr_t>(b);return av<=bv?bv-av<an:av-bv<bn;};
 const size_t output_bytes=size_t(p.width)*p.height*2;if(overlaps(out,output_bytes,dcg,dcg_bytes)||overlaps(out,output_bytes,lofic,lofic_bytes))return false;
 for(uint32_t y=0;y<p.height;y+=2)for(uint32_t x=0;x<p.width;x+=2){uint16_t a[4],b[4],result[4];for(unsigned i=0;i<4;++i){uint32_t yy=y+i/2,xx=x+i%2;a[i]=linear16_unpack14(dcg+size_t(yy)*p.stride_dcg,xx);b[i]=linear16_unpack10(lofic+size_t(yy)*p.stride_lofic,xx);}if(!fuse_integer18_cell(a,b,p,result))return false;size_t pos=size_t(y)*p.width+x;out[pos]=result[0];out[pos+1]=result[1];out[pos+p.width]=result[2];out[pos+p.width+1]=result[3];}
 return true;
}
}
