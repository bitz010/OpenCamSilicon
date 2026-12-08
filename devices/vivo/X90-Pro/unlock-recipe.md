# vivo X90 Pro Unlock & Overclock Recipe

> **Full Engineering Blueprint**: [09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md](../../../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md) & [02_X90_Pro_项目文档与参考资料/README_项目进度.md](../../../02_X90_Pro_项目文档与参考资料/README_项目进度.md)

## 1. Zero-Flash Reversible Architecture (KernelSU + LKM + Bind Mount)
- Uses KernelSU bind mounts + a reversible kernel helper (`04_内核驱动源码/x90_dcg_helper_v4.c`) controlled by `dcg.sh on | off | status`.
- Keeps `ID 0` stock RAW16 path completely unpolluted so stock `com.android.camera` (SAT 0.6×–40×) coexists hot with all 23 unlocked Camera2 endpoints without toggling the module.

## 2. Kernel LKM Runtime Register Injection (`x90_dcg_helper_v4.c`)
- Hooks MediaTek `imgsensor` scenario setup via `kprobe` to inject:
  - IMX989 true 14-bit DCG16 register sequence on `mode 20` (dedicated Camera `ID 9`)
  - Pure VTS overclock on `mode 7` (`4096x2304 @ 120fps`) and `mode 18` (`4096x3072 @ 60/80fps`)
  - Synchronizes `adaptor_ctx` frame-length/frame-duration fields so HAL3/SMVR does not desync or drop frames.

## 3. HAL3 Metadata, ISP 16-bit LBIT & HEVC Bitrate Unlock
- Exposes 17 RAW endpoints + focal-length-grouped auto-mode-switching Video endpoints in vendor metastore/logicalmodule/featurepolicy.
- Unlocks `libccd.so` 14/16-bit LBIT path, sets `OBC=-256`, bypasses `LSC_R1/R1W/T1`, corrects `AAO pregain1>>4`, applies dual-mode Möbius `LTM_R1 / GGM` tone mapping, and fixes `TNC_TGGM_END_VAR` highlight flicker race.
- Raises HEVC hardware encoder cap in `media_codecs_c2.xml` to `300 Mbps` / `6,000,000 blocks/s` in v4.0 (supporting 8K44 & 4:3 Open-Gate 90fps; AVC `200 Mbps`).
