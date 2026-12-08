# MediaTek MT6985 (Dimensity 9200) Camera Platform Notes

- **SoC Vendor**: MediaTek
- **SoC Codename**: `MT6985`
- **Camera HAL Stack**: MediaTek HAL3 (`libmtkcam_metastore.so`, `libcam.halsensor*.so`, `libmtkcam_hal_core_featurepolicy.so`, `libccd.so`, `libcam.halisp*.so`) + Linux V4L2 `imgsensor` kernel driver

## Platform-Wide Invariants & Lessons Learned

1. **No `maxRAWSizes` Shortcut**:
   - Unlike Qualcomm CamX, MediaTek exposes Camera2 static stream configurations from compiled vendor metadata (`libmtkcam_metastore.so` / `libmtkcam.logicalmodule.so`) and enforces routing inside `featurepolicy` + kernel `imgsensor` scenario tables.
2. **Reversible Runtime Register Overclocking via LKM (`kprobe`)**:
   - Kernel-level VTS/HTS/PLL/DCG16 register injection can be achieved with zero physical partition flashing via a reversible Loadable Kernel Module (`insmod`/`rmmod`) hooking sensor `set_scenario` / `set_frame_length` paths while synchronizing `adaptor_ctx` frame-duration metadata.
3. **14-bit / DCG16 ISP Pipeline Requirements**:
   - Exposing true native 14-bit/DCG16 data (not mere 10-bit padded inside Android `RAW16` container) requires verifying native ADC/histogram levels AND aligning `libccd.so` bit-depth gates, `OBC`, `LSC` bypass, `AAO pregain`, and `LTM/GGM` tone curves on ISP video paths.
4. **C-PHY vs D-PHY Link Bandwidth**:
   - Flagship sensors on MT6985 mix C-PHY and D-PHY across lenses (e.g., on vivo X90 Pro, `IMX989` runs 3-trio C-PHY at `~2.28 bits/symbol/trio` effective payload, whereas `IMX758` and `IMX663` run 4-lane D-PHY); always verify each lens's actual PHY type, symbol-rate vs bit-rate units, and cross-mode line-rate conservation (`L = FLL × fps`).

## Verified Devices

- [vivo X90 Pro](../../../devices/vivo/X90-Pro/device.json) (`live_verified`)
