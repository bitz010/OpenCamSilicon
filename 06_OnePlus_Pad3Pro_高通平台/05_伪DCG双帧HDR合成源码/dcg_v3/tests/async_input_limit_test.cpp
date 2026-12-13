#include <atomic>
#include <vector>
#include <cstdint>
#include <string>
static std::atomic<size_t> inputPixelCount{4};
static void inputPixels(std::vector<uint16_t>& out){out.assign(inputPixelCount.load(),100);}
#define DCG_ASYNC_HOST_RAW_READ(handle,out) inputPixels(out)
namespace dcg {struct SafeInput;}
static void observeInputSafety(const std::string&,const dcg::SafeInput*);
#define DCG_ASYNC_HOST_SAFETY(state,safety) observeInputSafety(state,safety)
#define main priorAsyncMain
#include "async_capture_test.cpp"
#undef main
static double actualInputScale=1;
static dcg::SafeInput observedSafety;
static bool safetyObserved=false;
static void observeInputSafety(const std::string& state,const dcg::SafeInput* safety){if(state=="fused"){assert(safety);observedSafety=*safety;safetyObserved=true;}}
struct SubmittedInput {int iso;int64_t exposure,duration;};
static std::vector<SubmittedInput> inputs;
static std::atomic<int> heldBuffers{0},peakBuffers{0};
static int submittedLimited(const camera3_device_t* device,camera3_capture_request_t* request){
 inputs.push_back({md.value<int32_t>(request->settings,TAG_ISO,0),md.value<int64_t>(request->settings,TAG_EXPOSURE,0),md.value<int64_t>(request->settings,TAG_DURATION,0)});
 int ret=fakeProcess(device,request);if(!ret&&(!request->output_buffers[0].buffer||!*request->output_buffers[0].buffer)){int n=++heldBuffers;assert(n<=8);int old=peakBuffers;while(n>old&&!peakBuffers.compare_exchange_weak(old,n)){};}return ret;
}
static void returnLimited(const camera3_callback_ops_t* cb,uint32_t count,const camera3_stream_buffer_t* const* buffers){frameworkReturn(cb,count,buffers);assert((heldBuffers-=int(count))>=0);}
static void resultLimited(const camera3_callback_ops_t* cb,const camera3_capture_result_t* result){frameworkResult(cb,result);for(uint32_t i=0;i<result->num_output_buffers;++i)if(result->output_buffers[i].buffer&&*result->output_buffers[i].buffer)assert(--heldBuffers>=0);}
static void emitLimited(const std::shared_ptr<CaptureContext>& c,uint32_t frame,const camera_metadata_t* settings,camera3_stream_t& stream,buffer_handle_t handle){
 auto metadata=md.copy(settings);if(actualInputScale!=1){int64_t reported=std::llround(md.value<int64_t>(metadata,TAG_EXPOSURE,0)*actualInputScale);md.put(metadata,TAG_EXPOSURE,&reported,1);}camera3_notify_msg_t shutter{};shutter.type=2;shutter.message.shutter.frame_number=frame;shutter.message.shutter.timestamp=1000000000+uint64_t(frame)*33333333;notifyHook(c->callbacks,&shutter);
 camera3_stream_buffer_t buffer{&stream,&handle,0,-1,-1};camera3_capture_result_t result{};result.frame_number=frame;result.result=metadata;result.partial_result=2;result.num_output_buffers=1;result.output_buffers=&buffer;resultHook(c->callbacks,&result);md.free(metadata);
}
static void finishLimited(const std::shared_ptr<CaptureContext>& c,uint32_t frame,camera3_stream_t& stream,buffer_handle_t low,buffer_handle_t high,bool expectError=false){for(uint32_t internal:{frame,frame+1}){camera_metadata_t* settings;{std::lock_guard<std::mutex> lock(c->async->mutex);settings=md.copy(c->async->frames.at(internal)->settings);}emitLimited(c,internal,settings,stream,internal==frame?low:high);md.free(settings);}settle(*c);assert(seen.back().error==expectError&&heldBuffers==0);}
static int configureLimited(const camera3_device_t*,camera3_stream_configuration_t*){return 0;}
int main(){
 exposureMin=1000;exposureMax=1000000000;frameMax=1000000000;isoMin=100;isoMax=6400;
 nativeTimings.replace({{32,2,2,33333333},{32,4,2,16666667}},true,{{15,15},{30,30},{60,60},{15,30}});
 camera3_device_ops_t ops{};ops.process_capture_request=submittedLimited;ops.flush=fakeFlush;ops.configure_streams=configureLimited;camera3_device_t device{};device.ops=&ops;camera3_callback_ops_t callbacks{};
 auto c=std::make_shared<CaptureContext>();c->device=&device;c->originalOps=&ops;c->callbacks=&callbacks;c->originalCallbacks.process_capture_result=resultLimited;c->originalCallbacks.notify=frameworkNotify;c->originalCallbacks.return_stream_buffers=returnLimited;contexts[&device]=c;asyncStart(*c);
 camera3_stream_t full{},hd{};full.format=32;full.width=full.height=2;full.max_buffers=8;hd=full;hd.width=4;camera3_stream_t* current[]={&full};camera3_stream_configuration_t cfg{};cfg.num_streams=1;cfg.streams=current;
 auto settings=md.copy(nullptr);uint8_t ae=0;md.put(settings,TAG_AE,&ae,1);buffer_handle_t empty=nullptr;camera3_stream_buffer_t output{&full,&empty,0,-1,-1};camera3_capture_request_t request{};request.num_output_buffers=1;request.output_buffers=&output;request.settings=settings;dcg::Config config;config.enabled=true;config.isoLow=0;config.isoHigh=1600;native_handle_t handles[100]{};size_t handle=0;std::string error;
 auto pair=[&](int appIso,int64_t appTime,double ratio,bool missingIso=false,bool nullSettings=false,int64_t periodOverride=0,int fixedFps=0,bool rejectScaled=false){
 config.ratio=ratio;int64_t duration=periodOverride>0?periodOverride:2*c->timing.nativeMinNs;if(!nullSettings){if(missingIso)settings->entries.erase(TAG_ISO);else md.put(settings,TAG_ISO,&appIso,1);md.put(settings,TAG_EXPOSURE,&appTime,1);md.put(settings,TAG_DURATION,&duration,1);}if(fixedFps>0){int32_t fps[2]={fixedFps,fixedFps};md.put(settings,TAG_AE_FPS,fps,2);}else settings->entries.erase(TAG_AE_FPS);request.settings=nullSettings?nullptr:settings;request.frame_number+=1;uint32_t first=c->sequence;const size_t n=inputs.size();assert(asyncSubmit(*c,request,config,error)==0);assert(inputs.size()==n+2);
 const int expectedIso=appIso<=0?100:std::max(100,std::min(1600,appIso));const int64_t ceiling=std::max(c->timing.nativeMinNs,(duration+1)/2)-100000;const auto& low=inputs[n];const auto& high=inputs[n+1];assert(low.iso==expectedIso&&high.iso==1600);assert(low.exposure>=exposureMin&&high.exposure>=exposureMin&&low.exposure<=ceiling&&high.exposure<=ceiling);if(config.exposureMode==dcg::ExposureMode::Ratio)assert(std::abs(double(high.exposure)/low.exposure/ratio-1)<.0001);else {assert(low.exposure==std::clamp(appTime,exposureMin,ceiling));assert(high.exposure==(config.exposureMode==dcg::ExposureMode::Max?ceiling:std::clamp(config.exposureHighNs,exposureMin,ceiling)));}assert(low.duration==high.duration&&low.duration+high.duration>=duration);
 if(appIso==500&&appTime==1000000)assert(low.exposure==appTime&&low.iso==500);
 if(!nullSettings){assert(md.value<int32_t>(c->lastSettings,TAG_ISO,0)==(missingIso?0:appIso));assert(md.value<int64_t>(c->lastSettings,TAG_EXPOSURE,0)==appTime);}
 const auto submittedConfig=config;config.exposureMode=dcg::ExposureMode::Max;config.exposureHighNs=42;config.ratio=9;
 const auto fusedBefore=c->fusedFrames;safetyObserved=false;actualInputScale=rejectScaled?1.5:1;
 finishLimited(c,first,*output.stream,&handles[handle],&handles[handle+1],rejectScaled);actualInputScale=1;if(rejectScaled){assert(c->fusedFrames==fusedBefore&&!safetyObserved);config=submittedConfig;handle+=2;return;}config=submittedConfig;assert(safetyObserved&&observedSafety.requestedIso==(missingIso?0:appIso)&&observedSafety.requestedNs==appTime&&observedSafety.appliedIso==expectedIso&&observedSafety.appliedNs==low.exposure);if(appIso==3200)assert(observedSafety.limited&&!observedSafety.reason.empty());if(appIso==500&&appTime==1000000&&!(config.exposureMode==dcg::ExposureMode::Manual&&config.exposureHighNs>ceiling))assert(!observedSafety.limited);handle+=2;
 };
 for(auto stream:{&full,&hd}){inputPixelCount=stream->width*stream->height;current[0]=stream;output.stream=stream;assert(configureHook(&device,&cfg)==0);pair(3200,1000000000LL/14,.5);pair(3200,1000000000LL/14,.5,false,true);pair(500,1000000,.5);pair(500,1000000,.5,false,true);pair(0,1000000000LL/14,2);pair(-1,1000000000LL/14,2);pair(0,1000000,4,true);pair(3200,1000000000LL/14,10);pair(3200,1000000000LL/14,.1);pair(500,1000000,2);}
 // HD15 must offer a33ms phase slot, then tighten immediately on HD30.
 inputPixelCount=8;current[0]=&hd;output.stream=&hd;assert(configureHook(&device,&cfg)==0);
 pair(500,33333333,1,false,false,66666667);assert(inputs[inputs.size()-2].exposure==33233334);
 pair(500,33333333,1,false,false,33333333,15);assert(inputs[inputs.size()-2].exposure==16566667);
 pair(500,33333333,1,false,false,33333333);assert(inputs[inputs.size()-2].exposure==16566667);
 pair(500,33333333,2,false,false,66666667);assert(inputs[inputs.size()-2].exposure==16616667);
 for(int fps:{15,24,30}){int64_t period=1000000000LL/fps;config.exposureMode=dcg::ExposureMode::Manual;config.exposureHighNs=8333333;pair(500,1000000,10,false,false,period);pair(500,1000000,10,false,true,period);config.exposureHighNs=1000000000;pair(500,1000000,10,false,false,period);assert(observedSafety.limited&&observedSafety.reason.find("T2 ")!=std::string::npos);config.exposureMode=dcg::ExposureMode::Max;pair(500,1000000,.1,false,false,period);pair(500,1000000,.1,false,true,period);}
 config.exposureMode=dcg::ExposureMode::Manual;config.exposureHighNs=8333333;pair(500,1000000,10,false,false,33333333,0,true);
 config.exposureMode=dcg::ExposureMode::Max;pair(500,1000000,.1,false,false,33333333,0,true);
 config.exposureMode=dcg::ExposureMode::Ratio;pair(500,1000000,2,false,false,33333333,0,true);
 // The serial explicit-buffer fallback must use the same limits and preserve
 // the original request settings; it owns only one framework output lease.
 inputPixelCount=4;output.stream=&full;current[0]=&full;assert(configureHook(&device,&cfg)==0);hostConfig=config;hostConfig.ratio=.5;int appIso=3200;int64_t longTime=1000000000LL/14;md.put(settings,TAG_ISO,&appIso,1);md.put(settings,TAG_EXPOSURE,&longTime,1);int64_t serialPeriod=66666666;md.put(settings,TAG_DURATION,&serialPeriod,1);buffer_handle_t explicitHandle=&handles[handle++];output.buffer=&explicitHandle;request.settings=settings;request.frame_number=900;heldBuffers=1;const size_t before=inputs.size();duringSubmit=[&](camera3_capture_request_t* native){emitLimited(c,native->frame_number,native->settings,*native->output_buffers[0].stream,*native->output_buffers[0].buffer);};assert(processHook(&device,&request)==0);duringSubmit={};assert(inputs.size()==before+2&&inputs[before].iso==1600&&inputs[before].exposure<=33233333&&!seen.back().error&&heldBuffers==0);assert(md.value<int64_t>(settings,TAG_EXPOSURE,0)==longTime&&md.value<int32_t>(settings,TAG_ISO,0)==3200);
 for(auto mode:{dcg::ExposureMode::Manual,dcg::ExposureMode::Max}){hostConfig.exposureMode=mode;hostConfig.exposureHighNs=8333333;hostConfig.ratio=10;int validIso=500;int64_t validTime=1000000;md.put(settings,TAG_ISO,&validIso,1);md.put(settings,TAG_EXPOSURE,&validTime,1);request.frame_number++;heldBuffers=1;size_t n=inputs.size();duringSubmit=[&](camera3_capture_request_t* native){emitLimited(c,native->frame_number,native->settings,*native->output_buffers[0].stream,*native->output_buffers[0].buffer);};assert(processHook(&device,&request)==0);duringSubmit={};assert(inputs.size()==n+2&&inputs[n].exposure==validTime&&inputs[n+1].exposure==(mode==dcg::ExposureMode::Manual?8333333:33233333)&&!seen.back().error&&heldBuffers==0);request.frame_number++;heldBuffers=1;actualInputScale=1.5;const auto fusedBefore=c->fusedFrames;duringSubmit=[&](camera3_capture_request_t* native){emitLimited(c,native->frame_number,native->settings,*native->output_buffers[0].stream,*native->output_buffers[0].buffer);};assert(processHook(&device,&request)==0);duringSubmit={};actualInputScale=1;assert(seen.back().error&&heldBuffers==0&&c->fusedFrames==fusedBefore);}
 asyncStop(*c);contexts.clear();md.free(settings);printf("manual safety input tests PASS: full/HD ISO3200 + 1/14, missing/negative ISO fallback, ratio .1..10, following 500 and NULL inheritance, phase bounds, per-pair mode snapshot, buffer balance, manual/max serial parity, independent actual shutter/ceiling rejection\n");
}
