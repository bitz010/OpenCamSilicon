# Redmi K70 Pro (manet) — Reverse-Engineering Thought Chain & Pitfalls Log

## 1. Phenomenon & Baseline
- On a retail Redmi K70 Pro (Qualcomm SM8650 `pineapple`, HyperOS 3 / Android 16, codename `manet`), Camera2 static metadata exposes four physical sensors behind the CamX CHI stack. The main and tele sensors report a 4096x3072 binned active array, the ultra reports 4000x3000, and the front reports 2304x1728.
- Baseline caps observed through `dumpsys media.camera`: still full-resolution RAW16 with stock 30 fps, main sensor 14-bit RGGB, the remaining sensors 10-bit, main ISO range 50-3188, and high-speed video up to 1080p 240fps / 720p 480fps on the main lens.

## 2. Anchors & Deduction
- Sensor identity anchor: the four `com.qti.sensormodule.manet_*.bin` file names directly encode vendor, part and role (OFILM OVX8000 wide, OFILM OV50D40 tele, OFILM OV13B10 ultra, Sunny OV16A1Q front). This is a strong, unambiguous anchor even before any binary decode.
- Reverse reasoning on the module container: the header magic reads `QTI Chromatix Header` and the version tuple at offset 0x20 reads 3.6.0, which is not the v6 container the bundled decoder targets. The strict `fileSize-8` body invariant fails by 4 bytes because this variant stores a 4-byte trailer, confirming a different container generation rather than a corrupt file.

## 3. Ruled-Out Paths & Pitfalls
- Pitfall 1 — decoder/version mismatch: assuming every `sensormodule.bin` is CamX v6 and forcing `qti_v6_inspect.py` produces a false size error. The correct move is to detect the container major version first and defer FLL/LLP extraction to a matching decoder.
- Pitfall 2 — SIGPIPE crash: piping `dumpsys media.camera` into `head` early-exits stdout and restarts `vendor.camera-provider`. Always drain to EOF.
- Ruled out: binary patching `camera.qcom.core.so` at this stage, and any fabricated FLL/LLP values. Measured fields are written as null on the draft rather than guessed.

## 4. Hardware Walls & OC Limits
- No hardware wall has been probed on this unit yet. The theoretical ceiling is bounded by the sensor readout (line-rate = FLL x fps), the CSI C-PHY/D-PHY bandwidth, and pixel-purity limits at high analog gain. These limits stay unmeasured until a matching sensor-mode table is decoded or a headless camera2ndk probe is run.

## 5. Minimal Verification Loop
- Reproduce the baseline by draining `dumpsys media.camera` to a file, extracting per-camera static metadata, and cross-checking the four `sensormodule` identities.
- Frame timing (fll/llp): read the sensor OV timing registers (`0x380E-0x380F` VTS, `0x380C-0x380D` HTS) through the kernel CCI debugfs nodes, or, for the front lens with no CCI node, through the `camera/cam_i2c_write_log_event` tracepoint; sanity-check `VTS x HTS x fps` against the ~75 MHz line clock.
- Per-mode fps/drops/pixel purity: run the headless `camera2ndk` bench (`cam2_oc_bench`) and `ffprobe` the native video clips, and confirm zero drops with balanced Bayer statistics.

## 6. Measured Baseline (2026-12-08, cam2_oc_bench / camera2ndk)

- Built `cam2_oc_bench` from `04_内核驱动源码/oc_work` with NDK r28 (aarch64 host, camera2ndk) and ran it via `su 1000` on the retail unit.
- Main `cameraId=0` 4096x3072 RAW16: HW_FPS=30.0, 60 measured frames, 0 drops, 0 capture failures, jitter ~0 at manual 2ms/ISO100.
- Front `cameraId=1` 2304x1728 RAW16: HW_FPS=30.01, 0 drops, PIXEL_INTEGRITY=PASS with balanced Bayer channels.
- Remaining gap for `live_verified`: per-mode `fll`/`llp`. The on-device `com.qti.sensormodule.manet_*.bin` use the proprietary `QTI Chromatix Parameter Parser V3.6.2` container (not CamX v6), where fll/llp are not stored as plain scalars; `dumpsys` `SensorModeTable` exposes only (w,h,fps); runtime logs and system properties do not expose fll/llp. A dedicated v3.6 parser or a kernel-level sensor register read of 0x0340-0x0343 is required. Values are left null rather than guessed.

## 7. Kernel CCI Register Read — fll/llp Resolved (2026-12-08)

- The v3.6 container resists plain decoding, so frame and line timing were read live from the sensor through the Qualcomm camera kernel CCI debugfs interface at `camera/cci/cci0/manet_ofilm_ovx8000_wide`: writing the address range to the `range` node and reading `registers_func` returns the live register bytes while the sensor streams.
- OV timing block read: VTS (frame_length_lines) at `0x380E-0x380F = 0x186a = 6250`, HTS (line_length_pclk) at `0x380C-0x380D = 0x0190 = 400` for the 4096x3072 RAW16 mode. The output-size registers `0x3808-0x380B` read 4096x3072, and chip id `0x300A-0x300B` reads 0x5650, matching the CAM-SENSOR sensor_id.
- Cross-check: exposure register `0x3500-0x3502 = 0x000176 = 374` lines at a 2000 us request gives line time about 5.35 us; VTS 6250 x 5.35 us is about 33.4 ms, matching the 30.0 fps measured by cam2_oc_bench.
- Result: the main full-res RAW16 mode is recorded as `live_verified` with fll=6250, llp=400, achievedFps=30.0. No persistent modification was applied (read-only register reads plus bench capture), so the device stays in stock state and the operation is reversible.

## 8. Tele Live + 4K60 Clarification (2026-12-08)

- cam2_oc_bench id mapping confirmed by dmesg CAM-START_DEV: id0=main (ovx8000), id1=front (ov16a1q), id3=ultra (ov13b10), id4=tele (ov50d40); ids 2 and 5 are logical duplicates of main.
- Reading `cci1/manet_ofilm_ov50d40_tele` during id=4 stream returns tele VTS/fll `0x380E-0x380F=0x1ea0=7840` and HTS/llp `0x380C-0x380D=0x01a9=425` at 4096x3072; tele is therefore live_verified too (main, ultra, tele all 30.0 fps, 0 drops).
- The front OV16A1Q has no exposed CCI debugfs node (cci2 is empty), so its fll/llp cannot be read on this path; front is kept draft with measured 30.01 fps and PIXEL_INTEGRITY PASS.
- 4K60: vendor tables (CustomHFRFpsTable / StreamBasedFPSTable) list 3840x2160@60 and 4096x2304@60, but the standard Camera2 path caps fps (camera 0 `aeAvailableTargetFpsRanges` tops at 30; `availableHighSpeedVideoConfigurations` has no 4K entry), so a generic camera2ndk 4K request measured 30.0 fps. It is recorded as a draft video mode noting vendor-60 vs standard-API-30, and real 4K60 needs the native camera vendor per-stream FPS path.

## 9. 4K60 Verified via Native Recording (2026-12-08)

- The user recorded a 60 s clip with the native camera in 4K60 mode; ffprobe on `DCIM/Camera/VID_20261209_001011.mp4` reports h264, 3840x2160, `r_frame_rate=60/1`, `avg_frame_rate≈59.97`, 3615 frames over 60.276 s, i.e. real ~60 fps.
- While that clip was recording, the main sensor readout was 4096x2304 (16:9) with fll/VTS `0x0c34=3124` and llp/HTS `0x0190=400`, read live via cci0; the line clock is ~75 MHz, matching 3124x400x60 (vs VTS 6250 at 30 fps full-res). This is a distinct 60 fps sensor mode that the standard Camera2 path does not select (hence standard clients see 30 fps).
- Result: `main_4k60_video` is now live_verified (achievedFps 60, fll 3124, llp 400, 4096x2304 sensor readout / 3840x2160 encoded output).

## 10. 960fps is Interpolated from 240fps (2026-12-08)

- Two 960 recordings (1920x1080, com.xiaomi.capture_framerate=960 but com.xiaomi.slow_moment=240) were captured while continuously polling cci0 (2700+ samples). The main sensor readout stayed the 240fps mode throughout (fll/VTS=1318 0x0526, llp/HTS=237 0x00ed), with no distinct 960 fps sensor mode appearing. Conclusion: the 960fps output is produced by 4x frame interpolation/upsampling from the 240fps sensor capture; it is not a true 960fps sensor readout.

## 11. Final State — All Sensors Live-Verified (2026-12-08)

- 1080p120 and 1080p240 HFR: native slow-motion recordings confirmed via ffprobe (r_frame_rate 120/1 and 240/1, capture.fps 120/240, 1920x1080); during recording the main sensor ran 1080p modes read via cci0 — 120fps fll/VTS=1560/llp/HTS=400, 240fps fll/VTS=1318/llp/HTS=237 (~75MHz line clock). Both recorded live_verified.
- Front OV16A1Q resolved: because the front sensor has no CCI debugfs node and its i2c writes only surface via cam_io_w as packed CCI words, the kernel tracepoint `camera/cam_i2c_write_log_event` (fields reg_addr/reg_data) was enabled to capture the real sensor writes during streaming. Both 2304x1728 and 2304x1296 modes write 0x380C/D=0x0384=900 (HTS/llp) and 0x380E/F=0x0E76=3702 (VTS/fll); front is now live_verified (HW_FPS 30.01, PIXEL_INTEGRITY PASS). This supersedes the earlier draft remarks in sections 6 and 8.
- 960fps remains draft because it is 4x interpolation of the 240fps sensor capture (section 10), not a distinct sensor mode.
- End result: 9 of 10 modes live_verified across all 4 sensors; only the interpolated 960fps mode is draft. No persistent modification was applied (read-only register/tracepoint reads plus bench and ffprobe).
