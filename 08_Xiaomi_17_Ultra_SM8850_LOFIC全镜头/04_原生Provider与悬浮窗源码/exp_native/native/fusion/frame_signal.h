#pragma once
#include <pthread.h>
#include <stdint.h>

typedef struct {
    pthread_mutex_t mutex;
    pthread_cond_t condition;
    uint64_t sequence;
} X17FrameSignal;

int x17_signal_init(X17FrameSignal *);
uint64_t x17_signal_sequence(X17FrameSignal *);
void x17_signal_notify(X17FrameSignal *);
int x17_signal_wait(X17FrameSignal *, uint64_t, int64_t);
void x17_signal_destroy(X17FrameSignal *);
