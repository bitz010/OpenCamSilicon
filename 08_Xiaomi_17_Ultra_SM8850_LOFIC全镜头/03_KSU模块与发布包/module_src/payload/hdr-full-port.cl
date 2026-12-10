
// SPDX-License-Identifier: Apache-2.0
// OpenCL 1.2. Packed inputs are immutable; output is uint16 BGGR Bayer.
#pragma OPENCL FP_CONTRACT OFF

typedef struct {
    float4 black14, ratios;
    float outputBlack, outputWhite, mergeStart, inverseMergeWidth;
    float toneStart, toneWidth, signalWhite, dcgWhite;
    uint width, height, stride14, stride10;
    float black10, clip14, clip10, blendPower;
    uint source;
    float recovery, loficScale;
    uint version;
    float4 sensorNeutral;
} Calibration;

float siteValue(float4 v,uint site){
    return (site&2u)?((site&1u)?v.w:v.z):((site&1u)?v.y:v.x);
}
int mirror(int x,int size){
    if(x>=0&&x<size)return x;
    int q=abs(x)%(2*(size-1));return q<size?q:2*(size-1)-q;
}
float4 unpack14(__global const uchar* p){
    uint tail=(uint)p[4]|((uint)p[5]<<8)|((uint)p[6]<<16);
    return convert_float4((convert_uint4(vload4(0,p))<<6)|(((uint4)(tail)>>(uint4)(0,6,12,18))&63u));
}
float4 unpack10(__global const uchar* p){
    return convert_float4((convert_uint4(vload4(0,p))<<2)|(((uint4)(p[4])>>(uint4)(0,2,4,6))&3u));
}
float code14(__global const uchar* raw,int x,int y,Calibration c){
    x=mirror(x,(int)c.width);y=mirror(y,(int)c.height);
    __global const uchar* p=raw+y*c.stride14+(x/4)*7;
    uint tail=(uint)p[4]|((uint)p[5]<<8)|((uint)p[6]<<16);
    return (float)(((uint)p[x&3]<<6)|((tail>>((x&3)*6))&63u));
}
float code10(__global const uchar* raw,int x,int y,Calibration c){
    x=mirror(x,(int)c.width);y=mirror(y,(int)c.height);
    __global const uchar* p=raw+y*c.stride10+(x/4)*5;
    return (float)(((uint)p[x&3]<<2)|(((uint)p[4]>>((x&3)*2))&3u));
}
float matched14(__global const uchar* raw,int x,int y,Calibration c){
    uint site=((uint)y&1u)*2u+((uint)x&1u);
    return fmax(code14(raw,x,y,c)-siteValue(c.black14,site),0.0f);
}
float green14(__global const uchar* raw,int x,int y,Calibration c){
    return .25f*(matched14(raw,x-1,y,c)+matched14(raw,x+1,y,c)+
                 matched14(raw,x,y-1,c)+matched14(raw,x,y+1,c));
}
typedef struct {float value;uint valid;float exhaustion;} Green;
Green green10(__global const uchar* raw,int x,int y,Calibration c){
    float l=code10(raw,x-1,y,c),r=code10(raw,x+1,y,c);
    float u=code10(raw,x,y-1,c),d=code10(raw,x,y+1,c);
    float horizontal=(y&1)?c.ratios.z:c.ratios.y;
    float vertical=(y&1)?c.ratios.y:c.ratios.z;
    float width=fmax(4.0f,.05f*(c.clip10-c.black10));
    float t=clamp((fmax(fmax(l,r),fmax(u,d))-c.clip10+width)/width,0.0f,1.0f);
    Green result={.25f*((fmax(l-c.black10,0.0f)+fmax(r-c.black10,0.0f))*horizontal+
                        (fmax(u-c.black10,0.0f)+fmax(d-c.black10,0.0f))*vertical),
                  (uint)(l<c.clip10&&r<c.clip10&&u<c.clip10&&d<c.clip10),t*t*(3.0f-2.0f*t)};
    return result;
}
float peak4(float4 v){return fmax(fmax(v.x,v.y),fmax(v.z,v.w));}
float handover(float primaryPeak,float shortPeak,Calibration c){
    float t=clamp((primaryPeak-c.mergeStart)*c.inverseMergeWidth,0.0f,1.0f);
    float weight=t*t*(3.0f-2.0f*t);
    if(c.blendPower!=1.0f)weight=pow(weight,c.blendPower);
    if(primaryPeak>=c.clip14)weight=1.0f;
    float shortWhite=(1023.0f-c.black10)*peak4(c.ratios);
    if(shortPeak>=c.clip10&&(primaryPeak<c.clip14||shortWhite<=c.dcgWhite))weight=0.0f;
    return weight;
}
float logOnePlus(float x){
    if(x<=0.0625f){float s=-1.0f/6.0f;s=.2f+x*s;s=-.25f+x*s;s=1.0f/3.0f+x*s;s=-.5f+x*s;return x*(1.0f+x*s);}
    return log(1.0f+x);
}
float toneGain(float guide,Calibration c){
    if(c.toneWidth<=0.0f||guide<=c.toneStart)return 1.0f;
    return (c.toneStart+c.toneWidth*logOnePlus((guide-c.toneStart)/c.toneWidth))/guide;
}
float4 mapSignal(float4 signal,float2 green,Calibration c){
    float colorPeak=fmax(1.0f,fmax(signal.x/fmax(green.x,1.0f),signal.w/fmax(green.y,1.0f)));
    return signal*(float4)(toneGain(green.x*colorPeak,c),toneGain(signal.y*colorPeak,c),
                          toneGain(signal.z*colorPeak,c),toneGain(green.y*colorPeak,c));
}
typedef struct {float4 signal;uchar4 flags;} Cell;
Cell fuseCell(__global const uchar* a,__global const uchar* b,int x,int y,
              float4 av,float4 bv,Calibration c){
    float4 primary=av-c.black14;
    Cell result={primary,(uchar4)(0)};
    if(c.source==1u||(c.source==0u&&c.recovery<=0.0f))return result;
    if(c.source==0u&&peak4(primary)<=c.toneStart&&peak4(av)<c.clip14)return result;
    float4 exposed=(bv-c.black10)*c.loficScale;
    // Normalize the adjusted input to the common radiance scale before blending.
    float normalization=c.source==0u?1.0f/c.loficScale:1.0f;
    float4 companion=exposed*normalization*c.ratios;
    float weight=c.source==2u?1.0f:handover(peak4(av),peak4(bv),c);
    float4 fused=primary+weight*(companion-primary),mapped=fused;
    if(c.source==0u&&c.loficScale<1.0f){
        float4 base=primary,shortSignal=companion;
        // Both inputs use the same increasing highlight curve before handover.
        if(c.toneWidth>0.0f){
            if(weight<1.0f&&peak4(primary)>c.toneStart){
                base=mapSignal(primary,(float2)(green14(a,x,y,c),green14(a,x+1,y+1,c)),c);
                result.flags.x=4;result.flags.w=4;
            }
            if(weight>0.0f&&peak4(companion)>c.toneStart){
                shortSignal=mapSignal(companion,(float2)(green10(b,x,y,c).value,green10(b,x+1,y+1,c).value),c);
                result.flags.x=4;result.flags.w=4;
            }
        }
        mapped=base+weight*(shortSignal-base);
    }
    else if(c.toneWidth>0.0f&&peak4(fused)>c.toneStart){
        float2 green;
        if(weight>=1.0f)green=(float2)(green10(b,x,y,c).value,green10(b,x+1,y+1,c).value)*c.loficScale;
        else{
            green=(float2)(green14(a,x,y,c),green14(a,x+1,y+1,c));
            if(weight>0.0f){
                float2 sg=(float2)(green10(b,x,y,c).value,green10(b,x+1,y+1,c).value)*c.loficScale;
                green+=weight*(sg-green);
            }
        }
        // Evaluate the same guide at each photosite, avoiding a 2x2 gain grid.
        // The color ratios also reserve headroom for saturated red or blue.
        float colorPeak=fmax(1.0f,fmax(fused.x/fmax(green.x,1.0f),fused.w/fmax(green.y,1.0f)));
        float4 gain=(float4)(toneGain(green.x*colorPeak,c),toneGain(fused.y*colorPeak,c),
                            toneGain(fused.z*colorPeak,c),toneGain(green.y*colorPeak,c));
        mapped*=gain;
        result.flags.x=gain.x<1.0f?4:0;result.flags.w=gain.w<1.0f?4:0;
    }
    result.signal=c.source==2u?mapped:primary+c.recovery*(mapped-primary);
    if(weight>0.0f){result.flags.x=4;result.flags.w=4;}
    return result;
}
void mergeRows(__global const uchar* a,__global const uchar* b,__global ushort* output,
               __global uchar* mask,Calibration c){
    uint g=get_global_id(0);if(g>=c.width*c.height/8u||c.version!=0x4e5a0700u)return;
    uint y=2u*(g/(c.width/4u)),x=4u*(g%(c.width/4u)),offset=y*c.width+x;
    float4 at=unpack14(a+y*c.stride14+(x/4u)*7u),ab=unpack14(a+(y+1u)*c.stride14+(x/4u)*7u);
    float4 bt=unpack10(b+y*c.stride10+(x/4u)*5u),bb=unpack10(b+(y+1u)*c.stride10+(x/4u)*5u);
    Cell left=fuseCell(a,b,(int)x,(int)y,(float4)(at.xy,ab.xy),(float4)(bt.xy,bb.xy),c);
    Cell right=fuseCell(a,b,(int)x+2,(int)y,(float4)(at.zw,ab.zw),(float4)(bt.zw,bb.zw),c);
    float scale=(c.outputWhite-c.outputBlack)/c.signalWhite;
    ushort4 top=convert_ushort4_rte(clamp((float4)(left.signal.xy,right.signal.xy)*scale+c.outputBlack,0.0f,c.outputWhite));
    ushort4 bottom=convert_ushort4_rte(clamp((float4)(left.signal.zw,right.signal.zw)*scale+c.outputBlack,0.0f,c.outputWhite));
    vstore4(top,0,output+offset);vstore4(bottom,0,output+offset+c.width);
    if(mask){
        ushort4 expectedTop=convert_ushort4_rte(clamp((at-c.black14.xyxy)*scale+c.outputBlack,0.0f,c.outputWhite));
        ushort4 expectedBottom=convert_ushort4_rte(clamp((ab-c.black14.zwzw)*scale+c.outputBlack,0.0f,c.outputWhite));
        int2 changedTop=abs(convert_int2(top.yw)-convert_int2(expectedTop.yw))>1;
        int2 changedBottom=abs(convert_int2(bottom.xz)-convert_int2(expectedBottom.xz))>1;
        vstore4((uchar4)(left.flags.x,changedTop.x?2:0,right.flags.x,changedTop.y?2:0),0,mask+offset);
        vstore4((uchar4)(changedBottom.x?2:0,left.flags.w,changedBottom.y?2:0,right.flags.w),0,mask+offset+c.width);
    }
}
__kernel void mergeRaw(__global const uchar* a,__global const uchar* b,__global ushort* output,Calibration c){
    mergeRows(a,b,output,(__global uchar*)0,c);
}
__kernel void mergeRawRange(__global const uchar* a,__global const uchar* b,__global ushort* output,
                            __global uchar* mask,Calibration c){
    mergeRows(a,b,output,mask,c);
}
int changedGreen(__global const uchar* mask,int x,int y,Calibration c){
    return (mask[mirror(y,(int)c.height)*c.width+mirror(x,(int)c.width)]&2u)!=0u;
}
float mergedGreen(__global const ushort* output,int x,int y,Calibration c){
    uint at=mirror(y,(int)c.height)*c.width+mirror(x,(int)c.width);
    return fmax(((float)output[at]-c.outputBlack)*c.signalWhite/(c.outputWhite-c.outputBlack),0.0f);
}
float stableRatio10(__global const uchar* raw,int x,int y,float center,Calibration c){
    float sumColor=0.0f,sumGreen=0.0f;
    uint site=((uint)y&1u)*2u+((uint)x&1u);
    for(int dy=-2;dy<=2;dy+=2)for(int dx=-2;dx<=2;dx+=2){
        if(dx!=0&&dy!=0)continue;
        Green green=green10(raw,x+dx,y+dy,c);
        float code=code10(raw,x+dx,y+dy,c);
        if(!green.valid||green.value<4.0f*fmin(c.ratios.y,c.ratios.z)||code>=c.clip10)continue;
        float w=fmin(center,green.value)/fmax(fmax(center,green.value),1.0f);w*=w;w*=w;
        if(dx==0&&dy==0)w*=2.0f;
        sumColor+=w*fmax(code-c.black10,0.0f)*siteValue(c.ratios,site);sumGreen+=w*green.value;
    }
    return sumGreen>0.0f?sumColor/sumGreen:0.0f;
}
// Only green sites are read from the output. R/B updates are race-free.
__kernel void repairHighlightColour(__global const uchar* a,__global const uchar* b,
    __global ushort* output,__global uchar* mask,Calibration c){
    uint g=get_global_id(0);if(g>=c.width*c.height/8u||c.version!=0x4e5a0700u||c.source!=0u||c.recovery<=0.0f)return;
    int y=2*(g/(c.width/4u)),x=4*(g%(c.width/4u));
    for(int cell=0;cell<2;cell++){
        int bx=x+2*cell,by=y;
        uint blueAt=by*c.width+bx,redAt=(by+1)*c.width+bx+1;
        int blue=(mask[blueAt]&4u)||changedGreen(mask,bx-1,by,c)||changedGreen(mask,bx+1,by,c)||
                  changedGreen(mask,bx,by-1,c)||changedGreen(mask,bx,by+1,c);
        int red=(mask[redAt]&4u)||changedGreen(mask,bx,by+1,c)||changedGreen(mask,bx+2,by+1,c)||
                 changedGreen(mask,bx+1,by,c)||changedGreen(mask,bx+1,by+2,c);
        mask[blueAt]=0;mask[redAt]=0;if(!blue&&!red)continue;
        float4 at=unpack14(a+by*c.stride14+(x/4)*7),ab=unpack14(a+(by+1)*c.stride14+(x/4)*7);
        float4 bt=unpack10(b+by*c.stride10+(x/4)*5),bb=unpack10(b+(by+1)*c.stride10+(x/4)*5);
        float4 av=cell?(float4)(at.zw,ab.zw):(float4)(at.xy,ab.xy);
        float4 bv=cell?(float4)(bt.zw,bb.zw):(float4)(bt.xy,bb.xy);
        float weight=handover(peak4(av),peak4(bv),c);
        for(int color=0;color<2;color++){
            if(!(color?red:blue))continue;
            int cx=bx+color,cy=by+color;uint at=cy*c.width+cx;
            float ratio=0.0f;
            if(weight<1.0f)ratio=matched14(a,cx,cy,c)/fmax(green14(a,cx,cy,c),1.0f);
            if(weight>0.0f){
                Green sg=green10(b,cx,cy,c);
                if(sg.value<4.0f*fmin(c.ratios.y,c.ratios.z))continue;
                float code=code10(b,cx,cy,c);
                float shortRatio=fmax(code-c.black10,0.0f)*(color?c.ratios.w:c.ratios.x)/sg.value;
                if(sg.valid&&code<c.clip10)shortRatio=stableRatio10(b,cx,cy,sg.value,c);
                else if(sg.exhaustion<=0.0f)continue;
                // Exhausted green cannot support excess red/blue chroma. Limit
                // only that excess; retain weaker measured color components.
                float neutral=color?c.sensorNeutral.w:c.sensorNeutral.x;
                shortRatio+=sg.exhaustion*(fmin(shortRatio,neutral)-shortRatio);
                ratio+=weight*(shortRatio-ratio);
            }
            float green=.25f*(mergedGreen(output,cx-1,cy,c)+mergedGreen(output,cx+1,cy,c)+
                               mergedGreen(output,cx,cy-1,c)+mergedGreen(output,cx,cy+1,c));
            output[at]=convert_ushort_rte(clamp(ratio*green*(c.outputWhite-c.outputBlack)/c.signalWhite+c.outputBlack,0.0f,c.outputWhite));
            mask[at]=1;
        }
    }
}

float4 postSignalWhite(Calibration c){
    float4 white=16383.0f-c.black14;
    if(c.recovery>0.0f)white=fmax(white,(1023.0f-c.black10)*c.ratios);
    white.y=white.z=fmax(white.y,white.z);
    return white;
}
float4 fuseForPost(float4 av,float4 bv,Calibration c){
    float4 primary=av-c.black14;
    if(c.recovery<=0.0f)return primary;
    float4 companion=(bv-c.black10)*c.ratios;
    float weight=handover(peak4(av),peak4(bv),c);
    // Preserve the complete measurement before appearance adjustments.
    return primary+weight*(companion-primary);
}
__kernel void mergeRawForPost(__global const uchar* a,__global const uchar* b,
    __global ushort* output,Calibration c){
    uint g=get_global_id(0);if(g>=c.width*c.height/8u||c.version!=0x4e5a0700u||c.source!=0u)return;
    uint y=2u*(g/(c.width/4u)),x=4u*(g%(c.width/4u)),offset=y*c.width+x;
    float4 at=unpack14(a+y*c.stride14+(x/4u)*7u),ab=unpack14(a+(y+1u)*c.stride14+(x/4u)*7u);
    float4 bt=unpack10(b+y*c.stride10+(x/4u)*5u),bb=unpack10(b+(y+1u)*c.stride10+(x/4u)*5u);
    float4 left=fuseForPost((float4)(at.xy,ab.xy),(float4)(bt.xy,bb.xy),c);
    float4 right=fuseForPost((float4)(at.zw,ab.zw),(float4)(bt.zw,bb.zw),c);
    float4 scale=(c.outputWhite-c.outputBlack)/postSignalWhite(c);
    ushort4 top=convert_ushort4_rte(clamp((float4)(left.xy*scale.xy,right.xy*scale.xy)+c.outputBlack,0.0f,c.outputWhite));
    ushort4 bottom=convert_ushort4_rte(clamp((float4)(left.zw*scale.zw,right.zw*scale.zw)+c.outputBlack,0.0f,c.outputWhite));
    vstore4(top,0,output+offset);vstore4(bottom,0,output+offset+c.width);
}

// ROM transport adapters only. The Lab kernels above run on the entire sensor
// raster so highlight neighborhoods are identical at every output crop edge.
__kernel void cropRaw(__global const ushort* full,__global ushort* output,
                      uint width,uint height,uint stride){
    uint g=get_global_id(0);if(g>=width*height)return;
    uint x=g%width,y=g/width;
    output[y*stride+x]=full[(y+(3072u-height)/2u)*4096u+x+(4096u-width)/2u];
}
__kernel void unpackDcg(__global const uchar* raw,__global ushort* output,
                        uint width,uint height,uint stride){
    uint g=get_global_id(0);if(g>=width*height/4u)return;
    uint x=4u*(g% (width/4u)),y=g/(width/4u);
    uint sx=x+(4096u-width)/2u,sy=y+(3072u-height)/2u;
    vstore4(convert_ushort4(unpack14(raw+sy*7168u+(sx/4u)*7u)),0,output+y*stride+x);
}



__kernel void mergeRawRangeFast(__global const uchar* a,__global const uchar* b,
        __global ushort* output,__global uchar* mask,Calibration c) {
    // Match the fixed Parameters values supplied by the ROM transport. Keep
    // sensor gain ratios, black levels and the user's HDR controls dynamic.
    c.source=0u;c.blendPower=1.0f;c.loficScale=1.0f;
    c.width=4096u;c.height=3072u;c.stride14=7168u;c.stride10=5120u;
    uint g=get_global_id(0);if(g>=4096u*3072u/8u||c.version!=0x4e5a0700u)return;
    uint y=(g>>10u)*2u,x=(g&1023u)*4u,offset=y*4096u+x;
    float4 at=unpack14(a+y*7168u+(x/4u)*7u);
    float4 ab=unpack14(a+(y+1u)*7168u+(x/4u)*7u);
    float4 primaryTop=at-c.black14.xyxy,primaryBottom=ab-c.black14.zwzw;
    bool dcgResult=c.source==1u || (c.source==0u && (c.recovery<=0.0f ||
        (fmax(peak4(primaryTop),peak4(primaryBottom))<=c.toneStart &&
         fmax(peak4(at),peak4(ab))<c.clip14)));
    if(dcgResult) {
        float scale=(c.outputWhite-c.outputBlack)/c.signalWhite;
        vstore4(convert_ushort4_rte(clamp(primaryTop*scale+c.outputBlack,0.0f,c.outputWhite)),0,output+offset);
        vstore4(convert_ushort4_rte(clamp(primaryBottom*scale+c.outputBlack,0.0f,c.outputWhite)),0,output+offset+4096u);
        vstore4((uchar4)(0),0,mask+offset);
        vstore4((uchar4)(0),0,mask+offset+4096u);
        return;
    }
    // Continue with the reference cell fusion using the DCG samples already
    // loaded above. Bright blocks must not decode the same packed data twice.
    float4 bt=unpack10(b+y*5120u+(x/4u)*5u);
    float4 bb=unpack10(b+(y+1u)*5120u+(x/4u)*5u);
    Cell left=fuseCell(a,b,(int)x,(int)y,(float4)(at.xy,ab.xy),(float4)(bt.xy,bb.xy),c);
    Cell right=fuseCell(a,b,(int)x+2,(int)y,(float4)(at.zw,ab.zw),(float4)(bt.zw,bb.zw),c);
    float scale=(c.outputWhite-c.outputBlack)/c.signalWhite;
    ushort4 top=convert_ushort4_rte(clamp((float4)(left.signal.xy,right.signal.xy)*scale+c.outputBlack,0.0f,c.outputWhite));
    ushort4 bottom=convert_ushort4_rte(clamp((float4)(left.signal.zw,right.signal.zw)*scale+c.outputBlack,0.0f,c.outputWhite));
    vstore4(top,0,output+offset);vstore4(bottom,0,output+offset+4096u);
    ushort4 expectedTop=convert_ushort4_rte(clamp(primaryTop*scale+c.outputBlack,0.0f,c.outputWhite));
    ushort4 expectedBottom=convert_ushort4_rte(clamp(primaryBottom*scale+c.outputBlack,0.0f,c.outputWhite));
    int2 changedTop=abs(convert_int2(top.yw)-convert_int2(expectedTop.yw))>1;
    int2 changedBottom=abs(convert_int2(bottom.xz)-convert_int2(expectedBottom.xz))>1;
    vstore4((uchar4)(left.flags.x,changedTop.x?2:0,right.flags.x,changedTop.y?2:0),0,mask+offset);
    vstore4((uchar4)(changedBottom.x?2:0,left.flags.w,changedBottom.y?2:0,right.flags.w),0,mask+offset+4096u);
}
