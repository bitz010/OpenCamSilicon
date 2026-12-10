#pragma once
#include <array>
#include <cstdint>
#include "bounded_queue.h"

namespace x17 {
template<size_t Capacity> class FrameBook {
    struct Slot { uint32_t frame=0; unsigned raw=0; bool busy=false, metadata=false, processing=false; };
    std::array<Slot,Capacity> slots{};
    BoundedQueue<int,Capacity> order;
public:
    int find(uint32_t frame) const {
        for (size_t index=0; index<Capacity; ++index)
            if (slots[index].busy && slots[index].frame==frame) return int(index);
        return -1;
    }
    int reserve(uint32_t frame) {
        if (find(frame)>=0) return -1;
        for (size_t index=0; index<Capacity; ++index) if (!slots[index].busy) {
            if (!order.push_back(int(index))) return -1;
            slots[index]={frame,0,true,false,false}; return int(index);
        }
        return -1;
    }
    bool raw(uint32_t frame, unsigned stream) {
        int index=find(frame);
        if (index<0 || stream>1 || slots[index].processing || (slots[index].raw&(1u<<stream))) return false;
        slots[index].raw|=1u<<stream; return true;
    }
    bool metadata(uint32_t frame) {
        int index=find(frame);
        if (index<0 || slots[index].processing) return false;
        slots[index].metadata=true; return true;
    }
    int start() {
        if (order.empty()) return -1;
        int index=order.front();
        if (slots[index].raw!=3 || !slots[index].metadata) return -1;
        slots[index].processing=true; order.pop_front(); return index;
    }
    bool finish(int index) {
        if (index<0 || size_t(index)>=Capacity || !slots[index].busy || !slots[index].processing) return false;
        slots[index]={}; return true;
    }
    bool cancel(uint32_t frame) {
        int index=find(frame);
        if (index<0 || slots[index].processing) return false;
        if (!order.erase(index)) return false;
        slots[index]={}; return true;
    }
    bool empty() const { for (const auto &slot:slots) if (slot.busy) return false; return true; }
};
}
