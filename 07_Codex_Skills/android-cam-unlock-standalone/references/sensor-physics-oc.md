# CMOS Sensor Physics, Datasheet Alignment & Pixel-Pure Overclocking

## 1. 4-Source Official CMOS & Retail-Spec Alignment Protocol

Never guess sensor limits from vague memory or copy register maps from another phone. Separate **Device Retail Spec Floor** from **CMOS Silicon Ceiling** so you never mistake a below-stock regression (e.g., shipping 4K48 on a lens officially rated for 4K60) for an "overclock"!

1. **Device Binary & Disassembly Ground Truth**:
   - Extract exact chip ID (`0xXXXX`), I2C slave address, MCLK, every stock mode's `(width, height, fps, LLP, FLL, VT_clk, OP_clk, CSI lanes/trios, C-PHY/D-PHY, bitWidth, binning, crop)`, `maxAnalogGain`, `maxLineCount`, and complete `initSettings` + `resSettings` register writes (checking CamX v6 `valueSymbolRefCount`!).
   - Disassemble the sensor's callback binary (`com.qti.sensor.*.so` or kernel `imgsensor` driver) using `scripts/elf_arm64_inspect.py` to prove gain clamping, coarse/fine tables, integration time, and FLL register writes.
2. **TWO Separate External Benchmarks (Retail Floor vs CMOS Silicon Spec)**:
   - **Retail Spec Floor** (official phone spec sheet / verified per-lens retail capture): record stock retail max video FPS per lens (e.g., Rear Main/UW/Tele 4K60, Front 4K30, 1080p120/240 HFR). **Any delivered FPS below the lens's verified retail spec is a REGRESSION/BUG — NEVER call it an overclock!**
   - **CMOS Silicon Datasheet** (sensor vendor spec): active array, native full-res max FPS, ISZ/crop modes, QBC/remosaic/16-in-1 binning, max analog gain, native ADC bit depth (RAW10/12/14/DCG16 — remember Android's `RAW16` buffer is just a 16-bit container and does NOT by itself prove native >10-bit or DCG16!), and max MIPI D-PHY Gbps/lane or C-PHY Gsps/trio.
3. **Cross-Mode Line-Rate Conservation Law (`L = FLL × fps`) & Slow-LLP Detection**:
   - On ANY CMOS sensor, within the same readout family (`readoutGroup`, e.g., full 1×1 vs 2×2 binned vs QBC remosaic), horizontal line rate **`L = FLL × achievedFps` (lines/sec)** is governed by the sensor's minimum ADC settling period `T_line_min = 1 / L_max`!
   - **Mandatory Cross-Mode Audit**: Once you establish `L_max` on one mode of a sensor (e.g., 50MP @ 30fps or 2× ISZ @ 60fps), compute the implied ceiling for EVERY OTHER mode on that same sensor (`expected_fps = L_max / (mode_height + VBI_min)`):
     - If a crop/ISZ/4K mode lags **>10%** behind `L_max` (e.g., 1.4× ISZ at 50fps vs ~56–57fps implied by `L_max`), treat it as **unexploited headroom** and sweep it!
     - If a 4K mode sits at an exact integer multiple of an 8K mode (e.g., `4K48 = 2 × 8K24`), inspect `LLP`, `VT`, `FLL`, and readout window to verify whether it accidentally **inherited the slow 8K line period** instead of switching to a faster 4K/binned timing!
4. **Full-Lens × Full-Tier Dual-Track Coverage (RAW AND Video HFR)**:
   - Audit **EVERY physical/logical camera lens** (Main, UW, Tele, Periscope, Front — never neglect secondary lenses!).
   - Audit **EVERY resolution tier** on both **`raw`** (`<=60fps` on CamX `maxRAWSizes=55`) AND **`video`** (including `>60fps` HFR like `1080p120/240` and `4K60/120`, plus **Front 4K30**!). Never drop low-res HFR or Front 4K just because high-res RAW is done.
   - Verify HFR end-to-end: confirm real sensor mode selection, capture timestamps, encoder timestamps, zero duplicate-frame padding, and zero frame drops!
5. **PHY-Specific Link Budget (C-PHY vs D-PHY)**:
   - **D-PHY**: `lane_bitrate_bps >= OP_clk * bit_width / lanes` (DDR clock = `lane_bitrate / 2`).
   - **C-PHY**: 3-wire trios carry ~2.28 bits/symbol (16 bits per 7 symbols); NEVER apply D-PHY `OP * bits / lanes` blindly to C-PHY! Verify trio symbol rate (Gsps/trio) against target SoC SENINF/CSIPHY receiver limits and check kernel receiver CRC error counters.
6. **Live Silicon Single-Variable Probing (Empirical Ground Truth)**:
   - Probe ONE variable at a time (blanking, OP, VT, analog gain, FLL wrap) and verify via actual RAW/YUV readback timestamps, black floor, brightness/noise scaling, and native bit-depth distribution.

### LOFIC & Physical Dual-Gain (`DCG`) vs PGA-Assisted `DCG16` Verification

- **Physical DCG and total gain.** Switching floating-diffusion (FD) capacitance gives a physical HCG/LCG conversion-gain ratio of about 4× on OV50X. PGA-assisted `DCG16` combines the FD ratio with an analog PGA multiplier programmed via `com.qti.sensor.*.so` for 16× total gain. Confirm the gain programming in sensor `.so` disassembly and verify the dark-frame noise floor across a gain sweep before attributing any ratio to the FD.
- **LOFIC and 14+12 linear fusion.** LOFIC adds a separate lateral overflow capacitor readout to HCG+LCG for highlight headroom. Measure the black pedestal and dark noise in each RAW14/RAW12 stream, then match the dark floors in a common linear domain before fusion. Preserve shadow code steps during quantization and retain the overflow channel's highlight headroom.

## 2. Core CMOS Timing Equations (Verify Clock-to-Pixel Units First!)

- **Frame rate**:
  `FPS = VT_clk / (LLP * FLL)`
- **Horizontal line period**:
  `T_line = LLP / VT_clk`
- **Clock-unit caution**: On multi-pixel-per-clock readout pipelines (e.g. 2-pix or 4-pix per VT clock), `LLP` is expressed in **clock cycles**, NOT single active pixels — so `LLP < width` is completely normal! Always calibrate unit scaling from stock modes before computing blanking limits.
- **Minimum CSI-2 MIPI lane bitrate**:
  `MIPI_bps_per_lane >= (OP_clk * bit_width) / lane_count` (D-PHY DDR clock = `MIPI_bps_per_lane / 2`).
- **Two levers to increase FPS**:
  1. **Blanking reduction** (lower `FLL` toward `height + VBI_min` and/or lower `LLP` toward the sensor's minimum line period in native clock units) — zero PLL stress, bounded by `T_line_min` (column ADC conversion time) and MIPI line-buffer drain rate.
  2. **Clock overclocking** (raise `OP_clk` and `VT_clk` via PLL registers) — bounded by CSI-2 PHY eye opening (`OP_clk`) and pixel/column ADC settling (`VT_clk`).

## 3. Decoupled Sweep Methodology & Mandatory Hardware-Wall Discovery

### Mandatory 4-Point Atomic Timing Synchronization (NEVER Skip Any Layer!)
Whenever raising FPS via `FLL` reduction, `LLP` reduction, or `PLL` overclocking, you **MUST** update ALL 4 layers together in the SAME test overlay — omitting even one causes CamX/HAL to silently clamp `frameDurationNs` back to `33,333,333 ns` (30 fps) or crash with `CSL StreamOn` / `MCTFE fence` errors:
1. **Sensor I2C registers**: `FLL` / `LLP` / `PLL` writes in `initSettings` / `resSettings` inside `.sensormodule.*.bin` (with recomputed trailing CRC64!).
2. **Mode timing metadata**: `ResolutionInformation.frameLengthLines`, `lineLengthPixelClock`, `outputPixelClockHz`, `settleTimeNs = 0`, and **`frameRate = exact VT_clk / (LLP * FLL)`** (matching within `<0.5 fps`!).
3. **Camera2 static FPS range**: `CameraHWConfiguration.config` `[StaticFPSRange]` — keep ALL stock variable ranges intact AND append `[target_fps, target_fps]` (and variable `[min, target_fps]` if applicable).
4. **Probe request**: Pass BOTH `ACAMERA_CONTROL_AE_TARGET_FPS_RANGE = [target, target]` AND `ACAMERA_SENSOR_FRAME_DURATION <= floor(1e9 / target_fps)` AND `exposureTime < frameDuration`!
- **Sanity check**: If your probe reports `frameDurationNs == 33,333,333` (`30.000 fps`) after lowering `FLL` or raising `PLL`, **that is a 4-point sync bug, NOT a silicon wall!** Fix the sync before concluding the hardware cannot run faster.

### "Never Stop Before Hitting a Real Hardware Wall!" (Exponential Expansion + Binary Search)
**STRICTLY FORBIDDEN**: Testing only `+1` / `+2` PLL steps that both pass cleanly and backing off to `+1` without ever hitting an actual physical wall! You MUST find the real silicon limit for EVERY lens and mode:

1. **Step 0 — Harvest Free Vertical Blanking (`FLL`) Per Mode FIRST**:
   - OEMs routinely reuse the 4:3 full-res `FLL` on 16:9 crop and 2×2 binned modes, wasting 30–60% of every frame in dead vertical blanking!
   - For EVERY mode, explicitly compute:
     `free_fps_from_FLL = stock_fps * stock_FLL / (mode_height + max(minVBI, 64))`
   - Whenever `stock_FLL > mode_height + 160` (e.g., 16:9 crop or 2×2 binned modes), you **MUST** first sweep `FLL` downward (with full 4-point atomic sync, keeping stock PLL/`LLP` untouched!) toward `mode_height + VBI_min` (`+120`, `+80`, `+48`, `+32` lines) until hitting the real vertical-blanking wall, then back off safely. This harvests massive **zero-PLL-stress free FPS** (often 30 fps → 40–60+ fps!).
2. **Step A — Clear MIPI Headroom (`OP_clk`) Next**:
   - Set `settleTimeNs = 0` (D-PHY auto-settle) and synchronize `outputPixelClockHz`.
   - Expand `OP_clk` independently (keeping `VT_clk` stock) until CSI-2 link failure (drops / CRC errors / black frames), then back off 5–10% to establish safe `OP_max`.
3. **Step B — Exponentially Expand `VT_clk` PLL & Horizontal `LLP` Until Hitting a REAL Wall**:
   - With `OP_clk` safely above required bandwidth, sweep `VT_clk` (and/or tighten `LLP`) upward in bold expanding steps (`+10% → +25% → +45% → +70% → +100%`) **UNTIL you observe an actual hardware failure**:
     - **Sync Wall**: frame drops, CSI timeout, provider crash, or `hw_fps` stops tracking; OR
     - **Pixel-Purity Wall (`T_line_min` ADC settling cliff)**: black-level collapse, variance spike, zero-pixel surge, stuck rows, horizontal banding, or Bayer channel shift!
   - **Record BOTH `lastCleanPoint` AND `firstHardwareWall`** in `04-experiments.json` (`overclockWalls`, mechanically enforced by `audit_gate.py --through live-verified`!).
   - **Binary-search** between `lastCleanPoint` and `firstHardwareWall` until the gap is `<= 1 PLL step` or `<= 5%`, then back off 1 clean step (3–5% margin) for production!
4. **Step C — Measure & Optimize the Column PGA Gain-Bandwidth (`GBW`) Trade-off**:
   - Higher analog gain (e.g. 32× vs 16×) narrows column PGA bandwidth and may hit a lower `VT_clk` Pixel-Purity Wall.
   - **MANDATORY**: Measure the clean `VT_clk` ceiling at **BOTH 16× (or stock max) AND 32× (max unlocked analog gain)**! If 32× forces sacrificing huge FPS headroom (e.g. cutting FPS by 30–50%), document BOTH points explicitly and make a principled trade-off (keep 16× analog where high FPS wins decisively, or keep 32× where FPS impact is small — NEVER silently leave 50%+ FPS on the table!).
5. **Step D — Verify FLL Bit-Width Wrap on Long Exposure**:
   - Measure actual frame duration across `0x7FFF`, `0x8000`, `0xFFFF`, and higher boundaries until observing real wrap or reaching target practical ceiling (e.g. 4 s+); cap `maxLineCount` strictly below the wrap threshold!
6. **Step E — Combine `(VT_max, FLL_opt)` Per Mode & Mandatory Merge-Bisect (NEVER Discard Proven Single-Mode FPS!)**:
   - After finding `VT_max` (clean at full-res) AND `FLL_min` (clean on crop/binned modes at stock VT), ALWAYS compute and test the **combined point** per mode:
     - `FLL_opt = max(FLL_min, ceil(VT_max / (LLP * target_cap_fps)))` (on Qualcomm CamX, keep `target_cap_fps <= 59.5` on modes where you want `RAW16` exported via `maxRAWSizes=55`, since `>60 fps` triggers `Skip HFR mode`!).
   - **In-Place First Rule for CamX v6 `.bin`**: Remember `FillExposureSettings` already programs `FLL` dynamically every frame from `ResolutionInformation.frameLengthLines`. Always test **in-place byte edits** (zero section relocation!) BEFORE writing a section-resizing register appender! If you must append register records, validate the modified `.bin` in single-mode isolation first.
   - **Mandatory Merge-Bisect Rule**: If a single-mode candidate passed cleanly at `lastCleanFps` (e.g. `42 fps`), and the merged multi-mode package fails or degrades, **YOU ARE FORBIDDEN from blindly throwing away the fast clock and retreating to near-stock FPS!** Bisect ONE merged change at a time (`section-resizing/register-injection`, `OP_clk` sync, individual mode `FLL`, `StaticFPSRange`, `>60fps` HFR threshold) until you isolate and fix the merge bug! `audit_gate.py` mechanically blocks `productionFps < 0.85 * lastCleanFps` unless backed by verified bisect proof!

### Diagnostic Pixel-Failure Signatures (Know WHY a Run Failed Instead of Guessing!)
- **Signature 1 — Frame Truncation / Partial DMA (NOT a PLL Noise Wall!)**:
  `mean ≈ black_level * (1 - zero_frac)` (e.g. `mean ≈ 16 = 64/4` or `21.5 = 65/3`), `zero_fraction > 0.10`, hundreds of `constantRows` → **Check software/patcher/timing bugs first!** Typical causes: CamX `.bin` section-relocation bug corrupting `resSettings`, `FLL` shorter than active readout + `VBI_min`, or `OP_clk` not raised to match `VT_clk`.
- **Signature 2 — CSI-2 / D-PHY Link Wall**:
  Kernel `dmesg` shows `CSID CRC` / `CSIPHY` error / `MCTFE fence` timeout / `captureErrors > 0` → `OP_clk` exceeded receiver eye limit or `settleTimeNs != 0`. Back off `OP_clk` 1 step (do NOT discard `VT_clk` or `FLL`!).
- **Signature 3 — True ADC / PGA GBW Settling Wall**:
  `0` drops, `zero_fraction ≈ 0`, `constantRows == 0`, ISO 100 clean, while high-ISO `variance` jumps > 2.5× stock same-ISO baseline (or black floor drifts monotonically) → true `VT_clk` / `T_line_min` silicon wall. Back off `VT_clk` 1 step (or compare 16× vs 32× GBW trade-off!).

## 4. Stock-Baseline Pixel-Purity Gate (Never Trust `HW_FPS` Alone!)

Before sweeping any clock, capture **per-mode stock dark-field AND lit flat-field baselines** recording RAW packing/stride, black-level pedestal, per-row/column variance, Bayer `R/Gr/Gb/B` ratios, zero-pixel fraction, timestamps, and drops.

An overclocked mode is **PASS** only if sustained capture passes ALL checks relative to stock baseline:
1. `HW_FPS` matches target within `±0.5 fps` and `FRAME_DROP == 0`.
2. **RAW dark floor (`mean`)**: stays close to stock black-level pedestal (no sudden drop to `0` or saturation jump).
3. **Row/column integrity (avoid naive `nonzero == 1.0` traps!)**: Check that zero-pixel ratio does not spike above stock dark-frame baseline AND that no full row/column is stuck at a constant value (a valid dark frame can have occasional `0` pixels, whereas a broken ADC can freeze a whole row at a nonzero constant!).
4. **Bayer balance**: `R`, `Gr`, `Gb`, `B` channel means remain consistent with stock ratios (no channel swap, phase shift, or single-channel collapse).
5. **Dark-room false-alarm awareness**: In a completely dark room with lens covered, an automated `edge_energy` check may report `PIXEL_INTEGRITY=FAIL` purely due to zero scene texture — inspect stock-vs-OC black floor, row/column variance, and Bayer ratios directly.
6. **Production Margin**: Lock final production clocks with a verified safety margin (typically 3–5% or 1 PLL step) below the first observed pixel-purity degradation point, verified at BOTH 1× and max unlocked analog gain!
