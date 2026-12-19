# OnePlus 13 (PJZ110) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

Decoded all 8 OnePlus 13 (dodge / PJZ110, ColorOS 16 C.92) odm sensor modules totaling 179 modes with CRC32 verified across all 8 OPlus shifted Chromatix v5 binaries (sdd=724B, res_info@+0x15C, streams@+0x20, timing@+0x38, fps@+0x54, regs@+0x90, caps@+0x108, per-mode maxAG@+0x120). Retail 4-camera configuration verified via /odm/etc/camera/camera_engmode.xml and CameraHWConfiguration.config: Main LYT-808 (0x9186, 43 modes), Ultra-Wide S5KJN5 (0x0805, S+L dual-supplier 100% identical, 21 modes), 3x Periscope LYT-600/IMX882 (0x8202, MP + pre-MP, 24 modes), Front IMX615 (0x0615, 14 modes), plus 2 unused EVT prototype leftovers (OV64B 0x6442 & 0x30E0).

## 2. 逆向锚点与推理 / Anchors and Deduction

1) Main LYT-808 (dodgemain, 0x9186) uses Sony's +0x10 shifted DCG/DOL bank (same genealogy as LYT-818): M33/M34/M40/M42 (4096x2304@60fps 12b) set 0x0112/13=0x0C, 0x3180=0x01, 0x3181=0x00, 0x3182=0x04 (4x ratio), 0x320B=0x01 (on-chip DCG12 combine ON) with caps=[DCG_Type19], corroborated by dodgemain.so sub_5cd0 (0x5da8 #16.0 / 0x5dc0 #4.0); M12/M18 set 0x3180=0x01, 0x3181=0x01, 0x3182=0x04, 0x320B=0x00 (4x Split-DXG 2x10b). 2) Ultra-Wide S5KJN5 (dodgeultrawideS/L, 0x0805) M03/M09 (12b@30fps, caps=[DCG_Type19]) set 0x0112=0x0A0C + 0x0722=0x1000 (on-chip DCG12 ON) and M04/M10/M16 set 0x0B30=0x0105/0x010A (Split-DXG 2x10b); ARM64 disassembly of dodgeultrawide.so sub_5cd0 (0x5d9c fmov #0.25 & 0x5e98 fmul #4.0) proves 4x DCG ratio where .bin maxAG=20x is the LCG ceiling (HCG = 20x * 4 = 80x). 3) Periscope LYT-600/IMX882 (dodgetele2_MP, 0x8202) provides 50MP Quad, 2x ISZ (M17/M20/M23), 4K60, and Stagger2 DOL2, differing from pre-MP dodgetele2.bin solely on M04 PDAF VC (VC6/7 vs VC2/3).

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

1) Excluded 19 generic Qualcomm QRD/SM7750 decoy .bin files in vendor.img (imx766/imx888/sm7750/qti_tpg*) that do not belong to OnePlus 13. 2) Ruled out dodgemain M39 & M41 (1x RAW12@60fps) from DCG: both set 0x3180=0x00, 0x320B=0x00, 0x0204=0x00, caps=[Normal] — proving true linear 12-bit single-stream. 3) Confirmed dodgetele (OV64B 0x6442) and dodgeultrawideD (0x30E0) are inactive EVT leftovers in CameraHWConfiguration.config (0 active Mode[] entries) and OV64B 12-bit modes (M12-M16) lack on-chip DCG hardware. 4) Avoided misreading S5KJN5 DCG maxAG=20x as HCG cap by verifying fmul #4.0 in dodgeultrawide.so.

## 4. 硬件边界与极限 / Hardware Walls and Limits

Per-mode maxAnalogGain (+0x120) & ARM64 .so verified (1x = ISO 50): Main LYT-808 global/Bin 64.0x (ISO 50-3200), 50MP/8K Quad 16.0x (ISO 50-800), 2x ISZ 16-24x (ISO 50-800/1200), 4x DCG12 & Split-DXG: LCG 1-16x (ISO 50-800) / HCG 4-64x (ISO 200-3200). Ultra-Wide S5KJN5 30fps Bin 160.0x (ISO 50-8000), 60/120/240fps & SHDR 80.0x (ISO 50-4000), 50MP Quad 16.0x (M00), 4x DCG12 & Split-DXG: LCG 1-20x (ISO 50-1000) / HCG 4-80x (ISO 200-4000). 3x Periscope LYT-600/IMX882 Bin/60fps/2x ISZ(M17/23) 64.0x (ISO 50-3200), 50MP Quad 15.86x (ISO 50-793), 2x ISZ(M20) 16.0x (ISO 50-800). Front IMX615 64.0x (ISO 50-3200).

## 5. 最小验证闭环 / Minimal Verification Loop

Deterministic CRC32 verified across all 8 OPlus v5 binaries, ARM64 .so disassembly verified via ocs_so_audit.py, retail active camera mapping confirmed via /odm/etc/camera/camera_engmode.xml & CameraHWConfiguration.config, strict sanity gate passed with errors=0 warnings=0, and bilingual v2_unified HTML/PNG/MD rendered.
