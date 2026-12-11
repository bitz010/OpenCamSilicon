#include "capture.h"
#include "capture_fps.h"
#include "buffer.h"
#include "buffer_fence.h"
#include "frame_book.h"
#include "preview.h"
#include "linear_preview.h"
#include "preview_cadence.h"
#include "pipeline_capacity.h"
#include "raw16_output.h"
#include "observation.h"
#include "mode5_dcg_pedestal.h"
#include "ov50x_exposure_ratio.h"
#include "exposure_control.h"
#include "exposure_mode_source.h"
#include "gain_request_source.h"
#include "sensor_activation.h"
#include "../linear16/float32_dng.h"
#include <android/log.h>
#include <android/data_space.h>
#include <camera/NdkCameraMetadataTags.h>
#include <array>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <cerrno>
#include <memory>
#include <mutex>
#include <thread>
#include <time.h>
#include <unistd.h>
#include <poll.h>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <sys/stat.h>

#define X17_LOG(...) __android_log_print(ANDROID_LOG_INFO,"X17_CAMERA9",__VA_ARGS__)
namespace x17 {
class CaptureBridge;
static std::mutex bridges_mutex;
static std::map<const Camera3Device *,std::shared_ptr<CaptureBridge>> bridges;
static std::map<const Camera3Callbacks *,std::weak_ptr<CaptureBridge>> callback_bridges;
static std::shared_ptr<CaptureBridge> lookup(const Camera3Device *device) {
    std::lock_guard<std::mutex> guard(bridges_mutex);
    auto found=bridges.find(device); return found==bridges.end() ? nullptr : found->second;
}
static std::shared_ptr<CaptureBridge> lookup(const Camera3Callbacks *callbacks) {
    std::lock_guard<std::mutex> guard(bridges_mutex);
    auto found=callback_bridges.find(callbacks); return found==callback_bridges.end() ? nullptr : found->second.lock();
}
namespace {
constexpr char kPerformancePath[]="/data/vendor/camera/x17-camera9/telemetry/performance.applied";
int64_t clock_ns(clockid_t clock) {
    timespec now{};
    return clock_gettime(clock,&now)==0 ? int64_t(now.tv_sec)*1000000000+now.tv_nsec : -1;
}
long long elapsed_us(int64_t start,int64_t end) {
    return start>=0 && end>=start ? (end-start)/1000 : -1;
}
const std::string& boot_id() {
    static const auto id=[] {
        char value[64]{};
        FILE* file=fopen("/proc/sys/kernel/random/boot_id","r");
        if (!file) return std::string{};
        const bool read=fgets(value,sizeof(value),file);
        fclose(file);
        return read ? std::string(value,std::strcspn(value,"\r\n")) : std::string{};
    }();
    return id;
}
struct FramePerformance {
    uint32_t frame;
    const int64_t start=clock_ns(CLOCK_MONOTONIC);
    const int64_t cpu_start=clock_ns(CLOCK_THREAD_CPUTIME_ID);
    int64_t dispatch_start=-1,dispatch_end=-1,copy_start=-1,copy_end=-1,sensor_ns=0;
    size_t raw_copy_bytes=0;
    bool dispatched=false,success=false;
    bool curve_known=false,curve_is_hdr=true;
    uint32_t output_black=1024;
    double signal_white=15359.0;
    const char* exposure_mode="app";
    int32_t requested_iso=-1;
    int64_t requested_exposure_ns=-1;
    int32_t result_iso=-1;
    int64_t result_exposure_ns=-1;

    ~FramePerformance() {
        const auto end=clock_ns(CLOCK_MONOTONIC);
        const auto cpu_end=clock_ns(CLOCK_THREAD_CPUTIME_ID);
        const auto& boot=boot_id();
        const char* curve_str=curve_known ? (curve_is_hdr ? "hdr" : "linear") : "unknown";
        char temporary[]="/data/vendor/camera/x17-camera9/telemetry/.performance-XXXXXX";
        const int fd=mkostemp(temporary,O_CLOEXEC);
        if (fd<0) return;
        fchmod(fd,0644);
        const int written=dprintf(fd,
            "performance.schema=1\nperformance.provider_build=v85-exp-linear16-multi\n"
            "performance.boot_id=%s\nperformance.pid=%d\nperformance.frame=%u\n"
            "performance.sensor_ns=%lld\nperformance.frame_success=%d\n"
            "performance.applied=%s\nperformance.engine_configured=vulkan\n"
            "performance.engine_applied=%s\nperformance.engine_fallback=none\n"
            "performance.configured_raw_egress=copy\n"
            "performance.raw_copy_bytes=%zu\nperformance.raw_fallback=0\n"
            "performance.curve_configured=%s\nperformance.curve_applied=%s\n"
            "performance.output_bits=16\nperformance.output_black=%u\n"
            "performance.output_white=%u\nperformance.signal_white=%.9g\n"
            "performance.exposure_mode=%s\nperformance.requested_iso=%d\n"
            "performance.requested_exposure_ns=%lld\nperformance.result_iso=%d\n"
            "performance.result_exposure_ns=%lld\n"
            "performance.pre_dispatch_wall_us=%lld\nperformance.dispatch_wall_us=%lld\n"
            "performance.copy_wall_us=%lld\nperformance.frame_wall_us=%lld\nperformance.frame_cpu_us=%lld\n",
            boot.c_str(),getpid(),frame,static_cast<long long>(sensor_ns),int(success),
            success ? "copy" : "failed",dispatched ? "vulkan" : "unknown",raw_copy_bytes,
            curve_str,success ? curve_str : "unknown",
            output_black,linear16_white,signal_white,
            exposure_mode ? exposure_mode : "app",requested_iso,static_cast<long long>(requested_exposure_ns),
            result_iso,static_cast<long long>(result_exposure_ns),
            elapsed_us(start,dispatch_start),elapsed_us(dispatch_start,dispatch_end),
            elapsed_us(copy_start,copy_end),elapsed_us(start,end),elapsed_us(cpu_start,cpu_end));
        const bool closed=close(fd)==0;
        if (written<0 || !closed || rename(temporary,kPerformancePath)!=0) unlink(temporary);
    }
};
bool packed_buffer_matches(AHardwareBuffer* buffer,const X17GpuParameters& p,uint32_t format) {
    if (!buffer) return false;
    AHardwareBuffer_Desc desc{};
    AHardwareBuffer_describe(buffer,&desc);
    return desc.width==p.width && desc.height==p.height && desc.layers==1 && desc.format==format;
}
FencePollResult poll_release_fence(int fd) {
    using namespace std::chrono;
    const auto deadline=steady_clock::now()+seconds(3);
    pollfd fence{fd,POLLIN,0};
    for (;;) {
        const auto remaining=ceil<milliseconds>(deadline-steady_clock::now());
        if (remaining.count()<=0) return FencePollResult::timeout;
        fence.revents=0;
        const int result=poll(&fence,1,int(remaining.count()));
        if (result<0 && errno==EINTR) continue;
        return classify_fence_poll(result,fence.revents&POLLIN,fence.revents&POLLERR,fence.revents&POLLNVAL);
    }
}
void close_fence(int fd) {
    if (fd>=0) ::close(fd);
}
} // namespace
struct PairBuffers {
    std::array<AHardwareBuffer *,2> buffers{};
    std::array<buffer_handle_t,2> handles{};
    std::array<BufferFenceState,2> fences;
    ~PairBuffers() { for (auto buffer:buffers) if (buffer) AHardwareBuffer_release(buffer); }
};
struct ManagedBuffer {
    AHardwareBuffer *buffer=nullptr;
    buffer_handle_t handle=nullptr;
    Camera3Stream *stream=nullptr;
    bool busy=false,in_frame=false;
    BufferFenceState fence;
    ~ManagedBuffer() { if (buffer) AHardwareBuffer_release(buffer); }
};
struct PendingFrame {
    uint32_t frame=0;
    std::array<Camera3Buffer,2> outputs{};
    std::array<buffer_handle_t,2> client_handles{};
    uint32_t output_count=0;
    int raw_index=-1,preview_index=-1;
    std::array<NativeCamera3Buffer,2> internal{};
    std::array<AHardwareBuffer *,2> raw_buffers{};
    std::array<ManagedBuffer *,2> managed{};
    std::array<BufferFenceState *,2> fences{};
    camera_metadata_t *settings=nullptr,*metadata=nullptr;
    bool failed=false,accepted=false,final_metadata=false,processing=false;
    Linear16Push linear{};
    sensor::GainRequest requested_gains{};
    bool gain_control_word_matched=false;
    const char* gain_source_state="unknown";
    int gain_source_errno=0;
    const char* exposure_mode_name="app";
    int32_t requested_iso=-1;
    int64_t requested_exposure_ns=-1;
    bool calibration_present=false;
    float observed_main_gain=1.0f;
    float observed_lofic_gain=1.0f;
    PendingFrame() { for (auto &output:outputs) { output.acquire_fence=-1; output.release_fence=-1; } }
};
class CaptureBridge {
    Camera3Device *device;
    Camera3Callbacks *callbacks;
    Camera3Callbacks original_callbacks;
    Camera3Ops original_ops,shadow_ops;
    int (*original_close)(HardwareDevice *);
    const MetadataApi &metadata;
    CaptureConfiguration configuration;
    fps::TemplateCache request_templates;
    HardwareBufferApi hardware;
    std::array<Camera3Stream,4> streams{};
    std::array<std::unique_ptr<PairBuffers>,kCaptureInFlightCapacity> pool;
    std::vector<std::unique_ptr<ManagedBuffer>> managed_buffers;
    std::array<PendingFrame,kCaptureInFlightCapacity> frames;
    std::unique_ptr<FusionGpu> gpu;
    std::vector<uint8_t> preview_pixels,preview_yuv;
    PreviewCadence preview_cadence;
    exposure::ModeSource exposure_mode;
    gain::RequestSource gain_source;
    exposure::State exposure_state;
    sensor::SensorLease sensor_lease;
    bool calibration_valid=false;
    bool requested_curve_linear_=false;
    uint32_t session_curve_logs_=0;
    FrameBook<kCaptureInFlightCapacity> book;
    std::mutex mutex,operations;
    std::condition_variable changed;
    std::thread worker;
    camera_metadata_t *last_settings=nullptr;
    bool configured=false,flushing=false,stopping=false,faulted=false;
    bool needs_hal_stop=false,closing=false,closed=false;
    int close_error=0;
    // Keep the HAL's streams, buffer handles and fences alive if close fails.
    std::shared_ptr<CaptureBridge> retained_after_close_failure;
    std::array<Camera3Stream *,2> client_streams{};
    // Slot state is protected by mutex, including access from HAL callbacks.
    ManagedBuffer *take_managed(const Camera3Buffer &buffer) {
        if (!buffer.buffer) return nullptr;
        for (auto &slot:managed_buffers) if (slot->stream==buffer.stream && slot->handle==*buffer.buffer
                                             && slot->busy && !slot->in_frame && slot->fence.reusable()) {
            slot->in_frame=true; return slot.get();
        }
        return nullptr;
    }
    void fence_fault() {
        faulted=true;
        needs_hal_stop=true;
        changed.notify_all();
    }
    bool wait_fence(BufferFenceState &fence) {
        if (fence.wait(poll_release_fence,close_fence)) return true;
        if (!needs_hal_stop) X17_LOG("RAW release fence fault phase=%d",int(fence.phase()));
        fence_fault();
        return false;
    }
    bool release_managed(const Camera3Buffer &buffer) {
        if (!buffer.buffer) return false;
        for (auto &slot:managed_buffers) if (slot->handle==*buffer.buffer) {
            if (slot->stream!=buffer.stream || !slot->busy || slot->in_frame || !slot->fence.reusable()
                || close_error) {
                slot->fence.poison(buffer.release_fence);
                fence_fault();
            } else {
                slot->fence.adopt(buffer.release_fence);
                if (wait_fence(slot->fence)) slot->busy=false;
            }
            return true;
        }
        return false;
    }
    void dispose_returned_buffer(const Camera3Buffer &buffer) {
        if (release_managed(buffer)) return;
        if (buffer.buffer && *buffer.buffer) {
            for (auto &pair:pool) if (pair) {
                for (size_t channel=0;channel<pair->handles.size();++channel) {
                    if (pair->handles[channel]!=*buffer.buffer) continue;
                    pair->fences[channel].poison(buffer.release_fence);
                    fence_fault();
                    return;
                }
            }
        }
        close_fence(buffer.release_fence);
    }
    int request_buffers(uint32_t count,const NativeBufferRequest *requests,uint32_t *returned,NativeBufferReturn *outputs) {
        if (!requests || !returned || !outputs || count>4) return 3;
        std::lock_guard<std::mutex> guard(mutex);
        *returned=0;
        if (faulted || flushing || stopping) return 4;
        int status=0;
        for (uint32_t request=0;request<count;++request) {
            auto &input=requests[request]; auto &output=outputs[request];
            int channel=-1;
            for (size_t index=0;index<streams.size();++index) if (input.stream==&streams[index]) channel=int(index);
            X17_LOG("internal buffer request channel=%d count=%u storage=%p",channel,input.count,output.buffers);
            output.stream=input.stream; output.status=0; output.count=0;
            if (channel<0 || !input.count || input.count>8 || !output.buffers) { output.status=4; status=1; ++*returned; continue; }
            for (uint32_t buffer=0;buffer<input.count;++buffer) {
                ManagedBuffer *chosen=nullptr;
                size_t allocated=0;
                for (auto &slot:managed_buffers) if (slot->stream==input.stream) {
                    ++allocated;
                    if (!slot->busy && slot->fence.reusable() && !chosen) chosen=slot.get();
                }
                if (!chosen && allocated<8) {
                    auto slot=std::make_unique<ManagedBuffer>(); slot->stream=input.stream;
                    AHardwareBuffer_Desc descriptor{}; descriptor.width=input.stream->width; descriptor.height=input.stream->height; descriptor.layers=1;
                    descriptor.format=input.stream->format; descriptor.usage=input.stream->producer_usage | input.stream->usage;
                    int allocation=AHardwareBuffer_allocate(&descriptor,&slot->buffer);
                    if (!allocation && slot->buffer) slot->handle=hardware.handle(slot->buffer);
                    if (slot->handle) { chosen=slot.get(); managed_buffers.push_back(std::move(slot)); }
                    else X17_LOG("internal buffer allocation failed channel=%d status=%d format=%u usage=%llx",channel,allocation,descriptor.format,static_cast<unsigned long long>(descriptor.usage));
                }
                if (!chosen) { output.status=2; status=1; break; }
                chosen->busy=true;
                output.buffers[output.count++]={{input.stream,&chosen->handle,0,-1,-1,nullptr},-1,0};
            }
            ++*returned;
        }
        return status;
    }
    void clear(PendingFrame &frame) {
        if (frame.settings) metadata.release(frame.settings);
        if (frame.metadata) metadata.release(frame.metadata);
        for (size_t channel=0;channel<2;++channel) {
            const bool ready=!frame.fences[channel] || wait_fence(*frame.fences[channel]);
            if (frame.managed[channel]) {
                frame.managed[channel]->in_frame=false;
                frame.managed[channel]->busy=!ready;
            }
        }
        for (uint32_t index=0;index<frame.output_count;++index)
            if (frame.outputs[index].acquire_fence>=0) ::close(frame.outputs[index].acquire_fence);
        frame={};
    }
    void reset_fences_after_hal_stop() {
        for (auto &pair:pool) if (pair)
            for (auto &fence:pair->fences) fence.reset_after_hal_stop(close_fence);
        for (auto &slot:managed_buffers) {
            slot->fence.reset_after_hal_stop(close_fence);
            slot->busy=slot->in_frame;
        }
        needs_hal_stop=false;
    }
    template<class Value> bool put_vendor(camera_metadata_t *target,const char *name,Value value) {
        auto found=configuration.tags.find(name);
        bool okay=found!=configuration.tags.end() && metadata.put(target,found->second,&value,1);
        if (!okay) X17_LOG("vendor control failed tag=%s present=%d",name,int(found!=configuration.tags.end()));
        return okay;
    }
    bool controls(camera_metadata_t *target,bool session) {
        bool okay=put_vendor<int32_t>(target,"org.codeaurora.qcamera3.sensor_meta_data.current_mode",5)
            && put_vendor<int32_t>(target,"xiaomi.app.module",163)
            && put_vendor<int32_t>(target,"com.xiaomi.sessionparams.enableLofic",1)
            && put_vendor<int32_t>(target,"org.codeaurora.qcamera3.sessionParameters.EnableHDRDCGMode",
                static_cast<int32_t>(5u | (14u << 8) | (configuration.linear.reserved[1] << 16)))
            && put_vendor<int32_t>(target,"org.codeaurora.qcamera3.sessionParameters.numHDRexposure",2)
            && put_vendor<int32_t>(target,"com.xiaomi.sessionparams.processId",getpid())
            && put_vendor<int32_t>(target,"com.xiaomi.sessionparams.operation",0)
            && put_vendor<int64_t>(target,"com.xiaomi.sessionparams.customizeFunctionMask",4)
            && put_vendor<int64_t>(target,"com.xiaomi.sessionparams.trdCloudSwitch",120);
        auto identity=configuration.tags.find("com.xiaomi.sessionparams.clientName");
        auto usecase=configuration.tags.find("com.xiaomi.sessionparams.MiStreamUsecase");
        const char name[]="com.x17uleica.nativeprobe";
        okay=okay && identity!=configuration.tags.end() && metadata.put(target,identity->second,name,sizeof(name)) && usecase!=configuration.tags.end();
        return okay && (session ? put_vendor<int32_t>(target,"com.xiaomi.sessionparams.MiStreamUsecase",2) : metadata.remove(target,usecase->second));
    }
    template<class Value> exposure::Field<Value> exposure_field(const camera_metadata_t* source,uint32_t tag,uint8_t type) const {
        CameraMetadataEntry found{}; exposure::Field<Value> result;
        if (metadata.find(source,tag,&found)) return result;
        result.present=true; result.valid=found.type==type && found.count==1 && found.data.ptr;
        if (result.valid) std::memcpy(&result.value,found.data.ptr,sizeof(Value));
        return result;
    }
    template<class Value> exposure::Field<Value> vendor_exposure_field(const camera_metadata_t* source,const char* name,uint8_t type) const {
        const auto found=configuration.tags.find(name);
        return found==configuration.tags.end() ? exposure::Field<Value>{} : exposure_field<Value>(source,found->second,type);
    }
    static const char* exposure_mode_str(exposure::Mode m) noexcept {
        switch (m) {
            case exposure::Mode::manual: return "manual";
            case exposure::Mode::shutter: return "shutter";
            case exposure::Mode::iso: return "iso";
            default: return "app";
        }
    }
    bool apply_client_exposure(camera_metadata_t* target,PendingFrame &pending,exposure::State &proposed) {
        const uint32_t frame=pending.frame;
        constexpr const char* selector="org.codeaurora.qcamera3.iso_exp_priority.select_priority";
        constexpr const char* value="org.codeaurora.qcamera3.iso_exp_priority.use_iso_exp_priority";
        constexpr const char* iso="org.codeaurora.qcamera3.iso_exp_priority.use_iso_value";
        exposure::Input input; input.mode=exposure_mode.current();
        pending.exposure_mode_name=exposure_mode_str(input.mode);
        pending.requested_iso=-1;
        pending.requested_exposure_ns=-1;
        input.iso=exposure_field<int32_t>(target,ACAMERA_SENSOR_SENSITIVITY,1);
        input.exposure_ns=exposure_field<int64_t>(target,ACAMERA_SENSOR_EXPOSURE_TIME,3);
        input.ae=exposure_field<uint8_t>(target,ACAMERA_CONTROL_AE_MODE,0);
        if (input.ae.valid && input.ae.value>5) input.ae.valid=false;
        input.vendor.selector=vendor_exposure_field<int32_t>(target,selector,1);
        input.vendor.use_value=vendor_exposure_field<int64_t>(target,value,3);
        input.vendor.use_iso=vendor_exposure_field<int32_t>(target,iso,1);
        auto typed=[&](const char* name,int type) { auto found=configuration.tag_types.find(name); return found!=configuration.tag_types.end() && found->second==type && configuration.tags.count(name); };
        input.vendor_writable={typed(selector,1),typed(value,3),typed(iso,1)};
        const auto decision=exposure::decide(input,exposure_state);
        proposed=decision.next_state;
        constexpr int32_t kMaxMode5Iso=800; // OV50X Mode 5 hardware analog ceiling (797 actual; 800 keeps 1/3-stop UI tick).
        if (decision.status!=exposure::Status::apply) {
            if (decision.status!=exposure::Status::pass_through && (frame<3 || frame%120==0))
                X17_LOG("exposure request passthrough frame=%u mode=%d reason=%d; no inferred pair",frame,int(input.mode),int(decision.status));
            if (input.iso.valid && input.iso.value>kMaxMode5Iso) {
                const int32_t clamped=kMaxMode5Iso;
                if (!metadata.put(target,ACAMERA_SENSOR_SENSITIVITY,&clamped,1)) return false;
            }
            return true; // Current client clone, never prior policy-mutated settings.
        }
        const int32_t clamped_iso=std::min(decision.requested.iso,kMaxMode5Iso);
        pending.requested_iso=clamped_iso;
        pending.requested_exposure_ns=decision.requested.exposure_ns;
        bool okay=metadata.put(target,ACAMERA_SENSOR_SENSITIVITY,&clamped_iso,1)
            && metadata.put(target,ACAMERA_SENSOR_EXPOSURE_TIME,&decision.requested.exposure_ns,1)
            && metadata.put(target,ACAMERA_CONTROL_AE_MODE,&decision.ae,1);
        if (decision.vendor_action==exposure::VendorAction::erase) {
            for (auto name:{selector,value,iso}) { const auto tag=configuration.tags.find(name); if (tag!=configuration.tags.end()) okay=okay && metadata.remove(target,tag->second); }
        } else if (decision.vendor_action==exposure::VendorAction::set) {
            const int32_t clamped_use_iso=std::min(decision.vendor.use_iso,kMaxMode5Iso);
            okay=okay && metadata.put(target,configuration.tags.find(selector)->second,&decision.vendor.selector,1)
                && metadata.put(target,configuration.tags.find(value)->second,&decision.vendor.use_value,1)
                && metadata.put(target,configuration.tags.find(iso)->second,&clamped_use_iso,1);
        }
        return okay; // Caller discards the whole clone on any failed mutation.
    }
    bool read_curve_is_linear() const {
        char buf[32]{};
        const int fd=::open("/data/vendor/camera/x17-camera9/fusion-curve",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
        if (fd<0) return false; // default: HDR nonlinear (uncompressed shadows, highlight-only roll-off)
        const ssize_t n=::read(fd,buf,sizeof(buf)-1);
        ::close(fd);
        if (n<=0) return false;
        size_t len=size_t(n);
        while (len>0 && (buf[len-1]=='\n' || buf[len-1]=='\r' || buf[len-1]==' ' || buf[len-1]=='\t')) --len;
        buf[len]='\0';
        return std::strcmp(buf,"linear")==0;
    }
    bool prepare_frame_linear(PendingFrame &frame) {
        frame.linear=configuration.linear;
        // Curve is latched once during configure() and held for the entire capture session.
        // This bridge's stream/routing contract requests mode5. If the result
        // reports a different mode, do not apply its empirical pedestal mapping.
        int32_t mode=5; auto tag=configuration.tags.find("org.codeaurora.qcamera3.sensor_meta_data.current_mode");
        CameraMetadataEntry entry{};
        if (tag!=configuration.tags.end() && !metadata.find(frame.metadata,tag->second,&entry)
            && entry.type==1 && entry.count==1) mode=entry.data.i32[0];
        auto parameters=configuration.parameters;

        // 1. Align RAW14 DCG black pedestal (1024.0 on OS4 Mode 5)
        if (configuration.cfa==3 && mode==5 && !metadata.find(frame.metadata,ACAMERA_SENSOR_DYNAMIC_BLACK_LEVEL,&entry)
            && entry.type==2 && entry.count==4) {
            float effective[4]; bool aligned=false;
            if (!select_os4_mode5_dcg_black(5,entry.data.f,effective,&aligned)) return false;
            if (aligned) std::copy(effective,effective+4,parameters.fusion.black_dcg);
        }

        // 2. Hardware-calibrated per-frame OV50X DCG/LOFIC ratio from xiaomi.hdr.stg.exposureInfo (0x50 bytes)
        const uint32_t lofic_bits = linear16_lofic_bits(configuration.linear);
        auto exp_tag = configuration.tags.find("xiaomi.hdr.stg.exposureInfo");
        CameraMetadataEntry exp_entry{};
        Ov50xRatioResult rr{};
        bool have_rr = false;
        if (exp_tag != configuration.tags.end() &&
            !metadata.find(frame.metadata, exp_tag->second, &exp_entry) &&
            exp_entry.type == 0 && exp_entry.data.ptr && exp_entry.count == 0x50) {
            if (compute_ov50x_exposure_ratios(exp_entry.data.ptr, exp_entry.count, lofic_bits, rr)) {
                const float bit_mul = (lofic_bits == 14u) ? 16.0f : (lofic_bits == 12u) ? 4.0f : 1.0f;
                for (unsigned k = 0; k < 4; ++k) {
                    parameters.fusion.scale_dcg[k] = 1.0f;
                    parameters.fusion.scale_lofic[k] = rr.ratios[k];
                    parameters.fusion.black_lofic[k] = 64.0f * bit_mul;
                    parameters.fusion.transition_start[k] = 12000.0f;
                    parameters.fusion.transition_end[k] = 15000.0f;
                }
                have_rr = true;
            }
        }
        frame.calibration_present = have_rr;
        frame.observed_main_gain = have_rr ? rr.main_gain : 1.0f;
        frame.observed_lofic_gain = have_rr ? rr.target_gain : 1.0f;
        if (!have_rr) {
            // Explicit DCG-only fallback when per-frame exposureInfo calibration is absent or malformed:
            // never blend uncalibrated static LOFIC ratios silently.
            for (unsigned k = 0; k < 4; ++k) {
                parameters.fusion.scale_dcg[k] = 1.0f;
                parameters.fusion.scale_lofic[k] = 1.0f;
                parameters.fusion.transition_start[k] = 16384.0f;
                parameters.fusion.transition_end[k] = 16385.0f;
            }
            if (frame.frame < 5u || frame.frame % 120u == 0u)
                X17_LOG("HDR_CURVE_FALLBACK frame=%u reason=missing_exposure_info_dcg_only", frame.frame);
        }

        const bool should_log = (session_curve_logs_ < 5u) || (frame.frame % 120u == 0u);
        if (requested_curve_linear_) {
            const bool ok = make_linear16_push(parameters, configuration.linear.output_black, frame.linear);
            if (ok && should_log) {
                ++session_curve_logs_;
                X17_LOG("HDR_CURVE frame=%u curve=linear bits=14+%u main_gain=%.4f step=%.4f ratios=%.3f,%.3f,%.3f,%.3f",
                        frame.frame, lofic_bits, have_rr ? rr.main_gain : 1.0f, frame.linear.radiance_per_code,
                        parameters.fusion.scale_lofic[0], parameters.fusion.scale_lofic[1],
                        parameters.fusion.scale_lofic[2], parameters.fusion.scale_lofic[3]);
            }
            return ok;
        }
        double knee=0, width=0, ms=0, me=0;
        const bool ok = make_hdr_nonlinear_push(parameters, configuration.linear.output_black, frame.linear, &knee, &width, &ms, &me);
        if (ok && should_log) {
            ++session_curve_logs_;
            X17_LOG("HDR_CURVE frame=%u curve=hdr bits=14+%u main_gain=%.4f knee=%.1f width=%.2f merge=%.0f..%.0f step=%.5f ratios=%.3f,%.3f,%.3f,%.3f",
                    frame.frame, lofic_bits, have_rr ? rr.main_gain : 1.0f, knee, width, ms, me, frame.linear.radiance_per_code,
                    parameters.fusion.scale_lofic[0], parameters.fusion.scale_lofic[1],
                    parameters.fusion.scale_lofic[2], parameters.fusion.scale_lofic[3]);
        }
        return ok;
    }
    LinearPreviewColor preview_color(const PendingFrame &frame) const {
        LinearPreviewColor color; CameraMetadataEntry entry{};
        if (!metadata.find(frame.metadata,ACAMERA_COLOR_CORRECTION_GAINS,&entry) && entry.type==2 && entry.count==4) {
            bool valid=true; for (int i=0;i<4;++i) { color.wb_rg_gb_b[i]=entry.data.f[i]; valid=valid && std::isfinite(entry.data.f[i]) && entry.data.f[i]>0; }
            color.apply_wb=valid;
        }
        if (!metadata.find(frame.metadata,ACAMERA_COLOR_CORRECTION_TRANSFORM,&entry) && entry.type==5 && entry.count==9) {
            // camera_metadata_rational_t is two consecutive int32_t fields.
            auto values=static_cast<const int32_t*>(entry.data.ptr); bool valid=true;
            for (int i=0;i<9;++i) {
                if (!values[i*2+1]) { valid=false; break; }
                color.camera_to_preview[i]=float(double(values[i*2])/values[i*2+1]);
                valid=valid && std::isfinite(color.camera_to_preview[i]);
            }
            color.apply_ccm=valid;
        }
        return color;
    }
    bool refresh_preview(const PendingFrame &frame) {
        if (frame.preview_index<0) return true;
        CameraMetadataEntry entry{}; int64_t timestamp=0;
        if (!metadata.find(frame.metadata,ACAMERA_SENSOR_TIMESTAMP,&entry) && entry.type==3 && entry.count==1 && entry.data.i64[0]>0)
            timestamp=entry.data.i64[0];
        else { timespec now{}; clock_gettime(CLOCK_BOOTTIME,&now); timestamp=int64_t(now.tv_sec)*1000000000LL+now.tv_nsec; }
        if (!preview_cadence.due(true,timestamp)) return true;
        const auto stream=frame.outputs[frame.preview_index].stream;
        const uint32_t w=stream->width,h=stream->height;
        const auto color=preview_color(frame);
        const bool is_hdr=(frame.linear.reserved[0]&linear16_hdr_nonlinear)!=0;
        const float hdr_knee=is_hdr ? float(frame.linear.reserved[1]&0xFFFFu)*frame.linear.radiance_per_code : 0.0f;
        const float hdr_width=is_hdr ? float(frame.linear.reserved[1]>>16)*frame.linear.radiance_per_code : 0.0f;
        const LinearPreviewDisplay display{frame.linear.radiance_per_code,16384.f,hdr_knee,hdr_width};
        if (!render_camera9_linear_preview(gpu->output(),gpu->output_samples(),configuration.parameters.width,
                configuration.parameters.height,configuration.cfa,frame.linear.output_black,65535,
                preview_pixels.data(),preview_pixels.size(),w,h,size_t(w)*4,&color,&display)) return false;
        if (stream->format==35) {
            const size_t n=size_t(w)*h;
            PreviewPlane tight[3]={{preview_yuv.data(),w,1},{preview_yuv.data()+n,w/2,1},{preview_yuv.data()+n+n/4,w/2,1}};
            if (!convert_camera9_yuv(preview_pixels.data(),w,h,size_t(w)*4,tight)) return false;
        }
        preview_cadence.commit(timestamp); return true;
    }
    bool fuse(PendingFrame &frame,size_t &clipped) {
        FramePerformance perf{frame.frame};
        CameraMetadataEntry timestamp{};
        if (!metadata.find(frame.metadata,ACAMERA_SENSOR_TIMESTAMP,&timestamp) &&
            timestamp.type==3 && timestamp.count==1 && timestamp.data.i64) perf.sensor_ns=timestamp.data.i64[0];
        if (!prepare_frame_linear(frame)) return false;
        perf.curve_known=true;
        perf.curve_is_hdr=(frame.linear.reserved[0]&linear16_hdr_nonlinear)!=0;
        perf.output_black=frame.linear.output_black;
        perf.signal_white=double(frame.linear.radiance_per_code)*double(linear16_white-frame.linear.output_black);
        perf.exposure_mode=frame.exposure_mode_name;
        perf.requested_iso=frame.requested_iso;
        perf.requested_exposure_ns=frame.requested_exposure_ns;
        {
            CameraMetadataEntry me{};
            if (!metadata.find(frame.metadata,ACAMERA_SENSOR_SENSITIVITY,&me) && me.type==1 && me.count==1) perf.result_iso=me.data.i32[0];
            if (!metadata.find(frame.metadata,ACAMERA_SENSOR_EXPOSURE_TIME,&me) && me.type==3 && me.count==1) perf.result_exposure_ns=me.data.i64[0];
        }
        const auto& parameters=configuration.parameters;
        if (!packed_buffer_matches(frame.raw_buffers[0],parameters,324) ||
            !packed_buffer_matches(frame.raw_buffers[1],parameters,configuration.lofic_format())) {
            X17_LOG("RAW descriptor mismatch frame=%u",frame.frame);
            return false;
        }
        BufferMapping dcg,lofic;
        bool first=dcg.lock(frame.raw_buffers[0],AHARDWAREBUFFER_USAGE_CPU_READ_RARELY,-1);
        bool second=lofic.lock(frame.raw_buffers[1],AHARDWAREBUFFER_USAGE_CPU_READ_RARELY,-1);
        if (!first || !second || dcg.bytes_per_stride<int(configuration.parameters.stride_dcg) || lofic.bytes_per_stride<int(configuration.parameters.stride_lofic)) {
            X17_LOG("RAW lock failed frame=%u DCG=%d status=%d stride=%d LOFIC=%d status=%d stride=%d",frame.frame,int(first),dcg.last_status,dcg.bytes_per_stride,int(second),lofic.last_status,lofic.bytes_per_stride); return false;
        }
        // The startup profile defines a fixed RAW-to-RAW mapping. Scene pixels
        // must not change calibration, output exposure or the quantization step.
        if (frame.frame<3 || frame.frame%120==0)
            X17_LOG("fixed_profile frame=%u step=%.9g",frame.frame,frame.linear.radiance_per_code);
        frame.linear.input.stride_dcg=dcg.bytes_per_stride;
        frame.linear.input.stride_lofic=lofic.bytes_per_stride;
        perf.dispatch_start=clock_ns(CLOCK_MONOTONIC);
        perf.dispatched=gpu->dispatch(dcg.pixels,lofic.pixels,frame.linear);
        perf.dispatch_end=clock_ns(CLOCK_MONOTONIC);
        if (!perf.dispatched) { X17_LOG("GPU failure frame=%u stage=%s",frame.frame,gpu->error().c_str()); return false; }
        if (!frame.frame && !access("/data/vendor/camera/x17-camera9/save-first",F_OK)) {
            std::string prefix="/data/vendor/camera/x17-camera9/sample/"+std::to_string(getpid())+"-"+std::to_string(reinterpret_cast<uintptr_t>(this));
            auto save=[&](const char *suffix,const void *data,size_t bytes) {
                FILE *file=fopen((prefix+suffix).c_str(),"wbx"); bool okay=file && fwrite(data,1,bytes,file)==bytes;
                if (file) fclose(file); X17_LOG("sample saved=%d bytes=%zu path=%s%s",int(okay),bytes,prefix.c_str(),suffix);
            };
            const auto bits=linear16_lofic_bits(frame.linear);
            const auto& input=frame.linear.input;
            save(".raw14",dcg.pixels,linear16_input_span(input.width,input.height,input.stride_dcg,14));
            const std::string suffix=".raw"+std::to_string(bits);
            save(bits==14 ? ".lofic.raw14" : suffix.c_str(),lofic.pixels,
                 linear16_input_span(input.width,input.height,input.stride_lofic,bits));
            save(".raw16",gpu->output(),gpu->output_samples()*sizeof(uint16_t));
            save(".parameters",&frame.linear.input,sizeof(frame.linear.input));
            save(".linear",&frame.linear,sizeof(frame.linear));
            save(".metadata",frame.metadata,metadata.size(frame.metadata));
        }
        if (::access("/data/vendor/camera/x17-camera9/floatdng/trigger",F_OK)==0) {
            static std::atomic<bool> g_float_dump_busy{false};
            ::unlink("/data/vendor/camera/x17-camera9/floatdng/trigger");
            if (!g_float_dump_busy.exchange(true)) {
                const uint32_t bits=linear16_lofic_bits(frame.linear);
                const X17GpuParameters snap_params=frame.linear.input;
                const size_t dcg_span=size_t(linear16_input_span(snap_params.width,snap_params.height,snap_params.stride_dcg,14));
                const size_t lofic_span=size_t(linear16_input_span(snap_params.width,snap_params.height,snap_params.stride_lofic,bits));
                auto dcg_copy=std::make_shared<std::vector<uint8_t>>(dcg_span);
                auto lofic_copy=std::make_shared<std::vector<uint8_t>>(lofic_span);
                std::memcpy(dcg_copy->data(),dcg.pixels,dcg_span);
                std::memcpy(lofic_copy->data(),lofic.pixels,lofic_span);
                Float32DngMeta dmeta{};
                dmeta.cfa=configuration.cfa;
                dmeta.iso=perf.result_iso>0 ? perf.result_iso : 50;
                dmeta.exposure_ns=perf.result_exposure_ns>0 ? perf.result_exposure_ns : 16666667LL;
                const auto pcol=preview_color(frame);
                if (pcol.apply_wb) {
                    const float gg=0.5f*(pcol.wb_rg_gb_b[1]+pcol.wb_rg_gb_b[2]);
                    if (gg>0.f && pcol.wb_rg_gb_b[0]>0.f && pcol.wb_rg_gb_b[3]>0.f) {
                        dmeta.as_shot_neutral[0]=gg/pcol.wb_rg_gb_b[0];
                        dmeta.as_shot_neutral[1]=1.0f;
                        dmeta.as_shot_neutral[2]=gg/pcol.wb_rg_gb_b[3];
                    }
                }
                const uint32_t snap_frame=frame.frame;
                const long long snap_sec=static_cast<long long>(std::time(nullptr));
                std::thread([dcg_copy,lofic_copy,snap_params,bits,dmeta,snap_frame,snap_sec]() {
                    char fname[128];
                    std::snprintf(fname,sizeof(fname),"X17_F32_%lld_f%u_ISO%d.dng",snap_sec,snap_frame,dmeta.iso);
                    const std::string out_path=std::string("/data/vendor/camera/x17-camera9/floatdng/")+fname;
                    const auto r=write_float32_linear_dng(dcg_copy->data(),dcg_copy->size(),lofic_copy->data(),lofic_copy->size(),snap_params,bits,dmeta,out_path);
                    char jbuf[512];
                    const int jn=std::snprintf(jbuf,sizeof(jbuf),
                        "{\"ok\":%s,\"file\":\"%s\",\"iso\":%d,\"exposureNs\":%lld,\"drRatio\":%.3f,\"baselineEv\":%.3f,\"bytes\":%llu}\n",
                        r.ok ? "true" : "false",fname,dmeta.iso,static_cast<long long>(dmeta.exposure_ns),
                        r.dr_ratio,r.baseline_ev,static_cast<unsigned long long>(r.bytes));
                    const char* jtmp="/data/vendor/camera/x17-camera9/floatdng/.last.json.tmp";
                    const int jfd=::open(jtmp,O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC|O_NOFOLLOW,0644);
                    if (jfd>=0) {
                        const bool jw=jn>0 && size_t(jn)<sizeof(jbuf) && ::write(jfd,jbuf,size_t(jn))==jn;
                        ::close(jfd);
                        if (jw) ::rename(jtmp,"/data/vendor/camera/x17-camera9/floatdng/last.json");
                        else ::unlink(jtmp);
                    }
                    X17_LOG("FLOAT32_DNG ok=%d file=%s iso=%d dr=%.2fx baseEV=+%.2f bytes=%llu",
                            int(r.ok),fname,dmeta.iso,r.dr_ratio,r.baseline_ev,static_cast<unsigned long long>(r.bytes));
                    g_float_dump_busy.store(false);
                }).detach();
            }
        }
        if (!finish_raw_inputs(dcg,lofic)) {
            X17_LOG("RAW unlock failed frame=%u DCG=%d LOFIC=%d",frame.frame,dcg.last_status,lofic.last_status);
            return false;
        }
        if (frame.frame<3 || frame.frame%30==0) {
            char content[1024];const int count=format_observation(content,sizeof(content),frame.frame,perf.sensor_ns,
                sensor::SensorLease::actual_lease_held(),configuration.runtime_alignment,frame.calibration_present,
                frame.linear.output_black,frame.linear.radiance_per_code,
                frame.requested_gains.dcg_q8,frame.requested_gains.lofic_q8,frame.gain_control_word_matched,frame.gain_source_state,frame.gain_source_errno);
            char temporary[160]; std::snprintf(temporary,sizeof(temporary),"/data/vendor/camera/x17-camera9/observations/.observed-%d.json",getpid());
            const int descriptor=::open(temporary,O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC|O_NOFOLLOW,0644);
            if(descriptor>=0){bool written=count>0 && size_t(count)<sizeof(content) && ::write(descriptor,content,size_t(count))==count;::close(descriptor);
                if(written) ::rename(temporary,"/data/vendor/camera/x17-camera9/observations/observed.json");else ::unlink(temporary);}
            // Also publish unified x17ctl control/observed.json so WebUI & Floating Overlay show live exp-* telemetry
            char ctl_json[512];
            const int ctl_n=std::snprintf(ctl_json,sizeof(ctl_json),
                "{\"providerPid\":%d,\"frame\":%u,\"sensorNs\":%lld,\"dcgCalculationFeedback\":null,"
                "\"mainAnalog\":%.6g,\"mainDigital\":1,\"mainISP\":1,"
                "\"loficAnalog\":%.6g,\"loficDigital\":1,\"loficISP\":1,\"physicalReadback\":false}\n",
                getpid(),frame.frame,static_cast<long long>(perf.sensor_ns),
                double(frame.observed_main_gain),double(frame.observed_lofic_gain));
            char ctl_tmp[160]; std::snprintf(ctl_tmp,sizeof(ctl_tmp),"/data/vendor/camera/x17-camera9/control/.observed-%d.json",getpid());
            const int cfd=::open(ctl_tmp,O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC|O_NOFOLLOW,0644);
            if(cfd>=0){bool cw=ctl_n>0 && size_t(ctl_n)<sizeof(ctl_json) && ::write(cfd,ctl_json,size_t(ctl_n))==ctl_n;::close(cfd);
                if(cw) ::rename(ctl_tmp,"/data/vendor/camera/x17-camera9/control/observed.json");else ::unlink(ctl_tmp);}
        }
        if (!refresh_preview(frame)) return false;
        clipped=0;
        perf.copy_start=clock_ns(CLOCK_MONOTONIC);
        for (uint32_t index=0;index<frame.output_count;++index) {
            auto &output=frame.outputs[index]; BufferMapping destination;
            int acquire=output.acquire_fence; output.acquire_fence=-1;
            uint64_t usage=uint64_t(output.stream->usage)|output.stream->producer_usage|0x30;
            bool raw=int(index)==frame.raw_index;
            if (!raw && output.stream->format==35) {
                bool imported=destination.imported_planes(hardware,frame.client_handles[index],usage,acquire,
                                                          output.stream->width,output.stream->height);
                if (!imported) { X17_LOG("YUV import failed frame=%u status=%d planes=%u",frame.frame,destination.last_status,destination.planes.planeCount); return false; }
                uint32_t width=output.stream->width,height=output.stream->height;
                PreviewPlane planes[3];
                for (size_t plane=0;plane<3;++plane) planes[plane]={static_cast<uint8_t *>(destination.planes.planes[plane].data),
                    destination.planes.planes[plane].rowStride,destination.planes.planes[plane].pixelStride};
                size_t capacities[3];
                for (size_t plane=0;plane<3;++plane) {
                    const size_t rows=plane ? height/2 : height,columns=plane ? width/2 : width;
                    capacities[plane]=(rows-1)*planes[plane].row_stride+(columns-1)*planes[plane].pixel_stride+1;
                }
                bool written=copy_tight_i420_to_planes(preview_yuv.data(),preview_yuv.size(),width,height,planes,capacities);
                bool finished=destination.finish(&output.release_fence);
                if (!written || !finished) { X17_LOG("YUV write failed frame=%u unlock=%d",frame.frame,int(finished)); return false; }
                continue;
            }
            if (!destination.imported(hardware,frame.client_handles[index],usage,acquire,raw ? 32 : 1,
                                      output.stream->width,output.stream->height,raw ? 2 : 4)) {
                X17_LOG("client buffer import failed frame=%u raw=%d status=%d pixel=%d stride=%d",frame.frame,int(raw),destination.last_status,destination.bytes_per_pixel,destination.bytes_per_stride); return false;
            }
            bool written=true;
            if (raw) {
                written=copy_raw16_rows(gpu->output(),gpu->output_samples(),destination.pixels,
                    size_t(destination.bytes_per_stride)*output.stream->height,
                    configuration.parameters.width,configuration.parameters.height,size_t(destination.bytes_per_stride));
                if (written) perf.raw_copy_bytes=gpu->output_samples()*sizeof(uint16_t);
            } else {
                const size_t row=size_t(output.stream->width)*4;
                for (uint32_t y=0;y<output.stream->height;++y)
                    std::memcpy(static_cast<uint8_t*>(destination.pixels)+size_t(y)*destination.bytes_per_stride,
                                preview_pixels.data()+size_t(y)*row,row);
            }
            bool finished=destination.finish(&output.release_fence);
            if (!written || !finished || clipped) { X17_LOG("client buffer write failed frame=%u raw=%d unlock=%d clipped=%zu",frame.frame,int(raw),int(finished),clipped); return false; }
        }
        perf.copy_end=clock_ns(CLOCK_MONOTONIC);
        perf.success=true;
        return true;
    }
    void run() {
        for (;;) {
            int index=-1; bool failed=false;
            {
                std::unique_lock<std::mutex> guard(mutex);
                changed.wait(guard,[&]{ return close_error || (index=book.start())>=0 || stopping; });
                if (close_error || index<0) break;
                auto &frame=frames[index];
                frame.processing=true;
                // Even failed frames must settle their producer fences.
                for (auto fence:frame.fences) if (fence) wait_fence(*fence);
                failed=frame.failed || faulted;
            }
            auto &frame=frames[index]; size_t clipped=0;
            if (failed) X17_LOG("fusion input skipped frame=%u",frame.frame);
            bool okay=!failed && gpu && fuse(frame,clipped);
            {
                std::lock_guard<std::mutex> guard(mutex);
                if (!okay && !failed) faulted=true;
                if (close_error) break;
                okay=okay && !faulted;
            }
            if (okay) {
                float black[4]; for (auto &value:black) value=float(frame.linear.output_black); int32_t white=65535;
                okay=metadata.put(frame.metadata,ACAMERA_SENSOR_DYNAMIC_BLACK_LEVEL,black,4)
                    && metadata.put(frame.metadata,ACAMERA_SENSOR_DYNAMIC_WHITE_LEVEL,&white,1);
                metadata.remove(frame.metadata,ACAMERA_SENSOR_NOISE_PROFILE);
                metadata.remove(frame.metadata,ACAMERA_LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID);
                okay=okay && metadata.compact(frame.metadata);
            }
            for (uint32_t output=0;output<frame.output_count;++output) {
                auto &buffer=frame.outputs[output]; buffer.status=okay ? 0 : 1; buffer.buffer=&frame.client_handles[output];
                if (buffer.acquire_fence>=0) { buffer.release_fence=buffer.acquire_fence; buffer.acquire_fence=-1; }
            }
            if (!okay) {
                Camera3Notify error{}; error.type=1; error.message.error.frame=frame.frame; error.message.error.code=2;
                original_callbacks.notify(callbacks,&error);
            }
            Camera3Result result{}; result.frame=frame.frame; result.output_count=frame.output_count; result.outputs=frame.outputs.data();
            result.metadata=okay ? frame.metadata : nullptr; result.partial=okay ? configuration.partial_count : 0;
            original_callbacks.result(callbacks,&result);
            timespec now{}; clock_gettime(CLOCK_BOOTTIME,&now);
            if (!okay || frame.frame<3 || frame.frame%120==0) X17_LOG("RAW16 frame=%u success=%d clipped=%zu ready_boot_ns=%lld",frame.frame,int(okay),clipped,static_cast<long long>(now.tv_sec)*1000000000LL+now.tv_nsec);
            {
                std::lock_guard<std::mutex> guard(mutex);
                clear(frame); book.finish(index);
            }
            changed.notify_all();
        }
    }
public:
    CaptureBridge(Camera3Device *native,Camera3Callbacks *callback,const MetadataApi &api,const CaptureConfiguration &config):
        device(native),callbacks(callback),original_callbacks(*callback),original_ops(*native->ops),shadow_ops(original_ops),original_close(native->common.close),metadata(api),configuration(config),request_templates(api),
        gain_source(config.gain_path.empty()?gain::RequestSource::kDefaultPath:config.gain_path.c_str()) {
    }
    ~CaptureBridge() {
        if (worker.joinable()) { { std::lock_guard<std::mutex> guard(mutex); stopping=true; } changed.notify_all(); worker.join(); }
        if (last_settings) metadata.release(last_settings);
        for (auto &frame:frames) clear(frame);
    }
    bool attach() {
        if (!hardware.load()) return false;
        worker=std::thread([this]{run();});
        shadow_ops.configure=&configure_entry; shadow_ops.process=&process_entry; shadow_ops.flush=&flush_entry; shadow_ops.signal_flush=&signal_flush_entry;
        shadow_ops.repeating_end=&repeating_end_entry;
        if (original_ops.default_settings)
            shadow_ops.default_settings=reinterpret_cast<void *>(&default_settings_entry);
        device->ops=&shadow_ops; device->common.close=&close_entry;
        callbacks->result=&result_entry; callbacks->notify=&notify_entry;
        callbacks->request_buffers=reinterpret_cast<void *>(&request_buffers_entry); callbacks->return_buffers=reinterpret_cast<void *>(&return_buffers_entry);
        X17_LOG("capture bridge installed native=%p callbacks=%p partial_count=%u",device,callbacks,configuration.partial_count);
        return true;
    }
    int configure(Camera3Configuration *requested) {
        std::lock_guard<std::mutex> operation(operations);
        if (!requested || !requested->count || requested->count>2 || !requested->streams) return -EINVAL;
        std::array<Camera3Stream *,2> clients{};
        for (uint32_t index=0;index<requested->count;++index) {
            auto client=requested->streams[index];
            if (!client || client->type!=0 || client->rotation) return -EINVAL;
            int kind=camera9_output_kind(client->format,client->width,client->height);
            if (kind<0 || clients[kind]) return -EINVAL;
            clients[kind]=client;
        }
        std::unique_ptr<camera_metadata_t,void(*)(camera_metadata_t*)> parameters(
            metadata.copy(requested->session),metadata.release);
        if (!parameters || !fps::apply(metadata,parameters.get(),configuration,fps::Source::Session) ||
            !controls(parameters.get(),true)) return -EINVAL;
        {
            std::lock_guard<std::mutex> guard(mutex);
            if (!book.empty() || stopping || flushing || needs_hal_stop) return -EBUSY;
            configured=false;
        }
        // From here the old configuration is invalidated. Every early return
        // releases its lease; validation/busy rejections above preserve it.
        struct ConfigureLeaseRollback {
            sensor::SensorLease& lease; bool committed=false;
            ~ConfigureLeaseRollback(){if(!committed) lease.Release();}
        } rollback{sensor_lease};
        auto new_gpu=std::make_unique<FusionGpu>();
        if (!new_gpu->initialize(configuration.linear,configuration.shader_path.c_str())) { X17_LOG("configure GPU failed: %s",new_gpu->error().c_str()); return -ENODEV; }
        std::array<std::unique_ptr<PairBuffers>,kCaptureInFlightCapacity> new_pool;
        for (auto &pair:new_pool) {
            pair=std::make_unique<PairBuffers>();
            for (size_t channel=0;channel<2;++channel) {
                AHardwareBuffer_Desc descriptor{}; descriptor.width=4096; descriptor.height=3072; descriptor.layers=1; descriptor.format=channel ? configuration.lofic_format() : 324; descriptor.usage=0x120003;
                int status=AHardwareBuffer_allocate(&descriptor,&pair->buffers[channel]);
                if (status || !pair->buffers[channel]) return -ENOMEM;
                pair->handles[channel]=hardware.handle(pair->buffers[channel]);
                if (!pair->handles[channel]) return -EINVAL;
            }
        }
        const uint32_t widths[4]={4096,4096,1440,640},heights[4]={3072,3072,1080,480};
        const int formats[4]={324,int(configuration.lofic_format()),34,35}; const uint32_t usages[4]={0x100003,0x100003,256,259};
        const uint64_t usecases[4]={0,524554,0,524555};
        std::array<Camera3Stream *,4> pointers{};
        {
            std::lock_guard<std::mutex> guard(mutex);
            if (needs_hal_stop) return -ENODEV;
            streams={};
            for (size_t index=0;index<4;++index) {
                auto &stream=streams[index]; stream.width=widths[index]; stream.height=heights[index]; stream.format=formats[index]; stream.usage=usages[index];
                stream.data_space=index==1 ? 1 : index==2 ? 0 : 146931712; stream.physical_id=index<2 ? "2" : "";
                stream.group_id=-1; stream.use_case=usecases[index]; stream.color_space=-1; stream.override_format=formats[index]; stream.id=0x60000000+index;
                stream.native_dynamic_range=1; stream.native_color_space=-1;
                stream.unknown34[0]=1; stream.color_space=0; stream.override_format=0; stream.id=index;
                pointers[index]=&stream;
            }
        }
        Camera3Configuration native{}; native.count=4; native.streams=pointers.data(); native.operation=0x9002; native.session=parameters.get(); native.flags=requested->flags;
        const auto prior=ensure_sensor_lease(configuration.require_sensor_lease,sensor_lease,
                                             configuration.sensor_loader);
        X17_LOG("preconfigure sensor lease=%s actualLeaseHeld=%d",prior.reason(),int(prior.held));
        // Some donors load the sensor during configure. Retry that case after HAL configure.
        if (prior.error() && prior.status!=sensor::Status::PriorUnavailable) return prior.error();
        int status=original_ops.configure(device,&native);
        parameters.reset();
        X17_LOG("configure result=%d DCG usage=%x producer=%llx max=%u LOFIC usage=%x producer=%llx max=%u",status,streams[0].usage,static_cast<unsigned long long>(streams[0].producer_usage),streams[0].max_buffers,streams[1].usage,static_cast<unsigned long long>(streams[1].producer_usage),streams[1].max_buffers);
        if (status) { sensor_lease.Release(); return status; }
        const auto leased=ensure_sensor_lease(configuration.require_sensor_lease,sensor_lease,
                                              configuration.sensor_loader);
        X17_LOG("sensor lease status=%s actualLeaseHeld=%d physicalReadback=false",leased.reason(),int(leased.held));
        if (leased.error()) return leased.error();
        for (size_t kind=0;kind<clients.size();++kind) if (clients[kind]) {
            auto client=clients[kind]; client->usage|=kind ? 0x30 : 0x33; client->producer_usage=0x30;
            client->max_buffers=kCaptureInFlightCapacity; client->override_format=kind && client->format==34 ? 1 : client->format;
            if (client->format==35) client->data_space=ADATASPACE_JFIF;
        }
        std::unique_ptr<FusionGpu> previous_gpu;
        {
            std::lock_guard<std::mutex> guard(mutex);
            if (needs_hal_stop) return -ENODEV;
            previous_gpu=std::move(gpu);
            gpu=std::move(new_gpu); pool=std::move(new_pool); client_streams=clients;
            const size_t preview_count=clients[1] ? size_t(clients[1]->width)*clients[1]->height : 0;
            preview_pixels.resize(preview_count*4); preview_yuv.resize(clients[1] && clients[1]->format==35 ? preview_count*3/2 : 0);
            preview_cadence.reset(); exposure::reset(exposure_state); calibration_valid=false;
            requested_curve_linear_=read_curve_is_linear();
            session_curve_logs_=0;
            X17_LOG("configure latched fusion_curve=%s",requested_curve_linear_?"linear":"hdr");
            if (last_settings) { metadata.release(last_settings); last_settings=nullptr; }
            configured=true; faulted=false;
        }
        rollback.committed=true;
        return 0;
    }
    int process(Camera3Request *request) {
        std::lock_guard<std::mutex> operation(operations);
        if (request && request->frame<3) X17_LOG("request frame=%u input=%p outputs=%u buffers=%p settings=%p physical=%u",request->frame,request->input,request->output_count,request->outputs,request->settings,request->physical_count);
        if (request && request->frame<3 && request->output_count==1 && request->outputs) X17_LOG("client buffer stream=%p pointer=%p handle=%p vendor=%p acquire=%d release=%d",request->outputs[0].stream,request->outputs[0].buffer,request->outputs[0].buffer ? *request->outputs[0].buffer : nullptr,request->outputs[0].vendor_buffer,request->outputs[0].acquire_fence,request->outputs[0].release_fence);
        if (!request || request->input || !request->output_count || request->output_count>2 || !request->outputs) { X17_LOG("request rejected invalid buffer layout"); return -EINVAL; }
        bool requested_kinds[2]{};
        for (uint32_t output=0;output<request->output_count;++output) {
            const auto &buffer=request->outputs[output];
            int kind=buffer.stream==client_streams[0] ? 0 : buffer.stream==client_streams[1] ? 1 : -1;
            if (!buffer.stream || !buffer.buffer || !*buffer.buffer || kind<0 || requested_kinds[kind]) return -EINVAL;
            requested_kinds[kind]=true;
        }
        std::unique_ptr<camera_metadata_t,void(*)(camera_metadata_t*)> next_client(nullptr,metadata.release);
        exposure::State next_exposure;
        int index=-1;
        {
            std::unique_lock<std::mutex> guard(mutex);
            if (!configured || flushing || stopping || faulted) { X17_LOG("request rejected state configured=%d flushing=%d stopping=%d faulted=%d",configured,flushing,stopping,faulted); return -ENODEV; }
            // Camera3 permits a null repeating template only after a request
            // with real settings has been accepted since configure_streams.
            if (!request->settings && !last_settings) return -EINVAL;
            bool room=changed.wait_for(guard,std::chrono::seconds(2),[&]{ if (flushing || stopping || faulted) return true; index=book.reserve(request->frame); return index>=0; });
            if (!room || index<0) return -EBUSY;
            auto &frame=frames[index]; frame.frame=request->frame;
            frame.settings=metadata.copy(request->settings ? request->settings : last_settings); frame.metadata=metadata.copy();
            if (request->settings) next_client.reset(metadata.copy(request->settings));
            if (!frame.settings || !frame.metadata || (request->settings && !next_client)
                || !apply_client_exposure(frame.settings,frame,next_exposure)
                || !fps::apply(metadata,frame.settings,configuration,fps::Source::Request)
                || !controls(frame.settings,false)) { X17_LOG("request rejected metadata frame=%u settings=%p metadata=%p",request->frame,frame.settings,frame.metadata); clear(frame); book.cancel(request->frame); return -EINVAL; }
            if (configuration.use_observed_routing) {
                auto routing=configuration.observed_routing;
                std::memcpy(routing.data(),&request->frame,sizeof(request->frame));
                auto tag=configuration.tags.find("com.xiaomi.camera.sensorpolicy.mcxFrameresult");
                if (tag==configuration.tags.end() || !metadata.put(frame.settings,tag->second,routing.data(),routing.size())) {
                    clear(frame); book.cancel(request->frame); return -EINVAL;
                }
            }
            frame.output_count=request->output_count;
            for (uint32_t output=0;output<request->output_count;++output) {
                frame.outputs[output]=request->outputs[output]; frame.client_handles[output]=*frame.outputs[output].buffer;
                frame.outputs[output].buffer=&frame.client_handles[output];
                if (frame.outputs[output].stream==client_streams[0]) frame.raw_index=int(output); else frame.preview_index=int(output);
            }
            for (size_t channel=0;channel<2;++channel) frame.internal[channel]={{&streams[channel],&pool[index]->handles[channel],0,-1,-1,nullptr},-1,0};
        }
        auto &frame=frames[index];
        Camera3Request native=*request; native.settings=frame.settings; native.output_count=2; native.outputs=reinterpret_cast<const Camera3Buffer *>(frame.internal.data());
        native.physical_count=0; native.physical_ids=nullptr; native.physical_settings=nullptr;
        frame.requested_gains=gain_source.current();
        frame.gain_source_state=gain_source.state();frame.gain_source_errno=gain_source.last_errno();
        frame.gain_control_word_matched=false;
        if(sensor_lease.active() && sensor::SensorLease::actual_lease_held()){
            const auto& requested=frame.requested_gains;
            const auto updated=sensor::SensorLease::UpdateRequestedGains(requested.dcg_q8,requested.lofic_q8);
            sensor::GainRequest adopted{};
            // Software owner-control acceptance only, never per-frame sensor
            // packet acknowledgement or physical gain readback. No ISP scaling.
            frame.gain_control_word_matched=updated==sensor::Status::Ok &&
                sensor::SensorLease::RequestedGains(adopted) &&
                adopted.dcg_q8==requested.dcg_q8 && adopted.lofic_q8==requested.lofic_q8;
        }
        {
            std::lock_guard<std::mutex> guard(mutex);
            if (faulted) {
                for (auto &output:frame.outputs) output.acquire_fence=-1;
                clear(frame); book.cancel(request->frame);
                changed.notify_all();
                return -ENODEV;
            }
        }
        // HAL may invoke result and buffer callbacks synchronously here.
        int status=original_ops.process(device,&native);
        if (status || request->frame<3) X17_LOG("native request frame=%u status=%d",request->frame,status);
        {
            std::lock_guard<std::mutex> guard(mutex);
            if (status) { for (auto &output:frame.outputs) output.acquire_fence=-1; clear(frame); book.cancel(request->frame); }
            else {
                if (next_client) { if (last_settings) metadata.release(last_settings); last_settings=next_client.release(); }
                exposure_state=next_exposure;
                frame.accepted=true; if (frame.final_metadata) book.metadata(frame.frame);
            }
        }
        changed.notify_all(); return status;
    }
    void result(const Camera3Result *result) {
        if (!result) return;
        if (result->frame<3) X17_LOG("native result frame=%u outputs=%u metadata=%p partial=%u physical=%u",result->frame,result->output_count,result->metadata,result->partial,result->physical_count);
        std::lock_guard<std::mutex> guard(mutex);
        int index=book.find(result->frame);
        if (result->input) {
            dispose_returned_buffer(*result->input);
            fence_fault();
        }
        if (index<0 || close_error || frames[index].processing) {
            X17_LOG("unexpected native result frame=%u",result->frame);
            for (uint32_t output=0;result->outputs && output<result->output_count;++output) {
                auto &buffer=reinterpret_cast<const NativeCamera3Buffer *>(result->outputs)[output].value;
                dispose_returned_buffer(buffer);
            }
            return;
        }
        auto &frame=frames[index];
        if (result->metadata) {
            if (!metadata.merge(frame.metadata,result->metadata)) { X17_LOG("logical metadata merge failed frame=%u partial=%u bytes=%zu",frame.frame,result->partial,metadata.size(result->metadata)); frame.failed=true; }
            for (uint32_t physical=0;physical<result->physical_count;++physical)
                if (result->physical_ids && result->physical_metadata && !strcmp(result->physical_ids[physical],"2") && result->physical_metadata[physical])
                    if (!metadata.merge(frame.metadata,result->physical_metadata[physical])) { X17_LOG("physical metadata merge failed frame=%u partial=%u bytes=%zu",frame.frame,result->partial,metadata.size(result->physical_metadata[physical])); frame.failed=true; }
            if (result->partial>=configuration.partial_count) { frame.final_metadata=true; if (frame.accepted) book.metadata(frame.frame); }
        }
        for (uint32_t output=0;result->outputs && output<result->output_count;++output) {
            auto &buffer=reinterpret_cast<const NativeCamera3Buffer *>(result->outputs)[output].value;
            int channel=buffer.stream==&streams[0] ? 0 : buffer.stream==&streams[1] ? 1 : -1;
            if (channel<0 || !book.raw(result->frame,channel)) {
                X17_LOG("unexpected RAW buffer frame=%u channel=%d",frame.frame,channel);
                dispose_returned_buffer(buffer); frame.failed=true; continue;
            }
            frame.managed[channel]=take_managed(buffer);
            if (frame.managed[channel]) {
                frame.raw_buffers[channel]=frame.managed[channel]->buffer;
                frame.fences[channel]=&frame.managed[channel]->fence;
            } else if (buffer.buffer && *buffer.buffer==pool[index]->handles[channel]) {
                frame.raw_buffers[channel]=pool[index]->buffers[channel];
                frame.fences[channel]=&pool[index]->fences[channel];
            }
            if (frame.fences[channel]) frame.fences[channel]->adopt(buffer.release_fence);
            else {
                dispose_returned_buffer(buffer);
                // The supplied private handle was not returned for this channel.
                pool[index]->fences[channel].poison();
                fence_fault();
            }
            if (buffer.status || !frame.raw_buffers[channel]) frame.failed=true;
            if (result->frame<8 || frame.failed) X17_LOG("native RAW frame=%u channel=%d status=%d managed=%d buffer=%p",result->frame,channel,buffer.status,int(frame.managed[channel]!=nullptr),frame.raw_buffers[channel]);
        }
        changed.notify_all();
    }
    void notify(const Camera3Notify *message) {
        if (!message) return;
        if (message->type==1) X17_LOG("native error frame=%u code=%d stream=%p",message->message.error.frame,message->message.error.code,message->message.error.stream);
        {
            std::lock_guard<std::mutex> guard(mutex);
            if (closing) return;
            if (message->type==1) {
                int index=book.find(message->message.error.frame);
                if (index>=0 && !frames[index].processing) {
                    frames[index].failed=true;
                    if (message->message.error.code==2 || message->message.error.code==3) {
                        frames[index].final_metadata=true; if (frames[index].accepted) book.metadata(frames[index].frame);
                    }
                }
                if (message->message.error.code!=1) { changed.notify_all(); return; }
            }
        }
        original_callbacks.notify(callbacks,message);
    }
    void finish_flushed_frames() {
        for (auto &frame:frames) if (frame.accepted && !frame.processing) {
            frame.failed=true;
            frame.final_metadata=true;
            book.raw(frame.frame,0);
            book.raw(frame.frame,1);
            book.metadata(frame.frame);
        }
    }
    int flush_locked() {
        {
            std::lock_guard<std::mutex> guard(mutex); flushing=true;
        }
        changed.notify_all();
        int status=original_ops.flush ? original_ops.flush(device) : -ENOSYS;
        {
            std::unique_lock<std::mutex> guard(mutex);
            if (!status) {
                // Keep quarantined buffers and their fences through final HAL close.
                finish_flushed_frames();
            }
            changed.notify_all();
            if (!changed.wait_for(guard,std::chrono::seconds(3),[&]{return book.empty();}) && !status) status=-ETIMEDOUT;
            if (book.empty()) { exposure::reset(exposure_state); calibration_valid=false; }
            if (status) fence_fault();
            flushing=false;
        }
        changed.notify_all(); return status;
    }
    int flush() {
        std::lock_guard<std::mutex> operation(operations);
        return closing ? -ENODEV : flush_locked();
    }
    int close(const std::shared_ptr<CaptureBridge> &self) {
        std::lock_guard<std::mutex> operation(operations);
        if (closed) return 0;
        if (closing) return close_error;
        const int flushed=flush_locked();
        {
            std::lock_guard<std::mutex> guard(mutex);
            closing=true;
            flushing=true;
        }
        int status=original_close(&device->common);
        {
            std::lock_guard<std::mutex> guard(mutex);
            if (!status) {
                reset_fences_after_hal_stop();
                finish_flushed_frames();
                closed=true;
            } else {
                fence_fault();
                close_error=status;
                retained_after_close_failure=self;
            }
            stopping=true;
        }
        changed.notify_all(); if (worker.joinable()) worker.join();
        gpu.reset();
        if (status) {
            X17_LOG("capture bridge retained after HAL close failure result=%d flush=%d",status,flushed);
            return status;
        }
        *callbacks=original_callbacks;
        const auto released=sensor_lease.Release();
        X17_LOG("sensor lease release=%s",sensor::StatusName(released));
        X17_LOG("capture bridge closed result=%d flush=%d",status,flushed); return status;
    }
    static int configure_entry(const Camera3Device *device,Camera3Configuration *requested) { auto bridge=lookup(device); return bridge ? bridge->configure(requested) : -ENODEV; }
    static const camera_metadata_t *default_settings_entry(const Camera3Device *device,int type) {
        auto bridge=lookup(device);
        if (!bridge) return nullptr;
        std::lock_guard<std::mutex> operation(bridge->operations);
        if (bridge->closing) return nullptr;
        const auto original=reinterpret_cast<fps::TemplateCache::DefaultSettings>(bridge->original_ops.default_settings);
        return bridge->request_templates.get(original,device,type,bridge->configuration);
    }
    static int process_entry(const Camera3Device *device,Camera3Request *request) { auto bridge=lookup(device); return bridge ? bridge->process(request) : -ENODEV; }
    static int flush_entry(const Camera3Device *device) { auto bridge=lookup(device); return bridge ? bridge->flush() : -ENODEV; }
    static void signal_flush_entry(const Camera3Device *device,uint32_t,const Camera3Stream *const *) {
        auto bridge=lookup(device);
        if (bridge && bridge->original_ops.signal_flush) {
            std::lock_guard<std::mutex> operation(bridge->operations);
            if (bridge->closing) return;
            const Camera3Stream *streams[4]={&bridge->streams[0],&bridge->streams[1],&bridge->streams[2],&bridge->streams[3]};
            bridge->original_ops.signal_flush(device,4,streams);
        }
    }
    static void repeating_end_entry(const Camera3Device *device,int32_t last_frame,uint32_t,const Camera3Stream *const *) {
        auto bridge=lookup(device);
        if (bridge && bridge->original_ops.repeating_end) {
            std::lock_guard<std::mutex> operation(bridge->operations);
            if (bridge->closing) return;
            const Camera3Stream *streams[2]={&bridge->streams[0],&bridge->streams[1]};
            bridge->original_ops.repeating_end(device,last_frame,2,streams);
        }
    }
    static void result_entry(const Camera3Callbacks *callbacks,const Camera3Result *result) {
        auto bridge=lookup(callbacks);
        if (bridge) bridge->result(result);
        else if (result && result->outputs)
            for (uint32_t index=0;index<result->output_count;++index)
                close_fence(reinterpret_cast<const NativeCamera3Buffer *>(result->outputs)[index].value.release_fence);
        if (!bridge && result && result->input) close_fence(result->input->release_fence);
    }
    static void notify_entry(const Camera3Callbacks *callbacks,const Camera3Notify *message) { auto bridge=lookup(callbacks); if (bridge) bridge->notify(message); }
    static int request_buffers_entry(const Camera3Callbacks *callbacks,uint32_t count,const NativeBufferRequest *requests,uint32_t *returned,NativeBufferReturn *outputs) {
        auto bridge=lookup(callbacks); return bridge ? bridge->request_buffers(count,requests,returned,outputs) : 4;
    }
    static void return_buffers_entry(const Camera3Callbacks *callbacks,uint32_t count,const NativeCamera3Buffer *const *buffers) {
        if (!buffers) return;
        auto bridge=lookup(callbacks);
        if (bridge) {
            std::lock_guard<std::mutex> guard(bridge->mutex);
            for (uint32_t index=0;index<count;++index)
                if (buffers[index]) bridge->dispose_returned_buffer(buffers[index]->value);
        } else {
            for (uint32_t index=0;index<count;++index)
                if (buffers[index]) close_fence(buffers[index]->value.release_fence);
        }
    }
    static int close_entry(HardwareDevice *native) {
        auto device=reinterpret_cast<Camera3Device *>(native); auto bridge=lookup(device);
        if (!bridge) return -ENODEV;
        int status=bridge->close(bridge);
        if (!status) {
            std::lock_guard<std::mutex> guard(bridges_mutex);
            auto found=bridges.find(device);
            if (found!=bridges.end() && found->second==bridge) {
                callback_bridges.erase(bridge->callbacks);
                bridges.erase(found);
            }
        }
        return status;
    }
};
bool install_capture(void *session,const MetadataApi &metadata,const CaptureConfiguration &configuration) {
    if (!session) return false;
    auto device=*reinterpret_cast<Camera3Device **>(static_cast<uint8_t *>(session)+0x190);
    auto callbacks=reinterpret_cast<Camera3Callbacks *>(static_cast<uint8_t *>(session)+0x50);
    Dl_info location{};
    if (!device || !device->ops || !device->common.close || !device->ops->configure || !device->ops->process || !callbacks->result || !callbacks->notify ||
        !dladdr(reinterpret_cast<void *>(callbacks->result),&location) ||
        uintptr_t(callbacks->result)-uintptr_t(location.dli_fbase)!=0x237c0) {
        X17_LOG("current-firmware session ABI guard failed"); return false;
    }
    auto bridge=std::make_shared<CaptureBridge>(device,callbacks,metadata,configuration);
    {
        std::lock_guard<std::mutex> guard(bridges_mutex);
        if (bridges.count(device) || callback_bridges.count(callbacks)) return false;
        bridges.emplace(device,bridge); callback_bridges.emplace(callbacks,bridge);
    }
    if (bridge->attach()) return true;
    std::lock_guard<std::mutex> guard(bridges_mutex); callback_bridges.erase(callbacks); bridges.erase(device); return false;
}
}
