#pragma once
#include <array>
#include <cstddef>
namespace x17 {
// Caller supplies synchronization. Fixed storage; never allocates or drops.
template<class T, size_t Capacity> class BoundedQueue {
 static_assert(Capacity>0,"queue capacity must be positive");
 std::array<T,Capacity> values{};size_t head=0,count=0;
public:
 bool empty()const{return count==0;}size_t size()const{return count;}
 bool full()const{return count==Capacity;}
 const T&front()const{return values[head];}
 bool push_back(const T&value){if(full())return false;values[(head+count)%Capacity]=value;++count;return true;}
 bool pop_front(){if(empty())return false;head=(head+1)%Capacity;--count;return true;}
 bool erase(const T&value){for(size_t i=0;i<count;++i)if(values[(head+i)%Capacity]==value){for(size_t j=i+1;j<count;++j)values[(head+j-1)%Capacity]=values[(head+j)%Capacity];--count;return true;}return false;}
};
}
