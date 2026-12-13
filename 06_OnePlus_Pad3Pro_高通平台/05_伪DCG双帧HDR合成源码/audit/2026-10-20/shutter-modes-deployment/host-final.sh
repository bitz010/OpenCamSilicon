#!/bin/bash
set -euo pipefail
cd <PROJECT_ROOT>
build_dir=$(mktemp -d /tmp/dcg-mode-queue-final.XXXXXX)
javac -d "$build_dir" dcg_v3/overlay/PendingControls.java dcg_v3/tests/PendingControlsTest.java
java -cp "$build_dir" com.dcg.control.PendingControlsTest
python3 dcg_v3/tests/probe_tools_test.py
