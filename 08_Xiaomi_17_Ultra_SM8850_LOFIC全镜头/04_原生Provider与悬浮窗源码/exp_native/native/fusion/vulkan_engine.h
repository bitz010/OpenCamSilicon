#pragma once
#include "fusion.h"
#include <stddef.h>

typedef struct {
    uint32_t width;
    uint32_t height;
    uint32_t stride_dcg;
    uint32_t stride_lofic;
    X17FusionParameters fusion;
} X17GpuParameters;

typedef int (*X17GpuSource)(void *, void *, size_t, void *, size_t);
typedef int (*X17GpuConsumer)(void *, const float *, size_t, double);

int x17_vulkan_process(const X17GpuParameters *parameters, const char *shader_path,
                       int maximum_pairs, void *context, X17GpuSource source,
                       X17GpuConsumer consumer);
