#pragma once
#include "../sensor/gain_request.h"
#include <cerrno>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

namespace x17 { namespace gain {
// Single request-thread cache. Only due polls touch the filesystem; no heap,
// sleeps, background work or per-frame file reads. Requests are not readback.
class RequestSource final {
public:
    static constexpr const char* kDefaultPath="/data/vendor/camera/x17-camera9/sensor-gains";
    static constexpr std::uint64_t kPollNs=250000000; // Engineering polling budget from the integration contract.
    explicit RequestSource(const char* path=kDefaultPath,uid_t expected_uid=0) noexcept
        : expected_uid_(expected_uid),path_valid_(copy_path(path)) {}
    RequestSource(const RequestSource&)=delete;
    RequestSource& operator=(const RequestSource&)=delete;
    sensor::GainRequest cached() const noexcept { return cached_; }
    const char* state() const noexcept { return state_; }
    int last_errno() const noexcept { return error_; }
    sensor::GainRequest current() noexcept {
        std::uint64_t now=0;
        if(!path_valid_ || !monotonic_ns(now))return cached_;
        // A faulty/regressing clock never earns extra file IO.
        if(attempted_ && (now<checked_at_ || now-checked_at_<kPollNs))return cached_;
        attempted_=true;checked_at_=now;
        if (load_control_request()) return cached_;
        (void)load_file();return cached_;
    }
    static bool parse_control_request(const char* text,std::size_t size,sensor::GainRequest& output) noexcept {
        if(!text || size<7 || size>=64) return false;
        char buf[64]{};
        std::memcpy(buf,text,size);
        buf[size]='\0';
        char* p=buf;
        char* end=nullptr;
        const unsigned long ver=std::strtoul(p,&end,10);
        if(ver!=1 || !end || *end!=' ') return false;
        p=end+1;
        (void)std::strtoull(p,&end,10); // sequence
        if(!end || *end!=' ') return false;
        p=end+1;
        const double dcg=std::strtod(p,&end);
        if(!end || *end!=' ' || !std::isfinite(dcg) || dcg<1.0 || dcg>16.0) return false;
        p=end+1;
        const double lofic=std::strtod(p,&end);
        if(!end || !std::isfinite(lofic) || lofic<1.0 || lofic>4.0) return false;
        while(*end==' '||*end=='\t'||*end=='\r'||*end=='\n') ++end;
        if(*end!='\0') return false;
        const auto dcg_q8=static_cast<std::uint32_t>(std::llround(dcg*256.0));
        const auto lofic_q8=static_cast<std::uint32_t>(std::llround(lofic*256.0));
        if(dcg_q8<256 || dcg_q8>4096 || lofic_q8<256 || lofic_q8>1024) return false;
        output.dcg_q8=dcg_q8;
        output.lofic_q8=lofic_q8;
        return true;
    }
    static bool parse(const char* text,std::size_t size,sensor::GainRequest& output) noexcept {
        if(!text || size<8 || size>10 || text[size-1]!='\n')return false;
        std::size_t offset=0;
        auto integer=[&](std::uint32_t& value) noexcept {
            const auto begin=offset;value=0;
            if(text[offset]<'1'||text[offset]>'9')return false;
            while(offset<size && text[offset]>='0'&&text[offset]<='9'){
                if(offset-begin>=4)return false;
                value=value*10+static_cast<unsigned>(text[offset++]-'0');
            }
            return offset-begin>=3 && value>=256 && value<=4096;
        };
        sensor::GainRequest parsed{};
        if(!integer(parsed.dcg_q8) || offset>=size || text[offset++]!=' ' ||
           offset>=size || !integer(parsed.lofic_q8) || offset!=size-1)return false;
        output=parsed;return true;
    }
private:
    static constexpr std::size_t kPathCapacity=4096,kNameCapacity=256;
    char path_[kPathCapacity]{};
    std::size_t leaf_offset_=0;
    uid_t expected_uid_=0;
    bool path_valid_=false,attempted_=false;
    std::uint64_t checked_at_=0;
    sensor::GainRequest cached_{};
    const char* state_="unknown";
    int error_=0;

    bool copy_path(const char* path) noexcept {
        if(!path || path[0]!='/')return false;
        std::size_t size=0;
        while(size<kPathCapacity && path[size])++size;
        if(size<2 || size==kPathCapacity || path[size-1]=='/')return false;
        for(std::size_t begin=1;begin<size;){
            std::size_t end=begin;while(end<size&&path[end]!='/')++end;
            const auto n=end-begin;
            if(!n || n>=kNameCapacity || (n==1&&path[begin]=='.') ||
               (n==2&&path[begin]=='.'&&path[begin+1]=='.'))return false;
            leaf_offset_=begin;begin=end+1;
        }
        std::memcpy(path_,path,size+1);return true;
    }
    static bool monotonic_ns(std::uint64_t& result) noexcept {
        timespec t{};
        if(::clock_gettime(CLOCK_MONOTONIC,&t)!=0 || t.tv_sec<0 || t.tv_nsec<0 || t.tv_nsec>=1000000000)return false;
        const auto seconds=static_cast<std::uint64_t>(t.tv_sec),ns=static_cast<std::uint64_t>(t.tv_nsec);
        if(seconds>(UINT64_MAX-ns)/1000000000)return false;
        result=seconds*1000000000+ns;return true;
    }
    int open_parent() const noexcept {
        constexpr int flags=O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK;
        int directory=::open("/",flags);
        if(directory<0)return -1;
        for(std::size_t begin=1;begin<leaf_offset_;){
            std::size_t end=begin;while(path_[end]!='/')++end;
            char component[kNameCapacity]{};std::memcpy(component,path_+begin,end-begin);
            const int next=::openat(directory,component,flags);(void)::close(directory);
            if(next<0)return -1;
            directory=next;begin=end+1;
        }
        // Shared ancestors (e.g. /data/vendor/camera) are traversed NOFOLLOW.
        // The request's immediate parent must be a trusted root-owned directory.
        struct stat s{};
        if(::fstat(directory,&s)!=0 || !S_ISDIR(s.st_mode) || s.st_uid!=expected_uid_ || (s.st_mode&0022)){
            (void)::close(directory);errno=EACCES;return -1;
        }
        return directory;
    }
    bool acceptable(const struct stat& s) const noexcept {
        return S_ISREG(s.st_mode) && s.st_uid==expected_uid_ && s.st_nlink==1 &&
               (s.st_mode&07777)==0644 && s.st_size>=8 && s.st_size<=10;
    }
    static bool same_snapshot(const struct stat& a,const struct stat& b) noexcept {
        return a.st_dev==b.st_dev && a.st_ino==b.st_ino && a.st_mode==b.st_mode &&
               a.st_uid==b.st_uid && a.st_gid==b.st_gid && a.st_nlink==b.st_nlink && a.st_size==b.st_size &&
               a.st_mtim.tv_sec==b.st_mtim.tv_sec && a.st_mtim.tv_nsec==b.st_mtim.tv_nsec &&
               a.st_ctim.tv_sec==b.st_ctim.tv_sec && a.st_ctim.tv_nsec==b.st_ctim.tv_nsec;
    }
    bool load_control_request() noexcept {
        constexpr const char* kControlReq="/data/vendor/camera/x17-camera9/control/request";
        const int fd=::open(kControlReq,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
        if(fd<0) return false;
        struct stat st{};
        char text[64]{};
        ssize_t n=-1;
        const bool ok_stat=::fstat(fd,&st)==0 && S_ISREG(st.st_mode) &&
            (st.st_uid==0 || st.st_uid==1047) && st.st_size>=7 && st.st_size<64;
        if(ok_stat) n=::read(fd,text,sizeof(text)-1);
        (void)::close(fd);
        if(!ok_stat || n<=0) return false;
        sensor::GainRequest parsed{};
        if(!parse_control_request(text,static_cast<std::size_t>(n),parsed)) return false;
        cached_=parsed;
        state_="control-request";
        error_=0;
        return true;
    }
    bool load_file() noexcept {
        const int directory=open_parent();if(directory<0){error_=errno;state_="unreadable";return false;}
        const char* leaf=path_+leaf_offset_;
        const int file=::openat(directory,leaf,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
        if(file<0){error_=errno;state_=error_==ENOENT?"missing":"unreadable";(void)::close(directory);return false;}
        struct stat before{},after{},entry{};
        char text[11]{};ssize_t count=-1;
        bool valid=::fstat(file,&before)==0 && acceptable(before);
        if(valid){
            count=::read(file,text,sizeof(text));
            if(count<0&&errno==EINTR)count=::read(file,text,sizeof(text));
            valid=count==before.st_size && ::fstat(file,&after)==0 &&
                  ::fstatat(directory,leaf,&entry,AT_SYMLINK_NOFOLLOW)==0 &&
                  acceptable(after) && acceptable(entry) && same_snapshot(before,after) && same_snapshot(after,entry);
        }
        (void)::close(file);(void)::close(directory);
        sensor::GainRequest parsed{};
        if(!valid || count<=0 || !parse(text,static_cast<std::size_t>(count),parsed)){state_="invalid";error_=EINVAL;return false;}
        cached_=parsed;state_="loaded";error_=0;return true;
    }
};
}} // namespace x17::gain
