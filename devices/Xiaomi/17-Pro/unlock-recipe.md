# Xiaomi 17 Pro (`pandora`) — Offline Unlock & Real-Time DCG Control Recipe

> **Status**: `offline_candidate` (verified via OTA static disassembly, ELF layout inspection, and 5,858-case Unicorn ARM64 emulation on CN HyperOS `OS4.0.10.0.XBLCNXM`; **not yet live-verified on physical hardware**).
> **Compliance**: Pure documentation, offsets, and patch formulas only — zero OEM binaries are redistributed in this repository.
> **Related Hardware Reference**: [SmartSens STX9500U Register & Gain Map](../../../hardware-database/SmartSens/STX9500U/README.md) · [Qualcomm SM8850 Platform Notes](../../../hardware-database/Qualcomm/SM8850/README.md)

---

## 1. Prerequisites & Exact Target Binary Verification (Fail-Closed)

Both main-camera vendor drivers on `pandora` (`OS4.0.10.0.XBLCNXM`) are `51,792 B` ARM64 ELF shared objects with **100% identical `.text` offsets** for `CalculateExposure` (`0x4030`), `FillExposureSettings` (`0x57D0`), and `ConvertSensorCGRatio` (`0x7530`):

| Target Path on Device | Stock SHA-256 (`OS4.0.10.0.XBLCNXM`) |
|---|---|
| `/odm/lib64/camera/com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so` | `ca275ea78439c766822c67e7264d13b52a15a05d14739a3d42416d366b85c475` |
| `/odm/lib64/camera/com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so` | `a1fee4e705d723976fe4da80c9d2a574ac3d59d02569b1eb188edc39ddeee2c6` |

Always verify `ro.product.vendor.device == pandora` and stock SHA-256 hashes before bind-mounting. Never flash `/odm`.

---

## 2. Option A — Minimal 3-Instruction Static DCG16 Lock (v1.0)

Locks all 10 STX9500U DCG/LOFIC modes (`M3/M4/M11/M12/M14/M17/M18/M26/M27/M29`) to `16.0x` DCG ratio while preserving every mode's native `HCG_AG_max` (`255x` / `96x` / `63.75x`) and `HCG_reg <= 16 * LCG_reg` safety clamps:

| File Offset (`wide_i.so` & `wide_ii.so`) | Original ARM64 Instruction (LE Hex) | Patched ARM64 Instruction (LE Hex) | Purpose |
|---|---|---|---|
| `0x4214` | `b.le 0x42fc` (`4d070054`) | `b 0x4374` (`58000014`) | Force all 6 pure 14-bit DCG modes to keep `s8 = 16.0f` |
| `0x4440` | `fmov s9, #2.0` (`0910201e`) | `fmov s9, #16.0` (`0910261e`) | Replace 14+12 LOFIC `2.0x` fallback with `16.0f` |
| `0x4448` | `b.pl 0x46d8` (`85140054`) | `b 0x46dc` (`a5000014`) | Bypass `0x46d8` (`fmov s9, s8`) so upstream `8x` AEC ratio cannot overwrite `s9 = 16.0f` |

---

## 3. Option B — Zero-Restart Per-Frame Real-Time DCG & LOFIC Floor Control (v2.0)

### 3.1 ELF Page-Tail Code Cave (`0x7C10..0x7FFF`)
- Both `wide_i.so` and `wide_ii.so` are 16 KB page-aligned (`p_align = 0x4000`), with `PT_LOAD[2]` (`R-X` @ PHDR offset `0xB0`) ending at `0x7C08` and **1,016 zero bytes** before `.data.rel.ro` at `0x8000`.
- Extend `PHDR[2]` `p_filesz` and `p_memsz` at `0xD0` / `0xD8` from `0x3C08` to `0x4000` (zero section or relocation shifts), then inject a position-independent, zero-PLT, BTI-safe ARM64 code cave at `0x7C10`.

### 3.2 Control File Contract (SELinux-Verified on `pandora`)
- Path: `/data/vendor/camera/pandora_dcg_ctrl.bin`
- SELinux label: `u:object_r:vendor_camera_data_file:s0` (confirmed allowed for `hal_camera` read/open/getattr in `pandora` `vendor_sepolicy.cil`).
- 16-byte packed little-endian struct:
  - `+0x00 uint32_t magic = 0x31474344` (`'DCG1'`)
  - `+0x04 uint32_t mode` (`0` = Stock/Auto passthrough, `1` = Fixed DCG ratio)
  - `+0x08 float dcg_ratio` (clamped inside cave to `[1.0f, 16.0f]`)
  - `+0x0C float lofic_min` (`0.0f` = Stock `1.4f / 0xB3`, else clamped to `[1.0f, 15.9375f]`)
- Fail-closed behavior: missing file, `EACCES`, short read, bad magic, `NaN`, or `mode == 0` falls through to **100% bit-exact stock behavior**.

### 3.3 Five Hook Points in `CalculateExposure` (Identical in Both Vendors)
| Offset | Original Instruction | Patched Instruction | Displaced Op & Target |
|---|---|---|---|
| `0x4374` | `ldr s6, [x21]` (`a60240bd`) | `bl 0x7c10` (`cave_dcg_s8`) | Pure DCG join #1 (`s9 > 16` or `s9 < 2`) |
| `0x44C8` | `ldr s6, [x21]` (`a60240bd`) | `bl 0x7c10` (`cave_dcg_s8`) | Pure DCG join #2 (`2 <= s9 <= 16`, critical — bypasses `0x4374`) |
| `0x46DC` | `movz w10, #0x437f, lsl #16` (`ea6fa852`) | `bl 0x7c28` (`cave_dcg_s9`) | 14+12 LOFIC unified join (all 3 branches) |
| `0x4888` | `fmov s24, w10` (`5801271e`) | `bl 0x7c40` (`cave_lofic_min`) | LOFIC float/Q7 floor override (`s24` & `w11`) |
| `0x48B8` | `cmp w13, #0xb3` (`bfcd0271`) | `cmp w13, w11` (`bf010b6b`) | Use dynamic Q7 floor `w11` instead of hardcoded `0xB3` |

### 3.4 Reversible KernelSU Deployment & Real-Time UI
1. Mount patched `.so` files read-only via `skip_mount` + `nsenter -t 1 -m -- mount -o bind,ro` after verifying SHA-256 and setting `u:object_r:vendor_file:s0`.
2. Write `/data/vendor/camera/pandora_dcg_ctrl.bin` atomically (`tmp -> fsync -> chmod 0644 -> setxattr security.selinux -> rename`) via a lightweight CLI/REPL helper (`pandora_dcgctl`), driven by either KernelSU WebUI or a standalone `SYSTEM_ALERT_WINDOW` floating overlay APK.
3. Changes take effect on the **next frame (~16–33 ms)** with zero camera restart.

---

## 4. Live-Device Acceptance Checklist (Required Before Upgrading to `live_verified`)

1. Confirm reversible `on -> off -> on` bind-mount restores exact stock SHA-256 with zero camera crash or log bloat.
2. Verify actual `0x3E08/09` (HCG) vs `0x3E82/83` (LCG) register ratio under bright daylight (`luxIdx ~ 200`) tracks `1x -> 8x -> 16x` live via overlay without restarting camera.
3. Inspect Stock Camera bright-daylight output for any Xiaomi ISP DRC/LTM tone mismatch against `mi_tuning` `dynamic_cg_ratio = [8, 16]` (if present, evaluate optional `[16, 16]` tuning sync).
4. Capture RAW12 (`M38`) and RAW14 (`M12`) gain sweeps to measure physical pure-analog linearity ceilings above `64x` HCG and `1.4x..15.9375x` LOFIC.
