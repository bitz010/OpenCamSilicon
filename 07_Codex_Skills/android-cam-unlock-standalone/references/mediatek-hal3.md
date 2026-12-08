# MediaTek (MTK HAL3) Reverse-Engineering & Patching Playbook

## 1. Fundamental Architectural Differences vs Qualcomm

| Area | MediaTek (MTK HAL3) | Impact on Unlock Strategy |
|---|---|---|
| `persist.vendor.camera.maxRAWSizes` | **DOES NOT EXIST** (0 hits across MTK HAL `.so` libraries) | Do NOT expect a property toggle to expose new RAW sizes on MTK. Must patch static metadata tables directly! |
| Camera2 Static Metadata | Compiled into `libmtkcam_metastore.so` (`0xd000a` / `0xd000b` stream configuration arrays & tag tables) | Unlocking full-pixel RAW16, multi-aspect RAW, ISZ, or high-FPS stream sizes requires binary patching `libmtkcam_metastore.so` (and verifying alignment/count fields). |
| Sensor Mode Tables & Registers | Compiled inside kernel `imgsensor` driver (built-in or `.ko`) + user-space `libcam.halsensor` | Live sensor mode overclocking / register overrides use kernel LKM (patching in-memory `imgsensor_info` / mode structs) or patched kernel `.ko` / driver rebuild. |
| Feature Policy & Scenario Routing | `libmtkcam_hal_core_featurepolicy.so`, `libmtkcam_hal_core_device.so`, `libmtkcam_featureutils.so` | Gates which Camera2 stream combinations route to `capture`, `video`, `high_speed`, `custom1..N`, or `full-size remosaic`. |
| Exposure & Analog/ISP Gain | `AeMgr` (`libmtkcam_aaa` / `libcam.hal3a`) + kernel `set_gain()` / `set_shutter()` | Raising sensor analog gain ceiling requires aligning BOTH kernel `min_gain`/`max_gain` + `gain2reg()` AND userspace `AeMgr` / static `SENSOR_INFO_SENSITIVITY_RANGE`. |

## 2. Step-by-Step MTK HAL3 Unlock Flow

1. **Inventory Active MTK HAL Binaries**:
   - Check `/vendor/lib64/` and `/odm/lib64/` for `libmtkcam_metastore.so`, `libcam.halsensor.so`, `libmtkcam_hal_core_featurepolicy.so`, `libmtkcam_pipeline*`, and active `camerahalserver` process (`pidof camerahalserver` / `android.hardware.camera.provider*`).
   - Check kernel sensor modules: `/proc/modules`, `/sys/bus/platform/drivers/imgsensor*`, `/proc/driver/camera*`, `dmesg | grep -i imgsensor`.
2. **Unlock Camera2 Stream Configs (`libmtkcam_metastore.so`)**:
   - Locate `ANDROID_SCALER_AVAILABLE_STREAM_CONFIGURATIONS` (`0xd000a`) and `ANDROID_SCALER_AVAILABLE_MIN_FRAME_DURATIONS` (`0xd000b`) + `ANDROID_SCALER_AVAILABLE_STALL_DURATIONS` (`0xd000c`).
   - Ensure every added `(format, width, height, OUTPUT)` entry has matching min-frame-duration (in nanoseconds, e.g. `16666666` for 60fps, `33333333` for 30fps) and stall-duration (`0` for non-stall streaming RAW/YUV).
   - Keep `CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES` consistent with added durations.
3. **Kernel Sensor Mode & Timing Unlock**:
   - Decode each scenario's `pclk` (`VT_clk`), `linelength` (`LLP`), `framelength` (`FLL`), `max_framerate`, `mipi_pixel_rate` (`OP_clk`), `mipi_data_lp2hs_settle_dc`, and sensor `setting` I2C arrays.
   - Verify whether the sensor uses **C-PHY (trio)** or **D-PHY (lane)** on MTK SENINF, and check `mipi_pixel_rate` headroom before raising sensor PLL/OP clocks.
   - For rapid safe iteration before permanent packaging, use a small reversible LKM that patches in-memory `imgsensor` structs and restores original bytes on `rmmod`.
4. **DCG16 / 12-bit / Full-Pixel Remosaic / ISZ Checks**:
   - Verify sensor actually outputs 12-bit/14-bit/16-bit unpacked/packed RAW (`DT=0x2C/0x2D/0x2E` per MIPI CSI-2 spec; note `0x2B` is RAW10!) and that MTK P1Node / SENINF / ISP pass-through does not truncate to 10-bit or clamp black level.
   - Confirm full-pixel (e.g. 50MP) and 2×/4× In-Sensor Zoom (ISZ) modes match exact active-array crop coordinates and PDAF readout modes.
5. **Runtime Verification**:
   - Confirm `/proc/$(pidof camerahalserver)/map_files` SHA-256 matches patched `libmtkcam_metastore.so` and HAL `.so` files.
   - Verify with Camera2 `dumpsys media.camera` + live RAW16 capture pixel-purity check!
