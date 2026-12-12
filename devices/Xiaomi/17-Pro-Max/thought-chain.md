# Xiaomi 17 Pro Max (`popsicle`) — Reverse-Engineering Thought Chain (`offline_candidate` + First Live DCG16 Proof)

> **Language**: **English** | [简体中文](thought-chain.zh-CN.md)
> **Cross-References**: [Case #4 Full Archive & Source](../../../09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/README_项目进度.md) · [SmartSens STX9500U Register Map](../../../hardware-database/SmartSens/STX9500U/README.md) · [Qualcomm SM8850 Notes](../../../hardware-database/Qualcomm/SM8850/README.md)

---

## 1. Phenomenon & Baseline

Xiaomi 17 Pro Max (`popsicle`, Qualcomm `SM8850`) shares the SmartSens `STX9500U` main camera (Light Fusion 950L) with Xiaomi 17 Pro (`pandora`), shipped in dual-vendor Ofilm (`popsicle_ofilm_stx9500u_wide_i`) and SEMCO (`popsicle_semco_stx9500u_wide_ii`) variants. Starting from user-extracted stock `popsicle` main-camera `.so` / `.bin` files and `aispsensormodesettings.json`, our goal was to verify binary/mode parity, deploy a zero-restart per-frame real-time DCG & LOFIC controller with an Apple-rounded floating overlay, debug real-device integration issues, and confirm physical DCG16 shadow-noise reduction on live hardware.

---

## 2. Anchors & Deduction

1. **Zero-Diff `.text` & 39-Mode Parity vs `pandora`**:
   - Disassembling `popsicle_ofilm_stx9500u_wide_i.so` and `popsicle_semco_stx9500u_wide_ii.so` (`51,792 B` each) against `pandora` proved **0 non-(`adrp`/`add`) instruction diffs** across `.text` (the only diffs are `.rodata` string pointer offsets because `"popsicle"` is 1 byte longer than `"pandora"`).
   - Decoding both `5.49 MB` `popsicle` sensormodule binaries with our CamX v6 (`884 B / 472 B`) parser proved **0 diffs** between Ofilm and SEMCO, and **0 metadata or register-write diffs** across all 39 modes (`M00–M38`) vs `pandora`.
   - `aispsensormodesettings.json` also maps the remaining 3 physical cameras (`PhysicalId 3` ultrawide, `PhysicalId 5` 5x periscope ultra-telephoto, `PhysicalId 17` front; `PhysicalId 2` marked unused).
2. **Real-Time Per-Frame ARM64 Code Cave (`0x7C10`)**:
   - Both `popsicle` `.so` files retain the exact 1,016-byte zero-padded 16 KB page tail (`0x7C08..0x7FFF`) inside `PT_LOAD[2]`. Extending `p_filesz/memsz` (`0x3C08 -> 0x4000`) and injecting our 481-byte zero-PLT BTI-safe cave (`pandora_dcg_cave.S`) at `0x7C10` with 5 hooks (`0x4374`, `0x44C8`, `0x46DC`, `0x4888`, `0x48B8`) enables `<1 ms` per-frame DCG (`Auto` / `1x–16x`) and LOFIC floor (`Stock 1.40x` / `1x–4x`) switching via `/data/vendor/camera/pandora_dcg_ctrl.bin` (`vendor_camera_data_file`).

---

## 3. Ruled-Out Paths & Pitfalls

1. **First Live-Device Bug — Standalone Overlay Falsely Showing "Unmounted (Stock)"**:
   - On the first live test, the standalone overlay APK reported `未挂载 (原厂)` even though the UI loaded cleanly.
   - A joint code audit with 6.3 Astra pinpointed four interacting bugs:
     - **Silent Root-Denial Masking (Primary Trigger)**: `app.js` initialized `mounted: false` and silently dropped `{"ok":false,"error":"Root denied"}` responses without showing an error banner, while hiding the Mount/Diagnostics card in standalone APK mode. Reproducing with a mocked `Root denied` payload matched the user's screenshot pixel-for-pixel — confirmed immediately when the user granted Root to the overlay app.
     - **Mount Namespace Isolation**: `dcg16.sh` mounted inside PID 1's mount namespace, whereas `pandora_dcgctl` originally read `/proc/self/mountinfo` from the app's isolated KernelSU Root namespace (`Inherited`). Fixed in v2.2 by parsing exact column 5 of `/proc/1/mountinfo` plus live `vendor.qti.camera.provider-service_64` `/proc/<pid>/mountinfo` and `/proc/<pid>/maps`.
     - **Shell Error Masking & Toybox `chcon --reference`**: `if mount_one` disabled `set -e` while `mount_one` unconditionally returned `0`, and Android Toybox rejected `chcon --reference`. Fixed in v2.2 by porting our 17 Ultra live-verified `/data/vendor/camera/.pandora_stage/` staging copy with exact `stat -c '%u %g %a %C'` attribute replication, checked `mount --bind`, SHA-256 verification, rollback, and `setprop ctl.restart vendor.camera-provider`.
     - **Stale APK Reuse**: `launch-overlay` previously checked only `pm path`; v2.2 compares `dumpsys package` `versionCode < 220` and stream-upgrades automatically.
2. **Secondary Camera Honesty**: Because only main-camera `.bin` files and `aispsensormodesettings.json` were supplied for `popsicle`, no secondary-camera FPS, LLP/FLL, or register values were extrapolated.

---

## 4. Hardware Walls & Limits

1. **Three Per-Mode HCG Ceilings (Identical to `pandora`)**:
   - `255x` group (`M3/M11/M12/M17/M18/M27`): full DCG16 up to **ISO 796.875**
   - `96x` group (`M4` 4:3 LOFIC, `M26` 60fps DCG): full DCG16 up to **ISO 300** (`6.02x` at ISO 797)
   - `63.75x` ISZ group (`M14/M29`): full DCG16 up to **ISO 199.2** (`4.0x` at ISO 797)
2. **True Analog Gain vs On-Chip Digital / ISP "Fake ISO" Distinction (Critical DCG16 Conclusion)**:
   - On Xiaomi 17 Ultra (`OV50X`), native sensor analog gain caps uniformly at `63.75x` (ISO 3,187.5); the additional `4x` up to ISO 12,800 is pure ISP/digital gain ("fake ISO") that never increases hardware HCG amplification, so real full-DCG16 always ends at `3,187.5 / 16 ≈ ISO 200`.
   - On Xiaomi 17 Pro / 17 Pro Max (`STX9500U`), the driver writes up to `255x` (`0x7F80`, ISO 12,750) directly into the sensor's HCG register bank (`0x3E08/09`) on Group A modes (`M3/11/12/17/18/27`), `96x` on Group B (`M4/26`), and `63.75x` on ISZ (`M14/29`) — yielding three nominal driver ceilings (**ISO 796.875 / 300 / 199.2**).
   - **However, a `255x` register cap does NOT automatically prove pure physical analog gain above `64x`**: SmartSens sensors frequently concatenate true analog PGA (`1x–64x`) with on-chip digital gain (`64x–255x`, i.e. "fake ISO" computed inside the sensor rather than the ISP). The decisive 10-second live test in MotionCam is fixing **ISO 800** and toggling **`DCG 4.00x` vs `16.00x`** on the floating overlay: if `16x` still yields a major drop in shadow noise / `below SNR 1`, `STX9500U` genuinely breaks the ISO 200 physical wall; if `16x` matches `4x`, everything above `64x` is on-chip digital gain and the physical full-DCG16 ceiling remains **ISO 200**.
   - Bright-daylight Stock Camera testing is also needed to check whether Xiaomi ISP DRC/LTM expects `mi_tuning [16, 16]`.

---

## 5. Minimal Verification Loop

1. **Offline Emulation (`11,716` total checks across 4 drivers)**: Both `popsicle_ofilm_stx9500u_wide_i.so` and `popsicle_semco_stx9500u_wide_ii.so` passed **2,784 DCG/LOFIC/fail-closed checks + 145 non-DCG regression checks each** (0 diffs, 0 FD leaks) in Unicorn ARM64 emulation with live `openat/read/close` syscall hooks.
2. **First Live Hardware Proof on Real Xiaomi 17 Pro Max (`popsicle`)**:
   - Running **MotionCam Pro (`4096x3072 @ 29.89fps MCRAW`, manual `ISO 50`, `1/30s`, `WB 5000K`, `LOFIC floor 1.00x`)** with our Apple-rounded floating overlay (`P17 DCG`) active on top:
   - Dragging `DCG Ratio` live **`1.00x <-> 16.00x`** with **zero camera restart and zero frame drops** visibly eliminated shadow noise on the very next frame and dropped MotionCam's live **`below SNR 1`** metric from **`34–35%` down to `5–7%`**.
   - Matched `ISO 50` 133% shadow-lifted still comparison confirmed dramatic elimination of green/magenta chroma noise across dark laptop screen, desk underside, and curtains.
3. **Promotion Path to `live_verified`**: Complete formal `on -> off -> on` SHA-256 reversible verification log + multi-ISO (`200/400/797`) PTC sweep + secondary-lens `.bin` extraction.
