# Platform Playbooks, OC Physics & Hard Invariants (v7.2)

> **Scope & Verification Principle**: Every platform pattern below is a verified starting hypothesis from Qualcomm CamX and MediaTek MTK HAL3 systems — NEVER blindly assume a heuristic holds on a new ROM without verifying against the target device's own binaries and live behavior. Always enforce **Retail-Spec Floor** (never ship below official per-lens retail FPS!), **Same-Sensor Line-Rate Conservation (`L = FLL × fps`, >10% lag requires wall proof!)**, **Full-Lens × Full-Tier Dual-Track Coverage** (Front 4K, Rear Main/UW/Tele `full_res` + `4k`/`isz`/`16x9` + `1080p_hfr`, BOTH `raw` AND `video` HFR), **C-PHY vs D-PHY link units**, and **Native Bit-Depth vs `RAW16` container distinction**!

## 1. Qualcomm CamX/CHI vs MediaTek MTK HAL3

| Dimension | Qualcomm (CamX / CHI) | MediaTek (MTK HAL3) |
|---|---|---|
| Sensor modes & registers | `*.sensormodule.*.bin` (CamX v6.x hashed modules with CRC64, or CamX v3.5/v3.6 named symbols with CRC32) | Kernel `imgsensor` driver (`.ko` / built-in) + `libcam.halsensor` |
| Analog gain / exposure code | `com.qti.sensor.*.so` (`GetSensorLibraryAPIs` → exposure/gain callbacks; verify by AArch64 disassembly) | Kernel sensor driver + `AeMgr` (`libmtkcam_hal_core_*`) |
| Multi-aspect RAW16/RAW10 unlock | **MANDATORY on Qualcomm**: include reversible `persist.vendor.camera.maxRAWSizes=55` (`InitializeScalerStaticCaps` commonly unlocks all `<=60fps` modes; verify live A/B/A before considering any binary HAL edit!) | Not observed on tested MTK HALs (verify via string/symbol scan of target HAL); unlock via static `libmtkcam_metastore.so` (`0xd000a` / `0xd000b` stream configs) |
| Static FPS range exposure | Plaintext `CameraHWConfiguration.config` `[StaticFPSRange]` (**keep stock variable ranges intact!**) | `libmtkcam_metastore.so` + `libmtkcam_hal_core_featurepolicy.so` |
| Sensor mode selection | `FindBestSensorMode` typically enforces tight FPS match (~`<0.5fps` on tested CamX; verify target HAL) | MTK scenario mapping (`preview`/`capture`/`video`/`custom1..N`) |
| MIPI settle timing | Prefer `settleTimeNs=0` (D-PHY auto-settle) when changing OP clock if supported by target PHY | SENINF / C-PHY or D-PHY timing in kernel `imgsensor_info` |
| Media recorder caps | Trace `/vendor/etc/media_codecs_c2.xml` & `media_codecs.xml` `<Include href=...>` chains (XML FDs close right after codec startup!) | Same `<Include href=...>` trace + `media_profiles_V1_0.xml` |

### Qualcomm Container Detection and Live Register Capture

- Read the version at `0x20`. CamX v6.x has four sections with hashed modules and an 8-byte CRC64 (polynomial `0x42F0E1EBA9EA3693`) over `body + uint32_le(len(body))`. CamX v3.x (3.5/3.6 builds on SM8450, SM8550 and SM8650) usually has three sections, a 60-byte named symbol table, and a 4-byte IEEE CRC32 over the body alone. `scripts/qti_v6_inspect.py` detects both, derives v3 mode strides from payload size and count, and verifies or recomputes the appropriate CRC.
- For an unfamiliar layout, a partial decode, or native camera verification, select a range via `/sys/kernel/debug/camera/cci/cci<N>/<sensor>/range` and read `registers_func` while streaming. For OmniVision use `0x3808–0x380F` (geometry and HTS/VTS), `0x3500–0x3502` (exposure), and `0x300A–0x300B` (chip ID). For Sony use `0x0340–0x0343` (FLL/LLP).
- For a lens without a CCI node, enable ftrace `camera/cam_i2c_write_log_event` before opening the mode and capture ordered `reg_addr` / `reg_data` writes through streaming. Restore the prior event state after capture. Check `VTS × HTS × measured fps` against the expected clock. In the Redmi K70 Pro report, the front sensor used ftrace and the 960 fps recording retained the 240 fps sensor mode. [PR #1 by liufan-eats-code](https://github.com/bitz010/OpenCamSilicon/pull/1)
- **Unknown CamX `.bin` Version Recovery (NEVER Give Up!)**: Qualcomm `.sensormodule.*.bin` files are NOT encrypted and NOT RSA-signed (only trailing 4-byte CRC32 or 8-byte CRC64). If an unfamiliar version (e.g. v5/v7/v8) fails `qti_v6_inspect.py`: (1) inspect header `0x00..0xC0` (`0x1C` body size, `0x20` version, `0x98` section directory, `sec[0]` plaintext vs hashed), (2) test IEEE CRC32 / v6 CRC64 or disassemble `ParserCRC` / `LoadBinaryParameters` in the phone's own `camera.qcom.core.so` / `libcamxexternalformatutils.so` via `scripts/elf_arm64_inspect.py` to copy the exact CRC & struct offsets directly, (3) anchor mode fields against `dumpsys` `width/height/30.0f64/chipId`, and (4) use CCI debugfs + `cam_i2c_write_log_event` + `maxRAWSizes=55` / `CameraHWConfiguration.config` in parallel!

## 2. Mandatory Qualcomm `persist.vendor.camera.maxRAWSizes=55` Pattern

Every Qualcomm CamX KSU module MUST implement this exact 3-state reversible lifecycle:
- **Anti-False-Negative Rule**: In CamX, `"maxRAWSizes"` often does NOT appear in plaintext inside `camera.qcom.core.so` (mapped via compiled CamX SettingsManager tables/hashes into the runtime struct field). **NEVER binary-patch `camera.qcom.core.so` unless a live single-variable A/B/A test proves `persist.vendor.camera.maxRAWSizes=55` failed after provider restart and Camera2 re-registration!**
- **Runtime vs Persistent Check**: Check BOTH runtime (`getprop | grep '^\[persist\.vendor\.camera\.maxRAWSizes\]'`) AND persistent store (`resetprop -P | grep maxRAWSizes`). During normal `on`, use runtime-only `resetprop -n persist.vendor.camera.maxRAWSizes 55` (do NOT pollute persistent storage unless explicitly restoring/cleaning).
- **On `on`**: If state file does not exist, record prior 3-state (`UNSET`, `EMPTY`, or `SET:<val>`) tagged with boot ID; apply `resetprop -n persist.vendor.camera.maxRAWSizes 55` **before** restarting `vendor.camera-provider`.
- **On `off` / `uninstall`**: Restore `SET:<val>` via `resetprop -n`, or delete via `resetprop --delete` when `UNSET`, remove state file, then restart `vendor.camera-provider`.
- **Post-Restart Readiness Wait**: NEVER trust `init.svc.vendor.camera-provider=running` alone — CameraService may still report `0 cameras`! Poll `dumpsys media.camera | awk '/static information:/ {c++} END {print c+0}'` (drained to EOF!) until expected camera count registers (timeout ~15s).

### Flagship SM8850 / Dual-IFE / LOFIC-DCG & Custom Provider Invariants

- **Dual-branch `82200002` skip with `exposeXiaomiFullSizeForQCFA=1`.** In `camera.qcom.core.so`, enabling this setting can skip population on both Front and Rear branches, dropping `org.codeaurora.qcamera3.quadra_cfa.availableStreamConfigurations (82200002)` and the `16320x12288` entries in `xiaomi.scaler.availableStreamConfigurations (81ba0000)`. Stock Camera can silently fall back from 200MP to 50MP. After enabling it, verify both tags and the full-size entries in `dumpsys media.camera`. If retaining the setting, patch both skip branches and recheck the metadata.
- **Dual-IFE width ceiling on SM8850.** A single IFE/IPP is limited to `14016 px`. Stock CamX splits 200MP (`16320x12288`) across two IFE stripes. Keep `camera.qcom.sm8850.so` stock. Spoofing `16384` breaks stock dual-IFE 200MP, and third-party `OpMode 0x0` still overflows CSID.
- **Keep `enableFullsizeQuadRaw=0` for dual-stream RAW.** Setting it to `1` zeros the lower half (`y >= height/2`) in dual-stream RAW14+RAW12 modes such as OV50X LOFIC+DCG.
- **Custom ODM provider and Adreno 840 SPIR-V.** Providers loaded by `/odm/bin/hw/vendor.qti.camera.provider-service_64` must link only against ODM-namespace libraries (`-lnativewindow -lvulkan -lbinder_ndk -llog -ldl`). Exclude `-landroid`. Flat-inline RAW fusion compute shaders and verify zero `OpFunctionCall` and zero `OpBitFieldUExtract` instructions to prevent odd-lane miscompilation.
- **CamX offline log bloat.** Set `enableTxtLogging=0`, `offlineLogNumber=0`, `xiaomiBinLogNumber=0`, and `xiaomiBinConfigLogNumber=0` in `camxoverridesettings.txt` to prevent 20–100+ GB of 50 MB `MiAECDebug_*.log` files under `/data/vendor/camera/offlinelog/`.

## 3. Sensor Overclocking Physics & Stock-Baseline Pixel-Purity Gate

1. **Fundamental Timing Equations (Verify Pixel-Clock Units First!)**:
   - `VT_clk = LLP * FLL * FPS` (NOTE: on multi-pixel-per-clock sensors, `LLP` is in pixel-clock cycles rather than single pixels, so `LLP < width` is completely normal! Always verify unit scaling from stock `LLP/FLL/FPS` before applying blanking bounds.)
   - `MIPI_bps_per_lane = OP_clk * bit_width / lane_count`
   - `T_line = LLP / VT_clk` (dropping below `T_line_min` collapses column ADC settling).
2. **4-Point Atomic Timing Sync & "Never Stop Before Hitting a Real Wall!"**:
   - Whenever changing `FLL`/`LLP`/`PLL` to raise FPS, update ALL 4 layers atomically in the same overlay: (1) sensor I2C registers, (2) `ResolutionInformation` (`FLL`/`LLP`/`outputPixelClockHz`/`settleTimeNs=0`/`frameRate` within `<0.5fps`), (3) `CameraHWConfiguration.config` `[StaticFPSRange]` (keep stock variable ranges!), (4) probe `--fps` & `frameDurationNs`. If measured `frameDurationNs` stays stuck at `33.33ms` (`30fps`), it is a 4-point sync bug, NOT a silicon wall!
   - **Step 0 (Free `FLL` Blanking First)**: On any mode with `stock_FLL > mode_height + 160` (16:9 crop, 2×2 binned), ALWAYS sweep `FLL` down toward `mode_height + VBI_min` first for zero-PLL-stress free FPS!
   - **Never stop at `+1`/`+2` clean PLL steps**: Expand `OP_clk` then `VT_clk`/`LLP` upward until hitting an ACTUAL Sync Wall or Pixel-Purity Wall (`firstHardwareWall`, numeric `lastCleanFps`, and `productionFps` required in `04-experiments.json` `overclockWalls`), binary-search the exact wall, and evaluate the 16× vs 32× PGA `GBW` FPS trade-off explicitly!
   - **Combined `(VT_max, FLL_opt)` + Merge-Bisect + CamX Shared-Symbol Rule**: After finding `VT_max` and `FLL_min`, combine them per mode (`FLL_opt = max(FLL_min, ceil(VT_max / (LLP * 59.5)))` on Qualcomm RAW16 modes to stay `<=60fps`). Check register value refcounts across init and mode tables before editing. CamX v3 aliases can use different entry IDs for the same canonical value payload, so check the v3 canonical ID and file offset alongside the refcount. Allocate an unshared value when `refcount > 1` to keep unrelated register writes intact. Also match integer FPS ranges with `floor` / `<0.5fps` separation so `FindBestSensorMode` never mis-selects a smaller mode. If a merged config fails with partial-frame truncation (`mean ≈ black_level * (1 - zero_frac)` + hundreds of constant rows), bisect ONE diff at a time (`audit_gate.py` blocks `productionFps < 0.85 * lastCleanFps` without `mergeBisectProofPath`!).
3. **PGA Gain-Bandwidth (`GBW`) Trade-off**: Always verify pixel purity at BOTH base gain (1×) AND maximum unlocked analog gain!
4. **FLL Bit-Width Wrap Detection**: Never assume FLL width from driver register writes alone — empirically verify actual frame period across power-of-two boundaries (`0x7FFF`/`0x8000`/`0xFFFF`+) before finalizing `maxLineCount`.
5. **Stock-Baseline Pixel Purity Acceptance**: Establish per-mode stock dark-field AND lit flat-field baselines first (recording packing, stride, black-level pedestal, row/column variance, Bayer `R/Gr/Gb/B` ratios, zero-pixel ratio, stuck constant rows, timestamps, and drops). An OC mode passes ONLY if it matches stock purity within tight tolerance at 0 frame drops (note: a healthy dark frame may contain legitimate zero pixels, while a broken ADC can stick an entire row at a nonzero constant!).

## 4. Windows, ADB, `mksh` & KernelSU Hard Invariants

1. **Windows & ADB**:
   - Keep `TEMP`/`TMP` and all workspaces on a roomy workspace/data drive (avoid low-space system drives like `C:` on Windows).
   - Use binary LF stdin (`text=False`, `\n`) for `adb shell su -c sh` (Windows text stdin converts `\n` to `\r\n`!).
   - Use `scripts/cam_recon.py` read-only `adb exec-out` tar streaming for pulls (handles non-ASCII host paths via Python `tarfile` with zero device writes).
   - **Headless Camera2 Probing**: NEVER `adb install` a GUI APK (blocked by ColorOS/MIUI USB-install popups on locked screens!). Always use a headless native NDK CLI compiled with `-lcamera2ndk -lmediandk -landroid -static-libstdc++` (or KB's `cam2_oc_bench` / headless `app_process64` `.dex`) invoked via `su 1000 -c ...`.
   - **`resetprop -p -d` quirk**: If runtime key is absent, `resetprop -p -d KEY` reports `not found` and skips persistent store; always use `resetprop -n KEY 1 && resetprop -p -d KEY` to purge persistent storage cleanly.
   - Never reboot the device unnecessarily during probes.
2. **Android `mksh` & KernelSU Module Invariants**:
   - **`/mnt` is `noexec`**: Mount a private `tmpfs` with `-o mode=0755,exec,seclabel`, copy staged files, mirror SELinux labels via Toybox-safe **`CTX=$(stat -c %C "$STOCK") && chcon "$CTX" "$STAGED"`** (Android Toybox `chcon` has NO `--reference`!), and stamp an owner sentinel file so `off`/`uninstall` never unmounts a foreign tmpfs!
   - **Stop HAL BEFORE `umount`**: Always `stop <camera_provider>` (wait for PID exit) BEFORE `umount`, then `start` and wait for all Camera2 IDs to register.
   - **Global mount namespace**: Wrap `mount`/`umount` with `nsenter -t 1 -m -- ...`.
   - **`mksh` `flock` trap**: Never use `exec 9>"$LOCK"` (`O_CLOEXEC` → `EBADF`); ALWAYS use inline `{ flock -n 9 || exit 1; ...; } 9>"$LOCK"`.
   - **`mksh` `E2BIG` AND `SIGPIPE` traps on `dumpsys media.camera`**: Never capture raw `dumpsys media.camera` into a shell variable (`E2BIG`), and **NEVER pipe `dumpsys media.camera` into `head` or early-exit `awk`** (`SIGPIPE` crashes/restarts `vendor.camera-provider`!). Always drain to EOF.
   - **Offline candidate boot safety**: Unverified offline candidate packages MUST default to boot-disabled / opt-in in `service.sh` (only auto-enable on boot after verified live activation + rollback, with failure fuse!).
   - **Strict `customize.sh` guard**: Verify platform, device, AND stock SHA-256 of every overlaid file.
   - **Live verification**: Verify `/proc/<pid>/map_files` SHA-256 on both enable AND stock rollback; return non-zero exit code on `degraded` / `needs-recovery` status.
