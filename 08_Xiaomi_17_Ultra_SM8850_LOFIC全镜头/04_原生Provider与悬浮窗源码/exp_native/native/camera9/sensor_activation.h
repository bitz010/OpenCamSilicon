#pragma once
#include "../sensor/lease.h"
#include <cerrno>
#include <string>
#include <sys/stat.h>

namespace x17 {
enum class SensorControlPolicy { Required, ExplicitlyOff, MarkerError };

inline SensorControlPolicy sensor_control_policy(const std::string& root, int& error) {
    struct stat marker{};
    error=0;
    if (!lstat((root+"/sensor-control.off").c_str(),&marker)) {
        if (S_ISREG(marker.st_mode)) return SensorControlPolicy::ExplicitlyOff;
        error=EINVAL;
    } else if (errno==ENOENT) {
        return SensorControlPolicy::Required;
    } else {
        error=errno;
    }
    return SensorControlPolicy::MarkerError;
}

struct SensorActivation {
    bool required;
    sensor::Status status;
    bool held;

    int error() const noexcept { return required && !held ? -ENODEV : 0; }
    const char* reason() const noexcept {
        return required ? sensor::StatusName(status) : "ExplicitlyOff";
    }
};

inline SensorActivation ensure_sensor_lease(bool required, sensor::SensorLease& lease,
                                           const sensor::Loader& loader) noexcept {
    if (!required) return {false,sensor::Status::Ok,false};
    auto status=lease.Acquire(&loader);
    if (status!=sensor::Status::Ok && status!=sensor::Status::AlreadyAcquired)
        return {true,status,false};
    const bool held=lease.active() && sensor::SensorLease::actual_lease_held();
    return {true,held ? status : sensor::Status::OwnershipLost,held};
}
}
