// Static-first camera3 capture adapter. This file deliberately has no sensor
// function patch and no independently advancing parity counters.
#include <condition_variable>
#include <mutex>
#include <map>
#include <chrono>
#include <algorithm>
#include <cstdio>
#include <deque>
#include "runtime.h"
#ifndef DCG_ASYNC_HOST_TEST
#include "buffer.h"
#endif
#include "gpu.h"
#include "timing_metadata.inc"
#include "session_barrier.h"
#include "opaque_status.h"
#include "handle_lease.h"
#include <sys/stat.h>
#include <limits>
#ifndef DCG_RETAINED_RAW_BUFFERS
#define DCG_RETAINED_RAW_BUFFERS 0
#endif
static_assert(DCG_RETAINED_RAW_BUFFERS==0 || DCG_RETAINED_RAW_BUFFERS==2 || DCG_RETAINED_RAW_BUFFERS==4,"DCG_RETAINED_RAW_BUFFERS must be 0, 2, or 4");
#ifndef DCG_REUSE_RAW_SCRATCH
#define DCG_REUSE_RAW_SCRATCH 0
#endif
static_assert(DCG_REUSE_RAW_SCRATCH==0 || DCG_REUSE_RAW_SCRATCH==1,"DCG_REUSE_RAW_SCRATCH must be 0 or 1");
#ifndef DCG_PROFILE_STAGES
#define DCG_PROFILE_STAGES 0
#endif
static_assert(DCG_PROFILE_STAGES==0 || DCG_PROFILE_STAGES==1,"DCG_PROFILE_STAGES must be 0 or 1");
#if DCG_PROFILE_STAGES
using DcgProfileClock=std::chrono::steady_clock;
static double dcgProfileMilliseconds(DcgProfileClock::time_point start){return std::chrono::duration<double,std::milli>(DcgProfileClock::now()-start).count();}
#endif
// camera3 max_buffers covers every dequeued output retained by the virtual HAL,
// including completed native captures awaiting module fusion/framework return.
// This experimental allowance does not enlarge a sensor/ISP request queue.
struct RetainedRawBudget {
    camera3_stream_t* stream=nullptr;
    uint32_t nativeMaximum=0,publishedMaximum=0;
    camera3_stream_t* beforeNative(const camera3_stream_configuration_t& config) const {
        if(!stream||!config.streams)return nullptr;
        // Only dereference pointers present in this live configuration. The
        // prior C++ stream allocation may already have been destroyed.
        for(uint32_t i=0;i<config.num_streams;++i)if(config.streams[i]==stream && stream->max_buffers==publishedMaximum){stream->max_buffers=nativeMaximum;return stream;}
        return nullptr;
    }
    void failed(camera3_stream_t* restored) const {if(restored)restored->max_buffers=publishedMaximum;}
    void configured(const camera3_stream_configuration_t& config){
        stream=nullptr;nativeMaximum=publishedMaximum=0;
#if DCG_RETAINED_RAW_BUFFERS
        if(config.num_streams!=1||!config.streams||!config.streams[0])return;
        auto candidate=config.streams[0];
        if(candidate->stream_type!=0||candidate->format!=32||!candidate->max_buffers||candidate->max_buffers>std::numeric_limits<uint32_t>::max()-DCG_RETAINED_RAW_BUFFERS)return;
        stream=candidate;nativeMaximum=candidate->max_buffers;publishedMaximum=nativeMaximum+DCG_RETAINED_RAW_BUFFERS;stream->max_buffers=publishedMaximum;
        LOG("experimental virtual RAW retention native=%u retained=%u published=%u",nativeMaximum,unsigned(DCG_RETAINED_RAW_BUFFERS),publishedMaximum);
#endif
    }
    uint32_t allowance(const camera3_capture_request_t& request) const {
        return stream&&request.num_output_buffers==1&&request.output_buffers&&request.output_buffers[0].stream==stream&&stream->max_buffers==publishedMaximum?publishedMaximum-nativeMaximum:0;
    }
};
static bool captureState(const std::string& state,const std::string& error,const dcg::Config& config,dcg::Exposure low,dcg::Exposure high,double ms,uint64_t frames,double outputFps=0,const dcg::SafeInput* safety=nullptr){
    if(state=="error")LOG("capture error: %s low_iso=%d low_ns=%lld high_iso=%d high_ns=%lld",error.c_str(),low.iso,(long long)low.ns,high.iso,(long long)high.ns);
    #ifdef DCG_ASYNC_HOST_TEST
    #ifdef DCG_ASYNC_HOST_STATE
    DCG_ASYNC_HOST_STATE(state,error);
    #endif
    #ifdef DCG_ASYNC_HOST_SAFETY
    DCG_ASYNC_HOST_SAFETY(state,safety);
    #endif
    return true; // Host transport tests never publish synthetic device status.
#else
    return dcg::writeState(state,error,config,low,high,ms,frames,outputFps,safety);
#endif
}
struct ReturnedBuffer {
    camera3_stream_buffer_t descriptor{};
    buffer_handle_t handle=nullptr; // Opaque original token: comparisons only.
    std::shared_ptr<HandleLease> lease;
    buffer_handle_t identity=nullptr;
    std::string failure;
#ifdef DCG_ASYNC_HOST_TEST
    bool fdlessHostFake=false;
#endif
    ReturnedBuffer()=default;
    ReturnedBuffer(const camera3_stream_buffer_t& source,buffer_handle_t token,std::shared_ptr<HandleLease> retained={}):descriptor(source),handle(token){
        descriptor.buffer=nullptr; // Never retain callback-owned pointer storage.
        if(retained){lease=std::move(retained);identity=lease->identityHandle();if(!lease->mappingHandle()){failure="owned RAW mapping unavailable";descriptor.status=1;}return;}
        if(!token)return;
        // This pinned OEM emits this non-handle sentinel in error results while
        // stopping. It denotes no usable buffer; never read it as native_handle.
        // Real acquired handles, including tagged pointers, retain full ownership.
        if(source.status && reinterpret_cast<uintptr_t>(token)==UINT64_C(0xffffffff00000001)){
            handle=nullptr;failure="HAL error returned no buffer";return;
        }
#ifdef DCG_ASYNC_HOST_TEST
        // Existing synthetic fixtures have no FDs or tail; device validation
        // remains strict. Real lifetime tests use version12 handles with FDs.
        if(token->version==0&&token->numFds==0&&token->numInts==0){fdlessHostFake=true;identity=token;return;}
#endif
        lease=HandleLease::capture(token,failure);
        if(lease)identity=lease->identityHandle();
        if(!identity){
            // A real acquired lease is not a missing buffer. With no safe
            // identity, process teardown must reclaim it; never publish ID0
            // and pretend that the actual lease was returned.
            LOG("FATAL acquired buffer identity could not be retained: %s",failure.c_str());
            std::abort();
        }
        if(!failure.empty())descriptor.status=1;
    }
    buffer_handle_t mappingHandle()const {
#ifdef DCG_ASYNC_HOST_TEST
        if(fdlessHostFake)return identity;
#endif
        return lease?lease->mappingHandle():nullptr;
    }
};
// The donor converter branches on descriptor.buffer itself. A null storage
// pointer emits AIDL BUFFER_ID_NO_BUFFER=0; &handle where handle==nullptr takes
// the popBufferId path and is not the missing-buffer representation.
static camera3_stream_buffer_t captureResultDescriptor(ReturnedBuffer& buffer,bool error) {
    auto descriptor=buffer.descriptor;
    if(buffer.identity)descriptor.buffer=&buffer.identity;
    else {
        descriptor.buffer=nullptr;
        descriptor.status=1;
        descriptor.acquire_fence=-1;
        if(buffer.descriptor.release_fence>=0)close(buffer.descriptor.release_fence);
        buffer.descriptor.release_fence=-1;descriptor.release_fence=-1;
    }
    if(error||!buffer.failure.empty())descriptor.status=1;
    return descriptor;
}
struct AsyncSession;
struct CaptureContext {
    std::shared_ptr<AsyncSession> async;
    bool terminalFailure=false, serialRecoveryPending=false;
    dcg::SessionTiming timing;
    RetainedRawBudget retainedRaw;
#if DCG_REUSE_RAW_SCRATCH
    // Completion worker only. Sizes are deliberately retained so same-sized
    // reads/resizes do not allocate or zero-initialize the vectors again.
    std::vector<uint16_t> rawHighScratch,rawFusedScratch;
    std::vector<std::vector<uint16_t>> rawLowScratchPool;
#endif
    dcg::SessionBarrier cppBarrier;
    void* cppSession=nullptr;
    std::shared_ptr<void> cppOwner;
    bool cppInstalled=false,cppClosePrepared=false,cppNativeClosed=false;
    int cppNativeCloseResult=0;
    std::atomic<bool> cppRecoveryQueued{false},cppCloseQueued{false},cppRetired{false};
    camera3_device_t* device=nullptr;
    camera3_device_ops_t* originalOps=nullptr;
    camera3_capture_result_t resultTemplate{};
    camera3_callback_ops_t* callbacks=nullptr;
    camera3_callback_ops_t originalCallbacks{};
    int (*originalClose)(hw_device_t*)=nullptr;
    // Preserve external request order independently of the native submission gate.
    // Completion recovery and flush never acquire admissions.
    std::mutex admissions,requests,mutex,leaseMutex;
    std::map<buffer_handle_t,std::pair<camera3_stream_t*,std::shared_ptr<HandleLease>>> acquiredLeases;
    std::condition_variable changed;
    uint32_t sequence=0,internalFrame=0,externalFrame=0;
    uint32_t expectedBuffers=0;
    bool active=false,cancelled=false,flushing=false,acceptedPhase=false,failed=false,finalMetadata=false,hasShutter=false;
    uint64_t shutter=0,fusedFrames=0;
    std::deque<uint64_t> outputTimestamps;
    std::vector<ReturnedBuffer> buffers;
    std::vector<ReturnedBuffer> expected;
    camera_metadata_t* metadata=nullptr;
    camera_metadata_t* lastSettings=nullptr;
    std::string failure;
    ~CaptureContext(){for(auto& b:buffers)if(b.descriptor.release_fence>=0)close(b.descriptor.release_fence);if(metadata)md.free(metadata);if(lastSettings)md.free(lastSettings);}
};
// Only successful delivery records cadence. Async completion and serial fallback
// are ordered, and configure drains completion before clearing this window.
static double captureOutputFps(CaptureContext& context,uint64_t timestamp) {
    auto& timestamps=context.outputTimestamps;
    if(!timestamp || (!timestamps.empty()&&timestamp<=timestamps.back()))timestamps.clear();
    if(!timestamp)return 0;
    timestamps.push_back(timestamp);
    if(timestamps.size()>30)timestamps.pop_front();
    if(timestamps.size()<2)return 0;
    return double(timestamps.size()-1)*1e9/double(timestamps.back()-timestamps.front());
}
static std::mutex contextsMutex;
// Preserve the original full vendor ops table, including unknown trailing slots.
// Only known slots are patched; non-virtual devices forward to saved functions.
static std::map<camera3_device_ops_t*,camera3_device_ops_t> savedOps;
static camera3_device_ops_t* originalFor(const camera3_device_t* d){std::lock_guard<std::mutex> l(contextsMutex);auto i=savedOps.find(d->ops);return i==savedOps.end()?nullptr:&i->second;}
static std::map<const camera3_device_t*,std::shared_ptr<CaptureContext>> contexts;
static std::shared_ptr<CaptureContext> byDevice(const camera3_device_t* d){std::lock_guard<std::mutex> l(contextsMutex);auto i=contexts.find(d);return i==contexts.end()?nullptr:i->second;}
static std::shared_ptr<CaptureContext> byCallback(const camera3_callback_ops_t* cb){std::lock_guard<std::mutex> l(contextsMutex);for(auto& i:contexts)if(i.second->callbacks==cb)return i.second;return nullptr;}
// Clone managed buffer identity while the framework loan is still valid,
// before OEM cancellation can discard its temporary native-handle storage.
static int requestBuffersHook(const camera3_callback_ops_t* cb,uint32_t count,
 const camera3_buffer_request_t* requests,uint32_t* returned,camera3_stream_buffer_ret_t* outputs){
 auto c=byCallback(cb);if(!c||!c->originalCallbacks.request_stream_buffers)return -ENODEV;
 using Fn=int(*)(const camera3_callback_ops_t*,uint32_t,const camera3_buffer_request_t*,uint32_t*,camera3_stream_buffer_ret_t*);
 int result=reinterpret_cast<Fn>(c->originalCallbacks.request_stream_buffers)(cb,count,requests,returned,outputs);
 if(returned&&*returned>count){LOG("FATAL invalid acquired stream count");std::abort();}
 if(returned&&outputs)for(uint32_t i=0;i<*returned;++i)for(uint32_t j=0;j<outputs[i].num_output_buffers;++j){
  auto& b=outputs[i].output_buffers[j];auto token=b.buffer?*b.buffer:nullptr;if(!token)continue;
  std::string error;auto owned=HandleLease::capture(token,error);
  if(!owned||!owned->identityHandle()){LOG("FATAL buffer acquisition ownership: %s",error.c_str());std::abort();}
  std::lock_guard<std::mutex> lock(c->leaseMutex);c->acquiredLeases[token]={b.stream,std::move(owned)};
 }
 return result;
}
static ReturnedBuffer retainResult(CaptureContext& c,const camera3_stream_buffer_t& descriptor,buffer_handle_t token){
 std::shared_ptr<HandleLease> owned;
 {std::lock_guard<std::mutex> lock(c.leaseMutex);auto found=c.acquiredLeases.find(token);if(found!=c.acquiredLeases.end()){owned=std::move(found->second.second);c.acquiredLeases.erase(found);}}
 if(!owned)for(const auto& expected:c.expected)if(expected.handle==token&&expected.lease){owned=expected.lease;break;}
 if(descriptor.status&&!owned&&c.originalCallbacks.request_stream_buffers){
  // An error can report no acquired buffer, with OEM temporary storage already
  // gone. Completion uses ID0; any unmatched acquired loans remain tracked
  // until a successful native flush returns them separately.
  auto missing=descriptor;missing.buffer=nullptr;ReturnedBuffer result(missing,nullptr);result.failure="HAL error without acquired buffer";return result;
 }
 return ReturnedBuffer(descriptor,token,std::move(owned));
}
static void returnBuffersHook(const camera3_callback_ops_t* cb,uint32_t count,const camera3_stream_buffer_t* const* buffers){
 auto c=byCallback(cb);if(!c||!c->originalCallbacks.return_stream_buffers)return;
 std::vector<ReturnedBuffer> held;held.reserve(count);
 for(uint32_t i=0;i<count;++i)if(buffers[i]){auto descriptor=*buffers[i];descriptor.status=1;held.push_back(retainResult(*c,descriptor,descriptor.buffer?*descriptor.buffer:nullptr));}
 std::vector<camera3_stream_buffer_t> values;values.reserve(held.size());for(auto& b:held)if(b.identity)values.push_back(captureResultDescriptor(b,true));
 std::vector<const camera3_stream_buffer_t*> pointers;for(auto& value:values)pointers.push_back(&value);
 if(!pointers.empty())c->originalCallbacks.return_stream_buffers(cb,pointers.size(),pointers.data());
}
#include "async.inc"
static void resultHook(const camera3_callback_ops_t* cb,const camera3_capture_result_t* r) {
    auto c=byCallback(cb);if(!c||!r)return;
    if(asyncResult(*c,*r))return;
    std::lock_guard<std::mutex> l(c->mutex);
    if(!c->active||r->frame_number!=c->internalFrame){LOG("discard stale internal result %u",r->frame_number);for(uint32_t i=0;i<r->num_output_buffers;++i)if(r->output_buffers[i].release_fence>=0)close(r->output_buffers[i].release_fence);return;}
    memcpy(c->resultTemplate.vendor_extension,r->vendor_extension,sizeof(r->vendor_extension));
    if(r->result){
        if(!md.merge(c->metadata,r->result)){c->failed=true;c->failure="metadata merge failed";}
        if(r->partial_result>=uint32_t(partialCount))c->finalMetadata=true;
    }
    for(uint32_t i=0;i<r->num_output_buffers;++i){
        const auto& b=r->output_buffers[i];
        bool duplicate=false;for(auto& old:c->buffers)if(old.descriptor.stream==b.stream)duplicate=true;
        if(duplicate){c->failed=true;c->failure="duplicate output stream buffer";if(b.release_fence>=0)close(b.release_fence);continue;}
        c->buffers.push_back(retainResult(*c,b,b.buffer?*b.buffer:nullptr));
        auto& captured=c->buffers.back();
        if(b.status||!captured.identity||!captured.mappingHandle()){
            c->failed=true;c->failure=captured.failure.empty()?"HAL returned buffer error or no owned mapping":captured.failure;
            if(captured.handle&&!captured.identity)c->terminalFailure=true;
        }
    }
    c->changed.notify_all();
}
static void notifyHook(const camera3_callback_ops_t* cb,const camera3_notify_msg_t* n) {
    auto c=byCallback(cb);if(!c||!n)return;
    if(asyncNotify(*c,*n))return;
    std::lock_guard<std::mutex> l(c->mutex);
    uint32_t frame=n->type==2?n->message.shutter.frame_number:n->message.error.frame_number;
    if(n->type==1&&n->message.error.error_code==1){c->failed=true;c->failure="HAL device error";}
    else if(c->active&&frame==c->internalFrame){
        if(n->type==2){c->hasShutter=true;c->shutter=n->message.shutter.timestamp;}
        else {c->failed=true;c->failure="HAL capture error "+std::to_string(n->message.error.error_code);}
    }
    c->changed.notify_all();
}
static bool runPhase(CaptureContext& c,camera3_capture_request_t request,const camera_metadata_t* settings,std::string& error) {
    {
        std::lock_guard<std::mutex> l(c.mutex);
        c.expected.clear();for(uint32_t i=0;i<request.num_output_buffers;++i){auto b=request.output_buffers[i];c.expected.push_back({b,b.buffer?*b.buffer:nullptr});}
        c.acceptedPhase=false;
        for(auto& b:c.buffers)if(b.descriptor.release_fence>=0)close(b.descriptor.release_fence);
        c.buffers.clear();if(c.metadata)md.free(c.metadata);c.metadata=md.copy(nullptr);
        if(c.cancelled||c.flushing){c.active=false;error="capture cancelled before submission";return false;}
        c.internalFrame=c.sequence++;c.expectedBuffers=request.num_output_buffers;
        c.active=true;c.failed=false;c.finalMetadata=false;c.hasShutter=false;c.failure.clear();
        request.frame_number=c.internalFrame;request.settings=settings;
    }
    if(!c.metadata){error="metadata allocation failed";return false;}
    int ret=c.originalOps->process_capture_request(c.device,&request);
    if(ret){std::lock_guard<std::mutex> l(c.mutex);c.active=false;error="HAL rejected request: "+std::to_string(ret);return false;}
    std::unique_lock<std::mutex> l(c.mutex);
    c.acceptedPhase=true;
    bool ready=c.changed.wait_for(l,std::chrono::seconds(5),[&]{return c.cancelled||c.failed||(c.finalMetadata&&c.hasShutter&&c.buffers.size()==c.expectedBuffers);});
    if(!ready||c.cancelled||c.failed){error=c.cancelled?"capture cancelled":(c.failed?c.failure:"capture metadata/buffer/shutter timeout");return false;}
    c.active=false;return true;
}
static dcg::Exposure actual(CaptureContext& c){return {md.value<int32_t>(c.metadata,TAG_ISO,0),md.value<int64_t>(c.metadata,TAG_EXPOSURE,0)};}
static int rawIndex(CaptureContext& c){int index=-1;for(size_t i=0;i<c.buffers.size();++i)if(c.buffers[i].descriptor.stream&&c.buffers[i].descriptor.stream->format==32){if(index>=0)return -2;index=int(i);}return index;}
static bool readRaw(CaptureContext& c,int index,std::vector<uint16_t>& pixels,std::string& error) {
    auto& b=c.buffers[index];RawBuffer mapped;
    if(!b.mappingHandle()){error=b.failure.empty()?"owned RAW mapping unavailable":b.failure;return false;}
    if(!mapped.open(b.descriptor,b.mappingHandle(),false,error))return false;
    mapped.read(pixels);return mapped.finish(error);
}
static bool flushAndRecover(CaptureContext& c) {
    int ret=c.originalOps->flush(c.device);
    std::lock_guard<std::mutex> l(c.mutex);
    if(ret) {
        c.terminalFailure=true;c.serialRecoveryPending=true;
        // A failed flush leaves this frame responsible for late native callbacks.
        c.active=true;return false;
    }
    c.active=false;
    // A successful camera3 flush has relinquished all hardware ownership.
    for(auto& expected:c.expected){bool found=false;for(auto& b:c.buffers)found|=b.descriptor.stream==expected.descriptor.stream;
        if(!found&&expected.handle){expected.descriptor.status=1;expected.descriptor.release_fence=c.acceptedPhase?-1:expected.descriptor.acquire_fence;expected.descriptor.acquire_fence=-1;c.buffers.push_back(expected);}}
    return true;
}
static void deliver(CaptureContext& c,bool error) {
    if(c.hasShutter&&!error){camera3_notify_msg_t n{};n.type=2;n.message.shutter.frame_number=c.externalFrame;n.message.shutter.timestamp=c.shutter;c.originalCallbacks.notify(c.callbacks,&n);}
    if(error){camera3_notify_msg_t n{};n.type=1;n.message.error.frame_number=c.externalFrame;n.message.error.error_code=2;c.originalCallbacks.notify(c.callbacks,&n);}
    if(error) {
        for(auto& expected:c.expected) {
            const bool present=std::any_of(c.buffers.begin(),c.buffers.end(),[&](const ReturnedBuffer& buffer){return buffer.descriptor.stream==expected.descriptor.stream;});
            if(!present) {auto missing=expected;missing.descriptor.acquire_fence=-1;missing.descriptor.release_fence=-1;c.buffers.push_back(missing);}
        }
    }
    std::vector<camera3_stream_buffer_t> outputs;
    for(auto& b:c.buffers)outputs.push_back(captureResultDescriptor(b,error));
    camera3_capture_result_t r=c.resultTemplate;r.frame_number=c.externalFrame;r.result=error?nullptr:c.metadata;
    r.input_buffer=nullptr;r.num_physcam_metadata=0;r.physcam_ids=nullptr;r.physcam_metadata=nullptr;
    r.partial_result=error?0:partialCount;r.num_output_buffers=outputs.size();r.output_buffers=outputs.data();
    c.originalCallbacks.process_capture_result(c.callbacks,&r);
    // Fence ownership transferred to the framework by process_capture_result.
    for(auto& b:c.buffers)b.descriptor.release_fence=-1;
    c.buffers.clear();
}
static int processHook(const camera3_device_t* dev,camera3_capture_request_t* request) {
    if(!dev||!request)return -EINVAL;auto c=byDevice(dev);if(!c){auto ops=originalFor(dev);return ops?ops->process_capture_request(dev,request):-EINVAL;}
    if(c->cppInstalled&&!c->cppBarrier.admissionAllowed())return -EBUSY;
    LOG("request external=%u outputs=%u",request->frame_number,request->num_output_buffers);
    std::lock_guard<std::mutex> ordered(c->admissions);
    std::unique_lock<std::mutex> one(c->requests);
    uint64_t requestGeneration=0;
    if(c->async) {
        std::lock_guard<std::mutex> l(c->async->mutex);
        requestGeneration=c->async->generation;
    }
    if(c->cppInstalled&&!c->cppBarrier.admissionAllowed())return -EBUSY;
    if(request->input_buffer||request->num_physcam_settings)return -EINVAL;
    {std::lock_guard<std::mutex> l(c->mutex);if(c->terminalFailure)return -ENODEV;if(c->flushing)return -EBUSY;c->cancelled=false;}
    dcg::Config config;std::string error;
#ifdef DCG_ASYNC_HOST_CONFIG
    config=DCG_ASYNC_HOST_CONFIG();
#else
    dcg::readConfig(config,error);
#endif
    if(c->async && asyncManaged(*request) && c->originalCallbacks.return_stream_buffers) {
        int ret=asyncSubmit(*c,*request,config,error);
        if(ret!=-ENOSPC)return ret;
    }
    // Keep external admissions ordered, but let recovery and flush submit to the
    // native HAL while this not-yet-accepted request waits for prior results.
    one.unlock();
    if(c->async) {
        std::unique_lock<std::mutex> prior(c->async->mutex);
        c->async->changed.wait(prior,[&] {
            return c->async->fatal || c->async->generation!=requestGeneration ||
                (c->async->pairs.empty() && c->async->orphans.empty() &&
                 !c->async->deviceErrorPending && !c->async->busy);
        });
    }
    one.lock();
    {std::lock_guard<std::mutex> l(c->mutex);if(c->terminalFailure)return -ENODEV;if(c->flushing)return -EBUSY;}
    if(c->cppInstalled&&!c->cppBarrier.admissionAllowed())return -EBUSY;
    if(c->async) {
        std::lock_guard<std::mutex> l(c->async->mutex);
        if(c->async->fatal)return -ENODEV;
        if(c->async->flushing || c->async->generation!=requestGeneration)return -EBUSY;
    }
    c->externalFrame=request->frame_number;
    dcg::Exposure low{},high{};double elapsed=0;
    const auto inherited=request->settings?request->settings:c->lastSettings;
    if(!inherited)return -EINVAL;
    auto settings=md.copy(inherited);if(!settings)return -ENOMEM;
    std::unique_ptr<camera_metadata_t,void(*)(camera_metadata_t*)> externalSettings(md.copy(inherited),md.free);
    if(!externalSettings){md.free(settings);return -ENOMEM;}
    int rawOutputs=0;for(uint32_t i=0;i<request->num_output_buffers;++i)rawOutputs+=request->output_buffers[i].stream&&request->output_buffers[i].stream->format==32;
    const bool manual=timingManual(settings);
    bool enabled=config.enabled&&manual&&rawOutputs==1;
    const bool automaticBypass=config.enabled&&rawOutputs==1&&!manual;
    if(automaticBypass)error="AE enabled; single-exposure bypass";
    int64_t t=md.value<int64_t>(settings,TAG_EXPOSURE,0),highExposure=0;
    int firstIso=0;
    dcg::SafeInput safeInput;
    if(enabled&&(config.isoHigh<isoMin||config.isoHigh>isoMax)){
        error="requested second ISO exceeds sensor range";enabled=false;
    }
    if(enabled){
        int64_t phasePeriod=0;if(!safetyPhasePeriod(c->timing,settings,phasePeriod,error)){md.free(settings);return -EINVAL;}
        if(!dcg::limitManualInput(config,md.value<int32_t>(settings,TAG_ISO,0),t,isoMin,isoMax,exposureMin,exposureMax,phasePeriod,safeInput,error)){md.free(settings);return -EINVAL;}
        firstIso=safeInput.appliedIso;t=safeInput.appliedNs;highExposure=safeInput.secondNs;
    }
    const dcg::SafeInput* safeReport=enabled?&safeInput:nullptr;
    dcg::RequestTiming requestTiming;std::string timingError;
    if(!dcg::planTiming(c->timing,rawOutputs>0,enabled,manual,requestedOutputPeriod(settings),t,highExposure,requestTiming,timingError)){md.free(settings);return -EINVAL;}
    if(!putTimingSettings(settings,requestTiming,false)){md.free(settings);return -ENOMEM;}
    if(enabled){uint8_t ae=0;if(!md.put(settings,TAG_AE,&ae,1)||!md.put(settings,TAG_ISO,&firstIso,1)||!md.put(settings,TAG_EXPOSURE,&t,1)){md.free(settings);return -ENOMEM;}}
    if(c->lastSettings)md.free(c->lastSettings);c->lastSettings=externalSettings.release();
    captureState(enabled?"capturing":(error.empty()||automaticBypass?"bypass":"error"),error,config,low,high,0,c->fusedFrames,0,safeReport);
    if(!runPhase(*c,*request,settings,error)){
        bool drained=flushAndRecover(*c);
        captureState("error",error,config,low,high,0,c->fusedFrames,0,safeReport);if(drained)deliver(*c,true);md.free(settings);return 0;
    }
    low=actual(*c);int index=rawIndex(*c);
    const int64_t lowDuration=md.value<int64_t>(c->metadata,TAG_DURATION,0);int64_t outputDuration=0;
    if(requestTiming.enforce&&!enabled&&!dcg::actualTiming(requestTiming,lowDuration,0,c->timing.maximumNs,outputDuration,timingError)){captureState("error",timingError,config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
    const uint32_t lowFrame=c->internalFrame;
    const uint64_t lowTimestamp=c->shutter;
    std::unique_ptr<camera_metadata_t,void(*)(camera_metadata_t*)> lowMetadata(md.copy(c->metadata),md.free);
    float pairBlack[4];memcpy(pairBlack,nativeBlack,sizeof(pairBlack));float pairWhite=nativeWhite;
    camera_metadata_entry_t calibration{};
    if(md.find(c->metadata,TAG_DYNAMIC_BLACK,&calibration)==0&&calibration.count==4)memcpy(pairBlack,calibration.data.f,sizeof(pairBlack));
    pairWhite=md.value<int32_t>(c->metadata,TAG_DYNAMIC_WHITE,int32_t(pairWhite));
    std::vector<uint16_t> lowPixels,highPixels,fused;
    if(enabled&&(index<0||!dcg::validPair(low,low)||!readRaw(*c,index,lowPixels,error))){if(error.empty())error="exactly one RAW_SENSOR output and actual exposure metadata required";captureState("error",error,config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
    if(enabled){
        int64_t highTime=highExposure;
        if(!md.put(settings,TAG_EXPOSURE,&highTime,1)||!md.put(settings,TAG_ISO,&config.isoHigh,1)||!putTimingSettings(settings,requestTiming,true)){captureState("error","high settings update failed",config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
        // Reuse buffers only after low capture completed and its fence signalled.
        std::vector<buffer_handle_t> handles;std::vector<camera3_stream_buffer_t> buffers;
        handles.reserve(request->num_output_buffers);buffers.reserve(request->num_output_buffers);
        std::vector<ReturnedBuffer> managedLow,explicitLow;
        for(auto& captured:c->buffers){
            const camera3_stream_buffer_t* input=nullptr;
            for(uint32_t i=0;i<request->num_output_buffers;++i)if(request->output_buffers[i].stream==captured.descriptor.stream){input=&request->output_buffers[i];break;}
            if(input&&input->buffer&&*input->buffer){
                // This synchronous process call and its original C++ scope
                // retain the framework request handles through both phases.
                if(enabled&&captured.descriptor.release_fence>=0){pollfd fence{captured.descriptor.release_fence,POLLIN,0};if(poll(&fence,1,3000)!=1){error="low output fence timeout";enabled=false;}else{close(captured.descriptor.release_fence);captured.descriptor.release_fence=-1;}}
                explicitLow.push_back(std::move(captured));
            }else managedLow.push_back(std::move(captured));
        }
        if(enabled&&!managedLow.empty()){
            if(!c->originalCallbacks.return_stream_buffers){error="HAL buffer management return callback unavailable";enabled=false;}
            else asyncReturn(*c,managedLow);
        }
        if(!enabled){for(auto& buffer:managedLow)explicitLow.push_back(std::move(buffer));}
        c->buffers=std::move(explicitLow);
        if(enabled)for(uint32_t i=0;i<request->num_output_buffers;++i){
            const auto& original=request->output_buffers[i];
            handles.push_back(original.buffer?*original.buffer:nullptr);
            auto output=original;output.buffer=&handles.back();output.acquire_fence=-1;output.release_fence=-1;buffers.push_back(output);
        }
        if(!enabled){captureState("error",error,config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
        if(enabled){
            camera3_capture_request_t second=*request;second.num_output_buffers=buffers.size();second.output_buffers=buffers.data();
            if(!runPhase(*c,second,settings,error)){bool drained=flushAndRecover(*c);captureState("error",error,config,low,high,0,c->fusedFrames,0,safeReport);if(drained)deliver(*c,true);md.free(settings);return 0;}
            high=actual(*c);index=rawIndex(*c);
            if(!dcg::actualTiming(requestTiming,lowDuration,md.value<int64_t>(c->metadata,TAG_DURATION,0),c->timing.maximumNs,outputDuration,timingError)){captureState("error",timingError,config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
            LOG("pair external=%u low_frame=%u low_iso=%d low_ns=%lld low_ts=%llu high_frame=%u high_iso=%d high_ns=%lld high_ts=%llu",c->externalFrame,lowFrame,low.iso,(long long)low.ns,(unsigned long long)lowTimestamp,c->internalFrame,high.iso,(long long)high.ns,(unsigned long long)c->shutter);
            double ratio=low.ns>0?double(high.ns)/low.ns:0;
            float highBlack[4];memcpy(highBlack,nativeBlack,sizeof(highBlack));
            if(md.find(c->metadata,TAG_DYNAMIC_BLACK,&calibration)==0&&calibration.count==4)memcpy(highBlack,calibration.data.f,sizeof(highBlack));
            float highWhite=md.value<int32_t>(c->metadata,TAG_DYNAMIC_WHITE,int32_t(nativeWhite));
            LOG("calibration low=%g,%g,%g,%g white=%g high=%g,%g,%g,%g white=%g",pairBlack[0],pairBlack[1],pairBlack[2],pairBlack[3],pairWhite,highBlack[0],highBlack[1],highBlack[2],highBlack[3],highWhite);
            if(index<0||!dcg::validPair(low,high)||low.iso!=firstIso||high.iso!=config.isoHigh||std::abs(ratio/(double(highExposure)/t)-1)>0.05){error="actual CaptureResult exposure/ISO did not match the requested pair";enabled=false;}
            if(enabled&&!dcg::verifyActualShutters(safeInput,low.ns,high.ns,error))enabled=false;
            else if(!readRaw(*c,index,highPixels,error))enabled=false;
            else {
                auto stream=c->buffers[index].descriptor.stream;fused.resize(lowPixels.size());
                if(!dcg::fuseGpu(lowPixels.data(),highPixels.data(),fused.data(),stream->width,stream->height,pairBlack,pairWhite,low,high,&elapsed,&error,highBlack,highWhite)){enabled=false;fused.clear();}
                // Development opt-in evidence: a root-created marker captures one
                // actual pair and GPU output, never synthetic test pixels.
                #ifndef DCG_ASYNC_HOST_TEST
                if(enabled&&access("/data/vendor/camera/dcg/capture_evidence",F_OK)==0){
                    auto save=[](const char* name,const std::vector<uint16_t>& pixels){std::string path=std::string("/data/vendor/camera/dcg/")+name;FILE* f=fopen(path.c_str(),"wb");if(!f)return false;bool ok=fwrite(pixels.data(),sizeof(uint16_t),pixels.size(),f)==pixels.size();ok=fclose(f)==0&&ok;return ok;};
                    bool ok=save("evidence-low.raw16",lowPixels)&&save("evidence-high.raw16",highPixels)&&save("evidence-fused.raw16",fused);
                    FILE* f=fopen("/data/vendor/camera/dcg/evidence.txt","w");if(f){fprintf(f,"width=%u height=%u low_iso=%d low_ns=%lld high_iso=%d high_ns=%lld low_black=%g,%g,%g,%g high_black=%g,%g,%g,%g low_white=%g high_white=%g low_frame=%u high_frame=%u external=%u timestamp=%llu files_ok=%d\n",stream->width,stream->height,low.iso,(long long)low.ns,high.iso,(long long)high.ns,pairBlack[0],pairBlack[1],pairBlack[2],pairBlack[3],highBlack[0],highBlack[1],highBlack[2],highBlack[3],pairWhite,highWhite,lowFrame,c->internalFrame,c->externalFrame,(unsigned long long)c->shutter,ok);fclose(f);}
                    unlink("/data/vendor/camera/dcg/capture_evidence");
                }
                #endif
            }
            if(!enabled){captureState("error",error,config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
            // Keep the reference exposure's color/WB/noise metadata. Timestamp
            // is the virtual completion exposure, also used for shutter/YUV.
            if(!lowMetadata){error="reference metadata allocation failed";captureState("error",error,config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
            md.free(c->metadata);c->metadata=lowMetadata.release();int64_t timestamp=c->shutter;md.put(c->metadata,TAG_TIMESTAMP,&timestamp,1);
        }
    }
    // Disabled/unsupported enhancement returns one normalized native exposure.
    // A failed second exposure or GPU operation returns a capture error above.
    if(index>=0){
        if(fused.empty()){
            if(lowPixels.empty()&&!readRaw(*c,index,lowPixels,error)){captureState("error",error,config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
            fused.resize(lowPixels.size());auto stream=c->buffers[index].descriptor.stream;
            if(pairWhite<=*std::max_element(pairBlack,pairBlack+4)){error="invalid native black/white calibration";captureState("error",error,config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
            for(size_t i=0;i<fused.size();++i){size_t x=i%stream->width,y=i/stream->width;float black=pairBlack[(y%2)*2+x%2];fused[i]=uint16_t(std::clamp((lowPixels[i]-black)/(pairWhite-black)*65535.f,0.f,65535.f)+.5f);}
        }
        auto& b=c->buffers[index];RawBuffer mapped;
        if(!b.mappingHandle()||!mapped.open(b.descriptor,b.mappingHandle(),true,error)){captureState("error",error,config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
        mapped.write(fused);
        if(!mapped.finish(error)){captureState("error",error,config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
        if(requestTiming.enforce&&!md.put(c->metadata,TAG_DURATION,&outputDuration,1)){captureState("error","output duration update failed",config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
        float black[4]={};int32_t white=65535;
        md.put(c->metadata,TAG_DYNAMIC_BLACK,black,4);md.put(c->metadata,TAG_DYNAMIC_WHITE,&white,1);
        md.put(c->metadata,TAG_ISO,&low.iso,1);md.put(c->metadata,TAG_EXPOSURE,&low.ns,1);
    } else if(enabled){error="no RAW_SENSOR stream";enabled=false;}
    if(!putVirtualTimingResult(c->metadata,requestTiming)){captureState("error","virtual fps result update failed",config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
    bool cancelled;{std::lock_guard<std::mutex> l(c->mutex);cancelled=c->cancelled;}
    if(cancelled){captureState("error","capture cancelled",config,low,high,0,c->fusedFrames,0,safeReport);deliver(*c,true);md.free(settings);return 0;}
    deliver(*c,false);
    if(enabled){++c->fusedFrames;captureState("fused","",config,low,high,elapsed,c->fusedFrames,captureOutputFps(*c,c->shutter),safeReport);}
    else captureState(error.empty()||automaticBypass?"bypass":"error",error,config,low,high,0,c->fusedFrames,0,safeReport);
    md.free(settings);return 0;
}
static int flushHook(const camera3_device_t* d) {
    auto c=byDevice(d);
    if(!c) {auto ops=originalFor(d);return ops?ops->flush(d):-EINVAL;}
    {
        std::lock_guard<std::mutex> l(c->mutex);
        c->flushing=true;c->cancelled=true;c->changed.notify_all();
    }
    asyncCancel(*c); // Wake window backpressure before taking the submission gate.
    std::unique_lock<std::mutex> one(c->requests);
    const int ret=c->originalOps->flush(d);
    asyncFlushed(*c,ret==0);
    if(ret) {
        std::lock_guard<std::mutex> l(c->mutex);
        c->terminalFailure=true;
        LOG("native flush failed; retaining callback maps and refusing new capture: %d",ret);
        return ret;
    }
    one.unlock();
    asyncDrain(*c); // Includes RAW access, GPU work, fences and external callbacks.
    std::vector<ReturnedBuffer> unclaimed;
    {std::lock_guard<std::mutex> lock(c->leaseMutex);for(auto& loan:c->acquiredLeases){camera3_stream_buffer_t b{};b.stream=loan.second.first;b.status=1;b.acquire_fence=b.release_fence=-1;unclaimed.emplace_back(b,loan.first,std::move(loan.second.second));}c->acquiredLeases.clear();}
    if(!unclaimed.empty())asyncReturn(*c,unclaimed);
    one.lock();
    if(c->serialRecoveryPending) {
        c->active=false;
        for(auto& expected:c->expected) {
            bool found=false;for(auto& b:c->buffers)found|=b.descriptor.stream==expected.descriptor.stream;
            if(!found) {auto missing=expected;missing.descriptor.status=1;missing.descriptor.acquire_fence=-1;missing.descriptor.release_fence=-1;c->buffers.push_back(missing);}
        }
        deliver(*c,true);c->serialRecoveryPending=false;
    }
    {
        std::lock_guard<std::mutex> l(c->mutex);c->flushing=false;
    }
    if(c->async) {
        std::lock_guard<std::mutex> l(c->async->mutex);
        c->async->flushing=false;c->async->changed.notify_all();
    }
    return ret;
}
static int configureHook(const camera3_device_t* d,camera3_stream_configuration_t* config) {
    if(!config) return -EINVAL;
    auto c=byDevice(d);
    if(!c) {auto ops=originalFor(d);return ops?ops->configure_streams(d,config):-EINVAL;}
    if(c->async) {
        bool pending;{std::lock_guard<std::mutex> l(c->async->mutex);pending=!c->async->pairs.empty()||c->async->busy;}
        if(pending) {int ret=flushHook(d);if(ret)return ret;}
    }
    std::lock_guard<std::mutex> one(c->requests);
    {std::lock_guard<std::mutex> l(c->mutex);if(c->terminalFailure)return -ENODEV;}
    for(uint32_t i=0;i<config->num_streams;++i) if(config->streams[i]&&config->streams[i]->format==32) {
        config->streams[i]->usage|=0x33;config->streams[i]->producer_usage|=0x33;
    }
    auto restoredRetention=c->retainedRaw.beforeNative(*config);
    int ret=c->originalOps->configure_streams(d,config);
    if(ret==0) {
        c->retainedRaw.configured(*config);
        c->timing=nativeTimings.configure(*config,frameMax);
        c->outputTimestamps.clear();
        if(c->lastSettings) {md.free(c->lastSettings);c->lastSettings=nullptr;}
        if(c->async) {std::lock_guard<std::mutex> l(c->async->mutex);++c->async->generation;}
    } else c->retainedRaw.failed(restoredRetention);
    return ret;
}
[[noreturn]] static void cppNativeCloseFailstop(CaptureContext& context,int result);
static int closeHook(hw_device_t* h) {
    auto d=(camera3_device_t*)h;auto c=byDevice(d);if(!c)return -EINVAL;
    if(c->cppInstalled) {
        if(!c->cppClosePrepared||!c->cppBarrier.owned(dcg::SessionBarrier::Call::Close))return -EBUSY;
        int result=c->originalClose(h);c->cppNativeCloseResult=result;
        if(result)cppNativeCloseFailstop(*c,result);
        c->cppNativeClosed=true;
        {std::lock_guard<std::mutex> l(contextsMutex);auto found=contexts.find(d);if(found!=contexts.end()&&found->second==c)contexts.erase(found);}
        return 0;
    }
    int drained=flushHook(d);
    if(drained) return drained; // Live hardware resources must retain their callback owner.
    std::lock_guard<std::mutex> one(c->requests);
    {std::lock_guard<std::mutex> l(c->mutex);c->flushing=true;}
    asyncStop(*c);
    // No queued completion can refer to the device after the join.
    int ret=c->originalClose(h);
    if(ret) {
        // Failed close keeps the context installed and rejects future requests.
        c->terminalFailure=true;
        if(c->async) {
            {std::lock_guard<std::mutex> l(c->async->mutex);c->async->stopping=false;c->async->fatal=true;}
            c->async->worker=std::thread(asyncWorker,c.get());
        }
        return ret;
    }
    {std::lock_guard<std::mutex> l(contextsMutex);contexts.erase(d);}
    return ret;
}
#include "session_barrier.inc"
static bool installCapture(void* session,const std::shared_ptr<void>& owner) {
    if(!owner||!prepareCppSessionHooks(session))return false;
    // Exact OPD2513 donor is SHA256-pinned at installation. Offsets verified
    // from CameraDeviceSession constructor and sProcessCaptureResult exports.
    auto d=*(camera3_device_t**)((char*)session+0x190);
    auto cb=(camera3_callback_ops_t*)((char*)session+0x50);
    if(!d||!d->ops||!d->ops->process_capture_request||!cb->process_capture_result||!cb->notify){LOG("ERROR camera3 adapter ABI rejected");return false;}
    auto c=std::make_shared<CaptureContext>();c->cppSession=session;c->cppOwner=owner;c->cppInstalled=true;c->device=d;c->callbacks=cb;c->originalCallbacks=*cb;c->originalClose=d->common.close;
    {
        std::lock_guard<std::mutex> l(contextsMutex);
        auto i=savedOps.find(d->ops);
        if(i==savedOps.end()||d->ops->process_capture_request!=&processHook){
            long ps=sysconf(_SC_PAGESIZE);uintptr_t address=(uintptr_t)d->ops&0x00ffffffffffffffULL;uintptr_t first=address&~(uintptr_t(ps)-1);
            uintptr_t end=(address+sizeof(camera3_device_ops_t)+ps-1)&~(uintptr_t(ps)-1);
            int protection=-1;FILE* maps=fopen("/proc/self/maps","r");char line[512];
            if(maps){while(fgets(line,sizeof(line),maps)){unsigned long a,b;char perms[5];if(sscanf(line,"%lx-%lx %4s",&a,&b,perms)==3&&first>=a&&end<=b){protection=(perms[0]=='r'?PROT_READ:0)|(perms[1]=='w'?PROT_WRITE:0)|(perms[2]=='x'?PROT_EXEC:0);break;}}fclose(maps);}
            if(protection<0){LOG("ERROR ops mapping unavailable");return false;}
            if(!(protection&PROT_WRITE)&&mprotect((void*)first,end-first,protection|PROT_WRITE)){LOG("ERROR ops mprotect");return false;}
            if(i==savedOps.end())i=savedOps.emplace(d->ops,*d->ops).first;else i->second=*d->ops;
            d->ops->process_capture_request=&processHook;d->ops->flush=&flushHook;d->ops->configure_streams=&configureHook;
            if(!(protection&PROT_WRITE))mprotect((void*)first,end-first,protection);
        }
        c->originalOps=&i->second;contexts[d]=c;cppContexts[session]=c;
    }
    try {asyncStart(*c);} catch(...) {
        {std::lock_guard<std::mutex> l(contextsMutex);contexts.erase(d);cppContexts.erase(session);}
        c->cppOwner.reset();return false;
    }
    cb->process_capture_result=&resultHook;cb->notify=&notifyHook;if(cb->request_stream_buffers)cb->request_stream_buffers=reinterpret_cast<void*>(&requestBuffersHook);if(cb->return_stream_buffers)cb->return_stream_buffers=&returnBuffersHook;d->common.close=&closeHook;
    LOG("camera3 adapter installed device=%p callback=%p",d,cb);
    return true;
}
