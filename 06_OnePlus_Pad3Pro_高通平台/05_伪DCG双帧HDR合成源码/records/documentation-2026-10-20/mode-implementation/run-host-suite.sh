#!/bin/bash
set -euo pipefail
cd <PROJECT_ROOT>
for name in core_test fence_wait_test timing_test metadata_contract_test control_runtime_test input_limits_test handle_lease_test async_capture_test async_timing_test async_vendor_error_test async_scratch_test async_retention_test async_credits_test async_input_limit_test session_barrier_test session_adapter_test; do
 echo "TEST $name"
 g++ -std=c++17 -pthread -g -fsanitize=address,undefined -fno-omit-frame-pointer -Idcg_v3/tests/host "dcg_v3/tests/$name.cpp" -o "/tmp/dcg_modes_$name"
 "/tmp/dcg_modes_$name"
done
python3 dcg_v3/tests/control_test.py
