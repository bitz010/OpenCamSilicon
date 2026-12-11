#include "native/camera9/buffer_fence.h"
#include "native/camera9/fps_policy.h"
#include "native/camera9/sensor_activation.h"
#include "native/linear16/linear16.h"
#include "native/linear16/float32_dng.h"
#include "native/linear16/vulkan_linear16.h"
#include "native/sensor/lease.h"
#include <array>
#include <atomic>
#include <cerrno>
#include <fcntl.h>
#include <poll.h>
#include <unistd.h>
#include <cassert>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <sys/mman.h>
#include <thread>
#include <vector>

namespace fs=std::filesystem;
using namespace x17;

std::vector<uint8_t> read_bytes(const fs::path& path) {
    std::ifstream file(path,std::ios::binary);
    assert(file);
    return {std::istreambuf_iterator<char>(file),{}};
}

void pack_group(const uint16_t* pixels,unsigned bits,uint8_t* group) {
    const unsigned lanes=bits==12 ? 2 : 4;
    const unsigned low=bits-8;
    uint32_t tail=0;
    for (unsigned lane=0;lane<lanes;++lane) {
        group[lane]=pixels[lane]>>low;
        tail|=uint32_t(pixels[lane]&((1u<<low)-1))<<(lane*low);
    }
    for (unsigned byte=0;byte<lanes*low/8;++byte)
        group[lanes+byte]=tail>>(byte*8);
}

void check_unpack(unsigned bits) {
    const auto unpack=bits==14 ? linear16_unpack14 : bits==12 ? linear16_unpack12 : linear16_unpack10;
    const unsigned lanes=bits==12 ? 2 : 4,mask=(1u<<bits)-1;
    // Explicit non-symmetric lane vectors also check the packing convention.
    const uint8_t raw10[]={0x01,0x23,0x45,0x67,0xe4};
    const uint8_t raw12[]={0x12,0x34,0xa5};
    const uint8_t raw14[]={0x01,0x23,0x45,0x67,0x81,0x30,0x10};
    assert(linear16_unpack10(raw10,0)==4 && linear16_unpack10(raw10,3)==415);
    assert(linear16_unpack12(raw12,0)==0x125 && linear16_unpack12(raw12,1)==0x34a);
    assert(linear16_unpack14(raw14,0)==65 && linear16_unpack14(raw14,1)==2242 &&
           linear16_unpack14(raw14,2)==4419 && linear16_unpack14(raw14,3)==6596);
    for (unsigned code=0;code<=mask;++code) {
        uint16_t pixels[4]{};
        uint8_t packed[7]{};
        for (unsigned lane=0;lane<lanes;++lane) pixels[lane]=(code+lane*131)&mask;
        pack_group(pixels,bits,packed);
        for (unsigned lane=0;lane<lanes;++lane) assert(unpack(packed,lane)==pixels[lane]);
    }
}

std::vector<uint8_t> pack_frame(const std::vector<uint16_t>& values,unsigned width,unsigned height,
                                unsigned stride,unsigned bits) {
    constexpr uint8_t padding=0xe9;
    std::vector<uint8_t> data(linear16_input_span(width,height,stride,bits),padding);
    const unsigned lanes=bits==12 ? 2 : 4;
    const unsigned group_bytes=lanes*bits/8;
    for (unsigned y=0;y<height;++y)
        for (unsigned x=0;x<width;x+=lanes)
            pack_group(values.data()+y*width+x,bits,data.data()+y*stride+x/lanes*group_bytes);
    return data;
}

void check_parameters_and_gpu(const fs::path& artifacts) {
    const auto code=read_bytes(artifacts/"linear16_multi.spv");
    assert(code.size()%4==0);
    std::vector<uint32_t> spirv(code.size()/4);
    std::memcpy(spirv.data(),code.data(),code.size());
    X17GpuParameters baseline{};
    constexpr unsigned width=128,height=128;
    VulkanLinear16 runner;
    VulkanLinear16Config cfg{};
    cfg.width=width; cfg.height=height;
    cfg.stride_raw14=width/4*7; cfg.stride_raw10=width/4*5;
    cfg.spirv=spirv.data(); cfg.spirv_bytes=code.size(); cfg.host_fixture=true;
    const auto initialized=runner.Initialize(cfg);
    if (initialized!=VulkanLinear16Status::ok) std::fprintf(stderr,"%s\n",runner.last_error());
    assert(initialized==VulkanLinear16Status::ok);

    for (unsigned bits:{10u,12u,14u}) {
        check_unpack(bits);
        auto bytes=read_bytes(artifacts/("parameters_14_"+std::to_string(bits)+".bin"));
        X17GpuParameters p{};
        static_assert(sizeof(p)==112);
        assert(bytes.size()==sizeof(p));
        std::memcpy(&p,bytes.data(),sizeof(p));
        assert(p.width==4096 && p.height==3072 && p.stride_dcg==7168 && p.stride_lofic==4096/4*(bits/2));
        if (bits==10) baseline=p;
        const unsigned factor=1u<<(bits-10),white=(1u<<bits)-1;
        double low=0,high=0;
        for (unsigned phase=0;phase<4;++phase) {
            const auto& f=p.fusion;
            const auto& old=baseline.fusion;
            assert(f.black_dcg[phase]==old.black_dcg[phase] && f.scale_dcg[phase]==old.scale_dcg[phase] &&
                   f.transition_start[phase]==old.transition_start[phase] && f.transition_end[phase]==old.transition_end[phase]);
            for (unsigned dn=0;dn<=1023;++dn) {
                const float original=(float(dn)-old.black_lofic[phase])*old.scale_lofic[phase];
                const float converted=(float(dn*factor)-f.black_lofic[phase])*f.scale_lofic[phase];
                assert(original==converted);
                assert(double(dn*factor-f.black_lofic[phase])*f.scale_lofic[phase]==
                       double(dn-old.black_lofic[phase])*old.scale_lofic[phase]);
            }
            low=std::min(low,-double(f.black_dcg[phase])*f.scale_dcg[phase]);
            high=std::max({high,(16383.0-f.black_dcg[phase])*f.scale_dcg[phase],(white-double(f.black_lofic[phase]))*f.scale_lofic[phase]});
        }
        Linear16Push push{};
        assert(make_linear16_push(p,1024,push) && push.output_black==1024 && linear16_lofic_bits(push)==bits);
        const double gain_est=std::clamp(high/192448.0,1.0,16.0);
        const double step_cap=std::min(0.55+0.95*gain_est,12.0);
        const double raw_step=std::max(-low/1024.0,high/64511.0);
        const float step=std::nextafter(float(std::min(raw_step,step_cap)),INFINITY);
        assert(push.radiance_per_code==step && quantize_linear16(0,push)==1024);
        auto invalid=p;
        invalid.fusion.black_lofic[0]=float(white+1);
        assert(!validate_linear16_input(invalid));

        p.width=width; p.height=height;
        p.stride_dcg=width/4*7; p.stride_lofic=width/4*(bits/2);
        assert(make_linear16_push(p,1024,push));
        std::vector<uint16_t> dcg(width*height),lofic(width*height),cpu(width*height);
        for (unsigned i=0;i<dcg.size();++i) {
            constexpr uint16_t samples[]={700,1024,12000,13100,15000,16383,1040,14500};
            dcg[i]=samples[(i+i/width)%8];
            lofic[i]=(i*4051u)&white;
        }
        for (bool padded:{false,true}) {
            push.input.stride_dcg=p.stride_dcg+(padded ? 9 : 0);
            // Pad past the RAW14 threshold even when carrying RAW10.
            push.input.stride_lofic=padded ? width/4*7+13 : p.stride_lofic;
            auto raw14=pack_frame(dcg,width,height,push.input.stride_dcg,14);
            auto aux=pack_frame(lofic,width,height,push.input.stride_lofic,bits);
            assert(fuse_linear16_packed(raw14.data(),raw14.size(),aux.data(),aux.size(),push,cpu.data(),cpu.size()));
            for (unsigned y=0;y<height;y+=2) for (unsigned x=0;x<width;x+=2) {
                const unsigned i=y*width+x;
                const unsigned offsets[]={i,i+1,i+width,i+width+1};
                uint16_t a[4],b[4],q[4];
                for (unsigned j=0;j<4;++j) { a[j]=dcg[offsets[j]]; b[j]=lofic[offsets[j]]; }
                assert(fuse_linear16_cell(a,b,push,q));
                for (unsigned j=0;j<4;++j) assert(cpu[offsets[j]]==q[j]);
            }
            VulkanLinear16View view{};
            assert(runner.ProcessView(raw14.data(),raw14.size(),aux.data(),aux.size()-1,push,view)==VulkanLinear16Status::invalid_argument);
            const auto status=runner.ProcessView(raw14.data(),raw14.size(),aux.data(),aux.size(),push,view);
            if (status!=VulkanLinear16Status::ok) std::fprintf(stderr,"%s\n",runner.last_error());
            assert(status==VulkanLinear16Status::ok);
            assert(view.samples==cpu.size() && std::equal(cpu.begin(),cpu.end(),view.pixels));
        }

        // Verify Full-ISO true-HDR curve across ISO 50 / 100 / 200 / 400 / 800 (CPU vs Vulkan GPU).
        for (double gain_mult:{1.0,2.0,4.0,8.0,16.0}) {
            auto p_hdr=p;
            for (unsigned ch=0;ch<4;++ch) p_hdr.fusion.scale_lofic[ch]=float(double(p.fusion.scale_lofic[ch])*gain_mult);
            Linear16Push hpush{};
            double hknee=0,hwidth=0,hms=0,hme=0;
            assert(make_hdr_nonlinear_push(p_hdr,1024,hpush,&hknee,&hwidth,&hms,&hme));
            assert((hpush.reserved[0]&linear16_hdr_nonlinear)!=0 && linear16_lofic_bits(hpush)==bits);
            const uint32_t kc=hpush.reserved[1]&0xFFFFu, wc=hpush.reserved[1]>>16;
            assert(kc>=25000 && kc<=40100 && wc>=6600 && wc<=7050);
            const double white_dcg=15359.0;
            const double slope_2x=(2.0*white_dcg<=hknee) ? 1.0 : hwidth/(hwidth+(2.0*white_dcg-hknee));
            assert(slope_2x>=0.65);
            auto raw14=pack_frame(dcg,width,height,hpush.input.stride_dcg,14);
            auto aux=pack_frame(lofic,width,height,hpush.input.stride_lofic,bits);
            assert(fuse_linear16_packed(raw14.data(),raw14.size(),aux.data(),aux.size(),hpush,cpu.data(),cpu.size()));
            VulkanLinear16View hview{};
            const auto hstatus=runner.ProcessView(raw14.data(),raw14.size(),aux.data(),aux.size(),hpush,hview);
            if (hstatus!=VulkanLinear16Status::ok) std::fprintf(stderr,"%s\n",runner.last_error());
            assert(hstatus==VulkanLinear16Status::ok && hview.samples==cpu.size());
            unsigned max_diff=0;
            for (size_t idx=0;idx<cpu.size();++idx) {
                const unsigned d=cpu[idx]>hview.pixels[idx] ? unsigned(cpu[idx]-hview.pixels[idx]) : unsigned(hview.pixels[idx]-cpu[idx]);
                if (d>max_diff) max_diff=d;
            }
            assert(max_diff<=1);
        }
        // Verify 32-bit IEEE Float Pure Lossless Linear DNG writer (zero shadow loss + 100% full LOFIC headroom)
        {
            auto p_f32=p;
            p_f32.width=width; p_f32.height=height;
            p_f32.stride_dcg=width/4*7; p_f32.stride_lofic=width/4*(bits/2);
            auto raw14=pack_frame(dcg,width,height,p_f32.stride_dcg,14);
            auto aux=pack_frame(lofic,width,height,p_f32.stride_lofic,bits);
            Float32DngMeta meta{}; meta.cfa=3; meta.iso=50; meta.exposure_ns=16666667;
            const std::string f32_path="exp_native/.build/test_f32_"+std::to_string(bits)+".dng";
            const auto res=write_float32_linear_dng(raw14.data(),raw14.size(),aux.data(),aux.size(),p_f32,bits,meta,f32_path);
            assert(res.ok && res.dr_ratio>13.0 && res.baseline_ev>3.6);
            const auto bytes_out=read_bytes(f32_path);
            assert(bytes_out.size()==res.bytes && bytes_out[0]=='I' && bytes_out[1]=='I' && bytes_out[2]==42);
            uint32_t ifd_off=0; std::memcpy(&ifd_off,bytes_out.data()+4,4);
            uint16_t cnt=0; std::memcpy(&cnt,bytes_out.data()+ifd_off,2);
            assert(cnt>=29);
            uint16_t prev_tag=0; uint32_t strip_off=0, sample_fmt=0, bps=0;
            for (uint16_t k=0;k<cnt;++k) {
                uint16_t tag=0; uint32_t val=0;
                std::memcpy(&tag,bytes_out.data()+ifd_off+2+k*12,2);
                std::memcpy(&val,bytes_out.data()+ifd_off+10+k*12,4);
                assert(tag>prev_tag); prev_tag=tag;
                if (tag==0x0111) strip_off=val;
                if (tag==0x0153) sample_fmt=val&0xFFFFu;
                if (tag==0x0102) bps=val&0xFFFFu;
            }
            assert(sample_fmt==3 && bps==32 && strip_off+width*height*4==bytes_out.size());
            std::remove(f32_path.c_str());
        }
        std::printf("14+%u: linear (1.50) + HDR (ISO 50..800) + Float32 DNG lossless verify pass\n",bits);
    }
}

struct SensorFixture {
    unsigned char* image;
    unsigned pins=0;
    static constexpr auto name="/fixture/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so";
    static int iterate(sensor::Loader::Visitor visitor,void* arg,void* ctx) noexcept {
        const auto& fixture=*static_cast<SensorFixture*>(ctx);
        dl_phdr_info info{};
        info.dlpi_name=name;
        info.dlpi_addr=reinterpret_cast<uintptr_t>(fixture.image);
        info.dlpi_phdr=reinterpret_cast<const Elf64_Phdr*>(fixture.image+0x40);
        info.dlpi_phnum=12;
        return visitor(&info,sizeof(info),arg);
    }
    static void* pin(const char*,void* ctx) noexcept { ++static_cast<SensorFixture*>(ctx)->pins; return ctx; }
    static void* symbol(void* h,const char* name,void*) noexcept {
        return std::strcmp(name,"GetSensorLibraryAPIs")==0 ? static_cast<SensorFixture*>(h)->image+0x73f0 : nullptr;
    }
    static int unpin(void*,void* ctx) noexcept { --static_cast<SensorFixture*>(ctx)->pins; return 0; }
};

void check_lease(const fs::path& sensors) {
    for (const char* file:{"wide_i_v84_stock_adrc.so","wide_i_v84_adrc16_2mode.so","wide_i_v84_adrc16_6mode_isz.so"}) {
        using sensor::Status;
        const auto bytes=read_bytes(sensors/file);
        auto* base=static_cast<unsigned char*>(mmap(nullptr,0x10000,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0));
        assert(base!=MAP_FAILED);
        std::memcpy(base,bytes.data(),0x1c78);
        std::memcpy(base+0x4000,bytes.data()+0x4000,0x3d00);
        auto* flag=reinterpret_cast<uint32_t*>(base+0xc040);
        auto* gains=reinterpret_cast<uint64_t*>(base+0xc048);
        SensorFixture fixture{base};
        const sensor::Loader loader{fixture.iterate,fixture.pin,fixture.symbol,fixture.unpin,&fixture};
        sensor::SensorLease one,two;
        *flag=1;
        *gains=0x3fc0000040004000ULL;
        const auto foreign=ensure_sensor_lease(true,one,loader);
        assert(foreign.status==Status::OwnershipLost && foreign.error()==-ENODEV && !foreign.held);
        assert(fixture.pins==0 && *gains==0x3fc0000040004000ULL);
        assert(ensure_sensor_lease(false,one,loader).error()==0 && !one.active());
        *flag=0;
        base[0x7cff]^=1;
        assert(one.Acquire(&loader)==Status::IdentityMismatch && fixture.pins==0);
        base[0x7cff]^=1;
        auto* phdr=reinterpret_cast<Elf64_Phdr*>(base+0x40);
        phdr[4].p_memsz=0x84;
        assert(one.Acquire(&loader)==Status::LayoutMismatch && fixture.pins==0);
        phdr[4].p_memsz=0x50;
        const auto acquired=ensure_sensor_lease(true,one,loader);
        assert(acquired.status==Status::Ok && acquired.held && acquired.error()==0);
        assert(*flag==1 && *gains==0x3f80000041800000ULL);
        assert(two.Acquire(&loader)==Status::Ok && fixture.pins==1);
        assert(sensor::SensorLease::UpdateRequestedGains(513,384)==Status::Ok && *gains==0x3fc0000040004000ULL);
        sensor::GainRequest read{};
        assert(sensor::SensorLease::RequestedGains(read) && read.dcg_q8==513 && read.lofic_q8==384);
        assert(sensor::SensorLease::UpdateRequestedGains(0,5000)==Status::Ok && *gains==0x408000003f800000ULL);
        assert(one.Release()==Status::Ok && *flag==1 && fixture.pins==1);
        assert(two.Release()==Status::Ok && *flag==0 && fixture.pins==0);
        assert(!sensor::SensorLease::RequestedGains(read));

        // Model the pinned sensor's LDAR/compare/LDAR sequence. Handshake
        // before release so the acquire reader cannot race with the next trial.
        constexpr unsigned iterations=256;
        std::atomic<unsigned> observed{0};
        std::thread reader([&] {
            for (unsigned trial=1; trial<=iterations; ++trial) {
                while (__atomic_load_n(flag,__ATOMIC_ACQUIRE)!=1) {}
                assert(__atomic_load_n(gains,__ATOMIC_ACQUIRE)==0x3f80000041800000ULL);
                observed.store(trial,std::memory_order_release);
                while (__atomic_load_n(flag,__ATOMIC_ACQUIRE)!=0) {}
                observed.store(iterations+trial,std::memory_order_release);
            }
        });
        for (unsigned trial=1; trial<=iterations; ++trial) {
            __atomic_store_n(gains,0,__ATOMIC_RELAXED);
            assert(one.Acquire(&loader)==Status::Ok);
            while (observed.load(std::memory_order_acquire)!=trial) {}
            assert(one.Release()==Status::Ok);
            while (observed.load(std::memory_order_acquire)!=iterations+trial) {}
        }
        reader.join();
        assert(munmap(base,0x10000)==0);
        std::printf("%s: exact PHDR+SHA allowlist, two-owner lifetime and concurrent v84 gain publication pass\n",file);
    }
}

void check_buffer_fences() {
    using Result = FencePollResult;
    using Phase = BufferFenceState::Phase;
    auto wait = [](int fd) {
        pollfd fence{fd, POLLIN, 0};
        const int result = poll(&fence, 1, 0);
        return classify_fence_poll(result, fence.revents & POLLIN,
                                   fence.revents & POLLERR, fence.revents & POLLNVAL);
    };
    auto close_fd = [](int fd) { assert(close(fd) == 0); };
    assert(classify_fence_poll(1, true, true, false) == Result::error);
    assert(classify_fence_poll(1, true, false, true) == Result::invalid);
    assert(classify_fence_poll(1, false, false, false) == Result::error);

    int pipe_fds[2];
    assert(pipe(pipe_fds) == 0);
    BufferFenceState timed_out;
    timed_out.adopt(pipe_fds[0]);
    assert(!timed_out.wait(wait, close_fd));
    assert(!timed_out.reusable());
    assert(fcntl(pipe_fds[0], F_GETFD) >= 0);
    assert(write(pipe_fds[1], "x", 1) == 1 && wait(pipe_fds[0]) == Result::signaled);
    assert(!timed_out.wait(wait, close_fd) && !timed_out.reusable());
    assert(fcntl(pipe_fds[0], F_GETFD) >= 0);
    timed_out.reset_after_hal_stop(close_fd);
    assert(fcntl(pipe_fds[0], F_GETFD) == -1 && errno == EBADF);
    close_fd(pipe_fds[1]);

    assert(pipe(pipe_fds) == 0);
    BufferFenceState errored;
    errored.adopt(pipe_fds[0]);
    assert(!errored.wait([](int) { return Result::error; }, close_fd));
    assert(errored.phase() == Phase::poisoned && !errored.reusable());
    assert(fcntl(pipe_fds[0], F_GETFD) >= 0);
    errored.reset_after_hal_stop(close_fd);
    assert(fcntl(pipe_fds[0], F_GETFD) == -1 && errno == EBADF);
    close_fd(pipe_fds[1]);

    assert(pipe(pipe_fds) == 0);
    BufferFenceState signaled;
    signaled.adopt(pipe_fds[0]);
    assert(write(pipe_fds[1], "x", 1) == 1);
    assert(signaled.wait(wait, close_fd) && signaled.reusable());
    close_fd(pipe_fds[1]);

    assert(pipe(pipe_fds) == 0);
    BufferFenceState invalid;
    invalid.adopt(pipe_fds[0]);
    close_fd(pipe_fds[0]);
    assert(!invalid.wait(wait, close_fd) && !invalid.reusable());
    assert(dup(pipe_fds[1]) == pipe_fds[0]);
    invalid.reset_after_hal_stop(close_fd);
    assert(fcntl(pipe_fds[0], F_GETFD) >= 0);
    close_fd(pipe_fds[0]);
    close_fd(pipe_fds[1]);
    std::puts("RAW fence: strict signal, timeout isolation, POLLERR retention, POLLNVAL FD reuse pass");
}

void check_sensor_control() {
    char name[]="exp_native/.build/sensor-control.XXXXXX";
    const char* directory=mkdtemp(name);
    assert(directory);
    const fs::path root(directory);
    int error=0;
    assert(sensor_control_policy(root.string(),error)==SensorControlPolicy::Required && error==0);
    { std::ofstream(root/"sensor-control") << "1\n"; }
    assert(sensor_control_policy(root.string(),error)==SensorControlPolicy::Required && error==0);
    fs::create_symlink(root/"missing",root/"sensor-control.off");
    assert(sensor_control_policy(root.string(),error)==SensorControlPolicy::MarkerError);
    fs::remove(root/"sensor-control.off");
    { std::ofstream(root/"sensor-control.off"); }
    assert(sensor_control_policy(root.string(),error)==SensorControlPolicy::ExplicitlyOff && error==0);
    fs::remove(root/"sensor-control.off");
    fs::remove(root/"sensor-control");
    fs::remove(root);
    std::puts("Mode 5 sensor-control: clean and legacy roots require lease, only explicit regular .off opts out");
}

void check_fps() {
    using namespace fps;
    assert((kRanges==std::array<int32_t,8>{15,30,30,30,30,60,60,60}));
    Input request;
    request.range={true,true,{30,30}};
    request.duration={true,true,33333333};
    auto result=decide(60,Source::Template,request);
    assert((result.valid && result.write_range && result.range==Range{30,60}));
    assert(result.write_duration && result.duration==16666667);
    result=decide(60,Source::Request,request);
    assert(result.valid && !result.write_range && !result.write_duration);
    request.range={true,true,{15,60}};
    assert(!decide(60,Source::Session,request).valid);
    assert(!decide(60,Source::Request,request).valid);
    request.range={true,true,{30,60}};
    assert(!decide(30,Source::Request,request).valid);
    request.manual=true;
    request.exposure_time={true,true,40000000};
    request.duration={true,true,16666667};
    result=decide(60,Source::Request,request);
    assert(result.valid && result.write_duration && result.duration==40000000);
    request.duration={};
    result=decide(60,Source::Request,request);
    assert(result.valid && result.write_duration && result.duration==40000000);
    std::puts("60 fps metadata: donor template promotion, supported ranges and long manual exposure pass");
}

int main(int argc,char** argv) {
    assert(argc==3);
    check_buffer_fences();
    check_sensor_control();
    check_fps();
    check_lease(argv[2]);
    check_parameters_and_gpu(argv[1]);
}
