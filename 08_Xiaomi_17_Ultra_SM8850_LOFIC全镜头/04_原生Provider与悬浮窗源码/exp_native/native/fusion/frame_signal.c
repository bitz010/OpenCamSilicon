#include "frame_signal.h"
#include <errno.h>
#include <time.h>

int x17_signal_init(X17FrameSignal *signal) {
    pthread_condattr_t attributes;
    int status = pthread_mutex_init(&signal->mutex, NULL);
    if (status) return status;
    status = pthread_condattr_init(&attributes);
    if (status) {
        pthread_mutex_destroy(&signal->mutex);
        return status;
    }
    status = pthread_condattr_setclock(&attributes, CLOCK_MONOTONIC);
    if (!status) status = pthread_cond_init(&signal->condition, &attributes);
    pthread_condattr_destroy(&attributes);
    if (status) pthread_mutex_destroy(&signal->mutex);
    signal->sequence = 0;
    return status;
}

uint64_t x17_signal_sequence(X17FrameSignal *signal) {
    pthread_mutex_lock(&signal->mutex);
    uint64_t sequence = signal->sequence;
    pthread_mutex_unlock(&signal->mutex);
    return sequence;
}

void x17_signal_notify(X17FrameSignal *signal) {
    pthread_mutex_lock(&signal->mutex);
    ++signal->sequence;
    pthread_cond_signal(&signal->condition);
    pthread_mutex_unlock(&signal->mutex);
}

int x17_signal_wait(X17FrameSignal *signal, uint64_t observed, int64_t timeout_ns) {
    if (timeout_ns <= 0) return -1;
    struct timespec deadline;
    if (clock_gettime(CLOCK_MONOTONIC, &deadline)) return -1;
    deadline.tv_sec += timeout_ns / 1000000000LL;
    deadline.tv_nsec += timeout_ns % 1000000000LL;
    if (deadline.tv_nsec >= 1000000000L) {
        ++deadline.tv_sec;
        deadline.tv_nsec -= 1000000000L;
    }
    pthread_mutex_lock(&signal->mutex);
    int status = 0;
    while (signal->sequence == observed && !status)
        status = pthread_cond_timedwait(&signal->condition, &signal->mutex, &deadline);
    int changed = signal->sequence != observed;
    pthread_mutex_unlock(&signal->mutex);
    return changed ? 1 : status == ETIMEDOUT ? 0 : -1;
}

void x17_signal_destroy(X17FrameSignal *signal) {
    pthread_cond_destroy(&signal->condition);
    pthread_mutex_destroy(&signal->mutex);
}
