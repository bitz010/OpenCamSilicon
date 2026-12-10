#include "gpu.h"
#include "buffer.h"
#include "quantizer.h"
#include <cstdio>
#include <cstring>
#include <vector>

static bool read_exact(const char *path,void *target,size_t size) {
    FILE *file=fopen(path,"rb"); if (!file) return false;
    bool okay=fread(target,1,size,file)==size && fgetc(file)==EOF; fclose(file); return okay;
}
int main(int argc,char **argv) {
    setvbuf(stdout,nullptr,_IOLBF,0);
    if (argc!=7) return 2;
    x17::HardwareBufferApi api;
    if (!api.load()) return 3;
    AHardwareBuffer_Desc descriptor{}; descriptor.width=4096; descriptor.height=3072; descriptor.layers=1; descriptor.format=32; descriptor.usage=0x120033;
    AHardwareBuffer *allocated=nullptr;
    int status=AHardwareBuffer_allocate(&descriptor,&allocated);
    if (status || !allocated) return 4;
    {
        x17::BufferMapping imported;
        if (!imported.imported(api,api.handle(allocated),descriptor.usage,-1)) return 5;
        auto first=static_cast<uint16_t *>(imported.pixels);
        auto last=reinterpret_cast<uint16_t *>(static_cast<uint8_t *>(imported.pixels)+3071*imported.bytes_per_stride);
        first[0]=13579; last[4095]=54321;
        int fence=-1;
        if (!imported.finish(&fence)) return 6;
        x17::BufferMapping verify;
        if (!verify.lock(allocated,AHARDWAREBUFFER_USAGE_CPU_READ_RARELY,fence)) return 7;
        bool matched=static_cast<uint16_t *>(verify.pixels)[0]==13579 && reinterpret_cast<uint16_t *>(static_cast<uint8_t *>(verify.pixels)+3071*verify.bytes_per_stride)[4095]==54321;
        printf("{\"kind\":\"native_handle_clone_mapping\",\"matched\":%s,\"bytes_per_stride\":%d}\n",matched ? "true" : "false",verify.bytes_per_stride);
        if (!matched) return 8;
    }
    AHardwareBuffer_release(allocated);
    X17GpuParameters parameters{};
    if (!read_exact(argv[1],&parameters,sizeof(parameters))) return 9;
    if (parameters.width!=4096 || parameters.height!=3072 || parameters.stride_dcg!=7168 || parameters.stride_lofic!=5120) return 10;
    std::vector<uint8_t> dcg(size_t(parameters.stride_dcg)*parameters.height),lofic(size_t(parameters.stride_lofic)*parameters.height);
    if (!read_exact(argv[3],dcg.data(),dcg.size()) || !read_exact(argv[4],lofic.data(),lofic.size())) return 11;
    x17::FusionGpu gpu;
    if (!gpu.initialize(parameters,argv[2]) || !gpu.dispatch(dcg.data(),lofic.data())) { fprintf(stderr,"%s\n",gpu.error().c_str()); return 12; }
    size_t pixels=size_t(parameters.width)*parameters.height;
    FILE *floating=fopen(argv[5],"wb");
    if (!floating) return 13;
    bool wrote=fwrite(gpu.output(),sizeof(float),pixels,floating)==pixels; fclose(floating);
    if (!wrote) return 14;
    x17::LinearQuantizer quantizer;
    if (!quantizer.initialize(parameters.fusion)) return 15;
    std::vector<uint16_t> output(pixels); size_t clipped=0;
    for (size_t index=0;index<pixels;++index) { bool sample_clipped=false; output[index]=quantizer.sample(gpu.output()[index],sample_clipped); clipped+=sample_clipped; }
    FILE *raw=fopen(argv[6],"wb");
    if (!raw) return 16;
    wrote=fwrite(output.data(),sizeof(uint16_t),pixels,raw)==pixels; fclose(raw);
    printf("{\"kind\":\"native_camera9_gpu_probe\",\"pixels\":%zu,\"clipped\":%zu,\"radiance_per_code\":%.9g,\"output_black\":%d,\"calibration_accepted\":false}\n",pixels,clipped,quantizer.radiance_per_code,quantizer.black);
    return wrote && !clipped ? 0 : 17;
}
