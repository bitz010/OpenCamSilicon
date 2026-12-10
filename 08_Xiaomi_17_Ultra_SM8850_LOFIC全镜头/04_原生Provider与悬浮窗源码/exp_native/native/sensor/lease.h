// Independent, exact-candidate sensor control lease. No camera hooks live here.
#ifndef X17_SENSOR_LEASE_H
#define X17_SENSOR_LEASE_H
#include <cstddef>
#include <cstdint>
#include <link.h>
#include "gain_request.h"

namespace x17 { namespace sensor {
enum class Status {
  Ok, AlreadyAcquired, PriorUnavailable, NotLoaded = PriorUnavailable,
  AmbiguousModule, InvalidLoader,
  EnumerationFailed, PinFailed, SymbolMismatch, LayoutMismatch,
  AddressOverflow, IdentityMismatch, PermissionMismatch, InvalidControl,
  OwnershipLost, DifferentModule, TooManyLeases, UnpinFailed
};
const char* StatusName(Status) noexcept;

// All callbacks must run in the SAME loader namespace, be thread-safe, and not
// re-enter SensorLease. pin MUST use RTLD_NOLOAD: never construct/load a DSO.
// Returned handle owns one reference until unpin; symbol must be dlsym on it.
// context and callback code must outlive every lease made with this Loader.
// Supplying this trusted adapter is optional; it is not a namespace bypass.
struct Loader {
  using Visitor = int (*)(dl_phdr_info*, std::size_t, void*);
  int (*iterate)(Visitor, void*, void*) noexcept = nullptr;
  void* (*pin)(const char*, void*) noexcept = nullptr;
  void* (*symbol)(void*, const char*, void*) noexcept = nullptr;
  int (*unpin)(void*, void*) noexcept = nullptr;
  void* context = nullptr;
};

class SensorLease final {
 public:
  // Engineering ownership bound, not an image/calibration parameter.
  static constexpr std::size_t kMaxConcurrentLeases = 64;
  SensorLease() noexcept = default;
  ~SensorLease() noexcept;
  SensorLease(const SensorLease&) = delete;
  SensorLease& operator=(const SensorLease&) = delete;
  SensorLease(SensorLease&&) = delete;
  SensorLease& operator=(SensorLease&&) = delete;

  // Try after camera0 opens. A caller that requires sensor control before stream
  // construction must reject that configuration if the sensor is still unavailable.
  // Keep ownership until camera/configuration/capture work is quiescent. Parent
  // must cover every Camera9 close/configure failure path (RAII recommended).
  // Acquire fails closed if invisible to this namespace or not the exact
  // v84 whitelist in lease.cpp.
  Status Acquire(const Loader* loader = nullptr) noexcept;
  // Last owner clears the activation flag with a 1-to-0 CAS. Foreign flag values are
  // left untouched, reported OwnershipLost. Idempotent when inactive.
  Status Release() noexcept;
  bool active() const noexcept;
  // Sticky for this object: a previous discovery saw no matching loaded DSO.
  bool prior_unavailable() const noexcept;
  // Process accounting AND current owned control word; sample for actualLeaseHeld on frame.
  // This is software ownership only, not register readback/physical gain proof.
  static bool process_lease_held() noexcept;
  // Clamps Q8 requests and release-stores the two packed floats while active.
  static Status UpdateRequestedGains(std::uint32_t dcg_q8,std::uint32_t lofic_q8) noexcept;
  static bool RequestedGains(GainRequest& output) noexcept;
  static bool actual_lease_held() noexcept { return process_lease_held(); }
 private:
  bool active_ = false;  // guarded by the process-wide manager mutex
  bool prior_unavailable_ = false;
};
// Link lease.cpp ONCE into the owning process component. Multiple independent
// copies (e.g. one per DSO) do not share accounting and are unsupported.
// Serialize lifecycle calls on each individual object; distinct objects are
// safe to use concurrently. Object destruction requires caller quiescence.
// Other writers must cooperate with first acquisition (gain prewrite, then CAS).
// An external owned-word ABA cannot be detected.
// An in-flight allocator snapshots once; Release is not a frame drain/barrier.
}}  // namespace x17::sensor
#endif
