#pragma once
#include "abi.h"
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <new>
#include <string>
#include <unistd.h>

// A camera3 callback lends both the handle storage and its FD numbers. Deferred
// consumers need two different representations: the original numeric identity
// for the donor's popBufferId cache, and owned duplicate FDs for mapper access.
class HandleLease final {
public:
    static constexpr int kMaxFds=64;
    static constexpr int kMaxInts=1024;
    static_assert(sizeof(native_handle_t)==12,"pinned native handle header ABI");

    // nullptr means the identity could not be safely captured. A non-null lease
    // with mappingHandle()==nullptr still owns a valid identity for error return;
    // its nonempty error explains the mapper clone failure. Call while incoming
    // and its variable-length tail are valid, before the native callback returns.
    static std::shared_ptr<HandleLease> capture(buffer_handle_t incoming,
                                                 std::string& error) {
        error.clear();
        if(!incoming){error="missing native handle";return nullptr;}
        const int version=incoming->version;
        const int fds=incoming->numFds,ints=incoming->numInts;
        if(version!=12||fds<0||fds>kMaxFds||ints<0||ints>kMaxInts){
            error="invalid native handle version or counts";return nullptr;
        }
        // Counts are bounded before reading the tail or computing allocation size.
        const size_t bytes=sizeof(native_handle_t)+
            (static_cast<size_t>(fds)+static_cast<size_t>(ints))*sizeof(int);
        std::shared_ptr<HandleLease> lease;
        try {lease=std::shared_ptr<HandleLease>(new HandleLease(incoming));}
        catch(const std::bad_alloc&){error="native handle lease allocation failed";return nullptr;}
        lease->identity_=static_cast<native_handle_t*>(std::malloc(bytes));
        if(!lease->identity_){error="native handle identity allocation failed";return nullptr;}
        std::memcpy(lease->identity_,incoming,bytes);
        if(lease->identity_->version!=version||lease->identity_->numFds!=fds||
           lease->identity_->numInts!=ints){
            error="native handle changed during capture";return nullptr;
        }
        for(int i=0;i<fds;++i)if(lease->identity_->data[i]<0){
            error="invalid negative native handle FD";return nullptr;
        }
        // Check the entire source set before creating any duplicate. Otherwise a
        // dup can fill a closed later source FD number and make it appear valid.
        for(int i=0;i<fds;++i){
            int flags;
            do {flags=fcntl(lease->identity_->data[i],F_GETFD);}
            while(flags<0&&errno==EINTR);
            if(flags<0){
                error="native handle source FD unavailable: "+std::to_string(errno);
                return lease;
            }
        }
        lease->mapping_=static_cast<native_handle_t*>(std::malloc(bytes));
        if(!lease->mapping_){error="native handle mapper allocation failed";return lease;}
        std::memcpy(lease->mapping_,lease->identity_,bytes);
        // Initialize all owned FD slots before any operation that can fail.
        for(int i=0;i<fds;++i)lease->mapping_->data[i]=-1;
        for(int i=0;i<fds;++i){
            int owned;
            do {owned=fcntl(lease->identity_->data[i],F_DUPFD_CLOEXEC,0);}
            while(owned<0&&errno==EINTR);
            if(owned<0){
                const int failure=errno;
                lease->releaseMapping();
                error="native handle FD clone failed: "+std::to_string(failure);
                return lease;
            }
            lease->mapping_->data[i]=owned;
        }
        return lease;
    }

    buffer_handle_t identityHandle() const {return identity_;}
    buffer_handle_t mappingHandle() const {return mapping_;}
    // Opaque deduplication token only. Never dereference it after capture.
    buffer_handle_t originalToken() const {return original_;}

    HandleLease(const HandleLease&)=delete;
    HandleLease& operator=(const HandleLease&)=delete;
    ~HandleLease(){releaseMapping();std::free(identity_);}
private:
    explicit HandleLease(buffer_handle_t original):original_(original){}
    void releaseMapping(){
        if(!mapping_)return;
        for(int i=0;i<mapping_->numFds;++i)
            if(mapping_->data[i]>=0)close(mapping_->data[i]);
        std::free(mapping_);mapping_=nullptr;
    }
    const buffer_handle_t original_;
    native_handle_t* identity_=nullptr;
    native_handle_t* mapping_=nullptr;
};

