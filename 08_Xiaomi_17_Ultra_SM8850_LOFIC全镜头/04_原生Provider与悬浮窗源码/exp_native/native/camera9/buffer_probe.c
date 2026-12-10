#include <android/hardware_buffer.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv, char **environment) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    uint32_t formats[] = {324, 37, 32};
    int failed = 0;
    for (size_t index = 0; index < sizeof(formats) / sizeof(formats[0]); ++index) {
        AHardwareBuffer_Desc requested = {.width=4096, .height=3072, .layers=1,
            .format=formats[index], .usage=0x120003};
        AHardwareBuffer *buffer = NULL;
        int status = AHardwareBuffer_allocate(&requested, &buffer);
        printf("{\"kind\":\"allocate\",\"format\":%u,\"requested_usage\":%llu,\"code\":%d}\n",
            formats[index], (unsigned long long) requested.usage, status);
        if (status || !buffer) { failed = 1; continue; }
        AHardwareBuffer_Desc actual = {0};
        AHardwareBuffer_describe(buffer, &actual);
        printf("{\"kind\":\"descriptor\",\"format\":%u,\"width\":%u,\"height\":%u,\"stride\":%u,\"usage\":%llu}\n",
            actual.format, actual.width, actual.height, actual.stride, (unsigned long long) actual.usage);
        void *mapping = NULL;
        int32_t bytes_per_pixel = -1, bytes_per_stride = -1;
        status = AHardwareBuffer_lockAndGetInfo(buffer, AHARDWAREBUFFER_USAGE_CPU_READ_RARELY,
            -1, NULL, &mapping, &bytes_per_pixel, &bytes_per_stride);
        printf("{\"kind\":\"lock_info\",\"format\":%u,\"code\":%d,\"mapped\":%s,\"bytes_per_pixel\":%d,\"bytes_per_stride\":%d}\n",
            formats[index], status, mapping ? "true" : "false", bytes_per_pixel, bytes_per_stride);
        if (!status) AHardwareBuffer_unlock(buffer, NULL);
        AHardwareBuffer_release(buffer);
    }
    return failed ? 7 : 0;
}
