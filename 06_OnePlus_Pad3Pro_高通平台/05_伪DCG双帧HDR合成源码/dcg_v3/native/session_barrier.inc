// SHA-pinned CameraDeviceSession boundary. Slot/entry pairs are checked against
// the actual donor before modifying its original vtable in place.
struct CppSessionHooks {
 using Simple=Status(*)(void*);
 using Configure=Status(*)(void*,const void*,void*);
 using Process=Status(*)(void*,const void*,const void*,int32_t*);
 using Signal=Status(*)(void*,const void*,int32_t);
 using Destructor=void(*)(void*);
 Simple close=nullptr,flush=nullptr;
 Configure configure=nullptr,configureV2=nullptr;
 Process process=nullptr;
 Signal signal=nullptr;
 Destructor d0=nullptr,d1=nullptr;
 bool verified=false;
};
static CppSessionHooks cppHooks;
static std::mutex cppHookMutex;
static std::map<void*,std::shared_ptr<CaptureContext>> cppContexts;
static std::shared_ptr<CaptureContext> byCppSession(void* session){std::lock_guard<std::mutex> lock(contextsMutex);auto found=cppContexts.find(session);return found==cppContexts.end()?nullptr:found->second;}
static dcg::JoinedSessionWork& cppSessionWork(){static dcg::JoinedSessionWork work;return work;}
static bool cppQuiescent(CaptureContext& context){
 std::unique_lock<std::mutex> submit(context.requests,std::try_to_lock);if(!submit.owns_lock())return false;
 {std::lock_guard<std::mutex> lock(context.mutex);if(context.active||context.serialRecoveryPending)return false;}
 if(!context.async)return true;
 std::lock_guard<std::mutex> lock(context.async->mutex);
 return context.async->pairs.empty()&&context.async->orphans.empty()&&!context.async->busy&&!context.async->deviceErrorPending;
}
static void cppMarkCancellation(CaptureContext& context){
 {std::lock_guard<std::mutex> lock(context.mutex);context.flushing=true;context.cancelled=true;context.changed.notify_all();}
 asyncCancel(context);
}
static int cppDrain(CaptureContext& context){
 const int result=flushHook(context.device);
 if(result){context.cppBarrier.quarantine();std::lock_guard<std::mutex> lock(context.mutex);context.terminalFailure=true;}
 return result;
}
static void retireCppSession(const std::shared_ptr<CaptureContext>& context){
 if(context->cppRetired.exchange(true))return;
 {std::lock_guard<std::mutex> lock(contextsMutex);
  auto device=contexts.find(context->device);if(device!=contexts.end()&&device->second==context)contexts.erase(device);
  auto session=cppContexts.find(context->cppSession);if(session!=cppContexts.end()&&session->second==context)cppContexts.erase(session);
 }
 // Releasing the pin may run D1. No lookup/worker mutex is held; the session
 // mapping is retired and the original close has already completed.
 context->cppOwner.reset();
}
[[noreturn]] static void cppNativeCloseFailstop(CaptureContext& context,int result){
 context.cppBarrier.quarantine();context.terminalFailure=true;
 LOG("FATAL native close failed %d; refusing to resume donor C++ cache cleanup",result);
#ifdef DCG_ASYNC_HOST_TEST
 throw HostCloseFailstop{};
#else
 // Donor C++ close ignores C-close failures and continues freeing caches. It
 // cannot safely resume on this path. A provider fail-stop preserves the
 // boundary instead of masking its failure or allowing a handle UAF.
 abort();
#endif
}
static Status cppDoClose(const std::shared_ptr<CaptureContext>& context){
 if(!cppQuiescent(*context))return makeErrorStatus(6,"session still owns capture resources");
 {std::lock_guard<std::mutex> lock(context->mutex);context->flushing=true;}
 asyncStop(*context);
 context->cppClosePrepared=true;context->cppNativeCloseResult=-ENODEV;
 Status result=cppHooks.close(context->cppSession);
 context->cppClosePrepared=false;
 if(context->cppNativeClosed){retireCppSession(context);return result;}
 context->cppBarrier.quarantine();context->terminalFailure=true;
 if(opaqueStatusOk(result)){discardOpaqueStatus(result);return makeErrorStatus(6,"native close did not confirm teardown");}
 return result;
}
static void queueCppRecovery(const std::shared_ptr<CaptureContext>& context,bool close){
 auto& queued=close?context->cppCloseQueued:context->cppRecoveryQueued;
 if(queued.exchange(true))return;
 context->cppBarrier.addPending();
 cppMarkCancellation(*context); // Wake capacity waits before the recovery worker takes the lifecycle gate.
 cppSessionWork().enqueue([context,close]{
  dcg::SessionBarrier::Guard scope(context->cppBarrier,close?dcg::SessionBarrier::Call::Close:dcg::SessionBarrier::Call::Recovery,false,true);
  if(!scope.valid()){context->cppBarrier.quarantine();return;}
  if(!context->cppRetired&&cppDrain(*context)==0&&close){Status result=cppDoClose(context);if(!opaqueStatusOk(result))LOG("deferred C++ close did not complete");discardOpaqueStatus(result);}
  if(close)context->cppCloseQueued=false;else context->cppRecoveryQueued=false;
 });
}
static Status cppCloseHook(void* session){
 auto context=byCppSession(session);if(!context)return cppHooks.close(session);
 dcg::SessionBarrier::Guard scope(context->cppBarrier,dcg::SessionBarrier::Call::Close,true);
 if(!scope.valid()||!cppQuiescent(*context)){queueCppRecovery(context,true);return makeErrorStatus(6,"close deferred until RPC releases managed callbacks");}
 return cppDoClose(context);
}
static Status cppConfigureCommon(void* session,const void* requested,void* output,bool v2){
 auto original=v2?cppHooks.configureV2:cppHooks.configure;
 auto context=byCppSession(session);if(!context)return original(session,requested,output);
 dcg::SessionBarrier::Guard scope(context->cppBarrier,v2?dcg::SessionBarrier::Call::ConfigureV2:dcg::SessionBarrier::Call::Configure,true);
 if(context->cppBarrier.quarantined())return makeErrorStatus(6,"session quarantined");
 if(!scope.valid()||!cppQuiescent(*context)){
  // Never wait inside configure: returnStreamBuffers may wait for this RPC.
  queueCppRecovery(context,false);return makeErrorStatus(6,"configuration refused while capture callbacks are pending");
 }
 return original(session,requested,output);
}
static Status cppConfigureHook(void* session,const void* requested,void* output){return cppConfigureCommon(session,requested,output,false);}
static Status cppConfigureV2Hook(void* session,const void* requested,void* output){return cppConfigureCommon(session,requested,output,true);}
static Status cppFlushHook(void* session){
 auto context=byCppSession(session);if(!context)return cppHooks.flush(session);
 dcg::SessionBarrier::Guard scope(context->cppBarrier,dcg::SessionBarrier::Call::Flush,false,false,[&]{cppMarkCancellation(*context);});
 if(!scope.valid()||cppDrain(*context)!=0)return makeErrorStatus(6,"native flush could not establish quiescence");
 return cppHooks.flush(session);
}
static bool cppCachesPresent(const void* caches,bool& valid){
 valid=caches!=nullptr;if(!valid)return false;
 uintptr_t span[2];memcpy(span,caches,sizeof(span));valid=span[1]>=span[0]&&(span[0]!=0||span[1]==0);return valid&&span[0]!=span[1];
}
static Status cppProcessHook(void* session,const void* requested,const void* caches,int32_t* processed){
 auto context=byCppSession(session);if(!context)return cppHooks.process(session,requested,caches,processed);
 bool valid=false;const bool removal=cppCachesPresent(caches,valid);
 if(!valid){if(processed)*processed=0;return makeErrorStatus(6,"invalid cache-removal vector");}
 dcg::SessionBarrier::Guard scope(context->cppBarrier,removal?dcg::SessionBarrier::Call::CacheRemoval:dcg::SessionBarrier::Call::Process,true);
 if(!scope.valid()||context->cppBarrier.quarantined()){if(processed)*processed=0;return makeErrorStatus(6,"session admission blocked");}
 if(removal&&!cppQuiescent(*context)){if(processed)*processed=0;queueCppRecovery(context,false);return makeErrorStatus(6,"cache removal refused while buffers are pending");}
 if(removal)scope.allowOriginalRequests();
 return cppHooks.process(session,requested,caches,processed);
}
static Status cppSignalHook(void* session,const void* streamIds,int32_t counter){
 auto context=byCppSession(session);if(!context)return cppHooks.signal(session,streamIds,counter);
 dcg::SessionBarrier::Guard scope(context->cppBarrier,dcg::SessionBarrier::Call::Signal,true);
 if(!scope.valid()||context->cppBarrier.quarantined())return makeErrorStatus(6,"stream flush blocked by lifecycle operation");
 // Reviewed donor signalStreamFlush builds a stream pointer array and invokes
 // native signal only; it performs no importer/cache destruction.
 return cppHooks.signal(session,streamIds,counter);
}
static void cppDestructorHook(void* session,bool deleting){
 auto context=byCppSession(session);
 if(!context){(deleting?cppHooks.d0:cppHooks.d1)(session);return;}
 // A live mapped virtual session has a strong owner pin. An unexpected direct
 // destructor must not run D1's unconditional cleanup before deferred close.
 queueCppRecovery(context,true);
 LOG("mapped virtual destructor quarantined until verified close; deleting=%d",deleting);
}
static void cppD0Hook(void* session){cppDestructorHook(session,true);}
static void cppD1Hook(void* session){cppDestructorHook(session,false);}
static bool prepareCppSessionHooks(void* session){
#ifdef DCG_ASYNC_HOST_TEST
 (void)session;return cppHooks.verified;
#else
 std::lock_guard<std::mutex> lock(cppHookMutex);
 constexpr const char* symbol="_ZTVN7android8hardware6camera6device14implementation19CameraDeviceSessionE";
 void* library=dlopen("/vendor/lib64/camx.device-impl.so",RTLD_NOW);if(!library)return false;
 auto table=static_cast<uintptr_t*>(dlsym(library,symbol));if(!table)return false;
 Dl_info info{};if(!dladdr(table,&info))return false;
 const auto address=[](uintptr_t value){return value&uintptr_t(0x00ffffffffffffffULL);};
 const uintptr_t base=address(reinterpret_cast<uintptr_t>(info.dli_fbase));
 if(address(reinterpret_cast<uintptr_t>(table))-base!=0x4c0f8)return false;
 auto point=table+2;if(address(reinterpret_cast<uintptr_t>(*static_cast<uintptr_t**>(session)))!=address(reinterpret_cast<uintptr_t>(point)))return false;
 if(cppHooks.verified)return true;
 struct Slot {size_t index;uintptr_t offset;};
 const Slot checked[]={{6,0x2a140},{7,0x2a3f0},{9,0x2adac},{13,0x2b3e0},{14,0x2b6c8},{17,0x2bfa0}};
 for(auto slot:checked)if(address(point[slot.index])-base!=slot.offset)return false;
 auto d0=dlsym(library,"_ZN7android8hardware6camera6device14implementation19CameraDeviceSessionD0Ev");
 auto d1=dlsym(library,"_ZN7android8hardware6camera6device14implementation19CameraDeviceSessionD1Ev");
 if(!d0||!d1||address(point[1])!=address(reinterpret_cast<uintptr_t>(d0))||address(point[0])!=address(reinterpret_cast<uintptr_t>(d1)))return false;
 CppSessionHooks original;original.d0=reinterpret_cast<CppSessionHooks::Destructor>(point[1]);original.d1=reinterpret_cast<CppSessionHooks::Destructor>(point[0]);original.close=reinterpret_cast<CppSessionHooks::Simple>(point[6]);original.configure=reinterpret_cast<CppSessionHooks::Configure>(point[7]);original.flush=reinterpret_cast<CppSessionHooks::Simple>(point[9]);original.process=reinterpret_cast<CppSessionHooks::Process>(point[13]);original.signal=reinterpret_cast<CppSessionHooks::Signal>(point[14]);original.configureV2=reinterpret_cast<CppSessionHooks::Configure>(point[17]);
 const long page=sysconf(_SC_PAGESIZE);const uintptr_t begin=address(reinterpret_cast<uintptr_t>(table))&~(uintptr_t(page)-1);const uintptr_t end=(address(reinterpret_cast<uintptr_t>(table))+200+page-1)&~(uintptr_t(page)-1);
 int protection=-1;FILE* maps=fopen("/proc/self/maps","r");char line[512];if(maps){while(fgets(line,sizeof(line),maps)){unsigned long low,high;char permissions[5];if(sscanf(line,"%lx-%lx %4s",&low,&high,permissions)==3&&begin>=low&&end<=high){protection=(permissions[0]=='r'?PROT_READ:0)|(permissions[1]=='w'?PROT_WRITE:0)|(permissions[2]=='x'?PROT_EXEC:0);break;}}fclose(maps);}
 if(protection<0||(!(protection&PROT_WRITE)&&mprotect(reinterpret_cast<void*>(begin),end-begin,protection|PROT_WRITE)))return false;
 cppHooks=original;
 point[0]=reinterpret_cast<uintptr_t>(&cppD1Hook);point[1]=reinterpret_cast<uintptr_t>(&cppD0Hook);point[6]=reinterpret_cast<uintptr_t>(&cppCloseHook);point[7]=reinterpret_cast<uintptr_t>(&cppConfigureHook);point[9]=reinterpret_cast<uintptr_t>(&cppFlushHook);point[13]=reinterpret_cast<uintptr_t>(&cppProcessHook);point[14]=reinterpret_cast<uintptr_t>(&cppSignalHook);point[17]=reinterpret_cast<uintptr_t>(&cppConfigureV2Hook);
 cppHooks.verified=true;
 if(!(protection&PROT_WRITE)&&mprotect(reinterpret_cast<void*>(begin),end-begin,protection)){LOG("ERROR C++ vtable protection restore failed");return false;}
 LOG("verified CameraDeviceSession barrier installed at %p; original vptr retained",point);return true;
#endif
}
