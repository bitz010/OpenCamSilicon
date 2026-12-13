#include <iostream>
#include <fstream>
#include <string>
#include <vector>
#include <sys/uio.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <cstdlib>

int main(int argc, char** argv) {
    std::cout << "--- DCG HAL Vtable Scanner ---" << std::endl;
    FILE* p = popen("pidof vendor.qti.camera.provider-service_64", "r");
    if (!p) {
        std::cerr << "Failed to run pidof" << std::endl;
        return 1;
    }
    char buf[128] = {0};
    if (!fgets(buf, sizeof(buf), p)) {
        std::cerr << "Process not found!" << std::endl;
        pclose(p);
        return 1;
    }
    pclose(p);
    pid_t pid = std::atoi(buf);
    std::cout << "Target PID: " << pid << std::endl;

    std::string mapsPath = "/proc/" + std::to_string(pid) + "/maps";
    std::ifstream maps(mapsPath);
    std::string line;
    uintptr_t base = 0;
    while (std::getline(maps, line)) {
        if (line.find("camx.provider-impl.so") != std::string::npos && line.find("r--p") != std::string::npos) {
            base = std::stoull(line.substr(0, line.find('-')), nullptr, 16);
            break;
        }
    }
    if (!base) {
        std::cerr << "Could not find camx.provider-impl.so base!" << std::endl;
        return 1;
    }
    std::cout << "camx.provider-impl.so base: 0x" << std::hex << base << std::endl;

    uintptr_t vtableAddr = base + 0x38058; // vtable[8]: getCameraIdList
    uintptr_t funcs[2] = {0};

    struct iovec local[1];
    local[0].iov_base = funcs;
    local[0].iov_len = sizeof(funcs);

    struct iovec remote[1];
    remote[0].iov_base = (void*)vtableAddr;
    remote[0].iov_len = sizeof(funcs);

    ssize_t nread = process_vm_readv(pid, local, 1, remote, 1, 0);
    if (nread == sizeof(funcs)) {
        std::cout << "Successfully read vtable via process_vm_readv!" << std::endl;
        std::cout << "  vtable[8] (getCameraIdList):          0x" << std::hex << funcs[0]
                  << " (offset: 0x" << (funcs[0] - base) << ")" << std::endl;
        std::cout << "  vtable[9] (getCameraDeviceInterface):  0x" << std::hex << funcs[1]
                  << " (offset: 0x" << (funcs[1] - base) << ")" << std::endl;
    } else {
        std::cerr << "process_vm_readv failed: " << nread << " (errno: " << errno << ")" << std::endl;
    }

    return 0;
}
