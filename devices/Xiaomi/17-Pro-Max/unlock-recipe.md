# Xiaomi 17 Pro Max (`popsicle`) — Real-Time STX9500U DCG/LOFIC Control Recipe (v2.2)

> **Status**: `offline_candidate` with **first live hardware confirmation** in MotionCam Pro (`4096x3072 @ 29.89fps MCRAW`, `ISO 50`, `1/30s`): sliding `DCG Ratio` live `1.00x <-> 16.00x` via our floating overlay drops `below SNR 1` from `34-35%` to `5-7%` on the next frame with zero camera restart.
> **Full Open-Source Code & Infographics**: [Case #4 Archive](../../../09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/README_项目进度.md) · [SmartSens STX9500U Register Map](../../../hardware-database/SmartSens/STX9500U/README.md) · [Qualcomm SM8850 Notes](../../../hardware-database/Qualcomm/SM8850/README.md)

---

## 1. Verified Main-Camera Targets (Dual-Vendor Ofilm + SEMCO)

Both `popsicle` STX9500U libraries (`51,792 B`) have **0 non-string `.text` math/branch diffs** vs Xiaomi 17 Pro (`pandora`) and identical `PT_LOAD[2]` (`0x4000..0x7C08`, 16 KB aligned, 1,016 zero bytes at `0x7C08..0x7FFF`):

| Target Path on Device | Stock SHA-256 |
|---|---|
| `/odm/lib64/camera/com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so` | `2c835e8d04485443f0c276bf7169ecef27b355c71d0b361ac04ed7ed854f5855` |
| `/odm/lib64/camera/com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so` | `01669408839abd7bc498a085171c695b912b8f2ba8e87a994957994993a43aac` |

---

## 2. Zero-Restart Per-Frame ARM64 Code Cave (`v2.2`)

1. Extend `PT_LOAD[2]` (`PHDR` @ `0xB0`) `p_filesz` & `p_memsz` from `0x3C08` to `0x4000`.
2. Inject the 481-byte PIC/BTI zero-PLT ARM64 cave ([pandora_dcg_cave.S](../../../09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/src/cave/pandora_dcg_cave.S)) at `0x7C10`.
3. Apply the 5 surgical hooks inside `CalculateExposure` (identical in both `wide_i.so` & `wide_ii.so`):
   - `0x4374` & `0x44C8` (`ldr s6, [x21]` -> `bl 0x7c10` `cave_dcg_s8` — covers **both** Pure DCG branches)
   - `0x46DC` (`movz w10, #0x437f, lsl #16` -> `bl 0x7c28` `cave_dcg_s9` — covers all LOFIC branches)
   - `0x4888` (`fmov s24, w10` -> `bl 0x7c40` `cave_lofic_min`) + `0x48B8` (`cmp w13, #0xb3` -> `cmp w13, w11`)
4. Control file `/data/vendor/camera/pandora_dcg_ctrl.bin` (`u:object_r:vendor_camera_data_file:s0`, 16-byte struct `magic='DCG1'`, `mode`, `dcg_ratio`, `lofic_min`) is updated atomically by [pandora_dcgctl.c](../../../09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/src/ctl/pandora_dcgctl.c) (`<1 ms` persistent `repl` mode).

---

## 3. Staged Reversible Mounting & Live Debugging Rules (`v2.2`)

1. Copy patched `.so` to `/data/vendor/camera/.pandora_stage/`, replicate exact target `uid:gid`, `mode`, and `stat -c '%C'` SELinux context (**do not** use `chcon --reference` on Android Toybox), execute checked `mount --bind`, verify column 5 of `/proc/1/mountinfo` + post-mount SHA-256, and restart `vendor.camera-provider` cleanly via `setprop ctl.restart vendor.camera-provider`.
2. **Grant Root to the standalone floating overlay app** (`com.pandora.dcgcontrol`) in KernelSU Manager so `ControlView.java` can drive `pandora_dcgctl repl` and `dcg16.sh`; v2.2 explicitly reports `未获 Root / 连接失败` rather than masking bridge failures as unmounted.
3. Verify mount visibility across **both** `/proc/1/mountinfo` and live `/proc/<provider_pid>/mountinfo` + `/proc/<provider_pid>/maps`.
