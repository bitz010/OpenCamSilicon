#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")" && pwd)

for name in timing_test metadata_contract_test async_capture_test async_timing_test async_vendor_error_test session_barrier_test session_adapter_test; do
    echo "[BUILD] $name"
    g++ -std=c++17 -pthread -g -fsanitize=address,undefined -fno-omit-frame-pointer \
        -I"$ROOT/dcg_v3/tests/host" "$ROOT/dcg_v3/tests/$name.cpp" -o "/tmp/dcg_$name"
    echo "[RUN] $name"
    "/tmp/dcg_$name"
done
