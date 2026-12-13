// Opt-in lease-credit regression with an independent native ownership counter.
#include <atomic>
static std::atomic<unsigned> capacityCheckpoint{0};
#define DCG_ASYNC_HOST_CAPACITY_WAIT(frame) (capacityCheckpoint=frame)
#define DCG_ASYNC_MAX_PAIRS 4
#define DCG_ASYNC_LEASE_CREDITS 1
#define main asyncTransportRegressionMain
#include "async_capture_test.cpp"
#undef main
static std::atomic<int> held{0},peak{0},budget{4};
static std::atomic<bool> holdReturn{false},returnEntered{false},holdResult{false},resultEntered{false};
static void adjustHeld(int delta){
 int count=held.fetch_add(delta)+delta;
 assert(count>=0&&count<=budget.load());
 int previous=peak.load();while(count>previous&&!peak.compare_exchange_weak(previous,count)){}
}
static int creditNative(const camera3_device_t* device,camera3_capture_request_t* request){
 int result=fakeProcess(device,request);if(result==0)adjustHeld(1);return result;
}
static void creditReturn(const camera3_callback_ops_t* callbacks,uint32_t count,const camera3_stream_buffer_t* const* buffers){
 returnEntered=true;
 while(holdReturn)std::this_thread::sleep_for(std::chrono::milliseconds(1));
 frameworkReturn(callbacks,count,buffers);adjustHeld(-int(count));
}
static void creditResult(const camera3_callback_ops_t* callbacks,const camera3_capture_result_t* result){
 resultEntered=true;
 while(holdResult)std::this_thread::sleep_for(std::chrono::milliseconds(1));
 frameworkResult(callbacks,result);
 for(uint32_t i=0;i<result->num_output_buffers;++i)if(result->output_buffers[i].buffer&&*result->output_buffers[i].buffer)adjustHeld(-1);
}
static void emitCredit(const std::shared_ptr<CaptureContext>& context,uint32_t frame,camera3_stream_t& stream,buffer_handle_t handle,bool final=true,int fence=-1){
 camera_metadata_t* metadata;
 {std::lock_guard<std::mutex> lock(context->async->mutex);metadata=md.copy(context->async->frames.at(frame)->settings);}
 camera3_notify_msg_t shutter{};shutter.type=2;shutter.message.shutter.frame_number=frame;shutter.message.shutter.timestamp=1000000000+uint64_t(frame)*33333333;notifyHook(context->callbacks,&shutter);
 camera3_stream_buffer_t buffer{&stream,&handle,0,-1,fence};camera3_capture_result_t result{};result.frame_number=frame;result.result=metadata;result.partial_result=final?2:1;result.num_output_buffers=1;result.output_buffers=&buffer;resultHook(context->callbacks,&result);md.free(metadata);
}
static void waitTrue(const std::atomic<bool>& value){for(int i=0;i<2000&&!value;++i)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(value&&"credit transition deadline");}
static void waitCapacity(uint32_t external){for(int i=0;i<2000&&capacityCheckpoint!=external;++i)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(capacityCheckpoint==external);}
static void waitLow(const std::shared_ptr<CaptureContext>& context,uint32_t frame){
 for(int i=0;i<2000;++i){{std::lock_guard<std::mutex> lock(context->async->mutex);auto found=context->async->frames.find(frame);if(found==context->async->frames.end())return;for(auto& pair:context->async->pairs)if(pair->low->frame==frame&&pair->lowDone)return;}std::this_thread::sleep_for(std::chrono::milliseconds(1));}assert(false&&"low lease return deadline");
}
int main(){
 camera3_device_ops_t ops{};ops.process_capture_request=creditNative;ops.flush=fakeFlush;camera3_device_t device{};device.ops=&ops;camera3_callback_ops_t callbacks{};
 auto context=std::make_shared<CaptureContext>();context->device=&device;context->originalOps=&ops;context->callbacks=&callbacks;context->originalCallbacks.process_capture_result=creditResult;context->originalCallbacks.notify=frameworkNotify;context->originalCallbacks.return_stream_buffers=creditReturn;context->timing={true,true,true,33333333,260468750,15,30};contexts[&device]=context;asyncStart(*context);
 camera3_stream_t raw{};raw.format=32;raw.width=2;raw.height=2;raw.max_buffers=4;buffer_handle_t empty=nullptr;camera3_stream_buffer_t output{&raw,&empty,0,-1,-1};camera3_capture_request_t request{};request.output_buffers=&output;request.num_output_buffers=1;
 auto settings=md.copy(nullptr);uint8_t ae=0;int64_t exposure=1000000,period=66666666;md.put(settings,TAG_AE,&ae,1);md.put(settings,TAG_EXPOSURE,&exposure,1);md.put(settings,TAG_DURATION,&period,1);request.settings=settings;dcg::Config config;config.isoLow=100;config.enabled=true;std::string error;native_handle_t handles[128]{};
 request.frame_number=100;assert(asyncSubmit(*context,request,config,error)==0);request.frame_number=200;assert(asyncSubmit(*context,request,config,error)==0);assert(held==4);
 // Holding the synchronous lease-return callback must not free a credit.
 holdReturn=true;returnEntered=false;int lowFence=eventfd(1,EFD_CLOEXEC);assert(lowFence>=0);emitCredit(context,0,raw,&handles[0],true,lowFence);waitTrue(returnEntered);
 std::atomic<bool> admitted{false};std::atomic<int> result{999};
 std::thread third([&]{auto next=request;next.frame_number=300;result=asyncSubmit(*context,next,config,error);admitted=true;});
 std::this_thread::sleep_for(std::chrono::milliseconds(25));assert(!admitted&&held==4);
 {std::lock_guard<std::mutex> lock(context->async->mutex);assert(!context->async->pairs.front()->lowDone);}
 holdReturn=false;waitLow(context,0);assert(fcntl(lowFence,F_GETFD)==-1&&errno==EBADF);assert(held==3);
 std::this_thread::sleep_for(std::chrono::milliseconds(25));assert(!admitted); // one free credit cannot reserve a pair
 emitCredit(context,2,raw,&handles[2]);waitLow(context,2);waitTrue(admitted);third.join();assert(result==0&&held==4&&peak==4);
 {std::lock_guard<std::mutex> lock(context->async->mutex);assert(context->async->pairs.size()==3&&context->async->pairs.size()<=raw.max_buffers);}
 assert(seen.empty()); // Three accepted pairs, all high phases still pending.
 // Low returns cannot permit an unbounded number of pair objects/high leases.
 admitted=false;result=999;std::thread fourth([&]{auto next=request;next.frame_number=400;result=asyncSubmit(*context,next,config,error);admitted=true;});
 emitCredit(context,4,raw,&handles[4]);waitLow(context,4);std::this_thread::sleep_for(std::chrono::milliseconds(25));assert(!admitted&&held==3);
 {std::lock_guard<std::mutex> lock(context->async->mutex);assert(context->async->pairs.size()==3&&context->async->pairs.size()<=raw.max_buffers);}
 // Deterministically let a waiter observe an entire generation change after
 // its condition-variable wait starts, with flushing already cleared again.
 waitCapacity(400);
 {std::lock_guard<std::mutex> lock(context->async->mutex);++context->async->generation;context->async->flushing=true;context->async->flushing=false;context->async->changed.notify_all();}
 waitTrue(admitted);fourth.join();assert(result==-EBUSY);
 for(uint32_t frame:{1u,3u,5u})emitCredit(context,frame,raw,&handles[frame],false);
 assert(flushHook(&device)==0);settle(*context);assert(held==0&&returns==3&&seen.size()==3);for(auto& item:seen)assert(item.error);
 assert(context->async->frames.empty()&&context->async->pairs.empty());
 // Partial submission rejection has one accepted low lease, no invented high.
 uint32_t low=context->sequence;reject=int(low+1);request.frame_number=500;assert(asyncSubmit(*context,request,config,error)==0);assert(held==1);emitCredit(context,low,raw,&handles[low]);settle(*context);assert(held==0&&returns==4&&seen.size()==4&&seen.back().error&&!seen.back().handle);
 int duplicateFence=eventfd(1,EFD_CLOEXEC);buffer_handle_t same=&handles[low];camera3_stream_buffer_t duplicateBuffer{&raw,&same,0,-1,duplicateFence};camera3_capture_result_t duplicate{};duplicate.frame_number=low;duplicate.num_output_buffers=1;duplicate.output_buffers=&duplicateBuffer;resultHook(&callbacks,&duplicate);assert(fcntl(duplicateFence,F_GETFD)==-1&&errno==EBADF);assert(returns==4&&held==0);
 reject=int(context->sequence);request.frame_number=600;assert(asyncSubmit(*context,request,config,error)==-EINVAL);settle(*context);assert(held==0&&seen.size()==4);reject=-1;
 // A two-buffer stream still cannot admit another pair after just its low return.
 raw.max_buffers=2;budget=2;peak=0;low=context->sequence;request.frame_number=700;assert(asyncSubmit(*context,request,config,error)==0);emitCredit(context,low,raw,&handles[low]);waitLow(context,low);assert(held==1);
 admitted=false;result=999;std::thread twoBufferNext([&]{auto next=request;next.frame_number=800;result=asyncSubmit(*context,next,config,error);admitted=true;});std::this_thread::sleep_for(std::chrono::milliseconds(25));assert(!admitted&&held==1);
 emitCredit(context,low+1,raw,&handles[low+1]);waitTrue(admitted);twoBufferNext.join();assert(result==0&&held==2&&peak==2);
 low=context->sequence-2;emitCredit(context,low,raw,&handles[low]);emitCredit(context,low+1,raw,&handles[low+1],false);assert(flushHook(&device)==0);settle(*context);assert(held==0&&returns==6&&seen.size()==6);
 // An orphan is not represented by any pair credit. Pause admission while
 // it is queued, and while the worker has moved it to a local return batch.
 raw.max_buffers=4;budget=4;peak=0;low=context->sequence;request.frame_number=900;
 assert(asyncSubmit(*context,request,config,error)==0);emitCredit(context,low,raw,&handles[low]);waitLow(context,low);
 holdResult=true;resultEntered=false;emitCredit(context,low+1,raw,&handles[low+1]);waitTrue(resultEntered);
 holdReturn=true;returnEntered=false;adjustHeld(1);
 {std::lock_guard<std::mutex> lock(context->async->mutex);camera3_stream_buffer_t orphan{&raw,nullptr,0,-1,-1};context->async->orphans.push_back({orphan,&handles[127]});context->async->changed.notify_all();}
 admitted=false;result=999;std::thread orphanWaiter([&]{auto next=request;next.frame_number=950;result=asyncSubmit(*context,next,config,error);admitted=true;});waitCapacity(950);
 {std::lock_guard<std::mutex> lock(context->async->mutex);assert(!admitted&&!context->async->orphans.empty());}
 holdResult=false;waitTrue(returnEntered);
 {std::lock_guard<std::mutex> lock(context->async->mutex);assert(context->async->orphans.empty()&&context->async->busy);context->async->changed.notify_all();}
 std::this_thread::sleep_for(std::chrono::milliseconds(25));assert(!admitted&&held==1);
 holdReturn=false;waitTrue(admitted);orphanWaiter.join();assert(result==0&&held==2);
 low=context->sequence-2;emitCredit(context,low,raw,&handles[low]);emitCredit(context,low+1,raw,&handles[low+1],false);assert(flushHook(&device)==0);settle(*context);assert(held==0);
 // Production target: max_buffers=8. Four initial pairs expand to seven
 // outstanding high leases, while the eighth pair still needs two credits.
 raw.max_buffers=8;budget=8;peak=0;std::vector<uint32_t> eightLows;
 for(int i=0;i<4;++i){request.frame_number=1000+i;uint32_t frame=context->sequence;assert(asyncSubmit(*context,request,config,error)==0);eightLows.push_back(frame);}assert(held==8);
 for(auto frame:eightLows){emitCredit(context,frame,raw,&handles[frame]);waitLow(context,frame);}assert(held==4);
 for(int i=0;i<2;++i){request.frame_number=1100+i;uint32_t frame=context->sequence;assert(asyncSubmit(*context,request,config,error)==0);eightLows.push_back(frame);}assert(held==8);
 for(size_t i=4;i<6;++i){auto frame=eightLows[i];emitCredit(context,frame,raw,&handles[frame]);waitLow(context,frame);}assert(held==6);
 request.frame_number=1200;low=context->sequence;assert(asyncSubmit(*context,request,config,error)==0);eightLows.push_back(low);assert(held==8);emitCredit(context,low,raw,&handles[low]);waitLow(context,low);assert(held==7);
 {std::lock_guard<std::mutex> lock(context->async->mutex);assert(context->async->pairs.size()==7&&asyncReservedCredits(*context->async)==7);}
 admitted=false;result=999;std::thread eighth([&]{auto next=request;next.frame_number=1300;result=asyncSubmit(*context,next,config,error);admitted=true;});waitCapacity(1300);
 {std::lock_guard<std::mutex> lock(context->async->mutex);assert(!admitted);}assert(held==7&&peak==8);
 for(auto frame:eightLows)emitCredit(context,frame+1,raw,&handles[frame+1],false);
 assert(flushHook(&device)==0);waitTrue(admitted);eighth.join();assert(result==-EBUSY);settle(*context);assert(held==0&&context->async->frames.empty()&&context->async->pairs.empty());
 std::set<buffer_handle_t> uniqueLow(leases.begin(),leases.end());assert(uniqueLow.size()==leases.size());
 asyncStop(*context);contexts.clear();md.free(settings);puts("lease credit tests passed: callback completion ownership, two-credit reservation, third pending pair, bounded buffers/objects, cancellation, partial rejection, duplicate fence, two-buffer backpressure, generation rollover, orphan queue/return barrier, eight-buffer seven-pair bound");return 0;
}
