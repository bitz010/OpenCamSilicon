# iQOO Neo9 Pro (PD2339) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

iQOO Neo9 Pro (PD2339, MediaTek Dimensity 9300 / MT6989, OriginOS 6 16.2.13.3.W10.V000L1) is OpenCamSilicon's first MediaTek Dimensity offline atlas. Unlike Qualcomm CamX Chromatix .bin containers, Dimensity 9300 embeds every CMOS sensor's complete register arrays, mode_struct tables, and MIPI CSI-2 frame_desc descriptors inside vendor_dlkm/lib/modules/imgsensor.ko (ELF64 ET_REL subdrv, 843,960 bytes). Deterministic .symtab + .rela.rodata + .rela.data relocation resolution decodes all 3 CMOS lenses (60 modes total) with zero cross-sensor mixups: Wide IMX920 (0x0921@0x0016, I2C 0x34, 28 modes, 3-trio C-PHY), Ultra-Wide S5KJN1 (0x38E3@0x0000, I2C 0x5A, 20 modes, 4-lane D-PHY), and Front S5K3P9SP (0x3109@0x0000, I2C 0x20, 12 modes, 4-lane D-PHY).

## 2. 逆向锚点与推理 / Anchors and Deduction

Each *_mipi_raw_entry symbol in .rodata pairs deterministically with its static_ctx (+0x000 sensor_id, +0x010 i2c_addr, +0x02C active_array, +0x034 cphy, +0x044/+0x048 global AG, +0x230 mode_num) and relocated mode_struct table in .data (stride 456B: +0x000 *_setting I2C u16 pair array, +0x048 pclk, +0x050 llp/fll/fps10/mipi_rate, +0x074 winsize crop/out, +0x0E0 frame_desc_* VC/DT descriptors, +0x0F4/+0x0F8 per-mode min/max AG in BASEGAIN=1024). Cross-mode diffs on IMX920 pinpoint M15/M16/M19/M23 (CUS11/12/15/19) toggling 0x3170: 0x00->0x01 with 0x3171=0x00, 0x321C=0x00, no 0x3172 DCG ratio, FLL halved (0x0340: 0x1D->0x0E, 0x0202: 0x1D->0x0C, 0x0225: 0xF4->0x94), and frame_desc emitting 2x RAW10 (VC0+VC1 0x2B) + 2x PDAF (0x30) — matching Sony IMX800/866/920 2-exposure STAGGER2_DOL2 in BABY_QUICK_INDEX.md and cross-confirmed by PD2339.json SHDR2EXP (PHOTOHDR2 / VHDR2 / HDR10+).

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

1) Ruled out On-Chip DCG across all 3 sensors (60/60 modes write 0x0112=0x0A RAW10; zero 12-bit/14-bit modes). Shared MediaTek kernel framework symbols inside imgsensor.ko (g_sensor_dcg_property, do_set_dcg_ae_ctrl) are generic MTK framework hooks NOT bound or enabled by imx920pd2339, s5kjn1pd2339, or s5k3p9sppd2339. 2) Ruled out MTK mode_struct +0x68 binning field as optical binning (on IMX920 M09/M13 8192x6144 Quad it stores 2x1 QBC/PDAF metadata rather than 1x1 optical readout); deriving optical binning directly from winsize crop/out recovers exact 1x1 Full-Res (M09/M13/M17) and exact 5x 2x ISZ modes (M12/M20/M21/M24/M26). 3) S5KJN1 writes 0x0702=0x00 across all 20 modes and S5K3P9SP outputs pure 10-bit RAW10 across all 12 modes — zero hidden HDR/DCG on secondary lenses.

## 4. 硬件边界与极限 / Hardware Walls and Limits

IMX920 Binning/HFR/DOL2 modes (M00–M08, M10, M14–M16, M18–M19, M22–M23, M25) enforce an elevated 1.43x (1464/1024, 0x0204=0x13) minimum analog gain floor up to 64.0x max (ISO 72–3200 at nominal 1x=50; M27 2048x1536@120fps is capped at 1.43–16.0x / ISO 72–800). In contrast, IMX920 50MP Quad (M09/M13 8192x6144@24fps), 8K30 Quad (M17 7680x4320@30fps), 1.42x crop (M11 5760x3240@30fps), and all 5 2x ISZ modes (M12/M20/M21/M24/M26, up to 4096x2304@60fps) lower 0x0204 to 0x00 for a 1.0–16.0x window (ISO 50–800). S5KJN1 runs 1.0–64.0x (ISO 50–3200, up to 4K60 M06) in 2x2 Binning and drops to 1.0–16.0x (ISO 50–800) in 50MP Quad M09 (10fps). S5K3P9SP is capped at 1.0–16.0x (ISO 50–800) across both 2x2 Binning and 16MP Full-Res M01/M09 (30fps).

## 5. 最小验证闭环 / Minimal Verification Loop

Verified deterministically via ocs_atlas.py scan -> extract (mtk-imgsensor-ko ELF64 reloc decoder, 3 modules / 60 modes, 0 skipped) -> summary cross-mode diffs -> finalize --strict-final (errors=0, warnings=0) -> cross-checked against vendor/etc/camera/PD2339.json (SHDR1EXP/SHDR2EXP/PHOTOHDR2/VHDR2/HDR10+) and BABY_QUICK_INDEX.md Sony 0x3170/0x3171/0x0112 register signatures -> dual independent Headless Chrome v2_unified PNG & bilingual HTML verification.
