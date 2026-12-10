#include "frame_queue.h"
#include <sched.h>
#include <stddef.h>

static void lock_queue(X17FrameQueue *queue) {
    while (atomic_flag_test_and_set_explicit(&queue->guard, memory_order_acquire)) sched_yield();
}

static void unlock_queue(X17FrameQueue *queue) {
    atomic_flag_clear_explicit(&queue->guard, memory_order_release);
}

int x17_queue_push(X17FrameQueue *queue, int stream, void *image, int64_t timestamp) {
    if (stream < 0 || stream > 1 || !image || timestamp <= 0) return -1;
    int result = -2;
    lock_queue(queue);
    if (queue->running) {
        result = -1;
        for (int slot = 0; slot < X17_QUEUE_CAPACITY; ++slot) {
            if (queue->pending[stream][slot].image) continue;
            queue->pending[stream][slot] = (X17QueuedFrame) {image, timestamp};
            result = 0;
            break;
        }
    }
    unlock_queue(queue);
    return result;
}

int x17_queue_pair(X17FrameQueue *queue, void **first, void **second, int64_t *timestamp) {
    int found = 0;
    lock_queue(queue);
    int64_t earliest = INT64_MAX;
    for (int stream = 0; stream < 2; ++stream)
        for (int slot = 0; slot < X17_QUEUE_CAPACITY; ++slot)
            if (queue->pending[stream][slot].image && queue->pending[stream][slot].timestamp < earliest)
                earliest = queue->pending[stream][slot].timestamp;
    for (int left = 0; left < X17_QUEUE_CAPACITY && !found; ++left) {
        X17QueuedFrame *dcg = &queue->pending[0][left];
        if (!dcg->image || dcg->timestamp != earliest) continue;
        for (int right = 0; right < X17_QUEUE_CAPACITY; ++right) {
            X17QueuedFrame *lofic = &queue->pending[1][right];
            if (!lofic->image || dcg->timestamp != lofic->timestamp) continue;
            *first = dcg->image;
            *second = lofic->image;
            *timestamp = dcg->timestamp;
            dcg->image = NULL;
            lofic->image = NULL;
            found = 1;
            break;
        }
    }
    unlock_queue(queue);
    return found;
}

void x17_queue_stop(X17FrameQueue *queue) {
    lock_queue(queue);
    queue->running = 0;
    unlock_queue(queue);
}

int x17_queue_drain(X17FrameQueue *queue, void **image) {
    int found = 0;
    lock_queue(queue);
    for (int stream = 0; stream < 2 && !found; ++stream) {
        for (int slot = 0; slot < X17_QUEUE_CAPACITY; ++slot) {
            if (!queue->pending[stream][slot].image) continue;
            *image = queue->pending[stream][slot].image;
            queue->pending[stream][slot].image = NULL;
            found = 1;
            break;
        }
    }
    unlock_queue(queue);
    return found;
}
