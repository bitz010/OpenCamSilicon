#include <iostream>
#include <fstream>
#include <string>
#include <cstring>
#include <cstdlib>
#include <unistd.h>
#include <sys/ptrace.h>
#include <sys/wait.h>
#include <sys/user.h>
#include <sys/uio.h>
#include <elf.h>
#include <dlfcn.h>
#include <algorithm>
#include <cerrno>

static uintptr_t get_module_base(pid_t pid, const char* mod_name) {
    std::string path = "/proc/" + std::to_string(pid) + "/maps";
    std::ifstream maps(path);
    std::string line;
    while (std::getline(maps, line)) {
        if (line.find(mod_name) != std::string::npos && line.find("r--p") != std::string::npos) {
            return std::stoull(line.substr(0, line.find('-')), nullptr, 16);
        }
    }
    return 0;
}

static bool write_mem(pid_t pid, uintptr_t addr, const void* data, size_t len) {
    struct iovec local = { (void*)data, len };
    struct iovec remote = { (void*)addr, len };
    ssize_t n = process_vm_writev(pid, &local, 1, &remote, 1, 0);
    if (n == (ssize_t)len) return true;
    
    // Fallback to ptrace POKEDATA
    const size_t word_size = sizeof(long);
    const uint8_t* p = (const uint8_t*)data;
    for (size_t i = 0; i < len; i += word_size) {
        long word = 0;
        memcpy(&word, p + i, std::min(word_size, len - i));
        if (ptrace(PTRACE_POKEDATA, pid, addr + i, word) != 0) {
            return false;
        }
    }
    return true;
}

int main(int argc, char** argv) {
    std::cout << "=== DCG Camera HAL Injector for Camera 9 ===" << std::endl;
    
    const char* so_path = (argc > 1) ? argv[1] : "/vendor/lib64/camera/com.qti.sensor.imx362.so";
    std::cout << "Target SO: " << so_path << std::endl;

    FILE* p = popen("pidof vendor.qti.camera.provider-service_64", "r");
    if (!p) {
        std::cerr << "Failed to find provider process" << std::endl;
        return 1;
    }
    char buf[128] = {0};
    if (!fgets(buf, sizeof(buf), p)) {
        std::cerr << "vendor.qti.camera.provider-service_64 is not running!" << std::endl;
        pclose(p);
        return 1;
    }
    pclose(p);
    pid_t pid = std::atoi(buf);
    std::cout << "Target PID: " << pid << std::endl;

    // 1. Find dlopen in remote process
    uintptr_t local_libdl = get_module_base(getpid(), "libdl.so");
    if (!local_libdl) local_libdl = get_module_base(getpid(), "libc.so");
    
    void* local_dlopen = dlsym(RTLD_DEFAULT, "dlopen");
    uintptr_t dlopen_offset = (uintptr_t)local_dlopen - local_libdl;

    uintptr_t remote_libdl = get_module_base(pid, "libdl.so");
    if (!remote_libdl) remote_libdl = get_module_base(pid, "libc.so");
    uintptr_t remote_dlopen = remote_libdl + dlopen_offset;

    std::cout << "Local dlopen:   " << local_dlopen << " (offset: 0x" << std::hex << dlopen_offset << ")" << std::endl;
    std::cout << "Remote dlopen:  0x" << std::hex << remote_dlopen << std::endl;

    // 2. Attach via ptrace
    if (ptrace(PTRACE_ATTACH, pid, nullptr, nullptr) != 0) {
        std::cerr << "PTRACE_ATTACH failed: " << strerror(errno) << std::endl;
        return 1;
    }
    int status = 0;
    waitpid(pid, &status, WUNTRACED);
    std::cout << "Attached to PID " << pid << std::endl;

    // 3. Read registers
    struct user_pt_regs regs, orig_regs;
    struct iovec iov = { &regs, sizeof(regs) };
    ptrace(PTRACE_GETREGSET, pid, NT_PRSTATUS, &iov);
    orig_regs = regs;

    // 4. Set up scratch space on stack
    uintptr_t scratch = (regs.sp - 512) & ~15ULL;
    uintptr_t so_path_addr = scratch;

    // Write so_path to remote stack
    write_mem(pid, so_path_addr, so_path, strlen(so_path) + 1);

    // 5. Prepare registers for remote dlopen(so_path, RTLD_NOW = 2)
    regs.regs[0] = so_path_addr; // x0 = so_path
    regs.regs[1] = 2;            // x1 = RTLD_NOW
    regs.regs[30] = 0;           // lr = 0 (executes ret -> branches to 0 -> SIGSEGV caught cleanly)
    regs.pc = remote_dlopen;     // pc = dlopen
    regs.sp = scratch - 64;      // reserve stack

    iov.iov_base = &regs;
    iov.iov_len = sizeof(regs);
    ptrace(PTRACE_SETREGSET, pid, NT_PRSTATUS, &iov);

    // 6. Resume execution to run dlopen
    ptrace(PTRACE_CONT, pid, nullptr, nullptr);
    waitpid(pid, &status, 0);

    if (WIFSTOPPED(status)) {
        int sig = WSTOPSIG(status);
        std::cout << "Remote process stopped with signal: " << sig << std::endl;
        
        // Read return register x0
        ptrace(PTRACE_GETREGSET, pid, NT_PRSTATUS, &iov);
        uintptr_t handle = regs.regs[0];
        std::cout << "dlopen returned handle: 0x" << std::hex << handle << std::endl;

        if (handle == 0) {
            std::cerr << "WARNING: dlopen returned NULL!" << std::endl;
        } else {
            std::cout << "SUCCESS: libdcg_shim.so successfully loaded into camera provider!" << std::endl;
        }
    } else {
        std::cerr << "Process terminated unexpectedly: status = " << status << std::endl;
    }

    // 7. Restore original registers and detach
    iov.iov_base = &orig_regs;
    iov.iov_len = sizeof(orig_regs);
    ptrace(PTRACE_SETREGSET, pid, NT_PRSTATUS, &iov);

    // Detach with signal 0 (discard SIGSEGV)
    ptrace(PTRACE_DETACH, pid, nullptr, 0);
    std::cout << "Detached from PID " << pid << std::endl;

    return 0;
}
