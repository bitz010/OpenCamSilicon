# Xiaomi 11 Ultra (star) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

小米 11 Ultra（代号 star，骁龙 888 / SM8350，HyperOS 2 OS2.0.7.0.UKACNXM）采用 Qualcomm Chromatix Parameter Parser V3.0.1（无末尾 CRC32、56B 符号表、32B 直写 VC 的 streamConfiguration）。真机实装 4 颗物理镜头共 38 档模式：24mm 主摄三星 S5KGN2（19 档，50MP 1/1.12"）、12mm 超广角索尼 IMX586（8 档）、120mm 5× 潜望索尼 IMX586（7 档）、前置三星 S5K3T2（4 档），全后置三摄均支持原生 8K24p 视频。

## 2. 逆向锚点与推理 / Anchors and Deduction

1) 主摄 S5KGN2（0x08E2@0x0000，3-trio C-PHY）三条独立硬件证据锁死三星 Smart-ISO Pro（ON_CHIP_DCG12）：M05 写入 0x021E=0x0500 + 0x0112=0x0A0C 且 LLP 翻倍至 20096（对比同芯片 M07/M08 的 0x021E=0x0400 DOL2/3）；M06 与 M17(60fps) 通过三星片上预设 0x0B30=0x0100/0x0101 启动单流 12-bit（M17 同时声明 cap=19 DCG_Type19）。2) M03（4080×3072 1×1）相对 8160×6144 物理阵列为 2× ISZ；M01（11536×8688@10fps）为 Dual-Pixel Pro 100MP 硬件双核超分。3) 5× 潜望 IMX586 M04（4000×3000 1×1）为 2× ISZ（等效 10× 240mm 无损裁切）。

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

1) 严禁跨 CMOS 厂商错套寄存器：三星 S5KGN2 绝不能用索尼 0x3172/0x3182 判断 DCG，必须对照三星 S5K 寄存器字典（0x021E=0x0500 / 0x0B30=0x0100/0101）。2) 同一 HyperOS 固件包混入了兄弟机型小米 11 Pro（代号 mars）的 3 个模块（mars_semco_s5kgn2_wide、mars_ofilm_ov13b10_ultra、mars_sunny_ov08a10_tele5x），已全部核实并剔除。3) .bin 全局标称 maxAG=64× 并不代表全模式可跑 64×，必须反汇编 .so 查真实钳位。

## 4. 硬件边界与极限 / Hardware Walls and Limits

经 ARM64 反汇编 com.qti.sensor.star_*.so 实锤：1) S5KGN2 在 .rodata@0x9C0 查表 [16, 16, 16, 16, 64, 16, 16]，导致 M00(50MP)/M01(100MP)/M02(8K)/M03(2×ISZ)/M05(DCG)/M06(DCG) 全部硬钳位 16×（参考 ISO 50–800），M07(DOL2)/M08(DOL3) 在 0x1068 同样钳位 16×，仅 M04 与 M09–M18（含 M17 60fps Smart-ISO Pro）放行 64×（ISO 50–3200）。2) 超广角与 5× 潜望双 IMX586 在 .so 中对所有 cap=4（QuadCFA_Remosaic：48MP/8K/2×ISZ）统一钳位 16×，2×2 合并模式放行 64×。

## 5. 最小验证闭环 / Minimal Verification Loop

全量 4 颗物理镜头 38 档模式已通过 ocs_atlas.py v3.0.1 原生解码 + sanity 硬门禁 0 报错校验 + AArch64 .so 汇编复核 + 独立双进程 Chrome 2160px 中英长图渲染核验。
