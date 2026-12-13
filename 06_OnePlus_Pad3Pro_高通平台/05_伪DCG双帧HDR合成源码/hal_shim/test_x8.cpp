#include <vector>
#include <string>

struct ScopedAStatus {
    void* astatus;
    ScopedAStatus() : astatus(nullptr) {}
    ~ScopedAStatus() {}
};

typedef ScopedAStatus (*OrigFn)(void*, std::vector<std::string>*);
OrigFn g_orig = nullptr;

extern "C" ScopedAStatus HookTest(void* thisPtr, std::vector<std::string>* outList) {
    ScopedAStatus s = g_orig(thisPtr, outList);
    if (outList) {
        outList->push_back("device@1.1/vendor_qti/9");
    }
    return s;
}
