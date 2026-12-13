// Fake vendor session with real cache destruction order and blocked Binder return.
#define main asyncTransportRegressionMain
#include "async_capture_test.cpp"
#undef main
struct FakeSession {
 camera3_device_t device{};camera3_device_ops_t ops{};camera3_callback_ops_t callbacks{};
 std::vector<std::unique_ptr<native_handle_t>> handles;
 camera3_stream_t raw{};camera3_stream_t* streams[1]{};camera3_stream_configuration_t configuration{};
 std::atomic<int> nativeFlushes{0},nativeCloses{0},configures{0},processes{0},signals{0},cleanups{0};
 int flushFailure=0,closeFailure=0;bool nested=false;void* lastStatus=nullptr;
 std::weak_ptr<CaptureContext> context;
 native_handle_t* allocate(){auto handle=std::make_unique<native_handle_t>();handle->version=12;handle->numFds=0;handle->numInts=0;auto pointer=handle.get();handles.push_back(std::move(handle));return pointer;}
};
static std::atomic<bool> binderBlocked{false},binderEntered{false},rpcReturned{false};
static FakeSession* activeSession=nullptr;
static int nativeFlush(const camera3_device_t* device){auto session=static_cast<FakeSession*>(device->priv);++session->nativeFlushes;return session->flushFailure;}
static int nativeClose(hw_device_t* hardware){auto device=reinterpret_cast<camera3_device_t*>(hardware);auto session=static_cast<FakeSession*>(device->priv);++session->nativeCloses;return session->closeFailure;}
static int nativeConfigure(const camera3_device_t*,camera3_stream_configuration_t*){return 0;}
static Status originalConfigureV2(void* object,const void*,void*){auto session=static_cast<FakeSession*>(object);Status status=makeOkStatus();session->lastStatus=status.status;return status;}
static Status originalConfigure(void* object,const void* requested,void* output){auto session=static_cast<FakeSession*>(object);++session->configures;
 if(session->nested){Status nested=cppConfigureV2Hook(object,requested,output);assert(opaqueStatusOk(nested));discardOpaqueStatus(nested);}
 ++session->cleanups;session->handles.clear(); // Donor frees BEFORE camera3 configure.
 if(auto context=session->context.lock())assert(configureHook(&session->device,&session->configuration)==0);
 Status status=makeOkStatus();session->lastStatus=status.status;return status;}
static Status originalFlush(void* object){auto session=static_cast<FakeSession*>(object);if(auto context=session->context.lock()){int result=flushHook(&session->device);if(result)return makeErrorStatus(6,"native flush failed");}Status status=makeOkStatus();session->lastStatus=status.status;return status;}
static Status originalClose(void* object){auto session=static_cast<FakeSession*>(object);if(auto context=session->context.lock()){int ignored=closeHook(&session->device.common);(void)ignored;}++session->cleanups;session->handles.clear();Status status=makeOkStatus();session->lastStatus=status.status;return status;}
static Status originalProcess(void* object,const void* request,const void* caches,int32_t* processed){auto session=static_cast<FakeSession*>(object);++session->processes;bool valid=false;if(cppCachesPresent(caches,valid)){++session->cleanups;session->handles.clear();}if(auto context=session->context.lock()){int result=processHook(&session->device,const_cast<camera3_capture_request_t*>(static_cast<const camera3_capture_request_t*>(request)));if(result){if(processed)*processed=0;return makeErrorStatus(6,"request rejected");}}if(processed)*processed=1;Status status=makeOkStatus();session->lastStatus=status.status;return status;}
static Status originalSignal(void* object,const void*,int32_t){++static_cast<FakeSession*>(object)->signals;return makeOkStatus();}
static void originalDtor(void*){}
static void checkedReturn(const camera3_callback_ops_t* callbacks,uint32_t count,const camera3_stream_buffer_t* const* buffers){binderEntered=true;while(binderBlocked&&!rpcReturned)std::this_thread::sleep_for(std::chrono::milliseconds(1));for(uint32_t i=0;i<count;++i){assert(buffers[i]->buffer&&*buffers[i]->buffer);volatile int descriptorCount=(*buffers[i]->buffer)->numFds;assert(descriptorCount==0);}frameworkReturn(callbacks,count,buffers);}
static void checkedResult(const camera3_callback_ops_t* callbacks,const camera3_capture_result_t* result){for(uint32_t i=0;i<result->num_output_buffers;++i)if(result->output_buffers[i].buffer){volatile int descriptorCount=(*result->output_buffers[i].buffer)->numFds;assert(descriptorCount==0);}frameworkResult(callbacks,result);}
static std::shared_ptr<CaptureContext> setup(const std::shared_ptr<FakeSession>& session){session->ops.process_capture_request=fakeProcess;session->ops.flush=nativeFlush;session->ops.configure_streams=nativeConfigure;session->device.ops=&session->ops;session->device.priv=session.get();session->device.common.close=&closeHook;
 auto context=std::make_shared<CaptureContext>();context->device=&session->device;context->originalOps=&session->ops;context->callbacks=&session->callbacks;context->originalCallbacks.process_capture_result=checkedResult;context->originalCallbacks.notify=frameworkNotify;context->originalCallbacks.return_stream_buffers=checkedReturn;context->originalClose=nativeClose;context->cppInstalled=true;context->cppSession=session.get();context->cppOwner=session;context->timing={true,true,true,33333333,260468750,15,30};session->context=context;
 session->raw.format=32;session->raw.width=2;session->raw.height=2;session->raw.max_buffers=4;session->streams[0]=&session->raw;session->configuration.num_streams=1;session->configuration.streams=session->streams;
 {std::lock_guard<std::mutex> lock(contextsMutex);contexts[&session->device]=context;cppContexts[session.get()]=context;}
 asyncStart(*context);return context;
}
static void waitEntered(){for(int i=0;i<2000&&!binderEntered;++i)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(binderEntered);}
int main(){
 cppHooks.close=originalClose;cppHooks.flush=originalFlush;cppHooks.configure=originalConfigure;cppHooks.configureV2=originalConfigureV2;cppHooks.process=originalProcess;cppHooks.signal=originalSignal;cppHooks.d0=originalDtor;cppHooks.d1=originalDtor;cppHooks.verified=true;
 nativeTimings.replace({{32,2,2,33333333}},true,{{15,15},{15,30},{30,30}});frameMax=260468750;hostConfig.enabled=true;hostConfig.isoLow=100;
 auto session=std::make_shared<FakeSession>();auto context=setup(session);activeSession=session.get();
 auto metadata=md.copy(nullptr);uint8_t ae=0;int iso=500;int64_t exposure=1000000,period=66666666;md.put(metadata,TAG_AE,&ae,1);md.put(metadata,TAG_ISO,&iso,1);md.put(metadata,TAG_EXPOSURE,&exposure,1);md.put(metadata,TAG_DURATION,&period,1);buffer_handle_t empty=nullptr;camera3_stream_buffer_t output{&session->raw,&empty,0,-1,-1};camera3_capture_request_t request{};request.frame_number=1;request.settings=metadata;request.num_output_buffers=1;request.output_buffers=&output;std::vector<int> caches;int32_t processed=0;
 Status process=cppProcessHook(session.get(),&request,&caches,&processed);assert(opaqueStatusOk(process)&&processed==1);discardOpaqueStatus(process);
 auto low=session->allocate();auto high=session->allocate();binderBlocked=true;binderEntered=false;rpcReturned=false;complete(context,0,session->raw,low);waitEntered();complete(context,1,session->raw,high);
 // ReturnStreamBuffers waits for configure RPC return. Configure MUST refuse,
 // retaining old cache pointers until the RPC can release this callback.
 Status refused=cppConfigureHook(session.get(),nullptr,nullptr);assert(!opaqueStatusOk(refused)&&session->cleanups==0);discardOpaqueStatus(refused);assert(!context->cppBarrier.admissionAllowed());rpcReturned=true;cppSessionWork().waitIdle();binderBlocked=false;assert(context->async->pairs.empty()&&context->cppBarrier.admissionAllowed());
 session->nested=true;Status configured=cppConfigureHook(session.get(),nullptr,nullptr);assert(opaqueStatusOk(configured)&&configured.status==session->lastStatus&&session->cleanups==1);discardOpaqueStatus(configured);
 // Nonempty cache removal is also before processHook in the donor.
 request.frame_number=2;process=cppProcessHook(session.get(),&request,&caches,&processed);assert(opaqueStatusOk(process));discardOpaqueStatus(process);low=session->allocate();high=session->allocate();complete(context,2,session->raw,low);complete(context,3,session->raw,high,false);std::vector<int> removals{17};const int cleanups=session->cleanups;processed=99;Status removed=cppProcessHook(session.get(),&request,&removals,&processed);assert(!opaqueStatusOk(removed)&&processed==0&&session->cleanups==cleanups);discardOpaqueStatus(removed);cppSessionWork().waitIdle();assert(context->async->pairs.empty());
 // Early flush establishes drain before the stock C++ flush body is entered.
 request.frame_number=3;process=cppProcessHook(session.get(),&request,&caches,&processed);assert(opaqueStatusOk(process));discardOpaqueStatus(process);low=session->allocate();high=session->allocate();complete(context,4,session->raw,low);complete(context,5,session->raw,high,false);Status flushed=cppFlushHook(session.get());assert(opaqueStatusOk(flushed)&&context->async->pairs.empty());discardOpaqueStatus(flushed);
 // A failed raw flush does not enter donor cleanup and pins the live session.
 request.frame_number=4;process=cppProcessHook(session.get(),&request,&caches,&processed);assert(opaqueStatusOk(process));discardOpaqueStatus(process);low=session->allocate();high=session->allocate();complete(context,6,session->raw,low);complete(context,7,session->raw,high,false);session->flushFailure=-EIO;const int beforeFailure=session->cleanups;Status failed=cppFlushHook(session.get());assert(!opaqueStatusOk(failed)&&context->cppBarrier.quarantined()&&session->cleanups==beforeFailure&&context->cppOwner);discardOpaqueStatus(failed);session->flushFailure=0;failed=cppFlushHook(session.get());assert(opaqueStatusOk(failed));discardOpaqueStatus(failed);
 // Stock C++ close ignores a native C close error. Host fail-stop injection
 // verifies execution never reaches that donor cleanup statement.
 session->closeFailure=-EIO;bool stopped=false;try{Status closing=cppCloseHook(session.get());discardOpaqueStatus(closing);}catch(const HostCloseFailstop&){stopped=true;}assert(stopped&&session->cleanups==beforeFailure&&cppContexts.count(session.get())==1&&context->cppOwner);
 session->closeFailure=0;Status closing=cppCloseHook(session.get());assert(opaqueStatusOk(closing)&&context->cppRetired&&!context->cppOwner&&contexts.empty()&&cppContexts.empty());discardOpaqueStatus(closing);assert(!context->async->worker.joinable());
 // Physical sessions forward their opaque original status unchanged.
 FakeSession physical;Status forwarded=cppConfigureHook(&physical,nullptr,nullptr);assert(opaqueStatusOk(forwarded)&&forwarded.status==physical.lastStatus&&physical.configures==1);discardOpaqueStatus(forwarded);
 md.free(metadata);session.reset();context.reset();puts("C++ adapter tests passed: early cache-free boundary, blocked configure RPC callback, deferred drain, cache removal, flush failure pinning, opaque status forwarding, nested V2, close fail-stop, physical forwarding");return 0;
}
