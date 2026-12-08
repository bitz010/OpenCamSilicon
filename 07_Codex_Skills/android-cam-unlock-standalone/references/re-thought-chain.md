# Universal First-Principles Reverse-Engineering Thought Chain (Unknown Phone & Unknown CMOS)

Use this 8-step deductive reasoning chain on ANY unfamiliar Android phone (Qualcomm or MediaTek) and ANY unfamiliar CMOS sensor brand (Sony, Samsung, SmartSens, OmniVision, GalaxyCore, Hynix). Reuse proven platform patterns and known pitfalls, but NEVER blind-paste hardcoded binary offsets or hashes from another device without verifying against the target's own pulled firmware!

---

## Step 1 — Process-to-File Boundary Mapping (Never Guess Active Files)
1. Identify the live camera HAL daemon (`ps -A | grep -iE 'camera|camerahal'`) and active media codec daemon (`media.hwcodec`, `media.swcodec`, `vendor.qti.media.c2*`).
2. Inspect `/proc/<pid>/maps` to prove **which exact `.so` and `.bin` files** the running camera provider loads. For codec XMLs, remember `media.hwcodec`/`media.swcodec` close XML FDs right after boot parsing — trace `/vendor/etc/media_codecs_c2.xml` `<Include href=...>` chains (and check `ro.boot.product.vendor.sku`) to find the active XML instead of expecting it to stay mapped.
3. Check active mounts (`mount | grep -E 'camera|odm|vendor'`) so you immediately know whether you are inspecting pure stock firmware or an already-modified environment.
4. **Never pipe `dumpsys media.camera` into `head` or early-exit `awk`**: closing the pipe early sends `SIGPIPE` to `vendor.camera-provider` and crashes/restarts it! Always drain `dumpsys media.camera` to EOF.

## Step 2 — Camera2 Static Capability Audit (Find Every Artificial Software Cap)
Stream `dumpsys media.camera` directly to disk (never into a shell variable!) and tabulate per camera ID:
- `activeArraySize` & `pixelArraySize` (true physical sensor resolution)
- `availableStreamConfigurations` for `RAW16`, `RAW10`, `RAW_PRIVATE`, `YUV_420_888`, `IMPLEMENTATION_DEFINED`
- `availableMinFrameDurations` (implied max FPS per size & format)
- `aeAvailableTargetFpsRanges` (static FPS ranges exposed to apps)
- `sensitivityRange` (min/max ISO exposed to Camera2) & `maxAnalogSensitivity`
- `exposureTimeRange` (min/max shutter duration in ns)
- Compare what Camera2 exposes vs what the sensor physically supports (e.g., sensor has 16:9 / full-res / binned modes, yet Camera2 only exposes 1 RAW size or caps FPS at 30 or caps ISO below sensor analog gain).

## Step 3 — Binary Ground-Truth Extraction & Unknown Register Deduction
**Never guess register addresses from memory.** Deduce them directly from the device's own binaries:

### On Qualcomm (CamX / CHI)
1. Decode every `*.sensormodule.*.bin` with `scripts/qti_v6_inspect.py` (or if container version != v6, inspect header magic + disassemble `libcamx*.so` / `camera.qcom.core.so` parser function to derive the binary layout & CRC).
2. Extract for every lens:
   - `sensorId` (`0xXXXX`), `sensorIdReg`, I2C slave address, MCLK, `maxAnalogGain`, `maxDigitalGain`, `maxLineCount`, `minLineCount`, `verticalOffset`.
   - Every mode's `width`, `height`, `frameRate`, `LLP`, `FLL`, `outputPixelClockHz`, `csiLaneCount`, `is3Phase` (C-PHY vs D-PHY), `bitWidth`, `binning`, `settleTimeNs`, and `resSettings` register array.
3. **Zero-Prior-Knowledge Register Role Deduction (Cross-Mode Diffing)**:
   - Compare `resSettings[0]` vs `resSettings[1..N]` side-by-side!
   - Any register pair whose big-endian 16-bit value equals each mode's `LLP` (or `LLP/2` or `LLP*2`) IS the sensor's **LLP (HTS) register**.
   - Any register pair whose value equals each mode's `FLL` (or `FLL/2` or `FLL*2`) IS the sensor's **FLL (VTS) register** (also cross-check `ExposureControlInfo.frameLengthLinesAddr`).
   - Registers whose 16-bit pairs track `(xStart, yStart, xEnd, yEnd)` or `(width, height)` ARE the **crop / output-size registers**.
   - Registers that change across modes with different `VT_clk = LLP * FLL * fps` or `OP_clk` (and sit near `initSettings` PLL blocks) ARE the **PLL multiplier / pre-divider / VT divider / OP divider registers**. Confirm by matching ratios: `MCLK * mult / prediv / vt_div == VT_clk` and `MCLK * mult / prediv / op_div == OP_clk`!
4. **Zero-Prior-Knowledge Exposure & Gain Callback Disassembly**:
   - Use `scripts/elf_arm64_inspect.py` (uses Python ELF64 + `capstone`) on each sibling `com.qti.sensor.*.so`:
     - First run `--strings "imx|s5k|ov[0-9]|sc[0-9]|gc[0-9]|hi[0-9]|lyt"` to extract embedded CMOS vendor part numbers directly from the sensor driver binary!
     - Find exported `GetSensorLibraryAPIs` (or symbol table entries) → trace the struct of function pointers it fills (`CalculateExposure`, `FillExposureSettings`, `SensorDriverData`, etc.).
     - Disassemble `CalculateExposure` and `FillExposureSettings` in AArch64!
     - Read the exact floating-point / integer clamp (`FCMP` / `FMIN` / `FMAX`), gain-to-register quantization formula, coarse/fine lookup table address in `.rodata`, and exact `(register_addr, value)` writes pushed into `regSetting`!
     - Check whether the `.so` hard-clamps analog gain below the official CMOS hardware ceiling (very common: OEMs cap a 32× or 64× sensor at 16× in `.so`!).
     - Check how many bytes of `frameLength` and `lineCount` `FillExposureSettings` writes (reveals 15-bit vs 16-bit vs >16-bit FLL registers directly from machine code!).

### On MediaTek (MTK HAL3)
1. Locate `libmtkcam_metastore.so`, `libcam.halsensor.so`, `libmtkcam_hal_core_featurepolicy.so`, and kernel `imgsensor` drivers (`.ko` or `/proc/kallsyms` + `dmesg`).
2. Disassemble / inspect `libmtkcam_metastore.so` to locate static `0xd000a` / `0xd000b` / `0xd000c` arrays per sensor ID.
3. Extract scenario tables (`pclk`, `linelength`, `framelength`, `mipi_pixel_rate`, `max_framerate`, `min_gain`, `max_gain`, `gain2reg`, `set_shutter`) from the kernel driver / `.ko` via `scripts/elf_arm64_inspect.py`.

## Step 4 — 4-Source Official CMOS Datasheet Alignment
Combine all 4 independent evidence sources to build the **Stock vs Hardware Ceiling Gap Matrix**:
1. **Binary & Disassembly Ground Truth** (Step 3 above).
2. **Official CMOS Vendor Datasheet / Spec Sheet** (via web/docs lookup if available, matching the exact `sensorId` + active array + pixel pitch).
3. **Clock & CSI-2 Link Budget Math**:
   - `VT_clk = LLP * FLL * FPS`
   - `MIPI_bps_per_lane = OP_clk * bitWidth / lanes`
   - Compare current lane bitrate against CSI-2 PHY generation limits (D-PHY v1.2 ~1.5–2.5 Gbps/lane; C-PHY ~2.5–4.5 Gsps/trio) and check if OEM throttled `OP_clk` or `VT_clk` far below datasheet spec.
4. **Live Silicon Single-Variable Empirical Verification**:
   - Whenever an official datasheet is unavailable or ambiguous (e.g., whether an undocumented upper coarse-gain code works, whether an extended FLL high-byte register is wired in silicon, or exact `T_line_min`), run a single-variable test on the live device and measure actual output brightness/noise/timestamps!

## Step 5 — Full-Stack Bottleneck Tracing (Fix Every Layer, Not Just One!)
Every Camera2 capability flows through a 5-layer chain. Before editing anything, trace where the target cap lives:
1. **HAL Property / Static Metadata Gate**:
   - Qualcomm: **MANDATORY** — always include reversible `persist.vendor.camera.maxRAWSizes=55`! Note that CamX `SettingsManager` maps this property via compiled settings tables/hashes, so `"maxRAWSizes"` often does NOT appear in plaintext inside `camera.qcom.core.so`. Test `resetprop -n persist.vendor.camera.maxRAWSizes 55` live first; NEVER binary-patch `camera.qcom.core.so` when the runtime property already works!
   - MediaTek: `libmtkcam_metastore.so` static metadata (`maxRAWSizes` does NOT exist on MTK).
2. **FPS / Mode Selection Gate**:
   - Qualcomm: `CameraHWConfiguration.config` `[StaticFPSRange]` (append new ranges; NEVER delete stock variable ranges!) + CamX `FindBestSensorMode` `<0.5fps` matching rule.
   - MediaTek: `libmtkcam_hal_core_featurepolicy.so` + scenario tables.
3. **Sensor Callback Logic**:
   - Qualcomm: `com.qti.sensor.*.so` `CalculateExposure` / `FillExposureSettings` gain table & clamp.
   - MediaTek: `AeMgr` + kernel `set_gain` / `set_shutter`.
4. **Sensor Register / Mode Table**:
   - Qualcomm: `*.sensormodule.*.bin` (`maxAnalogGain`, `maxLineCount`, `ResolutionInformation`, `resSettings`, trailing CRC64).
   - MediaTek: kernel `imgsensor` structs / LKM overlay.
5. **Media Codec / Recorder Gate**:
   - Active `media_codecs_*_v2*.xml` (traced from `/vendor/etc/media_codecs_c2.xml` / `media_codecs.xml` `<Include href=...>` chains & `ro.boot.product.vendor.sku`, since codec daemons close XML FDs right after boot parsing!).

## Step 6 — Hypothesis-Driven Single-Variable Unlock & Overclock Probing
**Anti-Over-Conservatism Rule**: Public CMOS marketing PDFs almost always omit full register maps, dormant analog gain codes, extended FLL registers, and overclock headroom (e.g., printing only "30 fps"). Whenever live device probing is allowed (the default unlock+OC workflow), **DO NOT stop at stock baseline just because the marketing brochure says 30fps or omits register details!** Systematically run isolated, reversible single-variable silicon probes:
1. **Verify Dormant Driver Capabilities First** (e.g., an already-present 32× entry in a `.so` coarse gain table, or extended FLL register bytes written by `FillExposureSettings` capped only by `maxLineCount`): test each one live with RAW readback to verify linear gain / non-wrapping exposure!
2. **Tighten Blanking First** (reduce `FLL` / `LLP` at stock PLL) to discover free FPS headroom and `T_line_min` baseline.
3. **Decouple `OP_clk` (MIPI) vs `VT_clk` (ADC)**:
   - On Qualcomm D-PHY, set `settleTimeNs = 0` (auto-settle) first.
   - Sweep `OP_clk` alone until link errors occur → back off 5–10% for safe `OP_max`.
   - Sweep `VT_clk` / blanking with `OP_clk` held comfortably high → identify BOTH the Sync Wall and the **Pixel-Purity Wall** (`T_line_min` ADC settling cliff).
4. **Stress-Test Column PGA GBW at Max Analog Gain**:
   - Re-verify RAW pixel purity at **1× gain AND max unlocked analog gain** (high analog gain slows PGA settling and can expose a lower `VT_clk` ceiling!).
5. **Verify FLL Bit-Width Wrap**:
   - Measure real frame period at extended exposure values to confirm the sensor counter does not wrap modulo `0x8000` or `0x10000`.
(Only defer live silicon sweeps when the user explicitly restricts the session to offline / read-only analysis.)

## Step 7 — Failure Diagnosis Decision Tree
- **Camera fails to open / HAL crash loop**: Read `logcat -b all | grep -iE 'camx|chi|sensor|dlopen|avc|crc'`. Top causes: bad CamX CRC64 (forgot trailing 4-byte LE length), `.so` bind-mounted from `noexec` `/mnt`, wrong SELinux context (`chcon --reference`), or ELF patch corrupted `.eh_frame_hdr`.
- **Mode never selected / stuck at 30fps**: Check `[StaticFPSRange]` in `CameraHWConfiguration.config`, check `ResolutionInformation.frameRate` is within `<0.5fps` of requested FPS, check `media_codecs_*_v2*.xml` for video recorder caps.
- **High `HW_FPS` but corrupted/banded/dark image**: Hit `T_line_min` ADC settling cliff, PGA GBW limit at high ISO, or MIPI settle mismatch (`settleTimeNs`). Back off `VT_clk` / raise `LLP` / set `settleTimeNs=0`.
- **RAW sizes unchanged on Qualcomm**: Verify `getprop persist.vendor.camera.maxRAWSizes` == `55` BEFORE `vendor.camera-provider` started, and note modes `>60fps` are skipped by `Skip HFR mode`.
- **`umount: Device or resource busy`**: Forgot to `stop` camera provider BEFORE `umount`.
- **`flock: Bad file descriptor` in `mksh`**: Used `exec 9>` (`O_CLOEXEC`); switch to inline `{ flock -n 9 ...; } 9>"$LOCK"`.

## Step 8 — Reversible Production Packaging & Proof
Build a deterministic Python patcher + KernelSU packager with:
- Exact stock SHA-256 verification before patching and inside `customize.sh`.
- Private `exec,seclabel` tmpfs + owner sentinel + `nsenter -t 1 -m` + `stop`-before-`umount` + inline `flock` + streaming `dumpsys | awk`.
- Reversible `persist.vendor.camera.maxRAWSizes=55` on every Qualcomm device.
- Automated static + live `on -> status -> off -> status -> on -> status` self-test and `/proc/<pid>/map_files` SHA-256 verification.
