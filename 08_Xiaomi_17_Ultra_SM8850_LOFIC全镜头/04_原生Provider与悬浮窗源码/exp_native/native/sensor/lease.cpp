#include "lease.h"

#include <cstring>
#include <dlfcn.h>
#include <limits>
#include <pthread.h>
#include <unistd.h>

namespace x17 { namespace sensor {
namespace {
constexpr char kName[] = "com.qti.sensor.nezha_semco_ovx10500u_wide_i.so";
constexpr std::uintptr_t kControl = 0xc040, kGains = 0xc048, kExport = 0x73f0;
constexpr std::size_t kPhnum = 12;
// All three staged v84 sensor variants share this exact program header table.
constexpr Elf64_Phdr kExpected[kPhnum] = {
  {6,4,0x40,0x40,0x40,0x2a0,0x2a0,8},
  {1,4,0,0,0,0x1c78,0x1c78,0x4000},
  {1,5,0x4000,0x4000,0x4000,0x3d00,0x3d00,0x4000},
  {1,6,0x8000,0x8000,0x8000,0x590,0x1000,0x4000},
  {1,6,0xc000,0xc000,0xc000,0,0x50,0x4000},
  {2,6,0x8200,0x8200,0x8200,0x330,0x330,8},
  {0x6474e552,4,0x8000,0x8000,0x8000,0x590,0x1000,1},
  {0x6474e550,4,0x1888,0x1888,0x1888,0x9c,0x9c,4},
  {0x6474e551,6,0,0,0,0,0,0},
  {0x6474e553,4,0x318,0x318,0x318,0x20,0x20,8},
  {4,4,0x2e0,0x2e0,0x2e0,0x38,0x38,4},
  {4,4,0x318,0x318,0x318,0x20,0x20,8}
};
static_assert(sizeof(Elf64_Ehdr)==64 && sizeof(Elf64_Phdr)==56, "ELF64 ABI");
static_assert(sizeof(std::uintptr_t)==8, "64-bit process required");
static_assert(__atomic_always_lock_free(sizeof(std::uint32_t), nullptr), "lock-free control");

static_assert(__atomic_always_lock_free(sizeof(std::uint64_t), nullptr), "lock-free gain pair");

// Small standalone SHA-256: hashes ONLY the already pinned module's exact R/RX
// extents. No file/mapping scans and no external crypto/link dependencies.
std::uint32_t Ror(std::uint32_t x, unsigned n) noexcept { return (x>>n)|(x<<(32-n)); }
bool DigestIs(const unsigned char* data, std::size_t length, const char* hex) noexcept {
  constexpr std::uint32_t k[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
  std::uint32_t h[8] = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
  const std::size_t blocks = (length+9+63)/64;
  for (std::size_t block=0; block<blocks; ++block) {
    unsigned char b[64] = {};
    for (std::size_t i=0; i<64; ++i) {
      const std::size_t at=block*64+i;
      if (at<length) b[i]=data[at];
      else if (at==length) b[i]=0x80;
      if (at>=blocks*64-8) b[i]=static_cast<unsigned char>((static_cast<std::uint64_t>(length)*8) >> ((blocks*64-1-at)*8));
    }
    std::uint32_t w[64];
    for (unsigned i=0;i<16;++i) w[i]=(std::uint32_t(b[i*4])<<24)|(std::uint32_t(b[i*4+1])<<16)|(std::uint32_t(b[i*4+2])<<8)|b[i*4+3];
    for (unsigned i=16;i<64;++i) {
      const auto x=w[i-15], y=w[i-2];
      w[i]=w[i-16]+(Ror(x,7)^Ror(x,18)^(x>>3))+w[i-7]+(Ror(y,17)^Ror(y,19)^(y>>10));
    }
    auto a=h[0],c1=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],z=h[7];
    for (unsigned i=0;i<64;++i) {
      const auto t1=z+(Ror(e,6)^Ror(e,11)^Ror(e,25))+((e&f)^(~e&g))+k[i]+w[i];
      const auto t2=(Ror(a,2)^Ror(a,13)^Ror(a,22))+((a&c1)^(a&c)^(c1&c));
      z=g; g=f; f=e; e=d+t1; d=c; c=c1; c1=a; a=t1+t2;
    }
    h[0]+=a;h[1]+=c1;h[2]+=c;h[3]+=d;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=z;
  }
  constexpr char digits[]="0123456789abcdef";
  for (unsigned i=0;i<32;++i) {
    const auto b=static_cast<unsigned char>(h[i/4]>>((3-i%4)*8));
    if (digits[b>>4]!=hex[i*2] || digits[b&15]!=hex[i*2+1]) return false;
  }
  return true;
}
bool Add(std::uintptr_t a, std::uint64_t b, std::uintptr_t* out) noexcept {
  if (b>std::numeric_limits<std::uintptr_t>::max()-a) return false;
  *out=a+static_cast<std::uintptr_t>(b); return true;
}
bool SameLoader(const Loader& a,const Loader& b) noexcept {
  return a.iterate==b.iterate && a.pin==b.pin && a.symbol==b.symbol && a.unpin==b.unpin && a.context==b.context;
}
int Iterate(Loader::Visitor f,void* arg,void*) noexcept {return dl_iterate_phdr(f,arg);}
void* Pin(const char* path,void*) noexcept {return dlopen(path,RTLD_NOW|RTLD_LOCAL|RTLD_NOLOAD);}
void* Symbol(void* h,const char* name,void*) noexcept {return dlsym(h,name);}
int Unpin(void* h,void*) noexcept {return dlclose(h);}
const Loader kDefault{Iterate,Pin,Symbol,Unpin,nullptr};
struct Candidate {
  Loader loader{};
  void* handle=nullptr;
  std::uintptr_t bias=0;
  std::uint32_t* control=nullptr;
  std::uint64_t* gains=nullptr;
  std::size_t matches=0;
  Status status=Status::NotLoaded;
};

Status Validate(const dl_phdr_info& info,Candidate& candidate) noexcept {
  const auto base=static_cast<std::uintptr_t>(info.dlpi_addr);
  std::uintptr_t table, control_at, gains_at, control_end;
  if (!base || !Add(base,0x40,&table) ||
      !Add(base,kControl,&control_at) || !Add(base,kGains,&gains_at) || !Add(gains_at,8,&control_end)) return Status::AddressOverflow;
  if (info.dlpi_phnum!=kPhnum || reinterpret_cast<std::uintptr_t>(info.dlpi_phdr)!=table)
    return Status::LayoutMismatch;
  const long page=sysconf(_SC_PAGESIZE);
  if ((page!=4096 && page!=16384) || base%static_cast<unsigned long>(page) || control_at%alignof(std::uint32_t) || gains_at%alignof(std::uint64_t))
    return Status::PermissionMismatch;
  // dl_iterate_phdr supplies the loader's readable PHDR table. Verify ALL
  // extents/overflow and effective (page-rounded) RELRO before any control read.
  bool writable=false;
  for (std::size_t i=0;i<kPhnum;++i) {
    const auto& p=info.dlpi_phdr[i];
    std::uintptr_t begin, limit;
    if (!Add(base,p.p_vaddr,&begin) || !Add(begin,p.p_memsz,&limit)) return Status::AddressOverflow;
    if (p.p_type==PT_LOAD) {
      if (p.p_filesz>p.p_memsz) return Status::LayoutMismatch;
      if (control_at>=begin && control_end<=limit) {
        if ((p.p_flags&(PF_R|PF_W|PF_X))!=(PF_R|PF_W)) return Status::PermissionMismatch;
        writable=true;
      }
    }
    if (p.p_type==PT_GNU_RELRO) {
      std::uintptr_t rounded;
      if (!Add(limit,static_cast<unsigned long>(page)-1,&rounded)) return Status::AddressOverflow;
      const auto mask=~(static_cast<std::uintptr_t>(page)-1);
      if (control_at<(rounded&mask) && control_end>(begin&mask)) return Status::PermissionMismatch;
    }
  }
  if (!writable) return Status::PermissionMismatch;
  if (std::memcmp(info.dlpi_phdr,kExpected,sizeof(kExpected))!=0) return Status::LayoutMismatch;
  constexpr const char* rx_digests[] = {
    "8d746c62e39f6965cd8fe40cc1e9b7bcf86fed87b91c3ad4ea7e2f2b0357464a", // stock ADRC
    "c5f48c6a02505840c46f4486d4bbec8f0bcd5a1b32015fd743c7c546b85bcfbf", // 2-mode
    "f531945ca4b8c09d39e551c6f3e88c08eda1d60bdf56c8ab32f2d4f1249fb50d", // 6-mode ISZ
  };
  const auto* bytes=reinterpret_cast<const unsigned char*>(base);
  if (!DigestIs(bytes,0x1c78,"5492e1ec73438513029cd1458f1031d84f1e1c0f85189c08072f32ced772043c"))
    return Status::IdentityMismatch;
  bool known_rx=false;
  for (const auto* digest:rx_digests)
    if (DigestIs(bytes+0x4000,0x3d00,digest)) { known_rx=true; break; }
  if (!known_rx) return Status::IdentityMismatch;
  candidate.control=reinterpret_cast<std::uint32_t*>(control_at);
  candidate.gains=reinterpret_cast<std::uint64_t*>(gains_at);
  return Status::Ok;
}
int Visit(dl_phdr_info* info,std::size_t size,void* opaque) {
  auto& c=*static_cast<Candidate*>(opaque);
  if (!info || size<offsetof(dl_phdr_info,dlpi_phnum)+sizeof(info->dlpi_phnum) || !info->dlpi_name) return 0;
  const char* path=info->dlpi_name;
  const char* slash=std::strrchr(path,'/');
  if (std::strcmp(slash?slash+1:path,kName)!=0) return 0;
  if (++c.matches>1) {c.status=Status::AmbiguousModule; return 0;}
  // Pin while still in the loader enumeration callback; no constructor loads.
  c.handle=c.loader.pin(path,c.loader.context);
  if (!c.handle) {c.status=Status::PinFailed;return 0;}
  c.bias=static_cast<std::uintptr_t>(info->dlpi_addr);
  std::uintptr_t entry;
  if (!Add(c.bias,kExport,&entry)) {c.status=Status::AddressOverflow;return 0;}
  if (reinterpret_cast<std::uintptr_t>(c.loader.symbol(c.handle,"GetSensorLibraryAPIs",c.loader.context))!=entry) {
    c.status=Status::SymbolMismatch;return 0;
  }
  c.status=Validate(*info,c);
  return 0;  // always enumerate through end to detect duplicate module identities
}

pthread_mutex_t gMutex=PTHREAD_MUTEX_INITIALIZER;
struct State {
  std::size_t refs=0;
  std::uintptr_t bias=0;
  std::uint32_t* control=nullptr;
  std::uint64_t* gains=nullptr;
  void* handle=nullptr;
  Loader loader{};
};
State gState;
struct Lock {
  Lock() noexcept {pthread_mutex_lock(&gMutex);}
  ~Lock() noexcept {pthread_mutex_unlock(&gMutex);}
};
Status Drop(const Candidate& c,Status status) noexcept {
  if (c.handle && c.loader.unpin(c.handle,c.loader.context)!=0) return Status::UnpinFailed;
  return status;
}
}  // namespace

SensorLease::~SensorLease() noexcept { (void)Release(); }
bool SensorLease::active() const noexcept {Lock lock;return active_;}
bool SensorLease::prior_unavailable() const noexcept {Lock lock;return prior_unavailable_;}
bool SensorLease::process_lease_held() noexcept {
  Lock lock;
  return gState.refs && __atomic_load_n(gState.control,__ATOMIC_ACQUIRE)==1;
}
Status SensorLease::UpdateRequestedGains(std::uint32_t dcg_q8,std::uint32_t lofic_q8) noexcept {
  const auto next=encode_gain_request({dcg_q8,lofic_q8});
  Lock lock;
  if (!gState.refs) return Status::PriorUnavailable;
  if (__atomic_load_n(gState.control,__ATOMIC_ACQUIRE)!=1) return Status::OwnershipLost;
  __atomic_store_n(gState.gains,next,__ATOMIC_RELEASE);
  return Status::Ok;
}
bool SensorLease::RequestedGains(GainRequest& output) noexcept {
  Lock lock;
  return gState.refs && __atomic_load_n(gState.control,__ATOMIC_ACQUIRE)==1 &&
         decode_gain_request(__atomic_load_n(gState.gains,__ATOMIC_ACQUIRE),output);
}
Status SensorLease::Acquire(const Loader* requested) noexcept {
  {Lock lock;if(active_) return Status::AlreadyAcquired;}
  const Loader loader=requested?*requested:kDefault;
  if (!loader.iterate || !loader.pin || !loader.symbol || !loader.unpin) return Status::InvalidLoader;
  // No manager mutex across loader calls: prevents manager/linker lock inversion
  // and permits concurrent discovery while a retained handle prevents unload.
  Candidate c;c.loader=loader;
  if (loader.iterate(Visit,&c,loader.context)!=0) c.status=Status::EnumerationFailed;
  if (c.status!=Status::Ok) {
    if (c.status==Status::PriorUnavailable) {Lock lock;prior_unavailable_=true;}
    return Drop(c,c.status);
  }
  Status result=Status::Ok;
  {
    Lock lock;
    if (active_) result=Status::AlreadyAcquired;
    else if (gState.refs && (gState.bias!=c.bias || !SameLoader(gState.loader,loader))) result=Status::DifferentModule;
    else if (gState.refs==kMaxConcurrentLeases) result=Status::TooManyLeases;
    else if (gState.refs) {
      if (__atomic_load_n(gState.control,__ATOMIC_ACQUIRE)!=1) result=Status::OwnershipLost;
      else {++gState.refs;active_=true;}
    } else {
      auto before=__atomic_load_n(c.control,__ATOMIC_ACQUIRE);
      if (before>1) result=Status::InvalidControl;
      else if (before!=0) result=Status::OwnershipLost;
      else {
        // The pinned Mode 5 reader acquire-loads control, compares it with 1,
        // then acquire-loads the packed pair. Publish the pair before control.
        __atomic_store_n(c.gains,kDefaultGainPair,__ATOMIC_RELEASE);
        __atomic_thread_fence(__ATOMIC_RELEASE);
        if (!__atomic_compare_exchange_n(c.control,&before,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) {
          result=Status::OwnershipLost;
        } else {
          gState.refs=1;gState.bias=c.bias;gState.control=c.control;
          gState.gains=c.gains;gState.handle=c.handle;gState.loader=loader;
          active_=true;c.handle=nullptr;  // transfer exactly one retained pin
        }
      }
    }
  }
  // For an extra pin, a close error cannot invalidate existing valid ownership.
  // Return error but roll back this lease if the cleanup failed.
  const Status cleaned=Drop(c,result);
  if (cleaned==Status::UnpinFailed && result==Status::Ok) (void)Release();
  return cleaned;
}
Status SensorLease::Release() noexcept {
  Candidate c;Status result=Status::Ok;
  {
    Lock lock;
    if (!active_) return Status::Ok;
    active_=false;
    if (--gState.refs!=0) return Status::Ok;
    std::uint32_t expected=1;
    if (!__atomic_compare_exchange_n(gState.control,&expected,0,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))
      result=Status::OwnershipLost;
    c.handle=gState.handle;c.loader=gState.loader;
    gState=State{};
  }
  return Drop(c,result);
}
const char* StatusName(Status s) noexcept {
  switch(s) {
#define X17_STATUS(n) case Status::n: return #n
    X17_STATUS(Ok);X17_STATUS(AlreadyAcquired);X17_STATUS(PriorUnavailable);X17_STATUS(AmbiguousModule);
    X17_STATUS(InvalidLoader);X17_STATUS(EnumerationFailed);X17_STATUS(PinFailed);X17_STATUS(SymbolMismatch);
    X17_STATUS(LayoutMismatch);X17_STATUS(AddressOverflow);X17_STATUS(IdentityMismatch);X17_STATUS(PermissionMismatch);
    X17_STATUS(InvalidControl);X17_STATUS(OwnershipLost);X17_STATUS(DifferentModule);X17_STATUS(TooManyLeases);X17_STATUS(UnpinFailed);
#undef X17_STATUS
  }
  return "Unknown";
}
}}  // namespace x17::sensor
