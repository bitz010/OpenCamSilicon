#include <cassert>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <string>
#include <sys/stat.h>
#include <sys/resource.h>
#include <unistd.h>
#include <vector>

#if __has_include("../native/handle_lease.h")
#include "../native/handle_lease.h"

static native_handle_t* makeHandle(const std::vector<int>& fds,
                                   const std::vector<int>& ints) {
    const size_t bytes=sizeof(native_handle_t)+(fds.size()+ints.size())*sizeof(int);
    auto* h=static_cast<native_handle_t*>(std::malloc(bytes));
    assert(h);
    h->version=sizeof(native_handle_t);
    h->numFds=static_cast<int>(fds.size());
    h->numInts=static_cast<int>(ints.size());
    for(size_t i=0;i<fds.size();++i)h->data[i]=fds[i];
    for(size_t i=0;i<ints.size();++i)h->data[fds.size()+i]=ints[i];
    return h;
}
static bool validFd(int fd) { return fcntl(fd,F_GETFD)>=0; }
static void snapshotOutlivesCallbackAndSharesOwnership() {
    int pipeFds[2];assert(pipe(pipeFds)==0);
    const int originalFd=pipeFds[0];
    const std::vector<int> vendorInts={0x12345678,-17,0,1920,1080};
    auto* original=makeHandle({originalFd},vendorInts);
    buffer_handle_t token=original;
    std::string error="old diagnostic";
    auto lease=HandleLease::capture(original,error);
    assert(lease&&error.empty());
    assert(lease->originalToken()==token);
    auto identity=lease->identityHandle();
    auto mapping=lease->mappingHandle();
    assert(identity&&mapping&&identity!=original&&mapping!=original&&identity!=mapping);
    assert(identity->version==12&&identity->numFds==1&&identity->numInts==5);
    const int mappingFd=mapping->data[0];
    assert(identity->data[0]==originalFd&&mappingFd!=originalFd);
    assert((fcntl(mappingFd,F_GETFD)&FD_CLOEXEC)!=0);
    for(size_t i=0;i<vendorInts.size();++i){
        assert(identity->data[1+i]==vendorInts[i]);
        assert(mapping->data[1+i]==vendorInts[i]);
    }
    const size_t originalBytes=sizeof(native_handle_t)+6*sizeof(int);
    std::memset(original,0xa5,originalBytes);
    std::free(original);
    assert(close(originalFd)==0);
    assert(!validFd(originalFd));
    assert(identity->data[0]==originalFd&&identity->data[1]==vendorInts[0]);
    const char sent='Q';char received=0;
    assert(write(pipeFds[1],&sent,1)==1);
    assert(read(mappingFd,&received,1)==1&&received==sent);
    // Recycling the original number detects an accidental close of identity FDs.
    assert(dup2(mappingFd,originalFd)==originalFd);
    auto second=lease,third=lease;
    lease.reset();assert(validFd(mappingFd));
    second.reset();assert(validFd(mappingFd));
    third.reset();
    errno=0;assert(fcntl(mappingFd,F_GETFD)==-1&&errno==EBADF);
    assert(validFd(originalFd));
    close(originalFd);close(pipeFds[1]);
}
static void unavailableSourceRetainsIdentityWithoutLeakingFds() {
    int pipeFds[2];assert(pipe(pipeFds)==0);
    int firstAvailable=dup(pipeFds[0]);assert(firstAvailable>=0);close(firstAvailable);
    int deadFd=fcntl(pipeFds[0],F_DUPFD_CLOEXEC,128);assert(deadFd>=128);assert(close(deadFd)==0);
    auto* original=makeHandle({pipeFds[0],deadFd},{42,-123});
    std::string error;
    auto lease=HandleLease::capture(original,error);
    assert(lease&&!error.empty()&&lease->identityHandle()&&!lease->mappingHandle());
    assert(lease->identityHandle()->data[0]==pipeFds[0]);
    assert(lease->identityHandle()->data[1]==deadFd);
    assert(lease->identityHandle()->data[2]==42);
    assert(lease->originalToken()==original);
    // Rejecting the unavailable source must not allocate or leak any FD.
    int probe=dup(pipeFds[0]);assert(probe==firstAvailable);close(probe);
    std::memset(original,0x5a,sizeof(native_handle_t)+4*sizeof(int));
    std::free(original);
    lease.reset();
    assert(validFd(pipeFds[0])&&validFd(pipeFds[1]));
    close(pipeFds[0]);close(pipeFds[1]);
}
static void closedTailFdCannotBeReopenedByOurOwnClone() {
    int fds[2];assert(pipe(fds)==0);
    int dead=dup(fds[0]);assert(dead>=0);close(dead);
    auto* input=makeHandle({fds[0],dead},{});
    std::string error;
    auto lease=HandleLease::capture(input,error);
    assert(lease&&lease->identityHandle()&&!lease->mappingHandle()&&!error.empty());
    std::free(input);lease.reset();close(fds[0]);close(fds[1]);
}
static void partialCloneFailureClosesOnlyOwnedDuplicates() {
    int fds[2];assert(pipe(fds)==0);
    int firstAvailable=dup(fds[0]);assert(firstAvailable>=0);close(firstAvailable);
    auto* input=makeHandle({fds[0],fds[1]},{});
    struct rlimit originalLimit{};assert(getrlimit(RLIMIT_NOFILE,&originalLimit)==0);
    auto limited=originalLimit;limited.rlim_cur=firstAvailable+1;
    assert(setrlimit(RLIMIT_NOFILE,&limited)==0);
    std::string error;
    auto lease=HandleLease::capture(input,error);
    assert(setrlimit(RLIMIT_NOFILE,&originalLimit)==0);
    assert(lease&&lease->identityHandle()&&!lease->mappingHandle()&&!error.empty());
    int probe=dup(fds[0]);assert(probe==firstAvailable);close(probe);
    lease.reset();assert(validFd(fds[0])&&validFd(fds[1]));
    std::free(input);close(fds[0]);close(fds[1]);
}
static void captureRejectsInvalidHeadersWithoutTouchingTail() {
    std::string error;
    assert(!HandleLease::capture(nullptr,error)&&!error.empty());
    native_handle_t h{};
    assert(!HandleLease::capture(&h,error)&&!error.empty());
    h.version=12;h.numFds=-1;
    assert(!HandleLease::capture(&h,error)&&!error.empty());
    h.numFds=0;h.numInts=-1;
    assert(!HandleLease::capture(&h,error)&&!error.empty());
    h.numInts=0;h.numFds=HandleLease::kMaxFds+1;
    assert(!HandleLease::capture(&h,error)&&!error.empty());
    h.numFds=0;h.numInts=HandleLease::kMaxInts+1;
    assert(!HandleLease::capture(&h,error)&&!error.empty());
    auto* negative=makeHandle({-1},{});
    assert(!HandleLease::capture(negative,error)&&!error.empty());
    std::free(negative);
}
static void zeroFdAndMultipleFdHandlesAreIndependent() {
    std::string error;
    auto* empty=makeHandle({},{});
    auto noFds=HandleLease::capture(empty,error);
    assert(noFds&&error.empty()&&noFds->identityHandle()&&noFds->mappingHandle());
    std::free(empty);noFds.reset();
    int fds[2];assert(pipe(fds)==0);
    auto* input=makeHandle({fds[0],fds[1]},{777});
    auto lease=HandleLease::capture(input,error);
    assert(lease&&error.empty());
    const int first=lease->mappingHandle()->data[0],second=lease->mappingHandle()->data[1];
    assert(first!=second&&first!=fds[0]&&second!=fds[1]);
    std::free(input);close(fds[0]);close(fds[1]);
    char c='M',got=0;assert(write(second,&c,1)==1&&read(first,&got,1)==1&&got==c);
    lease.reset();assert(!validFd(first)&&!validFd(second));
}
int main() {
    snapshotOutlivesCallbackAndSharesOwnership();
    unavailableSourceRetainsIdentityWithoutLeakingFds();
    closedTailFdCannotBeReopenedByOurOwnClone();
    partialCloneFailureClosesOnlyOwnedDuplicates();
    captureRejectsInvalidHeadersWithoutTouchingTail();
    zeroFdAndMultipleFdHandlesAreIndependent();
    std::puts("handle_lease_test PASS: identity snapshot, owned mapper FDs, shared lifetime, clone failure, strict validation");
}
#else
int main() {
    std::fputs("FAIL: callback handle ownership helper has not been implemented\n",stderr);
    return 1;
}
#endif



