// Synthetic camera3 transport test. This never captures a physical camera.
#include "../native/provider.cpp"
#include <cassert>
#include <atomic>
#include <thread>
#include <sys/eventfd.h>
static camera3_callback_ops_t callback{};
static int mode=0,delivered=0,errors=0,lastPartial=0,lastFence=-1;
static uint32_t lastFrame=0;
static void frameworkResult(const camera3_callback_ops_t*,const camera3_capture_result_t* r){++delivered;lastFrame=r->frame_number;lastPartial=r->partial_result;assert(r->num_output_buffers==1);lastFence=r->output_buffers[0].release_fence;}
static void frameworkNotify(const camera3_callback_ops_t*,const camera3_notify_msg_t* n){if(n->type==1)++errors;else lastFrame=n->message.shutter.frame_number;}
static int fakeFlush(const camera3_device_t*){return 0;}
static int fakeProcess(const camera3_device_t*,camera3_capture_request_t* req){
    if(mode==1)return -EINVAL;
    camera3_notify_msg_t notify{};notify.type=2;notify.message.shutter.frame_number=req->frame_number;notify.message.shutter.timestamp=123456;notifyHook(&callback,&notify);
    if(mode==2){notify.type=1;notify.message.error.frame_number=req->frame_number;notify.message.error.error_code=2;notifyHook(&callback,&notify);return 0;}
    auto meta=md.copy(nullptr);int iso=100;int64_t time=1000000;assert(md.put(meta,TAG_ISO,&iso,1));assert(md.put(meta,TAG_EXPOSURE,&time,1));
    camera3_capture_result_t r{};r.frame_number=req->frame_number;r.result=meta;r.partial_result=1;resultHook(&callback,&r);
    r.result=nullptr;r.partial_result=0;r.num_output_buffers=req->num_output_buffers;r.output_buffers=req->output_buffers;resultHook(&callback,&r);
    r.result=meta;r.partial_result=2;r.num_output_buffers=0;r.output_buffers=nullptr;resultHook(&callback,&r);md.free(meta);return 0;
}
int main(){
    assert(md.load());partialCount=2;
    camera3_device_ops_t ops{};ops.process_capture_request=fakeProcess;ops.flush=fakeFlush;
    camera3_device_t dev{};dev.ops=&ops;
    auto c=std::make_shared<CaptureContext>();c->device=&dev;c->originalOps=&ops;c->callbacks=&callback;c->originalCallbacks.process_capture_result=frameworkResult;c->originalCallbacks.notify=frameworkNotify;
    contexts[&dev]=c;c->externalFrame=42;
    camera3_stream_t stream{};stream.format=35;stream.width=640;stream.height=480;
    native_handle_t dummy{};buffer_handle_t handle=&dummy;
    camera3_stream_buffer_t buffer{&stream,&handle,0,-1,-1};
    camera3_capture_request_t req{};req.num_output_buffers=1;req.output_buffers=&buffer;
    std::string error;
    assert(runPhase(*c,req,nullptr,error));assert(actual(*c).iso==100&&actual(*c).ns==1000000);
    deliver(*c,false);assert(delivered==1&&lastFrame==42&&lastPartial==2&&errors==0);
    mode=1;buffer.acquire_fence=eventfd(0,EFD_CLOEXEC);assert(buffer.acquire_fence>=0);
    assert(!runPhase(*c,req,nullptr,error));flushAndRecover(*c);deliver(*c,true);
    assert(delivered==2&&errors==1&&lastFence==buffer.acquire_fence);close(lastFence);buffer.acquire_fence=-1;
    mode=2;assert(!runPhase(*c,req,nullptr,error));flushAndRecover(*c);deliver(*c,true);assert(delivered==3&&errors==2);
    // Cancellation must initialize ownership for THIS request before returning.
    c->cancelled=true;c->expected.clear();assert(!runPhase(*c,req,nullptr,error));flushAndRecover(*c);deliver(*c,true);assert(delivered==4&&errors==3);
    c->cancelled=false;
    std::atomic<bool> deliveryDone{false},started{false};
    std::thread inFlight([&]{std::lock_guard<std::mutex> one(c->requests);started=true;std::this_thread::sleep_for(std::chrono::milliseconds(100));deliveryDone=true;});
    while(!started.load())std::this_thread::yield();
    assert(flushHook(&dev)==0);assert(deliveryDone);inFlight.join();
    contexts.clear();printf("camera3 adapter synthetic tests passed: partials, rejection fence, missing buffer, cancellation, flush drain\n");
}
