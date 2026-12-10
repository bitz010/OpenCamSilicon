#pragma once
#include <cstdint>
namespace x17 {
// A phase-locked 15fps content budget, using rational nanosecond deadlines.
// Every requested output buffer is still returned; other frames reuse pixels.
class PreviewCadence {
    bool valid=false;
    int64_t anchor=0,last=0;
    uint64_t used_tick=0;
    uint64_t tick(int64_t timestamp) const {
        // Unsigned subtraction is exact for an ordered pair of signed values,
        // including a full signed-range jump. Split before multiplying by 15.
        const uint64_t elapsed=uint64_t(timestamp)-uint64_t(anchor);
        return elapsed/1000000000ULL*15ULL+
               ((elapsed%1000000000ULL+1ULL)*15ULL-1ULL)/1000000000ULL;
    }
public:
    bool due(bool requested,int64_t timestamp) const {
        return requested && (!valid || timestamp<last || tick(timestamp)>used_tick);
    }
    void commit(int64_t timestamp) {
        if (!valid || timestamp<last) { anchor=timestamp; used_tick=0; valid=true; }
        else used_tick=tick(timestamp);
        last=timestamp;
    }
    void reset() { valid=false; anchor=last=0; used_tick=0; }
};
}
