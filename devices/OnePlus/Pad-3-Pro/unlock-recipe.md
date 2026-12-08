# OnePlus Pad 3 Pro Unlock & Overclock Recipe

> **Reference Case Study**: [10_实机完整案例_OnePlus_Pad3Pro_高通SM8850与思特威超频.md](../../../01_通用移植教程/10_实机完整案例_OnePlus_Pad3Pro_高通SM8850与思特威超频.md) & [06_OnePlus_Pad3Pro_高通平台/README_项目进度.md](../../../06_OnePlus_Pad3Pro_高通平台/README_项目进度.md)

## 1. Multi-Size RAW16 Unlock (Zero Binary Patch to `camera.qcom.core.so`)
- Apply runtime property `resetprop -n persist.vendor.camera.maxRAWSizes 55` and restart `vendor.camera-provider`.
- On disable (`off`), delete `persist.vendor.camera.maxRAWSizes` via `resetprop --delete` when previously unset, or restore the recorded prior value when previously set (recommended for new modules: preserve explicit 3-state `UNSET` / `EMPTY` / `SET:<val>` via `getprop` + `resetprop -P`).
- Unlocks all `<= 60 fps` sensor modes in Camera2 RAW16/RAW10/RAW_PRIVATE (`4160x3120 @ 42fps` + `4160x2336 @ 56fps` rear; `3264x2448 @ 43.64fps` + `3264x1840 @ 58.18fps` front); `> 60 fps` modes (`84 / 120 / 87 fps`) remain video-only HFR by CamX design.

## 2. CamX v6 `.sensormodule.*.bin` Decoupled VT/OP Overclock & Timing Sync
- Decode active `com.qti.sensormodule.icelandmain.bin` (`SC1320CS`) and `com.qti.sensormodule.icelandfront.bin` (`SC820CS`) using `qti_v6_inspect.py --diff-modes`.
- Whenever a target register's value `symbolID` has `refcount > 1`, append a fresh value symbol instead of mutating in place (prevents cross-mode crop corruption).
- Raise decoupled PLL clocks and synchronize all 4 layers atomically:
  1. Sensor I2C PLL + blanking registers (`VT 120 -> 168 MHz` & `D-PHY 1324.8 -> 1843.2 Mbps/lane` rear with `LLP=1250`, `FLL=3200`; `VT 132 -> 192 MHz` & `D-PHY 660 -> 1320 Mbps/lane` front)
  2. CamX `ResolutionInformation` metadata (`frameRate`, `frameLengthLines`, `lineLengthPixelClock`, `outputPixelClockHz`, `settleTimeNs=0`)
  3. `CameraHWConfiguration.config` `[StaticFPSRange]` (rear `42/56/84/120`, front `43/58/87`, keeping stock variable ranges intact)
  4. Recompute trailing CamX v6 CRC64 over `body + uint32_le(len(body))` (`qti_v6_inspect.py --write-fixed-crc <new_path>`)

## 3. Analog Gain & Long Exposure Unlock
- Rear `SC1320CS`: patch `com.qti.sensor.icelandmain.so` and `.sensormodule.icelandmain.bin` for `32x` analog gain (+2x digital = ISO 6400) and extended `maxLineCount` (30s build config; `4.000s` live acceptance PASS, single-frame `10s` trial OK).
- Front `SC820CS`: `maxLineCount=32700` (`240ms` verified exposure); front callback analog gain kept at stock `16x` (+4x digital = ISO 6400).

## 4. Reversible KernelSU Packaging
- Stage overlays in `tmpfs` mounted with explicit `exec`, clone SELinux contexts via `stat -c %C` + `chcon`, bind-mount via `nsenter -t 1 -m -- mount --bind`, stop provider before `umount`, and enforce stock SHA-256 verification + mismatch `abort` inside `customize.sh`.
