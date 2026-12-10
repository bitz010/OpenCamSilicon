# Qualcomm SM8650 — Camera Platform Notes

## Overview
- SoC: Qualcomm SM8650 (Snapdragon 8 Gen 3, family codename `pineapple`).
- Camera stack: Qualcomm CamX / CHI exposed through camera device HAL `device@1.1/vendor_qti`.
- Vendor integration: Xiaomi / Redmi HyperOS camera on top of the Qualcomm CamX provider.

## Sensormodule Container

- The Redmi K70 Pro (`manet`) modules report `QTI Chromatix Header` version 3.6.0. The bundled inspector detects CamX v3.5/v3.6 (4-byte IEEE CRC32 over the body, 60-byte named symbols, and mode stride derived from the resolution payload size and count) and CamX v6 (8-byte CRC64 over the body plus its little-endian length). [qti_v6_inspect.py](../../../07_Codex_Skills/android-cam-unlock-standalone/scripts/qti_v6_inspect.py)
- To verify registers while streaming, select the range with `/sys/kernel/debug/camera/cci/cci<N>/<sensor>/range` and read `registers_func`. For the front sensor, which has no CCI node on the reference unit, use the ftrace event `camera/cam_i2c_write_log_event` (`reg_addr` / `reg_data`). Compare `VTS × HTS × measured fps` with the sensor timing clock. This also verified that the 960 fps recording uses the 240 fps sensor timing. [K70 Pro thought chain](../../../devices/Redmi/K70-Pro/thought-chain.md) · [PR #1 by liufan-eats-code](https://github.com/bitz010/OpenCamSilicon/pull/1)
- Xiaomi HyperOS candidate unlocks should be tested one change at a time. Probe `persist.vendor.camera.maxRAWSizes=55` with a reversible provider restart and compare Camera2 RAW sizes. When probing `exposeXiaomiFullSizeForQCFA=1`, check that the `82200002` QCFA stream tag still contains the expected full-size entries. In `CameraHWConfiguration.config`, append the candidate ranges to `[StaticFPSRange]`, retain stock ranges, and check the exported Camera2 ranges and measured frame cadence.

## Known Sensors On This Platform (reference unit)
- OFILM OVX8000 (wide/main, 50MP class, 14-bit binned output)
- OFILM OV50D40 (tele, 50MP class, 10-bit binned output)
- OFILM OV13B10 (ultra, 13MP class, 10-bit output)
- Sunny OV16A1Q (front, 16MP class, 10-bit binned output)

## Contribution Notes
- Draft device entries on this platform state measured Camera2 stream geometry and bit depth, and leave FLL/LLP and overclock results null until a matching container decode or live probe is completed.
