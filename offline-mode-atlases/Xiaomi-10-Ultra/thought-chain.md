# Xiaomi 10 Ultra (cas) 离线逆向思维链 / Thought Chain

## 1. 现象与基线 / Phenomenon and Baseline

小米 10 Ultra（代号 cas，骁龙 865 / SM8250，HyperOS 1 OS1.0.4.0.TJJCNXM）采用早期 Qualcomm Chromatix Parameter Parser V2.0.0 容器（无末尾 CRC、0x98 64 位节表 3×<QQQ>、72B 符号表、64B streamConfiguration、80B regSetting、288B resolutionData）及 32 位 ARM vendor/lib 传感器驱动。整机 5 颗物理镜头共 21 档模式：24mm 主摄豪威 OV48C（12 档）、12mm 超广角索尼 IMX350（2 档）、48mm 2× 人像三星 S5K2L7（1 档）、120mm 5× 潜望索尼 IMX586（3 档）、前置 20MP 三星 S5K3T2（3 档）。

## 2. 逆向锚点与推理 / Anchors and Deduction

1) 主摄 OV48C（0x4843@0x300B，3-trio C-PHY）通过 .bin 寄存器差分与 32 位 ARM com.qti.sensor.ov48c_cas.so 汇编双重实锤 5 种截然不同的 HDR 管线：M01 为单帧双原生 ISO 融合 ON_CHIP_DCG12（0x3823=0x06 + 0x5002=0x96 + 0x376C=0x00，.so 0x2824 硬编码 4.4× 黄金 HCG/LCG 比率写入 0x507A–0x507D）；M07 为双流 RAW10 2 曝交错 STAGGER2（0x3823=0x84）；M08 为三流 RAW10 3 曝交错 3STG（0x3823=0xC4, 0x3828=0x03，控 0x3500/3540/3580 三路曝光）；M09/M10 为片上合成 2 曝 Staggered HDR 12-bit/14-bit（0x3823=0x84 + 0x3C00=0x0D + 0x0360=0x02/0x03，M10 在 .so 0x3464 固定 16× 长短曝比）。2) 主摄 OV48C M06 与 5× 潜望 IMX586 M02 均支持原生 8K24p 视频。

## 3. 排除路径与踩坑 / Ruled-Out Paths and Pitfalls

1) 严禁把 OV48C M09（RAW12）与 M10（RAW14）误判为单帧 DCG：二者 0x3823=0x84 且 0x3C00=0x0D，并且 .so 0x3418/0x3464 显式计算长短双快门写入 0x3501/02 与 0x3541/42，属于「片上合成 2 曝光 Staggered HDR」，仅 M01（0x3823=0x06）才是真正的单帧双原生 ISO 融合 DCG12。2) OV48C 的 HTS 基准时钟是 SCLK=115.2 MHz，而 CamX opPixelClk（889–1368 MHz）是 MIPI C-PHY 像素等效输出时钟，严禁用 LLP×H/opPixelClk 错算读出时间（必须用 H/(FLL×FPS)）。

## 4. 硬件边界与极限 / Hardware Walls and Limits

经 ARM32 反汇编实锤：1) ov48c_cas.so 对 resIndex∈{2,3,4,8}（M02/M03/M04/M08）以及 M01 的 HCG 通道放行 1.0–62.0×（0x3E00，参考 ISO 50–3100），但对 M00(48MP)/M05(240fps)/M06(8K)/M07/M09/M10/M11 及 M01 的 LCG 通道全部硬钳位 0x0F80=15.5×（参考 ISO 50–775）。2) cas_imx586.so 在 0x138C（bic r1, r3, #2）对 M00(48MP)/M02(8K) 硬钳位 AG 16×（reg=960，DG=8×），仅 M01(12MP 2×2) 放行 AG 64×（reg=1008，DG=4×）。

## 5. 最小验证闭环 / Minimal Verification Loop

全部 5 颗物理镜头 21 档模式已通过 ocs_atlas.py v2.0.0 原生解码 + sanity 硬门禁 0 报错校验 + ARM32 .so 汇编复核 + 双进程独立 Chrome 2160px 中英长图渲染一致验证。
