#include "../native/buffer.h"
#include <cassert>
#include <sys/eventfd.h>
#include <thread>
#include <chrono>
int main(){
  int fd=eventfd(0,EFD_CLOEXEC);assert(fd>=0);
  auto begin=std::chrono::steady_clock::now();
  assert(!dcgmapper::waitFence(fd,20));
  auto elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-begin).count();
  assert(elapsed<500);
  // A timeout leaves the caller's fence valid and can be waited again.
  std::thread signal([fd]{std::this_thread::sleep_for(std::chrono::milliseconds(10));uint64_t one=1;assert(write(fd,&one,sizeof(one))==sizeof(one));});
  assert(dcgmapper::waitFence(fd,500));signal.join();close(fd);
  assert(!dcgmapper::waitFence(fd,20));
  puts("bounded fence tests PASS: timeout, retained ownership, later signal, invalid fd");
}
