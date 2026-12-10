#include "status.h"
#include <dlfcn.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <string>
#include <vector>

struct Metadata { std::vector<uint8_t> data; };
using List = CameraStatus (*)(void *, std::vector<std::string> *);
using Device = CameraStatus (*)(void *, const std::string &, std::shared_ptr<void> *);
using Characteristics = CameraStatus (*)(void *, Metadata *);

int main(int argc, char **argv) {
    setvbuf(stdout, nullptr, _IOLBF, 0);
    void *library = dlopen("/odm/lib64/camx.provider-impl.so", RTLD_NOW | RTLD_LOCAL);
    if (!library) { std::printf("dlopen_failure=%s\n", dlerror()); return 3; }
    auto constructor = reinterpret_cast<void (*)(void *)>(dlsym(library,
        "_ZN7android8hardware6camera8provider14implementation14CameraProviderC1Ev"));
    if (!constructor) return 4;
    alignas(16) uint8_t storage[8192] = {};
    constructor(storage);
    auto table = *reinterpret_cast<uintptr_t **>(storage);
    std::vector<std::string> names;
    auto status = reinterpret_cast<List>(table[8])(storage, &names);
    std::printf("{\"kind\":\"provider_list\",\"ok\":%s,\"count\":%zu}\n", status.isOk() ? "true" : "false", names.size());
    if (!status.isOk() || names.empty() || names.size() > 32) return 5;
    for (const auto &name : names) std::printf("camera_name=%s\n", name.c_str());
    std::shared_ptr<void> device;
    status = reinterpret_cast<Device>(table[9])(storage, std::string("device@1.1/vendor_qti/0"), &device);
    std::printf("{\"kind\":\"provider_device\",\"ok\":%s,\"present\":%s}\n", status.isOk() ? "true" : "false", device ? "true" : "false");
    if (!status.isOk() || !device) return 6;
    auto methods = *reinterpret_cast<uintptr_t **>(device.get());
    Metadata metadata;
    status = reinterpret_cast<Characteristics>(methods[6])(device.get(), &metadata);
    std::printf("{\"kind\":\"device_characteristics\",\"ok\":%s,\"bytes\":%zu}\n", status.isOk() ? "true" : "false", metadata.data.size());
    int result = status.isOk() && metadata.data.size() > 128 ? 0 : 7;
    device.reset();
    reinterpret_cast<void (*)(void *)>(table[0])(storage);
    return result;
}
