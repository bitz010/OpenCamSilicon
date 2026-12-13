#pragma once
#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <deque>
#include <functional>
#include <mutex>
#include <thread>
#include <utility>
namespace dcg {
class SessionBarrier {
public:
 enum class Call {Process,Configure,ConfigureV2,Flush,Close,CacheRemoval,Signal,Recovery,Destructor};
 class Guard;
private:
 std::mutex lifecycle;
 std::atomic<size_t> pending{0};
 std::atomic<bool> terminal{false};
 inline static thread_local Guard* owner=nullptr;
 static bool nestedAllowed(Call parent,Call child){return (parent==Call::Configure&&child==Call::ConfigureV2)||(parent==Call::ConfigureV2&&child==Call::Configure)||(parent==Call::Destructor&&child==Call::Close);}
public:
 void addPending(){pending.fetch_add(1,std::memory_order_acq_rel);}
 size_t pendingCount()const{return pending.load(std::memory_order_acquire);}
 void quarantine(){terminal.store(true,std::memory_order_release);}
 bool quarantined()const{return terminal.load(std::memory_order_acquire);}
 bool admissionAllowed()const;
 bool owned(Call call)const;
 class Guard {
  friend class SessionBarrier;
  SessionBarrier& barrier;
  Call call;
  Guard* previous=nullptr;
  std::unique_lock<std::mutex> lock;
  bool registered=false,accepted=false,isNested=false,originalRequests=false;
 public:
  Guard(SessionBarrier& target,Call operation,bool tryOnly,bool adoptPending=false,const std::function<void()>& beforeWait={}):barrier(target),call(operation),lock(target.lifecycle,std::defer_lock){
   if(owner&&&owner->barrier==&barrier){
    if(!nestedAllowed(owner->call,call))return;
    previous=owner;owner=this;accepted=true;isNested=true;return;
   }
   if(call!=Call::Process){if(!adoptPending)barrier.addPending();registered=true;}
   else if(barrier.pendingCount()||barrier.quarantined())return;
   if(beforeWait)beforeWait();
   if(tryOnly){if(!lock.try_lock())return;}else lock.lock();
   if(call==Call::Process&&(barrier.pendingCount()||barrier.quarantined())){lock.unlock();return;}
   previous=owner;owner=this;accepted=true;
  }
  ~Guard(){if(accepted)owner=previous;if(lock.owns_lock())lock.unlock();if(registered)barrier.pending.fetch_sub(1,std::memory_order_acq_rel);}
  Guard(const Guard&)=delete;Guard& operator=(const Guard&)=delete;
  bool valid()const{return accepted;}
  bool nested()const{return isNested;}
  void allowOriginalRequests(){if(accepted&&call==Call::CacheRemoval)originalRequests=true;}
 };
};
inline bool SessionBarrier::admissionAllowed()const{
 if(quarantined())return false;
 if(!pendingCount())return true;
 return owner&&&owner->barrier==this&&owner->originalRequests;
}
inline bool SessionBarrier::owned(Call call)const{
 for(auto guard=owner;guard;guard=guard->previous)if(&guard->barrier==this&&guard->call==call)return true;
 return false;
}
// Deferred work runs after a refusing RPC can return. This is process-owned and
// joined at destruction; no completion or cleanup thread is detached.
class JoinedSessionWork {
 std::mutex mutex;
 std::condition_variable changed;
 std::deque<std::function<void()>> jobs;
 bool stopping=false,active=false;
 std::thread worker;
 void run(){std::unique_lock<std::mutex> lock(mutex);for(;;){changed.wait(lock,[&]{return stopping||!jobs.empty();});if(jobs.empty()){if(stopping)return;continue;}auto job=std::move(jobs.front());jobs.pop_front();active=true;lock.unlock();job();lock.lock();active=false;changed.notify_all();}}
public:
 JoinedSessionWork():worker([this]{run();}){}
 ~JoinedSessionWork(){{std::lock_guard<std::mutex> lock(mutex);stopping=true;changed.notify_all();}if(worker.joinable())worker.join();}
 void enqueue(std::function<void()> job){std::lock_guard<std::mutex> lock(mutex);jobs.push_back(std::move(job));changed.notify_all();}
 void waitIdle(){std::unique_lock<std::mutex> lock(mutex);changed.wait(lock,[&]{return jobs.empty()&&!active;});}
};
} // namespace dcg
