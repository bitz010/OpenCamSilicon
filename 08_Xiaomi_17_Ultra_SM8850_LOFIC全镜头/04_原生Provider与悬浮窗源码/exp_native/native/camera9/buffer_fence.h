#pragma once
#include <algorithm>
#include <vector>

namespace x17 {
enum class FencePollResult { signaled, timeout, error, invalid };

// Keep POSIX event constants and FD operations at the call site.
constexpr FencePollResult classify_fence_poll(int result, bool readable, bool error, bool invalid) {
    if (result < 0) return FencePollResult::error;
    if (result == 0) return FencePollResult::timeout;
    if (invalid) return FencePollResult::invalid;
    return readable && !error ? FencePollResult::signaled : FencePollResult::error;
}

// One state per buffer. The caller serializes access and resets the state
// before destroying its buffer, after successful HAL close.
class BufferFenceState {
public:
    enum class Phase { ready, pending, quarantined, poisoned };

    BufferFenceState() = default;
    BufferFenceState(const BufferFenceState&) = delete;
    BufferFenceState& operator=(const BufferFenceState&) = delete;

    Phase phase() const { return phase_; }
    bool reusable() const { return phase_ == Phase::ready; }

    void adopt(int fd) {
        if (!reusable()) { poison(fd); return; }
        if (fd < 0) return;
        fd_ = fd;
        phase_ = Phase::pending;
    }

    void poison(int fd = -1) {
        phase_ = Phase::poisoned;
        if (fd < 0 || fd == fd_) return;
        if (fd_ < 0) { fd_ = fd; return; }
        if (std::find(extra_.begin(), extra_.end(), fd) == extra_.end()) extra_.push_back(fd);
    }

    template<class Wait, class Close>
    bool wait(Wait poll, Close close_fd) {
        if (phase_ != Phase::pending) return reusable();
        const auto result = poll(fd_);
        if (result == FencePollResult::signaled) {
            close_fd(fd_);
            fd_ = -1;
            phase_ = Phase::ready;
            return true;
        }
        // POLLNVAL identifies a number with no open descriptor to retain.
        if (result == FencePollResult::invalid) fd_ = -1;
        phase_ = result == FencePollResult::timeout ? Phase::quarantined : Phase::poisoned;
        return false;
    }

    template<class Close>
    void reset_after_hal_stop(Close close_fd) {
        if (fd_ >= 0) close_fd(fd_);
        for (int fd : extra_) close_fd(fd);
        fd_ = -1;
        extra_.clear();
        phase_ = Phase::ready;
    }

private:
    Phase phase_ = Phase::ready;
    int fd_ = -1;
    std::vector<int> extra_;
};
} // namespace x17
