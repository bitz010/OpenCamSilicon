#pragma once
#include <stdatomic.h>
#include <stdint.h>

#define X17_QUEUE_CAPACITY 3
#define X17_FRAME_QUEUE_INIT {.guard = ATOMIC_FLAG_INIT, .running = 1}

typedef struct {
    void *image;
    int64_t timestamp;
} X17QueuedFrame;

typedef struct {
    atomic_flag guard;
    int running;
    X17QueuedFrame pending[2][X17_QUEUE_CAPACITY];
} X17FrameQueue;

int x17_queue_push(X17FrameQueue *, int, void *, int64_t);
int x17_queue_pair(X17FrameQueue *, void **, void **, int64_t *);
void x17_queue_stop(X17FrameQueue *);
int x17_queue_drain(X17FrameQueue *, void **);
