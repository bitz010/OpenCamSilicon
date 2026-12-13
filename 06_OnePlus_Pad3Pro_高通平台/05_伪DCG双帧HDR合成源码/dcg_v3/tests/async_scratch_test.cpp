#ifndef DCG_REUSE_RAW_SCRATCH
#define DCG_REUSE_RAW_SCRATCH 1
#endif
#ifndef DCG_PROFILE_STAGES
#define DCG_PROFILE_STAGES 1
#endif
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <cmath>
#include "../native/abi.h"
#include <algorithm>
#include <atomic>
#include <map>
#include <mutex>
#include <vector>
#include <thread>
#include <chrono>
#include <cassert>
static std::atomic<int> lowProfiles{0},deliveryProfiles{0};
static std::atomic<bool> invalidProfile{false};
static void profileLog(const char* format,...){if(strncmp(format,"dcg profile ",12)!=0)return;char text[512];va_list args;va_start(args,format);vsnprintf(text,sizeof(text),format,args);va_end(args);unsigned frame=0;double a=0,b=0,c=0;
 if(strncmp(text,"dcg profile low ",16)==0){if(sscanf(text,"dcg profile low external=%u read_return_ms=%lf",&frame,&a)!=2||!std::isfinite(a)||a<0)invalidProfile=true;++lowProfiles;}
 else if(strncmp(text,"dcg profile deliver ",20)==0){if(sscanf(text,"dcg profile deliver external=%u transform_ms=%lf result_callback_ms=%lf telemetry_ms=%lf",&frame,&a,&b,&c)!=4||!std::isfinite(a)||!std::isfinite(b)||!std::isfinite(c)||a<0||b<0||c<0)invalidProfile=true;++deliveryProfiles;}}
#define LOG(...) profileLog(__VA_ARGS__)
static std::mutex pixelMutex;
static std::map<buffer_handle_t,std::vector<uint16_t>> pixelData;
static std::atomic<int> vectorGrowth{0},sizeReset{0};
static std::atomic<bool> holdGpu{false},gpuEntered{false};
static const uint16_t *gpuLow=nullptr,*gpuHigh=nullptr;static uint16_t* gpuOut=nullptr;
static void readPixels(buffer_handle_t handle,std::vector<uint16_t>& out){std::lock_guard<std::mutex> lock(pixelMutex);const auto& input=pixelData.at(handle);if(out.capacity()<input.size())++vectorGrowth;if(out.size()!=input.size())++sizeReset;out.resize(input.size());std::copy(input.begin(),input.end(),out.begin());}
static void writePixels(buffer_handle_t handle,const std::vector<uint16_t>& out){std::lock_guard<std::mutex> lock(pixelMutex);pixelData.at(handle)=out;}
static void beforeGpu(const uint16_t* low,const uint16_t* high,uint16_t* out,uint32_t,uint32_t){gpuLow=low;gpuHigh=high;gpuOut=out;gpuEntered=true;while(holdGpu)std::this_thread::sleep_for(std::chrono::milliseconds(1));}
#define DCG_ASYNC_HOST_RAW_READ(handle,out) readPixels(handle,out)
#define DCG_ASYNC_HOST_RAW_WRITE(handle,out) writePixels(handle,out)
#define DCG_ASYNC_HOST_BEFORE_GPU(low,high,out,w,h) beforeGpu(low,high,out,w,h)
#define DCG_ASYNC_HOST_GPU_PIXEL(low,high) uint16_t(2*(low)+3*(high))
#define DCG_ASYNC_MAX_PAIRS 4
#define DCG_ASYNC_LEASE_CREDITS 1
#define main priorAsyncMain
#include "async_capture_test.cpp"
#undef main
static int configureNative(const camera3_device_t*,camera3_stream_configuration_t*){return 0;}
static void waitFlag(const std::atomic<bool>& flag){for(int i=0;i<2000&&!flag;++i)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(flag);}
static void waitCancelled(const std::shared_ptr<CaptureContext>& c){for(int i=0;i<2000;++i){{std::lock_guard<std::mutex> lock(c->async->mutex);if(c->async->flushing)return;}std::this_thread::sleep_for(std::chrono::milliseconds(1));}assert(false&&"cancellation did not start");}
static void fillPixels(buffer_handle_t low,buffer_handle_t high,size_t count,int l,int h){std::lock_guard<std::mutex> lock(pixelMutex);auto& a=pixelData[low];auto& b=pixelData[high];a.resize(count);b.resize(count);for(size_t i=0;i<count;++i){a[i]=l+i%17;b[i]=h+i%13;}}
static void checkPixels(buffer_handle_t high,size_t count,int l,int h){std::lock_guard<std::mutex> lock(pixelMutex);const auto& out=pixelData.at(high);assert(out.size()==count);for(size_t i=0;i<count;++i)assert(out[i]==2*(l+i%17)+3*(h+i%13));}
int main(){
 nativeTimings.replace({{32,37,29,33333333},{32,43,31,33333333}},true,{{15,15},{15,30},{30,30}});frameMax=260468750;
 camera3_device_ops_t ops{};ops.process_capture_request=fakeProcess;ops.flush=fakeFlush;ops.configure_streams=configureNative;camera3_device_t device{};device.ops=&ops;camera3_callback_ops_t callbacks{};
 auto c=std::make_shared<CaptureContext>();c->device=&device;c->originalOps=&ops;c->callbacks=&callbacks;c->originalCallbacks.process_capture_result=frameworkResult;c->originalCallbacks.notify=frameworkNotify;c->originalCallbacks.return_stream_buffers=frameworkReturn;contexts[&device]=c;
 camera3_stream_t raw{},larger{};raw.format=32;raw.width=37;raw.height=29;raw.max_buffers=8;larger=raw;larger.width=43;larger.height=31;camera3_stream_t* one[]={&raw};camera3_stream_t* two[]={&larger};camera3_stream_configuration_t config{};config.num_streams=1;config.streams=one;assert(configureHook(&device,&config)==0);asyncStart(*c);
 auto settings=md.copy(nullptr);uint8_t ae=0;int64_t exposure=1000000,period=66666666;md.put(settings,TAG_AE,&ae,1);md.put(settings,TAG_EXPOSURE,&exposure,1);md.put(settings,TAG_DURATION,&period,1);buffer_handle_t empty=nullptr;camera3_stream_buffer_t output{&raw,&empty,0,-1,-1};camera3_capture_request_t request{};request.settings=settings;request.num_output_buffers=1;request.output_buffers=&output;dcg::Config controls;controls.enabled=true;controls.isoLow=100;std::string error;native_handle_t handles[20]{};
 auto start=[&](int index,int l,int h){fillPixels(&handles[index],&handles[index+1],size_t(output.stream->width)*output.stream->height,l,h);request.frame_number=100+index;uint32_t frame=c->sequence;assert(asyncSubmit(*c,request,controls,error)==0);complete(c,frame,*output.stream,&handles[index]);complete(c,frame+1,*output.stream,&handles[index+1]);};
 start(0,11,31);settle(*c);checkPixels(&handles[1],37*29,11,31);assert(vectorGrowth==2&&sizeReset==2);
#if DCG_PROFILE_STAGES
 assert(lowProfiles>0&&deliveryProfiles>0&&!invalidProfile);
#endif
 const auto firstHigh=gpuHigh;const auto firstOut=gpuOut;
 start(2,71,17);settle(*c);checkPixels(&handles[3],37*29,71,17);
#if DCG_REUSE_RAW_SCRATCH
 assert(vectorGrowth==2&&sizeReset==2&&gpuHigh==firstHigh&&gpuOut==firstOut);
#else
 assert(vectorGrowth==4&&sizeReset==4);
#endif
 // A cancelled GPU operation retains all CPU input/output storage until it
 // returns. New capture is refused, and the next pair must use its new pixels.
 holdGpu=true;gpuEntered=false;start(4,91,41);waitFlag(gpuEntered);std::atomic<bool> flushed{false};std::thread flush([&]{assert(flushHook(&device)==0);flushed=true;});waitCancelled(c);assert(!flushed&&gpuLow[0]==91&&gpuHigh[0]==41);assert(asyncSubmit(*c,request,controls,error)==-EBUSY);holdGpu=false;flush.join();settle(*c);assert(seen.back().error);
 start(6,121,23);settle(*c);checkPixels(&handles[7],37*29,121,23);assert(!seen.back().error);
 // Configure to a different size while GPU is held; no stream replacement or
 // scratch reuse may complete before the original worker finishes its frame.
 holdGpu=true;gpuEntered=false;start(8,151,37);waitFlag(gpuEntered);config.streams=two;std::atomic<bool> configured{false};std::thread change([&]{assert(configureHook(&device,&config)==0);configured=true;});waitCancelled(c);assert(!configured&&gpuLow[0]==151&&gpuHigh[0]==37);holdGpu=false;change.join();assert(seen.back().error);output.stream=&larger;
 start(10,181,43);settle(*c);checkPixels(&handles[11],43*31,181,43);const int growth=vectorGrowth.load();start(12,211,47);settle(*c);checkPixels(&handles[13],43*31,211,47);
#if DCG_REUSE_RAW_SCRATCH
 assert(vectorGrowth==growth&&c->rawLowScratchPool.size()<=2);
#endif
 asyncStop(*c);assert(c->async->pairs.empty()&&c->async->frames.empty());contexts.clear();md.free(settings);
 printf("RAW scratch tests PASS: enabled=%d, varying low/high pixels, stable buffers after warmup, cancellation/GPU lifetime, size transition, pool bound; no performance claim\n",DCG_REUSE_RAW_SCRATCH);
}
