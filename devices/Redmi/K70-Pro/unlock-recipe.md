# Redmi K70 Pro (manet) Unlock & Overclock Recipe

> Status: `live_verified` (read-only reconnaissance + per-mode timing verified). No sensor overclock, no binary patch, and no KernelSU module deployment has been performed on this unit; the device was left in stock state throughout.

## 1. Read-Only Baseline Capture
- Enumerate Camera2 static metadata with `dumpsys media.camera` drained fully to end of output (never pipe into `head`, which crashes `vendor.camera-provider` via SIGPIPE).
- Record per-lens `android.sensor.info.pixelArraySize`, `physicalSize`, `whiteLevel`, `sensitivityRange`, `exposureTimeRange`, and the full `availableStreamConfigurations` set (RAW16, RAW10, private, YUV420). Also capture per-mode frame rate with a headless `camera2ndk` probe (`cam2_oc_bench` built for arm64 and run as `su 1000`).

## 2. Sensor Identity & Frame Timing (How fll/llp were obtained)
- The four `com.qti.sensormodule.manet_*.bin` payloads identify the stack by file name: OFILM OVX8000 (wide/main), OFILM OV50D40 (tele), OFILM OV13B10 (ultra), Sunny OV16A1Q (front).
- The on-device sensormodule container reports a QTI Chromatix header with version tuple 3.6.0, which the bundled v6 `qti_v6_inspect.py` does not decode, so frame timing was obtained at runtime instead of from the container:
  - Main / tele / ultra / main video modes: read the sensor OV timing registers through the kernel CCI debugfs register nodes (`camera/cci/cci0/<sensor>/range` + `registers_func`): VTS = `0x380E-0x380F` (fll), HTS = `0x380C-0x380D` (llp), output size `0x3808-0x380B`, read while the sensor streams.
  - Front OV16A1Q (no CCI debugfs node): enabled the kernel tracepoint `camera/cam_i2c_write_log_event`, which logs each sensor i2c write with `reg_addr`/`reg_data`; read the actual `0x380E/0x380F` and `0x380C/0x380D` writes during streaming.
- Cross-check: for 30 fps the line clock is about 75 MHz (VTS x HTS x fps), and the exposure register (`0x3500-0x3502`) tracks the requested exposure line count, confirming the VTS is genuine.

## 3. Candidate Raw-Size / Overclock Path (Not Applied)
- The documented Qualcomm property `persist.vendor.camera.maxRAWSizes=55` remains a candidate single-variable probe to expose additional RAW sizes; it has NOT been applied on this unit.
- Any live A/B/A probe must preserve the three-state value (absent, present-empty, set) and restart `vendor.camera-provider` reversibly.

## 4. Reversible Packaging (Deferred)
- No KernelSU overlay or bind-mount module is included. Any future module must clone SELinux contexts, mount staging tmpfs with explicit exec, stop the provider before unmount, and verify stock SHA-256 before any change.
