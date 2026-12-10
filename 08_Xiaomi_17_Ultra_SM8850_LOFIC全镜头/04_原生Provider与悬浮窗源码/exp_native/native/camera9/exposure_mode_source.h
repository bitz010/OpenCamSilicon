#pragma once
#include "exposure_control.h"
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <sys/inotify.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

namespace x17 { namespace exposure {

// Single-owner/single-calling-thread cache for an exposure MODE, not exposure
// values. No socket, worker thread, Android dependency, heap or per-frame file
// read. inotify is nonblocking; tiny regular-file reads on updates/recovery are
// not a hard real-time storage guarantee. Do not share across request threads.
class ModeSource {
public:
    static constexpr const char* kDefaultPath =
        "/data/vendor/camera/x17-camera9/exposure-mode";
    static constexpr uid_t kDefaultUid = 0;
    static constexpr std::uint64_t kRetryNs = 100000000; // engineering 100ms

    ModeSource() noexcept : ModeSource(kDefaultPath,kDefaultUid) {}
    // Explicit host-fixture override. Production construction keeps root/path.
    ModeSource(const char* absolute_path, uid_t expected_uid) noexcept
        : expected_uid_(expected_uid) {
        path_valid_=copy_path(absolute_path);
        if (path_valid_) (void)current();
    }
    ~ModeSource() noexcept { drop_watch(); }
    ModeSource(const ModeSource&)=delete;
    ModeSource& operator=(const ModeSource&)=delete;
    ModeSource(ModeSource&&)=delete;
    ModeSource& operator=(ModeSource&&)=delete;

    Mode current() noexcept {
        if (!path_valid_) return Mode::app;
        std::uint64_t now=0;
        if (!monotonic_ns(now)) {
            drop_watch(); attempted_=false; return Mode::app;
        }
        const bool due=!attempted_ || now<checked_at_ || now-checked_at_>=kRetryNs;
        if (notify_fd_<0) {
            if (due) {
                checked_at_=now; attempted_=true;
                if (attach_watch()) (void)load_file();
            }
            return cached_;
        }
        bool changed=false;
        if (!drain_events(changed)) {
            fail_watch(now); return Mode::app;
        }
        if (due) {
            checked_at_=now;
            // An ancestor may move without IN_MOVE_SELF on the watched child.
            // Audit the path/identity at 10Hz, never re-open the mode per frame.
            int directory=open_parent();
            struct stat parent{};
            const bool same=directory>=0 && ::fstat(directory,&parent)==0 &&
                            same_identity(parent,directory_stat_);
            if (directory>=0) (void)::close(directory);
            if (!same) {
                // The 100ms retry/audit budget is due NOW. An open deleted
                // directory can delay its self-delete event; replace its watch
                // in this same bounded attempt, not another interval later.
                if (attach_watch()) (void)load_file();
                return cached_;
            }
            struct stat entry{};
            if (::fstatat(directory_fd_,leaf(),&entry,AT_SYMLINK_NOFOLLOW)!=0 ||
                !acceptable(entry) || !signature_valid_ ||
                !same_snapshot(entry,file_stat_)) changed=true;
        }
        if (changed) (void)load_file();
        return cached_;
    }

private:
    static constexpr std::size_t kPathCapacity=4096;
    static constexpr std::size_t kNameCapacity=256;
    char path_[kPathCapacity]{};
    std::size_t leaf_offset_=0;
    uid_t expected_uid_=kDefaultUid;
    int notify_fd_=-1;
    int directory_fd_=-1;
    int watch_=-1;
    Mode cached_=Mode::app;
    bool path_valid_=false;
    bool attempted_=false;
    bool signature_valid_=false;
    std::uint64_t checked_at_=0;
    struct stat directory_stat_{};
    struct stat file_stat_{};

    const char* leaf() const noexcept { return path_+leaf_offset_; }
    bool copy_path(const char* path) noexcept {
        if (!path || path[0]!='/') return false;
        std::size_t size=0;
        while (size<kPathCapacity && path[size]) ++size;
        if (size<2 || size==kPathCapacity || path[size-1]=='/') return false;
        for (std::size_t begin=1;begin<size;) {
            std::size_t end=begin;
            while (end<size && path[end]!='/') ++end;
            const auto length=end-begin;
            if (!length || length>=kNameCapacity ||
                (length==1 && path[begin]=='.') ||
                (length==2 && path[begin]=='.' && path[begin+1]=='.')) return false;
            leaf_offset_=begin;
            begin=end+1;
        }
        std::memcpy(path_,path,size+1);
        return true;
    }
    static bool monotonic_ns(std::uint64_t& result) noexcept {
        timespec t{};
        if (::clock_gettime(CLOCK_MONOTONIC,&t)!=0 || t.tv_sec<0 ||
            t.tv_nsec<0 || t.tv_nsec>=1000000000) return false;
        const auto sec=static_cast<std::uint64_t>(t.tv_sec);
        if (sec>(UINT64_MAX-static_cast<std::uint64_t>(t.tv_nsec))/1000000000)
            return false;
        result=sec*1000000000+static_cast<std::uint64_t>(t.tv_nsec);
        return true;
    }
    int open_parent() const noexcept {
        constexpr int flags=O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK;
        int directory=::open("/",flags);
        if (directory<0) return -1;
        for (std::size_t begin=1;begin<leaf_offset_;) {
            std::size_t end=begin;
            while (path_[end]!='/') ++end;
            char component[kNameCapacity]{};
            std::memcpy(component,path_+begin,end-begin);
            const int next=::openat(directory,component,flags);
            (void)::close(directory);
            if (next<0) return -1;
            directory=next; begin=end+1;
        }
        return directory;
    }
    void drop_watch() noexcept {
        if (notify_fd_>=0) (void)::close(notify_fd_);
        if (directory_fd_>=0) (void)::close(directory_fd_);
        notify_fd_=-1; directory_fd_=-1; watch_=-1;
        cached_=Mode::app; signature_valid_=false;
    }
    void fail_watch(std::uint64_t now) noexcept {
        drop_watch(); checked_at_=now; attempted_=true;
    }
    bool attach_watch() noexcept {
        drop_watch();
        directory_fd_=open_parent();
        if (directory_fd_<0 || ::fstat(directory_fd_,&directory_stat_)!=0 ||
            !S_ISDIR(directory_stat_.st_mode)) { drop_watch(); return false; }
        notify_fd_=::inotify_init1(IN_NONBLOCK|IN_CLOEXEC);
        if (notify_fd_<0) { drop_watch(); return false; }
        // Watch the directory already verified with component-wise NOFOLLOW.
        // /proc/self/fd is our owned descriptor, not a caller-supplied symlink.
        char reference[64]{};
        const int n=std::snprintf(reference,sizeof(reference),"/proc/self/fd/%d",directory_fd_);
        if (n<=0 || static_cast<std::size_t>(n)>=sizeof(reference)) {
            drop_watch(); return false;
        }
        constexpr std::uint32_t mask=IN_ONLYDIR|IN_CREATE|IN_CLOSE_WRITE|
            IN_MOVED_TO|IN_MOVED_FROM|IN_DELETE|IN_ATTRIB|IN_DELETE_SELF|IN_MOVE_SELF;
        watch_=::inotify_add_watch(notify_fd_,reference,mask);
        if (watch_<0) { drop_watch(); return false; }
        return true;
    }
    bool drain_events(bool& changed) noexcept {
        // At most two reads/8KiB per call. A full work budget is treated as an
        // uncertain backlog: APP, close/rebuild after 100ms, never an endless
        // event-drain loop that can stall capture under directory-event spam.
        alignas(inotify_event) unsigned char buffer[4096];
        for (unsigned batch=0;batch<2;++batch) {
            const ssize_t count=::read(notify_fd_,buffer,sizeof(buffer));
            if (count<0) {
                if (errno==EAGAIN || errno==EWOULDBLOCK) return true;
                if (errno==EINTR && batch==0) continue;
                return false;
            }
            if (count==0 || static_cast<std::size_t>(count)>sizeof(buffer)) return false;
            std::size_t offset=0;
            while (offset<static_cast<std::size_t>(count)) {
                if (static_cast<std::size_t>(count)-offset<sizeof(inotify_event)) return false;
                inotify_event event{};
                std::memcpy(&event,buffer+offset,sizeof(event));
                const auto remaining=static_cast<std::size_t>(count)-offset-sizeof(event);
                if (event.len>remaining) return false;
                if (event.mask&IN_Q_OVERFLOW) return false;
                if (event.wd==watch_) {
                    if (event.mask&(IN_IGNORED|IN_DELETE_SELF|IN_MOVE_SELF|IN_UNMOUNT)) return false;
                    if (!event.len && (event.mask&IN_ATTRIB)) return false;
                    if (event.len) {
                        const char* name=reinterpret_cast<const char*>(buffer+offset+sizeof(event));
                        std::size_t length=0;
                        while (length<event.len && name[length]) ++length;
                        if (length==event.len) return false;
                        if (length==std::strlen(leaf()) && std::memcmp(name,leaf(),length)==0)
                            changed=true;
                    }
                }
                offset+=sizeof(event)+event.len;
            }
        }
        return false;
    }
    bool acceptable(const struct stat& s) const noexcept {
        // Reject group writes too, preserving the original production rule.
        return S_ISREG(s.st_mode) && s.st_uid==expected_uid_ &&
               !(s.st_mode&0022) && s.st_size>0 && s.st_size<=8;
    }
    static bool same_identity(const struct stat& a,const struct stat& b) noexcept {
        return a.st_dev==b.st_dev && a.st_ino==b.st_ino;
    }
    static bool same_snapshot(const struct stat& a,const struct stat& b) noexcept {
        return same_identity(a,b) && a.st_mode==b.st_mode && a.st_uid==b.st_uid &&
               a.st_gid==b.st_gid && a.st_size==b.st_size &&
               a.st_mtim.tv_sec==b.st_mtim.tv_sec && a.st_mtim.tv_nsec==b.st_mtim.tv_nsec &&
               a.st_ctim.tv_sec==b.st_ctim.tv_sec && a.st_ctim.tv_nsec==b.st_ctim.tv_nsec;
    }
    static bool parse(const char* text,std::size_t size,Mode& mode) noexcept {
        if (size && text[size-1]=='\n') --size;
        if (size==3 && std::memcmp(text,"app",3)==0) mode=Mode::app;
        else if (size==6 && std::memcmp(text,"manual",6)==0) mode=Mode::manual;
        else if (size==7 && std::memcmp(text,"shutter",7)==0) mode=Mode::shutter;
        else if (size==3 && std::memcmp(text,"iso",3)==0) mode=Mode::iso;
        else return false;
        return true;
    }
    bool load_file() noexcept {
        cached_=Mode::app; signature_valid_=false;
        const int file=::openat(directory_fd_,leaf(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
        if (file<0) return false;
        struct stat before{},after{},entry{};
        char text[9]{};
        bool valid=::fstat(file,&before)==0 && acceptable(before);
        ssize_t count=-1;
        if (valid) {
            count=::read(file,text,sizeof(text));
            if (count<0 && errno==EINTR) count=::read(file,text,sizeof(text));
            valid=count==before.st_size && ::fstat(file,&after)==0 &&
                  ::fstatat(directory_fd_,leaf(),&entry,AT_SYMLINK_NOFOLLOW)==0 &&
                  acceptable(after) && acceptable(entry) &&
                  same_snapshot(before,after) && same_snapshot(after,entry);
        }
        (void)::close(file);
        Mode parsed=Mode::app;
        if (!valid || count<=0 || !parse(text,static_cast<std::size_t>(count),parsed)) return false;
        cached_=parsed; file_stat_=after; signature_valid_=true;
        return true;
    }
};

}} // namespace x17::exposure
