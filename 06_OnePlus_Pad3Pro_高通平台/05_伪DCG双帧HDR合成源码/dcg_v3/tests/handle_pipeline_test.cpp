#include "../native/abi.h"
#include <atomic>
#include <cassert>
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <map>
#include <mutex>
#include <vector>
#include <thread>
#include <chrono>
#include <unistd.h>
static std::atomic<bool> pauseRead{false},readEntered{false},pauseReturn{false},returnEntered{false},pauseResult{false},resultEntered{false};
static std::mutex loanMutex;
using Key=std::pair<int,int>;
static std::map<Key,int> returnedKeys;
static std::map<int,buffer_handle_t> originalTokens;
static std::map<int,int> mapperFds;
static void leaseRead(buffer_handle_t handle,std::vector<uint16_t>& out){readEntered=true;while(pauseRead)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(handle&&handle->version==12&&handle->numFds==1&&handle->numInts==2);int id=handle->data[1];{std::lock_guard<std::mutex> lock(loanMutex);mapperFds[id]=handle->data[0];assert(Key(handle->data[0],id)!=Key(returnedKeys.begin()->first));}out.resize(4);assert(pread(handle->data[0],out.data(),8,0)==8);}
static void leaseWrite(buffer_handle_t handle,const std::vector<uint16_t>& data){assert(handle&&handle->version==12&&handle->numFds==1);assert(pwrite(handle->data[0],data.data(),data.size()*2,0)==ssize_t(data.size()*2));}
#define DCG_ASYNC_HOST_RAW_READ(handle,out) leaseRead(handle,out)
#define DCG_ASYNC_HOST_RAW_WRITE(handle,out) leaseWrite(handle,out)
#define main priorAsyncMain
#include "async_capture_test.cpp"
#undef main
static void waitFlag(const std::atomic<bool>& flag){for(int i=0;i<2000&&!flag;++i)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(flag);}
struct Loan {
 native_handle_t* header=nullptr;buffer_handle_t token=nullptr;int fd=-1,monitor=-1,id=0;bool originalClosed=false;
 explicit Loan(int identity){id=identity;char path[]="/tmp/dcg-handle-XXXXXX";fd=mkstemp(path);assert(fd>=0);unlink(path);uint16_t pixels[]={100,200,300,400};assert(write(fd,pixels,sizeof(pixels))==sizeof(pixels));monitor=dup(fd);assert(monitor>=0);header=static_cast<native_handle_t*>(malloc(sizeof(native_handle_t)+3*sizeof(int)));header->version=12;header->numFds=1;header->numInts=2;header->data[0]=fd;header->data[1]=id;header->data[2]=0x12345678;token=header;std::lock_guard<std::mutex> lock(loanMutex);returnedKeys[{fd,id}]=0;originalTokens[id]=token;}
 void closeOriginal(){assert(!originalClosed);assert(close(fd)==0);originalClosed=true;}
 void destroySource(){if(!originalClosed)closeOriginal();assert(header);memset(header,0xa5,sizeof(native_handle_t)+3*sizeof(int));free(header);header=nullptr;int sentinel=open("/dev/null",O_RDONLY|O_CLOEXEC);assert(sentinel>=0);if(sentinel!=fd){assert(dup2(sentinel,fd)==fd);close(sentinel);}}
 void checkReturned(){std::lock_guard<std::mutex> lock(loanMutex);assert(returnedKeys.at({fd,id})==1);assert(fcntl(fd,F_GETFD)>=0);}
 ~Loan(){if(header)free(header);if(fd>=0)close(fd);if(monitor>=0)close(monitor);}
};
static void popIdentity(const camera3_stream_buffer_t& b){if(!b.buffer){assert(b.status==1);return;}auto h=*b.buffer;assert(h&&h->version==12&&h->numFds==1&&h->numInts==2&&h->data[2]==0x12345678);std::lock_guard<std::mutex> lock(loanMutex);auto key=Key(h->data[0],h->data[1]);assert(returnedKeys.count(key)&&returnedKeys[key]==0);assert(h!=originalTokens.at(h->data[1]));++returnedKeys[key];}
static void vendorReturn(const camera3_callback_ops_t* cb,uint32_t count,const camera3_stream_buffer_t* const* buffers){returnEntered=true;while(pauseReturn)std::this_thread::sleep_for(std::chrono::milliseconds(1));for(uint32_t i=0;i<count;++i)popIdentity(*buffers[i]);frameworkReturn(cb,count,buffers);}
static void vendorResult(const camera3_callback_ops_t* cb,const camera3_capture_result_t* r){resultEntered=true;while(pauseResult)std::this_thread::sleep_for(std::chrono::milliseconds(1));for(uint32_t i=0;i<r->num_output_buffers;++i)popIdentity(r->output_buffers[i]);frameworkResult(cb,r);}
static void emitLoan(const std::shared_ptr<CaptureContext>& c,uint32_t frame,camera3_stream_t& stream,buffer_handle_t token,int status=0){camera_metadata_t* settings;{std::lock_guard<std::mutex> lock(c->async->mutex);settings=md.copy(c->async->frames.at(frame)->settings);}camera3_notify_msg_t shutter{};shutter.type=2;shutter.message.shutter.frame_number=frame;shutter.message.shutter.timestamp=1000000000+uint64_t(frame)*33333333;notifyHook(c->callbacks,&shutter);camera3_stream_buffer_t b{&stream,&token,status,-1,-1};camera3_capture_result_t r{};r.frame_number=frame;r.result=settings;r.partial_result=2;r.num_output_buffers=1;r.output_buffers=&b;resultHook(c->callbacks,&r);md.free(settings);}
int main(){
 camera3_device_ops_t ops{};ops.process_capture_request=fakeProcess;ops.flush=fakeFlush;camera3_device_t device{};device.ops=&ops;camera3_callback_ops_t callbacks{};auto c=std::make_shared<CaptureContext>();c->device=&device;c->originalOps=&ops;c->callbacks=&callbacks;c->originalCallbacks.process_capture_result=vendorResult;c->originalCallbacks.notify=frameworkNotify;c->originalCallbacks.return_stream_buffers=vendorReturn;c->timing={true,true,true,33333333,260468750,15,30};contexts[&device]=c;asyncStart(*c);
 camera3_stream_t raw{};raw.format=32;raw.width=raw.height=2;raw.max_buffers=8;buffer_handle_t empty=nullptr;camera3_stream_buffer_t out{&raw,&empty,0,-1,-1};camera3_capture_request_t request{};request.num_output_buffers=1;request.output_buffers=&out;auto settings=md.copy(nullptr);uint8_t ae=0;int64_t ns=1000000,duration=66666666;md.put(settings,TAG_AE,&ae,1);md.put(settings,TAG_EXPOSURE,&ns,1);md.put(settings,TAG_DURATION,&duration,1);request.settings=settings;dcg::Config config;config.enabled=true;config.isoLow=100;std::string error;
 Loan low(1),high(2);assert(asyncSubmit(*c,request,config,error)==0);pauseRead=true;readEntered=false;emitLoan(c,0,raw,low.token);waitFlag(readEntered);low.destroySource();pauseRead=false;waitFlag(returnEntered);low.checkReturned();pauseRead=true;readEntered=false;emitLoan(c,1,raw,high.token);waitFlag(readEntered);high.destroySource();pauseRead=false;settle(*c);low.checkReturned();high.checkReturned();assert(!seen.back().error);
 // Retired-frame duplicates use the opaque original token without touching it.
 int fence=eventfd(1,EFD_CLOEXEC);camera3_stream_buffer_t duplicate{&raw,&low.token,0,-1,fence};camera3_capture_result_t late{};late.frame_number=0;late.num_output_buffers=1;late.output_buffers=&duplicate;resultHook(&callbacks,&late);assert(fcntl(fence,F_GETFD)==-1&&errno==EBADF);low.checkReturned();
 // A fresh late orphan is a different lease and must be snapshotted/returned.
 Loan orphan(3);pauseReturn=true;returnEntered=false;camera3_stream_buffer_t extra{&raw,&orphan.token,0,-1,-1};late.output_buffers=&extra;resultHook(&callbacks,&late);waitFlag(returnEntered);orphan.destroySource();pauseReturn=false;settle(*c);orphan.checkReturned();
 // FD cloning failure still has the original cache identity for error return.
 Loan bad(4),errorHigh(5);request.frame_number=2;uint32_t first=c->sequence;assert(asyncSubmit(*c,request,config,error)==0);bad.closeOriginal();pauseReturn=true;returnEntered=false;emitLoan(c,first,raw,bad.token);waitFlag(returnEntered);bad.destroySource();pauseReturn=false;pauseResult=true;resultEntered=false;emitLoan(c,first+1,raw,errorHigh.token);waitFlag(resultEntered);errorHigh.destroySource();pauseResult=false;settle(*c);bad.checkReturned();errorHigh.checkReturned();assert(seen.back().error);
 // Serial request rejection snapshots expected identity before the native
 // process returns, so recovery never reads the now-freed request header.
 Loan serial(6);out.buffer=&serial.token;request.frame_number=3;hostConfig=config;reject=int(c->sequence);duringSubmit=[&](camera3_capture_request_t*){serial.destroySource();};assert(processHook(&device,&request)==0);duringSubmit={};reject=-1;serial.checkReturned();assert(seen.back().error);
 asyncStop(*c);contexts.clear();md.free(settings);puts("handle pipeline lifetime tests PASS: callback header/FD destruction, identity returns, mapper duplicates, retired duplicate/orphan, clone failure and serial expected recovery");
}
