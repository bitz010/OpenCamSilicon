# Xiaomi 14 Ultra (aurora) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

小米 14 Ultra（代号 aurora，骁龙 8 Gen 3 / SM8650，HyperOS 4 OS4.0.2.0.XNACNXM / Android 17）采用升级版 Qualcomm Chromatix v3.6.0（sdd=724B，slaveInfo/maxAG 偏移 +0x10 至 0x3C/0x12C，模式时序后移 +0x20）。整机 5 颗物理镜头共 109 档模式（跳过 3 个合成 TPG）：23mm 主摄索尼 LYT-900（55 档）、12mm 超广角 IMX858（12 档）、75mm 3.2× 浮动长焦 IMX858（12 档）、120mm 5× 潜望 IMX858（20 档）、前置 OV32B40（10 档）。

## 2. 逆向锚点与推理 / Anchors and Deduction

1) 主摄 LYT-900（0xA18A@0x0016）静态寄存器精准区分四类高动态/低噪管线：8 档 4× ON_CHIP_DCG14（M07/13/20/22[4K60]/33/39/46/48[4K60]，0x3170=0x01, 0x3172=0x04）、3 档 16× ON_CHIP_DCG14（M21/M23[4K60]/M51[4K24]，0x3170=0x01, 0x3172=0x10，.so persist.vendor.camera.LYT900.DCG1_16 互证）、4 档 3 曝光 RAW14 STAGGER3_DOL3（M09/15/35/41，0x3180=0x01, 0x3181=0x01）、4 档 LYTIA LN2 低噪 CMS 14-bit（M05/11/31/37，0x3144=0x01）。2) 前置豪威 OV32B40 M07 实锤 0x3823=0x84 + 0x3541/42 短快门，为 2 曝光 STAGGER2_DOL2。

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

1) 严守同 CMOS 厂商寄存器边界：索尼 0x3170/0x3172 仅用于 LYT-900，豪威 OV32B40 独立以 0x3823/0x3541 判定，零跨厂商串用。2) 排除了 LYT-900 全部 26 档纯线性 RAW14（0x3170=0x00，包括 12 档 2× ISZ 与 5 档 50MP/8K 14-bit Remosaic）被误标为 DCG14。3) 排除了三颗 IMX858 全部 10-bit 模式的伪 DCG 猜想。

## 4. 硬件边界与极限 / Hardware Walls and Limits

LYT-900 全局与 binned/DCG HCG 上限 64.0×（参考 ISO 50–3200；DCG 4× LCG ≤16× / ISO 800，DCG 16× LCG ≤4× / ISO 200），50MP/8K Quad 与 2× ISZ 硬钳位 16.0×（ISO 50–800）。三颗 IMX858 模块标称 22.38×、部分 binned 档位声明 32.0×，全部 2× ISZ（5× 潜望 8 档等效 10×、超广角 2 档）硬钳位 8.0×（ISO 50–400）。前置 OV32B40 全 10 档上限 15.9×（ISO 50–795）。

## 5. 最小验证闭环 / Minimal Verification Loop

通过全新三段清零接力器 ocs_relay.py（18m57s 端到端盲测）+ HyperOS 4 v3.6.0 原生解码 + ocs_atlas.py sanity --strict-final（含 LENS_LABEL_MISSING 与 FULLRES_QUAD_MISLABELED_SINGLE 0 errors）+ 双进程 Chrome 2160px 中英双语长图一致性核验。
