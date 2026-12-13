#include <android/log.h>
#include <dlfcn.h>
#include <sys/mman.h>
#include <unistd.h>
#include <cstring>
#include <memory>
#include <string>
#include <vector>
#include "abi.h"
#include "metadata.h"
#include "timing.h"
constexpr uint32_t TAG_CONTROL_MODE=ACAMERA_CONTROL_MODE, TAG_AE_FPS=ACAMERA_CONTROL_AE_TARGET_FPS_RANGE;
// NDK r29 omits the public name for this stable AOSP metadata tag. Its wire
// value is also verified as c0008 in audit/2026-10-19/camera-current.txt.
constexpr uint32_t TAG_MAX_INPUT_STREAMS=ACAMERA_REQUEST_START+8;
static dcg::TimingCatalog nativeTimings;
#include "timing_metadata.inc"
#define LOG(...) __android_log_print(ANDROID_LOG_INFO,"DCG_V3",__VA_ARGS__)
#ifdef DCG_STAGING
#define DCG_DONOR "/vendor/lib64/camera/com.qti.sensor.imx363.so"
#else
#define DCG_DONOR "/vendor/lib64/libdcg_provider_real.so"
#endif
#include "opaque_status.h"
struct Metadata { std::vector<uint8_t> data; };
using ListFn=Status(*)(void*,std::vector<std::string>*);
using GetFn=Status(*)(void*,const std::string&,std::shared_ptr<void>*);
using CharFn=Status(*)(void*,Metadata*);
using OpenFn=Status(*)(void*,const std::shared_ptr<void>&,std::shared_ptr<void>*);
static ListFn origList;
static GetFn origGet;
static CharFn origChar;
static OpenFn origOpen;
static std::weak_ptr<void> virtualDevice;
static bool isVirtual(void* p){auto live=virtualDevice.lock();return live&&live.get()==p;}
static uintptr_t shadow[32];
static bool installCapture(void* session,const std::shared_ptr<void>& owner);
static float nativeBlack[4]={0,0,0,0};
static float nativeWhite=0;
static int partialCount=1;
static int64_t exposureMin=0,exposureMax=0,frameMax=0;
static int isoMin=0,isoMax=0;
static Status chars(void* p,Metadata* m) {
    Status s=origChar(p,m);
#ifndef DCG_BASELINE
    if(!isVirtual(p)||!m||m->data.empty()||!md.find)return s;
    auto original=(camera_metadata_t*)m->data.data();
    camera_metadata_entry_t e{};
    if(md.find(original,TAG_BLACK,&e)==0&&e.count==4)for(int i=0;i<4;++i)nativeBlack[i]=e.data.i32[i];
    nativeWhite=md.value<int32_t>(original,TAG_WHITE,0);
    partialCount=md.value<int32_t>(original,TAG_PARTIAL_COUNT,1);
    if(md.find(original,TAG_EXPOSURE_RANGE,&e)==0&&e.count==2){exposureMin=e.data.i64[0];exposureMax=e.data.i64[1];}
    frameMax=md.value<int64_t>(original,TAG_MAX_DURATION,0);
    if(md.find(original,TAG_ISO_RANGE,&e)==0&&e.count==2){isoMin=e.data.i32[0];isoMax=e.data.i32[1];}
    // Only advertise RAW16 for this virtual camera. Physical cameras untouched.
    auto copy=md.copy(original); if(!copy)return s;
    std::string timingError;
    if(!patchVirtualTiming(true,original,copy,ACAMERA_SCALER_AVAILABLE_MIN_FRAME_DURATIONS,ACAMERA_CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES,nativeTimings,timingError)) {
        LOG("virtual timing characteristics rejected: %s",timingError.c_str());md.free(copy);return s;
    }
    if(!patchVirtualCapabilities(true,original,copy,ACAMERA_REQUEST_AVAILABLE_CAPABILITIES,ACAMERA_INFO_SUPPORTED_HARDWARE_LEVEL,ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS,TAG_MAX_INPUT_STREAMS,timingError)) {
        LOG("virtual capability characteristics rejected: %s",timingError.c_str());md.free(copy);return s;
    }
    const uint32_t streamTags[]={ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS,
      ACAMERA_SCALER_AVAILABLE_MIN_FRAME_DURATIONS,ACAMERA_SCALER_AVAILABLE_STALL_DURATIONS};
    for(auto tag:streamTags)if(md.find(copy,tag,&e)==0){
        if(e.type==1){std::vector<int32_t> v;for(size_t i=0;i+3<e.count;i+=4)if(e.data.i32[i]!=37&&e.data.i32[i]!=38)v.insert(v.end(),e.data.i32+i,e.data.i32+i+4);md.put(copy,tag,v.data(),v.size());}
        else if(e.type==3){std::vector<int64_t> v;for(size_t i=0;i+3<e.count;i+=4)if(e.data.i64[i]!=37&&e.data.i64[i]!=38)v.insert(v.end(),e.data.i64+i,e.data.i64+i+4);md.put(copy,tag,v.data(),v.size());}
    }
    int32_t zero[4]={},white=65535;md.put(copy,TAG_BLACK,zero,4);md.put(copy,TAG_WHITE,&white,1);
    m->data.assign((uint8_t*)copy,(uint8_t*)copy+md.size(copy));md.free(copy);
#endif
    return s;
}
static Status openDevice(void* p,const std::shared_ptr<void>& cb,std::shared_ptr<void>* out) {
    Status s=origOpen(p,cb,out);
    if(isVirtual(p) && out && out->get() && opaqueStatusOk(s)) {
        if(!installCapture(out->get(),*out)) {
            // No request was exposed to the framework. A stock destructor can
            // safely close this fresh session after a failed atomic install.
            out->reset();discardOpaqueStatus(s);
            return makeErrorStatus(6,"Camera9 session lifetime barrier unavailable");
        }
    }
    return s;
}
static void patchDevices() {
    static bool done=false; if(done)return;
    void* h=dlopen("/vendor/lib64/camx.device-impl.so",RTLD_NOW);
    auto v=(uintptr_t*)dlsym(h,"_ZTVN7android8hardware6camera6device14implementation12CameraDeviceE");
    if(!v){LOG("ERROR device vtable missing");return;}
    long ps=sysconf(_SC_PAGESIZE);
    uintptr_t start=(uintptr_t)v&~(uintptr_t(ps)-1);
    if(mprotect((void*)start,ps*2,PROT_READ|PROT_WRITE)){LOG("ERROR mprotect");return;}
    origChar=(CharFn)v[8]; origOpen=(OpenFn)v[12];
    v[8]=(uintptr_t)&chars; v[12]=(uintptr_t)&openDevice;
    done=true;
}
static Status getList(void* p,std::vector<std::string>* list) {
    Status s=origList(p,list);
    const std::string name="device@1.1/vendor_qti/9";
    if(list){bool exists=false;for(auto& n:*list)exists|=n==name;if(!exists)list->push_back(name);}
    return s;
}
static Status getDevice(void* p,const std::string& name,std::shared_ptr<void>* out) {
    if(name=="device@1.1/vendor_qti/9") {
        Status s=origGet(p,std::string("device@1.1/vendor_qti/0"),out);
        if(out&&out->get()){virtualDevice=*out;patchDevices();}
        return s;
    }
    return origGet(p,name,out);
}
extern "C" __attribute__((visibility("default")))
void _ZN7android8hardware6camera8provider14implementation14CameraProviderC1Ev(void* p) {
    LOG("provider v3 loading %s",DCG_DONOR);
    if(!md.load()){LOG("FATAL metadata API unavailable");abort();}
    void* h=dlopen(DCG_DONOR,RTLD_NOW|RTLD_GLOBAL);
    auto ctor=h?(void(*)(void*))dlsym(h,"_ZN7android8hardware6camera8provider14implementation14CameraProviderC1Ev"):nullptr;
    if(!ctor){LOG("FATAL donor: %s",dlerror());abort();}
    ctor(p);auto v=*(uintptr_t**)p;
    origList=(ListFn)v[8];origGet=(GetFn)v[9];
    shadow[0]=v[-2];shadow[1]=v[-1];
    for(int i=0;i<16;++i)shadow[i+2]=v[i];
    shadow[10]=(uintptr_t)&getList;shadow[11]=(uintptr_t)&getDevice;
    *(uintptr_t**)p=shadow+2;
}
extern "C" __attribute__((visibility("default")))
void _ZN7android8hardware6camera8provider14implementation14CameraProviderC2Ev(void* p) {
    _ZN7android8hardware6camera8provider14implementation14CameraProviderC1Ev(p);
}
#ifdef DCG_BASELINE
static bool installCapture(void* session,const std::shared_ptr<void>&) { LOG("baseline Camera9 open session=%p; no capture/sensor hooks",session);return true; }
#else
#include "capture.inc"
#endif
