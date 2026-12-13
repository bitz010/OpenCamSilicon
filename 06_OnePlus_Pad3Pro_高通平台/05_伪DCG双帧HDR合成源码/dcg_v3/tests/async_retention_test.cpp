#ifndef DCG_RETAINED_RAW_BUFFERS
#define DCG_RETAINED_RAW_BUFFERS 4
#endif
#include <atomic>
static std::atomic<unsigned> retentionCheckpoint{0};
#define DCG_ASYNC_HOST_CAPACITY_WAIT(frame) (retentionCheckpoint=frame)
#define DCG_ASYNC_MAX_PAIRS 4
#define DCG_ASYNC_LEASE_CREDITS 1
#define main priorAsyncMain
#include "async_capture_test.cpp"
#undef main
static std::atomic<int> frameworkHeld{0},frameworkPeak{0},nativePending{0};
static std::atomic<bool> holdOutput{false},outputEntered{false};
static uint32_t nativeConfigured=8,frameworkLimit=8;
static bool configureFailure=false;
static std::vector<uint32_t> nativeConfigureInputs;
static int configured(const camera3_device_t*,camera3_stream_configuration_t* config){
 nativeConfigureInputs.push_back(config->streams[0]->max_buffers);
 if(configureFailure)return -EINVAL;
 for(uint32_t i=0;i<config->num_streams;++i)config->streams[i]->max_buffers=8;
 nativeConfigured=8;return 0;
}
static void heldChange(int delta){int current=frameworkHeld.fetch_add(delta)+delta;assert(current>=0&&current<=int(frameworkLimit));int old=frameworkPeak.load();while(current>old&&!frameworkPeak.compare_exchange_weak(old,current)){};}
static int submittedNative(const camera3_device_t* device,camera3_capture_request_t* request){
 // Independent hardware throttle, never enlarged by the advertised retention.
 if(nativePending>=int(nativeConfigured))return -EAGAIN;
 int ret=fakeProcess(device,request);if(!ret){++nativePending;heldChange(1);}return ret;
}
static void returned(const camera3_callback_ops_t* cb,uint32_t count,const camera3_stream_buffer_t* const* buffers){frameworkReturn(cb,count,buffers);heldChange(-int(count));}
static void delivered(const camera3_callback_ops_t* cb,const camera3_capture_result_t* result){outputEntered=true;while(holdOutput)std::this_thread::sleep_for(std::chrono::milliseconds(1));frameworkResult(cb,result);for(uint32_t i=0;i<result->num_output_buffers;++i)if(result->output_buffers[i].buffer&&*result->output_buffers[i].buffer)heldChange(-1);}
static void completeRetention(const std::shared_ptr<CaptureContext>& c,uint32_t frame,camera3_stream_t& stream,buffer_handle_t handle){
 camera_metadata_t* metadata;{std::lock_guard<std::mutex> lock(c->async->mutex);metadata=md.copy(c->async->frames.at(frame)->settings);}
 assert(--nativePending>=0);camera3_notify_msg_t shutter{};shutter.type=2;shutter.message.shutter.frame_number=frame;shutter.message.shutter.timestamp=1000000000+uint64_t(frame)*33333333;notifyHook(c->callbacks,&shutter);
 camera3_stream_buffer_t buffer{&stream,&handle,0,-1,-1};camera3_capture_result_t result{};result.frame_number=frame;result.result=metadata;result.partial_result=2;result.num_output_buffers=1;result.output_buffers=&buffer;resultHook(c->callbacks,&result);md.free(metadata);
}
static void waitLow(const std::shared_ptr<CaptureContext>& c,uint32_t frame){for(int i=0;i<2000;++i){{std::lock_guard<std::mutex> lock(c->async->mutex);for(auto& pair:c->async->pairs)if(pair->low->frame==frame&&pair->lowDone)return;}std::this_thread::sleep_for(std::chrono::milliseconds(1));}assert(false&&"low return deadline");}
static void waitFlag(const std::atomic<bool>& value){for(int i=0;i<2000&&!value;++i)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(value);}
int main(){
 nativeTimings.replace({{32,2,2,33333333}},true,{{15,15},{15,30},{30,30}});frameMax=260468750;
 camera3_device_ops_t ops{};ops.configure_streams=configured;ops.process_capture_request=submittedNative;ops.flush=fakeFlush;camera3_device_t device{};device.ops=&ops;camera3_callback_ops_t callbacks{};
 auto c=std::make_shared<CaptureContext>();c->device=&device;c->originalOps=&ops;c->callbacks=&callbacks;c->originalCallbacks.process_capture_result=delivered;c->originalCallbacks.notify=frameworkNotify;c->originalCallbacks.return_stream_buffers=returned;contexts[&device]=c;savedOps[&ops]=ops;
 camera3_stream_t raw{},yuv{},physicalRaw{};raw.format=32;raw.width=raw.height=2;yuv=raw;yuv.format=35;physicalRaw=raw;camera3_stream_t* single[]={&raw};camera3_stream_configuration_t config{};config.num_streams=1;config.streams=single;
 const uint32_t published=8+DCG_RETAINED_RAW_BUFFERS;
 assert(configureHook(&device,&config)==0);assert(raw.max_buffers==published);assert(nativeConfigured==8);
 assert(configureHook(&device,&config)==0);assert(raw.max_buffers==published);assert(nativeConfigureInputs.back()==8);
 configureFailure=true;assert(configureHook(&device,&config)==-EINVAL);assert(raw.max_buffers==published);configureFailure=false;
 camera3_stream_t* mixed[]={&raw,&yuv};config.num_streams=2;config.streams=mixed;assert(configureHook(&device,&config)==0);assert(raw.max_buffers==8&&yuv.max_buffers==8&&nativeConfigureInputs.back()==8);
 camera3_stream_t* nonraw[]={&yuv};config.num_streams=1;config.streams=nonraw;assert(configureHook(&device,&config)==0&&yuv.max_buffers==8);
 raw.stream_type=1;config.streams=single;assert(configureHook(&device,&config)==0&&raw.max_buffers==8);raw.stream_type=0;
 camera3_device_t physical{};physical.ops=&ops;camera3_stream_t* physicalStreams[]={&physicalRaw};config.num_streams=1;config.streams=physicalStreams;assert(configureHook(&physical,&config)==0);assert(physicalRaw.max_buffers==8);
 config.streams=single;assert(configureHook(&device,&config)==0);assert(raw.max_buffers==published);frameworkLimit=raw.max_buffers;
 asyncStart(*c);buffer_handle_t empty=nullptr;camera3_stream_buffer_t out{&raw,&empty,0,-1,-1};camera3_capture_request_t request{};request.num_output_buffers=1;request.output_buffers=&out;
 auto settings=md.copy(nullptr);uint8_t ae=0;int64_t exposure=1000000,period=66666666;md.put(settings,TAG_AE,&ae,1);md.put(settings,TAG_EXPOSURE,&exposure,1);md.put(settings,TAG_DURATION,&period,1);request.settings=settings;dcg::Config controls;controls.enabled=true;controls.isoLow=100;std::string error;native_handle_t handles[64]{};std::vector<uint32_t> lows;
 for(int i=0;i<4;++i){request.frame_number=100+i;uint32_t low=c->sequence;assert(asyncSubmit(*c,request,controls,error)==0);lows.push_back(low);}assert(frameworkHeld==8&&nativePending==8);
 for(auto low:lows){completeRetention(c,low,raw,&handles[low]);waitLow(c,low);}assert(frameworkHeld==4&&nativePending==4);
 holdOutput=true;completeRetention(c,lows[0]+1,raw,&handles[lows[0]+1]);waitFlag(outputEntered);for(size_t i=1;i<4;++i)completeRetention(c,lows[i]+1,raw,&handles[lows[i]+1]);assert(nativePending==0&&frameworkHeld==4);
 const size_t more=(published-4)/2;for(size_t i=0;i<more;++i){request.frame_number=200+i;uint32_t low=c->sequence;assert(asyncSubmit(*c,request,controls,error)==0);lows.push_back(low);}assert(frameworkHeld==int(published)&&frameworkPeak==int(published)&&nativePending==int(more*2));assert(nativePending<=8);
 std::atomic<bool> done{false};std::atomic<int> blockedResult{999};std::thread blocked([&]{auto next=request;next.frame_number=999;blockedResult=asyncSubmit(*c,next,controls,error);done=true;});for(int i=0;i<2000&&retentionCheckpoint!=999;++i)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(retentionCheckpoint==999);
 {std::lock_guard<std::mutex> lock(c->async->mutex);assert(!done);++c->async->generation;c->async->changed.notify_all();}waitFlag(done);blocked.join();assert(blockedResult==-EBUSY);
 for(size_t i=4;i<lows.size();++i){auto low=lows[i];completeRetention(c,low,raw,&handles[low]);completeRetention(c,low+1,raw,&handles[low+1]);}assert(nativePending==0);holdOutput=false;asyncDrain(*c);assert(frameworkHeld==0&&c->async->frames.empty());asyncStop(*c);contexts.clear();savedOps.clear();md.free(settings);
 printf("retention ownership/config tests PASS: native=8, advertised=%u, held peak=%d, repeated/failed configure, mixed/physical unchanged, bounded admission; no performance claim\n",published,int(frameworkPeak));
}
