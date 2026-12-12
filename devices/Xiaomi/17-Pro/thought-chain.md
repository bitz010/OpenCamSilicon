# Xiaomi 17 Pro (`pandora`) — Reverse-Engineering Thought Chain (`offline_candidate`)

> **Language**: **English** | [简体中文](thought-chain.zh-CN.md)
> **Scope & Honesty Banner**: Pure offline static analysis, ARM64 disassembly, and Unicorn instruction-level emulation on CN HyperOS `OS4.0.10.0.XBLCNXM` (OTA ZIP SHA-256 `0040ba6aae274ed51f3a587e50d41d29273ef8b956d1afcbb4203dff52c2325b`). **No physical device was attached; this entry is strictly `offline_candidate` until live hardware verification completes.**
> **Cross-References**: [SmartSens STX9500U Register & Gain Map](../../../hardware-database/SmartSens/STX9500U/README.md) · [Qualcomm SM8850 Platform Notes](../../../hardware-database/Qualcomm/SM8850/README.md)

---

## 1. Phenomenon & Baseline

Xiaomi 17 Pro (`pandora`, Qualcomm `SM8850`) pairs a SmartSens `STX9500U` main camera (Light Fusion 950L, dual-vendor Ofilm `wide_i` and Sunny `wide_ii`) with a dual-vendor Samsung `S5KJN5` telephoto and single-vendor OmniVision `OV50M` ultrawide and front cameras.

Our baseline objective was twofold:
1. Audit and extract the complete 4-camera mode matrix, real per-mode DCG ratio ceilings, LOFIC register control set, and independent LOFIC analog gain limits directly from the official full OTA firmware (`odm`, `vendor`, `vendor_dlkm`, and `dtbo` all SHA-256 verified against the OTA manifest).
2. Engineer a reversible, fail-closed dual-vendor KernelSU solution capable of not just static `16x` DCG locking, but **zero-restart, per-frame real-time DCG ratio (`Auto` / `1x–16x`) and LOFIC gain floor (`Stock 1.4x` / `1x–4x`) adjustment** via WebUI and a floating overlay for rapid live testing.

An important metadata discrepancy was logged at baseline: the top-level OTA metadata fingerprint declares Android 17 / SDK 37, whereas `/odm` reports Android 16 / SDK 36. All camera HAL binaries (`com.qti.sensormodule.pandora_*.bin`, `com.qti.sensor.pandora_*.so`, `libmiaec.so`, `camxoverridesettings.txt`) reside under `/odm`, while `camera.ko` resides under `/vendor_dlkm`.

---

## 2. Anchors & Deduction

### 2.1 CamX v6 Container Layout Shift (`884 B / 472 B`)
Standard SM8850/CamX v6 parsers assuming `788 B` or `892 B` `SensorDriverData` and `484 B` `ResolutionData` misaligned immediately on `pandora`. Using known sensor anchors (Chip ID `0x3107=0xB77D`, I2C `0x20`/`0x10`, MCLK `19.2 MHz`, `8192x6144` / `4096x3072` geometry), we deduced the exact container stride: **`SensorDriverData = 884 B`** and **`ResolutionData = 472 B`**. Cross-checking decoded `0x3208..0x320F` register widths, heights, LLP, and FLL against CamX descriptors matched all **128 modes across 6 sensormodules**, with **6/6 trailing CRC64 checksums valid**.

### 2.2 Three Independent Hardware Gain Channels (`FillExposureSettings @0x57D0`)
Comparing `com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so` and `pandora_sunny_stx9500u_wide_ii.so` (`51,792 B` each) proved that both libraries share **100% identical `.text` math and branch offsets** (`CalculateExposure @0x4030`, `FillExposureSettings @0x57D0`, `ConvertSensorCGRatio @0x7530`). Decoding `FillExposureSettings` confirmed three fully independent Q7 (`0x0080 = 1.0x`) hardware analog gain register banks:
- **HCG**: `0x3E07[22:18] / 0x3E2C[17:16] / 0x3E08[15:8] / 0x3E09[7:0]` (pure DCG `short`, LOFIC `middle`)
- **LCG**: `0x3E81[22:18] / 0x3E90[17:16] / 0x3E82[15:8] / 0x3E83[7:0]` (`long`)
- **LOFIC**: `0x3E11[22:18] / 0x3E3C[17:16] / 0x3E12[15:8] / 0x3E13[7:0]` (LOFIC `short`, standalone RAW12 calibration `M38` `long`)

OTP intrinsic ratios at `@0x7530` / `@0x565C` default to `sensorCGRatio = 10.0x` (`9.0–11.0x`) and `sensorLoficRatio = 11.2x` (`10.08–12.32x`).

### 2.3 Upstream AEC vs Driver Entry Points
Disassembling `libmiaec.so` (`CalculateLoficExpIdx @0x196C88–0x196DA4`) showed that Xiaomi AEC interpolates 417 rows of `mi_tuning` `dynamic_cg_ratio = [8, 16]` (`luxIdx 200 -> 8x`, `250 -> 12x`, `300 -> 16x`). Crucially, `FillExposureSettings` writes **no separate on-chip merger-ratio register**; the hardware DCG ratio is determined directly by the programmed HCG/LCG gain registers computed in `CalculateExposure`.

---

## 3. Ruled-Out Paths & Pitfalls

1. **Pitfall 1 — Treating descriptor `maxAnalogGain = 255x` or `sensorCGRatio = 10.0x` as a uniform DCG16 ceiling**:
   Real DCG ratio is governed per mode group by `min(16, HCG_AG_max / LCG_AG)` with `ISO = 50 * LCG_AG` (`ISO100Gain = 2.0x`) and driver cap `HCG_reg <= 16 * LCG_reg`:
   - Group A (`255x` / `0x7F80`, `M3/M11/M12/M17/M18/M27`): full DCG16 holds up to **ISO 796.875** (`8x` at ISO 1600, `4x` at ISO 3200).
   - Group B (`96x` / `0x3000`, `M4` 4:3 LOFIC & `M26` 60fps DCG): full DCG16 ends at **ISO 300** (drops to `6.02x` at ISO 797).
   - Group C (`63.75x` / `0x1FE0`, `0x3E1B=0x77`, ISZ `M14/M29`): full DCG16 ends at **ISO 199.2** (`4.0x` at ISO 797; `M29` also starts at `2.5x` = ISO 125).
   Also ruled out an earlier resolution misread: `M27` is `3936x2208@60.04` (14+12 LOFIC), **not** `4096x3072@60` (full-height 60fps is RAW10 `M23`).

2. **Pitfall 2 — Mistaking `0x380B` for a standalone LOFIC master switch**:
   Intersecting `(M3->M4) ∩ (M11->M12) ∩ (M17->M18)` yielded **328 shared diffs**. Filtering against all 5 LOFIC modes (`M4/M12/M18/M27/M38`) with zero false positives across the other 34 modes proved that `0x380B` (`0x59` single-main / `0x5D` dual-RAW10 / `0x5B` 14+12 LOFIC / `0x56` single-RAW12 `M38`) is only a stream-combination selector. The genuine zero-false-positive LOFIC control group is led by **`0x3E1D = 0x1D`** (clean 3-state: `0x0F` normal / `0xFF` pure DCG / `0x1D` LOFIC), `0x3E15 = 0x40`, `0x3250 = 0x7F`, `0x5013 = 0x83`, `0x5014 = 0x30`, `0x363F`, `0x3664–3668`, `0x372E`, and 30+ `0x33xx/0x34xx` analog bias writes.

3. **Pitfall 3 — Missing the second Pure-DCG join point (`0x44C8`) when designing the real-time hook**:
   In `CalculateExposure`, the `2.0 <= s9 <= 16.0` branch takes `0x4304 -> 0x44C4 (fmov s8, s9) -> 0x44C8 (ldr s6, [x21])` and jumps directly into `0x4380`, bypassing `0x4374`. Hooking only `0x4374` would have failed whenever upstream AEC supplied a normal `8x–16x` ratio. Hooking **both** `0x4374` and `0x44C8` (plus `0x46DC` for LOFIC) closed the gap completely.

4. **Pitfall 4 — Confusing software LOFIC clamp `15.9375x` with proven physical analog linearity**:
   `CalculateExposure @0x47E0–0x48D0` clamps LOFIC gain to `[1.4x, 15.9375x]` (`0x00B3..0x07F8`). Software clamp limits do not prove pure-analog linearity or acceptable highlight headroom loss; practical LOFIC floor tuning on sibling flagships typically stays within `1.0x–4.0x`.

---

## 4. Hardware Walls & Limits

1. **Per-Mode HCG Register Ceilings**: Hard capped at `255x` (`M3/11/12/17/18/27`), `96x` (`M4/26`), and `63.75x` (`M14/29` ISZ). Both v1.0 and v2.0 patches deliberately leave every downstream clamp intact so no mode can write out-of-range gain codes.
2. **True Analog Gain vs On-Chip Digital / ISP "Fake ISO" Conclusion**: Unlike Xiaomi 17 Ultra (`OV50X`), where analog gain caps at `63.75x` (ISO 3,187.5) and `4x` ISP digital gain ("fake ISO") reaches ISO 12,800 — fixing real full-DCG16 at **ISO 200** — `STX9500U` writes `255x / 96x / 63.75x` directly into sensor gain registers (`0x3E08/09`), yielding nominal driver ceilings of **ISO 796.875 / 300 / 199.2**. Because SmartSens sensors often combine true analog PGA (`1x–64x`) with on-chip digital gain (`64x–255x`), only a live ISO 800 `4.00x` vs `16.00x` MotionCam test (or RAW14 PTC sweep) can separate genuine analog extension from on-chip "fake ISO".
3. **Daylight Xiaomi ISP DRC/LTM Expectation Mismatch**: Forcing sensor `DCG = 16x` while `mi_tuning` retains `dynamic_cg_ratio = [8, 16]` may shift Stock Camera bright-daylight tone mapping (`luxIdx < 300`); third-party RAW apps are unaffected, and `[16, 16]` tuning sync remains an optional live follow-up if needed.
4. **No Offline Overclocking Claims**: No FLL/LLP overclocking was attempted offline; `achievedFps` remains `null` across all modes.

---

## 5. Minimal Verification Loop

1. **ELF & Disassembly Verification**: Verified `0x7C10..0x7FFF` zero-filled 16 KB page tail in both `wide_i.so` and `wide_ii.so`, assembled the 481-byte PIC/BTI code cave (`pandora_dcg_cave.S`) with zero relocations, extended `PT_LOAD[2]` `p_filesz/memsz` (`0x3C08 -> 0x4000`), and audited all 5 hook sites via `llvm-objdump`.
2. **SELinux Policy Verification**: Confirmed in `pandora`'s extracted `vendor_file_contexts` and `vendor_sepolicy.cil` that `/data/vendor/camera(/.*)?` is labeled `vendor_camera_data_file` with full `hal_camera` `read / open / getattr` allow rules.
3. **Unicorn ARM64 Emulation (`5,858` total checks)**: Extended the Unicorn harness with `UC_HOOK_INTR` to emulate Linux AArch64 `openat/read/close` syscalls against a virtual `/data/vendor/camera/pandora_dcg_ctrl.bin`. Verified both `wide_i.so` and `wide_ii.so` across:
   - 6 fail-closed cases (missing file, `mode=0` Auto, bad magic, short read, `NaN`, negative) -> **100% bit-exact stock**;
   - 10 DCG ratios (`0.5x` clamped to `1.0x`, `1x..16x`, `32x` clamped to `16.0x`) across all 10 DCG/LOFIC modes;
   - 6 LOFIC floor values (`1.0x..15.9375x`, `99x` clamped to `0x7F8`) across all 4 LOFIC modes;
   - All 29 non-DCG modes -> **0 diffs**, **7,888 syscalls**, **0 FD leaks**.
4. **Controller UI & Package Verification**: Verified `pandora_dcgctl` (`aarch64` PIE, `-Wall -Wextra -Werror`), signed `Pandora-DCG-Overlay.apk` (`apksigner verify`), POSIX `sh -n` across all 4 KSU scripts, and Playwright headless Chrome rendering at `390x844` (WebUI) and exact `208x188` (floating overlay: `scrollH=188`, `loficBottom=179`, zero clipping, zero JS errors).
5. **v2.2 Joint Audit with 6.3 Astra & Sibling `popsicle` (17 Pro Max) Live Proof**: During first live testing on sibling hardware (`Xiaomi 17 Pro Max`, zero non-string `.text` diffs and zero 39-mode diffs vs `pandora`), a joint audit with 6.3 Astra caught and fixed 4 integration bugs: silent `Root denied` masking in `app.js`, `/proc/self/mountinfo` app mount-namespace isolation (upgraded to exact column-5 `/proc/1/mountinfo` + live `vendor.qti.camera.provider-service_64` `mountinfo`/`maps`), `if mount_one` error swallowing & Toybox `chcon --reference` failure (upgraded to `/data/vendor/camera/.pandora_stage/` with exact `stat -c '%u %g %a %C'` replication + `setprop ctl.restart vendor.camera-provider`), and `versionCode`-aware APK auto-upgrade. After granting Root on live 17 Pro Max, MotionCam Pro (`4096x3072 @ 29.89fps MCRAW`, `ISO 50`) verified zero-restart `1.00x <-> 16.00x` DCG sliding dropping `below SNR 1` from `34–35%` to `5–7%`. Full archive: [Case #4](../../../09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/README_项目进度.md).
