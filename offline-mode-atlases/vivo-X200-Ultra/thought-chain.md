# vivo X200 Ultra (PD2454) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

现象：解包 x200u_full_15.0.20.4.zip 完整固件后检出 8 个 pd2454 传感器模块 bin（qti-chromatix-v5 容器、CRC 全部通过、Card 2 路由），共 180 个模式：imx06c 主摄 25、imx06c_wide 超广角 31（另 cnc 镜像 31）、s5khp9sp 潜望长焦 39（另 cnc 镜像 39）、s5kjn1 前置 7、gc1 辅助 3、nova327 辅助 5。基线：各模块取最低帧率全幅线性模式为 SINGLE_STREAM 参考，全部多流模式逐寄存器与基线对比。

## 2. 逆向锚点与推理 / Anchors and Deduction

vivo SM8750 Chromatix v5.2.0 (sdd=912B, slaveInfo@0x34, resInfo@0x1B0, modeStride=416B) decoded all 8 modules / 180 modes. Key silicon breakthrough: Sony LYT-818 (IMX06C, 0xA18C@0x0016, 256x) shifts Sony DCG/DOL register banks by +0x10 vs IMX989/LYT-900 — DCG14 uses 0x0112/13=0E/0E + 0x3180/81/82=01/00/10 (16x) + 0x320B/0D=01/01 + 0x0204=3D (M05 4K60, M12/M10 4K30), Split-DXG uses 0x3180/81/82=01/01/10 + 0x320B=00 (M09/M11, M07/M09), and DOL2 shifts to 0x3190=01 (M02/M03). Samsung S5KHP9 (0x1B73@0x0000, 128x) enables on-chip DCG14 on M12 (4K60) & M23 (4K30) via 0x0B30=0x010F + .so SensorFusion_DCG + PD2454.json DCGHDR60/30_V2H2_LOG, plus 2x ISZ (bin=2x2: M05/10/17/29/34/36) and 4x ISZ (bin=1x1: M06/07/31).

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

排除项与陷阱：① gc1/nova327 无 com.qti.tuned.* bin、无内核传感器驱动（gc1 仅内核 I3C+MIPI-RX 专用枚举，dtbo cam-sensor-gc1@31，Camera ID 6）→ 判为辅助镜头而非主成像；② 14-bit ≠ 片上 DCG：imx06c M05/M12 与 s5khp9sp M12/M23 有 0x0112=0x0E 但无 0x3170/0x3171/0x3172 DCG 三元组、FLL=0x1E7C 并非 0x3200 基准之半 → SINGLE_STREAM（KB 红线1：跨代复用陷阱，LYT-900 的 0x3180=0x01 不能直接等同 IMX06C）；③ HP9 交错 ≠ Split-DXG：全模式无 0x0112=0x0C0C 12-bit iDCG 位、无 DCG_Type19 能力位，.so 的 SensorFusion_DCG DCGHDRRatio 表明为 DCG-HDR 交错融合；④ oem zip 仅含 SKU 属性无模式数据；⑤ nova327 M00/M01 寄存器 diff=0（仅帧率 30/90fps 不同）。

## 4. 硬件边界与极限 / Hardware Walls and Limits

Per-mode maxAnalogGain (+0x158 in vivo 416B struct) & DCG ratios verified against .bin + ARM64 .so: LYT-818 (35mm Main & 14mm Ultra): Binning/DCG HCG ceiling 256.0x (50MP Quad & 2x ISZ capped at 64.0x = ISO 50-3200); in 16x DCG (0x3182=0x10), LCG = 1-16x (ISO 50-800) + HCG = 16-256x (ISO 800-12800). S5KHP9 (85mm 200MP Periscope): Binning/DCG HCG ceiling 128.0x (50MP & 2x ISZ capped at 64.0x = ISO 50-3200; 4x ISZ M06/M07/M31 capped at 16.0x = ISO 50-800); s5khp9sp.so (0x52ec) computes LCG = HCG / DCGHDRRatio (4x: LCG 1-32x ISO 50-1600; 16x: LCG 1-8x ISO 50-400; HCG<=128x ISO 6400). S5KJN1 Front: 64.0x (ISO 50-3200). gc1/nova327: external V3+/VS1 companion ISP channels (0 I2C writes).

## 5. 最小验证闭环 / Minimal Verification Loop

验证闭环：① KB BABY_QUICK_INDEX 表对照（Sony DOL 标志位 0x3180/81、0x3170/71/72 三元组、红线1 跨代陷阱）；② crossModeHdrDiffs 静态 diff（M01→M02：0x0340 0x30→0x18、0x3190 0x00→0x01、0x0216 第二槽写入；M02→M04：0x0B30 0x0105→0x0102）；③ .so 字符串证据（imx06c_wide.so 含 SHDR mode height is 3072 与 Shdr mode readout time；s5khp9sp.so 含 SensorFusion_DCG DCGHDRRatio 与 HP9 frameLengthLines/lineCount/analogRegisterGain；s5kjn1.so 无 DCG 字符串）；④ strict sanity 门槛全 PASS（180/180 模式 REVIEWED、evidenceNote 全部非空且多流模式带 hex 寄存器证据）。
