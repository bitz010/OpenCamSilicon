#pragma once
#include <android/binder_status.h>

class CameraStatus {
    AStatus *value = nullptr;
public:
    CameraStatus() = default;
    CameraStatus(const CameraStatus &) = delete;
    CameraStatus &operator=(const CameraStatus &) = delete;
    CameraStatus(CameraStatus &&other) noexcept : value(other.value) { other.value = nullptr; }
    CameraStatus &operator=(CameraStatus &&other) noexcept {
        if (this != &other) {
            if (value) AStatus_delete(value);
            value = other.value;
            other.value = nullptr;
        }
        return *this;
    }
    ~CameraStatus() { if (value) AStatus_delete(value); }
    bool isOk() const { return value && AStatus_isOk(value); }
    static CameraStatus okay() { CameraStatus status; status.value=AStatus_newOk(); return status; }
    static CameraStatus error(int code, const char *message) {
        CameraStatus status;
        status.value = AStatus_fromServiceSpecificErrorWithMessage(code, message);
        return status;
    }
};
static_assert(sizeof(CameraStatus) == sizeof(void *));
