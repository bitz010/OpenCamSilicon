# Xiaomi 13 (fuxi) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

固件解包出 6 颗物理传感器模组共 45 档模式（另有 3 个合成 TPG 测试图生成器已跳过）：主摄索尼 IMX800 双供（semco/sunny，14 档，0x0008@0x0016）、超广角豪威 OV13B10（ofilm，4 档，0x0D42@0x300B）、3.2x 长焦三星 S5K3K1 双版（semco/semco，各 4 档，0x30B1@0x0000）、前置豪威 OV32C（sunny，5 档）。容器版本 qti-chromatix-v3，CRC32 全部校验通过。

## 2. 逆向锚点与推理 / Anchors and Deduction

主摄 chipID 锚点 0x0008@0x0016，位深寄存器 0x0112=0A（RAW10），全部 14 档均为 10-bit 0x2B 单/多流；HDR 档切换锚点 0x3170:0x00->0x01 与 CIT 0x0202、时序 0x0340/0x0342、短曝光 CIT 0x0224 联动，证明 M08-M11 为 DOL 时序 HDR 而非 DCG。长焦 0x0702=00 证明 S5K3K1 无片内 HDR 合并。

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

已排除误标：IMX800 M01 与 S5K3K1 M00 虽带 DAG_HDR capability 标志，但均为单流 1xRAW10 且无任何 DCG 寄存器切换（0x3170=00 / 0x0702=00），绝不可标 ON_CHIP_DCG；全表无任何 12/14-bit 模式，故无 ON_CHIP_DCG14 档；无 LOFIC 证据，全硬件仅两路增益（HCG/AG），明确标注 No hardware LOFIC evidence。

## 4. 硬件边界与极限 / Hardware Walls and Limits

主摄 IMX800：binned 模式 maxAG=64.0x（M03 60fps 档为 45.0704x），Quad/ISZ 模式 maxAG=16.0x；超广角 OV13B10 maxAG=15.5x；长焦 S5K3K1 maxAG=16.0x；前置 OV32C maxAG=15.9x。按 1x=ISO 50 名义参考：主摄 binned 最高约 ISO 3200，Quad 最高约 ISO 800。

## 5. 最小验证闭环 / Minimal Verification Loop

6 个模组二进制 CRC32 确定性校验通过；autoHint 与人工核验一致；SUPPLIER_PARITY 显示 wide semco==sunny 与 tele semco==semco 在全部模式下 100% 一致；sanity --strict-final 门禁通过；待实机验证项：Camera2 RAW10 采集与 I2C 寄存器回读、K_ISO 标定值。
