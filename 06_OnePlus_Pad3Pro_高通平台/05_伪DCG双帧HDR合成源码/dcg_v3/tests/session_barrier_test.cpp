#include "../native/session_barrier.h"
#include <cassert>
#include <atomic>
#include <chrono>
#include <thread>
#include <iostream>
using dcg::SessionBarrier;
static void waitFlag(const std::atomic<bool>& flag){for(int i=0;i<2000&&!flag;++i)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(flag);}
int main(){
 SessionBarrier barrier;dcg::JoinedSessionWork work;
 std::atomic<bool> rpcReturned{false},callbackInside{false},callbackReturned{false},cleanup{false},recoveryDone{false};
 std::thread callback([&]{callbackInside=true;while(!rpcReturned)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(!cleanup);callbackReturned=true;});
 waitFlag(callbackInside);
 // A configure RPC cannot wait for a return callback that waits for this RPC.
 {SessionBarrier::Guard configure(barrier,SessionBarrier::Call::Configure,true);assert(configure.valid());assert(!barrier.admissionAllowed());
  assert(!callbackReturned);barrier.addPending();
  work.enqueue([&]{SessionBarrier::Guard recovery(barrier,SessionBarrier::Call::Recovery,false,true);assert(recovery.valid());waitFlag(callbackReturned);recoveryDone=true;});
 }
 assert(!cleanup&&!recoveryDone&&!barrier.admissionAllowed());rpcReturned=true;callback.join();work.waitIdle();assert(recoveryDone&&barrier.admissionAllowed());
 // A verified nested configure/V2 does not reacquire its own lifecycle mutex.
 {SessionBarrier::Guard configure(barrier,SessionBarrier::Call::Configure,true);assert(configure.valid());SessionBarrier::Guard v2(barrier,SessionBarrier::Call::ConfigureV2,true);assert(v2.valid()&&v2.nested());assert(!barrier.admissionAllowed());cleanup=true;}
 assert(barrier.admissionAllowed());
 std::atomic<bool> originalEntered{false},finishOriginal{false},flushEntered{false},finishFlush{false};
 std::thread first([&]{SessionBarrier::Guard configure(barrier,SessionBarrier::Call::Configure,true);assert(configure.valid());originalEntered=true;waitFlag(finishOriginal);});waitFlag(originalEntered);
 std::thread second([&]{SessionBarrier::Guard flush(barrier,SessionBarrier::Call::Flush,false);assert(flush.valid());flushEntered=true;waitFlag(finishFlush);});
 for(int i=0;i<2000&&barrier.pendingCount()<2;++i)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(barrier.pendingCount()==2&&!barrier.admissionAllowed());finishOriginal=true;first.join();waitFlag(flushEntered);assert(barrier.pendingCount()==1&&!barrier.admissionAllowed());finishFlush=true;second.join();assert(barrier.admissionAllowed());
 // Cache removal may submit only after an explicit quiescence check.
 {SessionBarrier::Guard cache(barrier,SessionBarrier::Call::CacheRemoval,true);assert(cache.valid()&&!barrier.admissionAllowed());cache.allowOriginalRequests();assert(barrier.admissionAllowed());SessionBarrier::Guard unverified(barrier,SessionBarrier::Call::Flush,true);assert(!unverified.valid());}
 barrier.quarantine();assert(!barrier.admissionAllowed());
 std::cout<<"session barrier tests passed: configure RPC/callback deadlock avoidance, deferred drain, pending counters, full-call admission block, verified nesting, cache-removal ownership, quarantine\n";
}
