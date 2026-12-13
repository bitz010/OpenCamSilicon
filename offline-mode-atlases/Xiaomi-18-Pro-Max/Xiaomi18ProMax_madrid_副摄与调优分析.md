# Xiaomi 18 Pro Max madrid 副摄与调优分析

<!-- atlas18:start -->
交互图谱（本地归档 `../Xiaomi18ProMax_全镜头模式表_Astra版.html`） · 中文长图（本地归档 `../Xiaomi18ProMax_传感器模式介绍图_Astra版.png`） · English atlas（本地归档 `../Xiaomi18ProMax_Sensor_Mode_Atlas_EN_Astra.png`）

`v2_unified` · 网页默认中文，右上角切换 EN，支持 `?lang=en`。点击模式号查看原厂 `FillExposureSettings` 有序写列。第 13 列按实写 AG 端点和原厂预览标尺换算，整数按 `FCVTAS` 取整。

仅主摄 `wide_c/d`（0xBFA1）的 M06/M12/M17 有硬件 LOFIC。`0x3E12/13` 实写底码 `0x0095 = 149/128 = 1.1640625×`，M06/M12 为 LOFIC ISO 58–800，M17 为 LOFIC ISO 58–400；M11 的 16× 边界为 ISO 163 (162.5)。A/B 的 M05/M08 是 DCG+VS。
<!-- atlas18:end -->

## 结论

5 套副摄 CamX V7 `.bin` 已完整解码，模式总数 `67`。潜望 A/B 是同一颗 2.013 亿像素级传感器配置，ChipID `0x1B75`，原生阵列 `16384×12288`。超广 A 与前摄 A/B 使用同一 ChipID `0x5144`、原生阵列 `8192×6144` 的传感器配置，具体内部别名分别为 `madrid_ultra_a`、`madrid_front_a`、`madrid_front_b`。

`smartae_hardware_config.json` 的 OV51D（`0xF09`）与 HP5（`0x1096`）绑定超广和潜望。独立前摄型号没有在这批 tuned 找到，仍按 `sensorName + ChipID + 原生阵列` 标识。`madrid_sem1218s` 和 `madrid_bu24631` 是潜望 A/B 的 OIS/模块配置字符串，不能单独当作 sensor model。

## 5 套副摄正身

| 逻辑镜头 | sensorName | ChipID | 身份绑定 | I²C 地址 | 原生阵列 | PHY | 模式数 |
|---|---|---:|---|---:|---:|---|---:|
| 潜望长焦 A | `madrid_tele_a` | `0x1B75` (7029) | **HP5**（同机配置 + Q5 分档 + Samsung bank 写序） | `0x5A` | `16384×12288` | `C-PHY` | 18 |
| 潜望长焦 B | `madrid_tele_b` | `0x1B75` (7029) | **HP5**（同机配置 + Q5 分档 + Samsung bank 写序） | `0x5A` | `16384×12288` | `C-PHY` | 18 |
| 超广 A | `madrid_ultra_a` | `0x5144` (20804) | **OV51D** | `0x6C` | `8192×6144` | `D-PHY` | 13 |
| 前摄 A | `madrid_front_a` | `0x5144` (20804) | **OV51D 同 ID 候选** | `0x20` | `8192×6144` | `D-PHY` | 9 |
| 前摄 B | `madrid_front_b` | `0x5144` (20804) | **OV51D 同 ID 候选** | `0x20` | `8192×6144` | `D-PHY` | 9 |

潜望 A/B 的 `16384×12288 = 201,326,592` 像素，属于 200MP 级原生阵列。二者 M00 为 200MP 级全像素，M01 的 `8192×6144` 是约 50.33MP，另外有裁切／视频模式。

`0x1B75` 绑定 **HP5** 的依据是同机配置、Q5 分档和 Samsung `FCFC/6028/6F12` bank 写序。`ultra_a 0x5144` 绑定 **OV51D**。`front_a/b 0x5144` 保留为 **OV51D 同 ID 候选**，与 `hongkong_front_a` 的 M00/M02/M04 末值寄存器逐地址为 0 的差异对照一致，但没有把候选写成已证实独立料号。

## 全模式清单

行频 = FLL × 名义 FPS，行周期为行频的倒数，有效读出 = 主图像高度 ÷ 行频。OP 是输出时钟。VC、DT、位宽、非零起点与静态写数来自 BIN；AG 为模拟增益，DG 列区分 ABI 码与 Fill 写值。双增益以 L 为主，只有实写 H:L 达到 16:1 才列满血边界。AG-E0/E1 为独立曝光，SHDR 枚举不代表新增 AG。

### tele_a · selector v0 · 18 档

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 短图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>200MP<br>BIN 0x1120E7 | 16384×12288<br>4:3 | 7.5 | 19968<br>12820 | 96.15 kHz<br>10.4 µs<br>127.8 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>16384×12288 | — | — | — | AG<br>1–16×<br>0x0206 ← 0x0020–0x0200 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–320<br>1× 基线 ISO 20<br>16× — | 1598 写<br>FULLQUAD<br>QUADCFA · ADC 0 |
| M01<br>50MP<br>BIN 0x1122FF | 8192×6144<br>4:3 | 30.01 | 9984<br>6409 | 192.334 kHz<br>5.199 µs<br>31.944 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 102 写<br>FULLQUAD<br>QUADCFA · BINCROP43 · ADC 0 |
| M02<br>ISZ<br>BIN 0x112517 | 5888×4416<br>4:3 | 30.01 | 9984<br>6409 | 192.334 kHz<br>5.199 µs<br>22.96 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>5888×4416<br>起点 1152,864 | — | — | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 102 写<br>FULLQUAD<br>QUADCFA · INSENSORZOOM · BINCROP43 · ADC 0 |
| M03<br>SHDR<br>BIN 0x11272F | 4096×3072<br>4:3 | 30 | 6240<br>10256 | 307.68 kHz<br>3.25 µs<br>9.984 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 4,5<br>0x2B · 10b<br>4096×768 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 102 写<br>BINNING<br>NORMAL · SHDR · BINCROP43 · ONEEXPOSURE · ADC 0 |
| M04<br>LBMF<br>双曝光<br>SHDR<br>BIN 0x112947 | 4096×3072<br>4:3 | 30 | 6240<br>10256 | 307.68 kHz<br>3.25 µs<br>9.984 ms | 2035.584<br>C-PHY<br>3 trio | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 4,5<br>0x2B · 10b<br>4096×768 | — | AG-E0<br>1–256×<br>0x0E12 ← 0x0020–0x2000<br>AG-E1<br>1–256×<br>0x0E20 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>无 DG 写 | 主路 ISO 20–5120<br>短帧 ISO 20–5120<br>16× —<br>1×=20 | 113 写<br>BINNINGLBMF2<br>SHDR · LBMF · BINCROP43 · TWOEXPOSURE · ADC 0 |
| M05<br>DCG 枚举<br>BIN 0x112B5F | 4096×3072<br>4:3 | 30.01 | 20376<br>3140 | 94.231 kHz<br>10.612 µs<br>32.601 ms | 1454<br>C-PHY<br>3 trio | VC 0,1<br>0x2D · 14b<br>4096×3072 | — | VC 4,5<br>0x2B · 10b<br>4096×768 | — | AG<br>1–32×<br>0x0206 ← 0x0020–0x0400<br>H 回报 16–512× | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–640<br>1× 基线 ISO 20<br>16× — | 102 写<br>DCGCOMBINE<br>DCG · BINCROP43 · ONEEXPOSURE · VARIABLE · ADC 0 |
| M06<br>ISZ<br>BIN 0x112D77 | 4096×3072<br>4:3 | 30 | 9984<br>6410 | 192.3 kHz<br>5.2 µs<br>15.975 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | VC 4,5<br>0x2B · 10b<br>2048×384 | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 102 写<br>INSENSORZOOMQUAD<br>QUADCFA · INSENSORZOOM · BINCROP43 · ADC 0 |
| M07<br>ISZ<br>LBMF<br>双曝光<br>SHDR<br>BIN 0x112F8F | 4096×3072<br>4:3 | 30 | 9984<br>6410 | 192.3 kHz<br>5.2 µs<br>15.975 ms | 2035.584<br>C-PHY<br>3 trio | VC 2,3<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | VC 4,5<br>0x2B · 10b<br>2048×384 | — | AG-E0<br>1–64×<br>0x0E12 ← 0x0020–0x0800<br>AG-E1<br>1–64×<br>0x0E20 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>无 DG 写 | 主路 ISO 20–1280<br>短帧 ISO 20–1280<br>16× —<br>1×=20 | 113 写<br>INSENSORZOOMQUADLBMF2<br>QUADCFA · SHDR · INSENSORZOOM · LBMF · SHDRINSENSORZOOM · BINCROP43 · TWOEXPOSURE · ADC 0 |
| M08<br>SHDR<br>BIN 0x1131A7 | 4096×2560<br>8:5 | 30 | 6240<br>10256 | 307.68 kHz<br>3.25 µs<br>8.32 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 4,5<br>0x2B · 10b<br>4096×640 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 102 写<br>BINNING<br>NORMAL · SHDR · VIDEOSIZE · BINCROP169 · ONEEXPOSURE · ADC 0 |
| M09<br>DCG 枚举<br>BIN 0x1133BF | 4096×2560<br>8:5 | 30.01 | 20376<br>3140 | 94.231 kHz<br>10.612 µs<br>27.167 ms | 1454<br>C-PHY<br>3 trio | VC 0,1<br>0x2D · 14b<br>4096×2560<br>起点 0,256 | — | VC 4,5<br>0x2B · 10b<br>4096×640<br>起点 0,256 | — | AG<br>1–32×<br>0x0206 ← 0x0020–0x0400<br>H 回报 16–512× | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–640<br>1× 基线 ISO 20<br>16× — | 102 写<br>DCGCOMBINE<br>DCG · VIDEOSIZE · BINCROP169 · ONEEXPOSURE · VARIABLE · ADC 0 |
| M10<br>ISZ<br>BIN 0x1135D7 | 4096×2560<br>8:5 | 30 | 9984<br>6410 | 192.3 kHz<br>5.2 µs<br>13.313 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 2048,1792 | — | VC 4,5<br>0x2B · 10b<br>2048×320 | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 102 写<br>INSENSORZOOMRMSC<br>INSENSORZOOM · VIDEOSIZE · BINCROP169 · ADC 0 |
| M11<br>线性<br>BIN 0x1137EF | 4096×3072<br>4:3 | 60 | 6240<br>5128 | 307.68 kHz<br>3.25 µs<br>9.984 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>4096×3072 | — | VC 1<br>0x2B · 10b<br>4096×768 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 1598 写<br>BINNING<br>INTERNAL · ONEEXPOSURE · ADC 0 |
| M12<br>线性<br>BIN 0x113A07 | 4096×2560<br>8:5 | 60 | 6240<br>5128 | 307.68 kHz<br>3.25 µs<br>8.32 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 4,5<br>0x2B · 10b<br>4096×640 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 102 写<br>BINNING<br>NORMAL · VIDEOSIZE · NONE · ONEEXPOSURE · ADC 0 |
| M13<br>ISZ<br>BIN 0x113C1F | 4096×2560<br>8:5 | 60 | 9984<br>3205 | 192.3 kHz<br>5.2 µs<br>13.313 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 2048,1792 | — | VC 4,5<br>0x2B · 10b<br>2048×320 | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 102 写<br>INSENSORZOOMRMSC<br>INSENSORZOOM · NONE · ADC 0 |
| M14<br>4K120<br>BIN 0x113E37 | 4096×2304<br>16:9 | 120 | 6240<br>2564 | 307.68 kHz<br>3.25 µs<br>7.488 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 1<br>0x2B · 10b<br>4096×576 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 1598 写<br>BINNING<br>HFR · ADC 0 |
| M15<br>8K<br>ISZ<br>BIN 0x11404F | 7680×4320<br>16:9 | 30 | 9984<br>6410 | 192.3 kHz<br>5.2 µs<br>22.465 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>7680×4320<br>起点 256,912 | — | VC 1<br>0x2B · 10b<br>3840×540 | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 1598 写<br>INSENSORZOOMRMSC<br>QUADCFA · ADC 0 |
| M16<br>240fps<br>BIN 0x114267 | 1920×1080<br>16:9 | 240 | 6240<br>1282 | 307.68 kHz<br>3.25 µs<br>3.51 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>1920×1080<br>起点 64,228 | — | VC 1<br>0x2B · 10b<br>1920×270 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 1598 写<br>BINNING<br>HFR · ADC 0 |
| M17<br>480fps<br>BIN 0x11447F | 1280×720<br>16:9 | 480 | 3072<br>1302 | 624.96 kHz<br>1.6 µs<br>1.152 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | — | — | AG<br>1–128×<br>0x0206 ← 0x0020–0x1000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–2560<br>1× 基线 ISO 20<br>16× — | 1598 写<br>BINNING<br>HFR · ADC 0 |

### tele_b · selector v0 · 18 档

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 短图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>200MP<br>BIN 0x110507 | 16384×12288<br>4:3 | 7.5 | 19968<br>12820 | 96.15 kHz<br>10.4 µs<br>127.8 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>16384×12288 | — | — | — | AG<br>1–16×<br>0x0206 ← 0x0020–0x0200 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–320<br>1× 基线 ISO 20<br>16× — | 1598 写<br>FULLQUAD<br>QUADCFA · ADC 0 |
| M01<br>50MP<br>BIN 0x11071F | 8192×6144<br>4:3 | 30.01 | 9984<br>6409 | 192.334 kHz<br>5.199 µs<br>31.944 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 102 写<br>FULLQUAD<br>QUADCFA · BINCROP43 · ADC 0 |
| M02<br>ISZ<br>BIN 0x110937 | 5888×4416<br>4:3 | 30.01 | 9984<br>6409 | 192.334 kHz<br>5.199 µs<br>22.96 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>5888×4416<br>起点 1152,864 | — | — | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 102 写<br>FULLQUAD<br>QUADCFA · INSENSORZOOM · BINCROP43 · ADC 0 |
| M03<br>SHDR<br>BIN 0x110B4F | 4096×3072<br>4:3 | 30 | 6240<br>10256 | 307.68 kHz<br>3.25 µs<br>9.984 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 4,5<br>0x2B · 10b<br>4096×768 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 102 写<br>BINNING<br>NORMAL · SHDR · BINCROP43 · ONEEXPOSURE · ADC 0 |
| M04<br>LBMF<br>双曝光<br>SHDR<br>BIN 0x110D67 | 4096×3072<br>4:3 | 30 | 6240<br>10256 | 307.68 kHz<br>3.25 µs<br>9.984 ms | 2035.584<br>C-PHY<br>3 trio | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 4,5<br>0x2B · 10b<br>4096×768 | — | AG-E0<br>1–256×<br>0x0E12 ← 0x0020–0x2000<br>AG-E1<br>1–256×<br>0x0E20 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>无 DG 写 | 主路 ISO 20–5120<br>短帧 ISO 20–5120<br>16× —<br>1×=20 | 113 写<br>BINNINGLBMF2<br>SHDR · LBMF · BINCROP43 · TWOEXPOSURE · ADC 0 |
| M05<br>DCG 枚举<br>BIN 0x110F7F | 4096×3072<br>4:3 | 30.01 | 20376<br>3140 | 94.231 kHz<br>10.612 µs<br>32.601 ms | 1454<br>C-PHY<br>3 trio | VC 0,1<br>0x2D · 14b<br>4096×3072 | — | VC 4,5<br>0x2B · 10b<br>4096×768 | — | AG<br>1–32×<br>0x0206 ← 0x0020–0x0400<br>H 回报 16–512× | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–640<br>1× 基线 ISO 20<br>16× — | 102 写<br>DCGCOMBINE<br>DCG · BINCROP43 · ONEEXPOSURE · VARIABLE · ADC 0 |
| M06<br>ISZ<br>BIN 0x111197 | 4096×3072<br>4:3 | 30 | 9984<br>6410 | 192.3 kHz<br>5.2 µs<br>15.975 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | VC 4,5<br>0x2B · 10b<br>2048×384 | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 102 写<br>INSENSORZOOMQUAD<br>QUADCFA · INSENSORZOOM · BINCROP43 · ADC 0 |
| M07<br>ISZ<br>LBMF<br>双曝光<br>SHDR<br>BIN 0x1113AF | 4096×3072<br>4:3 | 30 | 9984<br>6410 | 192.3 kHz<br>5.2 µs<br>15.975 ms | 2035.584<br>C-PHY<br>3 trio | VC 2,3<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | VC 4,5<br>0x2B · 10b<br>2048×384 | — | AG-E0<br>1–64×<br>0x0E12 ← 0x0020–0x0800<br>AG-E1<br>1–64×<br>0x0E20 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>无 DG 写 | 主路 ISO 20–1280<br>短帧 ISO 20–1280<br>16× —<br>1×=20 | 113 写<br>INSENSORZOOMQUADLBMF2<br>QUADCFA · SHDR · INSENSORZOOM · LBMF · SHDRINSENSORZOOM · BINCROP43 · TWOEXPOSURE · ADC 0 |
| M08<br>SHDR<br>BIN 0x1115C7 | 4096×2560<br>8:5 | 30 | 6240<br>10256 | 307.68 kHz<br>3.25 µs<br>8.32 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 4,5<br>0x2B · 10b<br>4096×640 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 102 写<br>BINNING<br>NORMAL · SHDR · VIDEOSIZE · BINCROP169 · ONEEXPOSURE · ADC 0 |
| M09<br>DCG 枚举<br>BIN 0x1117DF | 4096×2560<br>8:5 | 30.01 | 20376<br>3140 | 94.231 kHz<br>10.612 µs<br>27.167 ms | 1454<br>C-PHY<br>3 trio | VC 0,1<br>0x2D · 14b<br>4096×2560<br>起点 0,256 | — | VC 4,5<br>0x2B · 10b<br>4096×640<br>起点 0,256 | — | AG<br>1–32×<br>0x0206 ← 0x0020–0x0400<br>H 回报 16–512× | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–640<br>1× 基线 ISO 20<br>16× — | 102 写<br>DCGCOMBINE<br>DCG · VIDEOSIZE · BINCROP169 · ONEEXPOSURE · VARIABLE · ADC 0 |
| M10<br>ISZ<br>BIN 0x1119F7 | 4096×2560<br>8:5 | 30 | 9984<br>6410 | 192.3 kHz<br>5.2 µs<br>13.313 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 2048,1792 | — | VC 4,5<br>0x2B · 10b<br>2048×320 | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 102 写<br>INSENSORZOOMRMSC<br>INSENSORZOOM · VIDEOSIZE · BINCROP169 · ADC 0 |
| M11<br>线性<br>BIN 0x111C0F | 4096×3072<br>4:3 | 60 | 6240<br>5128 | 307.68 kHz<br>3.25 µs<br>9.984 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>4096×3072 | — | VC 1<br>0x2B · 10b<br>4096×768 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 1598 写<br>BINNING<br>INTERNAL · ONEEXPOSURE · ADC 0 |
| M12<br>线性<br>BIN 0x111E27 | 4096×2560<br>8:5 | 60 | 6240<br>5128 | 307.68 kHz<br>3.25 µs<br>8.32 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 4,5<br>0x2B · 10b<br>4096×640 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 102 写<br>BINNING<br>NORMAL · VIDEOSIZE · NONE · ONEEXPOSURE · ADC 0 |
| M13<br>ISZ<br>BIN 0x11203F | 4096×2560<br>8:5 | 60 | 9984<br>3205 | 192.3 kHz<br>5.2 µs<br>13.313 ms | 2035.584<br>C-PHY<br>3 trio | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 2048,1792 | — | VC 4,5<br>0x2B · 10b<br>2048×320 | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 102 写<br>INSENSORZOOMRMSC<br>INSENSORZOOM · NONE · ADC 0 |
| M14<br>4K120<br>BIN 0x112257 | 4096×2304<br>16:9 | 120 | 6240<br>2564 | 307.68 kHz<br>3.25 µs<br>7.488 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 1<br>0x2B · 10b<br>4096×576 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 1598 写<br>BINNING<br>HFR · ADC 0 |
| M15<br>8K<br>ISZ<br>BIN 0x11246F | 7680×4320<br>16:9 | 30 | 9984<br>6410 | 192.3 kHz<br>5.2 µs<br>22.465 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>7680×4320<br>起点 256,912 | — | VC 1<br>0x2B · 10b<br>3840×540 | — | AG<br>1–64×<br>0x0206 ← 0x0020–0x0800 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–1280<br>1× 基线 ISO 20<br>16× — | 1598 写<br>INSENSORZOOMRMSC<br>QUADCFA · ADC 0 |
| M16<br>240fps<br>BIN 0x112687 | 1920×1080<br>16:9 | 240 | 6240<br>1282 | 307.68 kHz<br>3.25 µs<br>3.51 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>1920×1080<br>起点 64,228 | — | VC 1<br>0x2B · 10b<br>1920×270 | — | AG<br>1–256×<br>0x0206 ← 0x0020–0x2000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–5120<br>1× 基线 ISO 20<br>16× — | 1598 写<br>BINNING<br>HFR · ADC 0 |
| M17<br>480fps<br>BIN 0x11289F | 1280×720<br>16:9 | 480 | 3072<br>1302 | 624.96 kHz<br>1.6 µs<br>1.152 ms | 2035.584<br>C-PHY<br>3 trio | VC 0<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | — | — | AG<br>1–128×<br>0x0206 ← 0x0020–0x1000 | 1×<br>ABI 0x0100<br>020E=100 | 主路 ISO 20–2560<br>1× 基线 ISO 20<br>16× — | 1598 写<br>BINNING<br>HFR · ADC 0 |

### ultra_a · selector v0 · 13 档

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 短图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP<br>BIN 0x98226 | 8192×6144<br>4:3 | 15 | 1016<br>6288 | 94.32 kHz<br>10.602 µs<br>65.14 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG<br>2–31×<br>0x3508/0x3509 ← 0x0200–0x1F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 100–1550<br>1× 基线 ISO 50<br>16× — | 610 写<br>FULLRMSC<br>QUADCFA · BINCROP43 |
| M01<br>线性<br>BIN 0x9843E | 4096×3072<br>4:3 | 30 | 984<br>3198 | 95.94 kHz<br>10.423 µs<br>32.02 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 4,5<br>0x2B · 10b<br>4096×768 | — | AG<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–3150<br>1× 基线 ISO 50<br>16× — | 610 写<br>BINNING<br>NORMAL · BINCROP43 |
| M02<br>纯 DCG<br>BIN 0x98656 | 4096×3072<br>4:3 | 30 | 1012<br>3162 | 94.86 kHz<br>10.542 µs<br>32.385 ms | 684.342858<br>D-PHY<br>4 lane | VC 0,1<br>0x2D · 14b<br>4096×3072 | — | VC 4,5<br>0x2B · 10b<br>1024×768 | — | H<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80<br>L<br>1–15.5×<br>0x3548/0x3549 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 354A=1<br>354B=0 354C=0 | 主路 ISO 50–775<br>HCG ISO 50–775<br>16× —<br>1×=50 | 610 写<br>DCGCOMBINE<br>DCG · BINCROP43 · ONEEXPOSURE · VARIABLE |
| M03<br>LBMF<br>双曝光<br>SHDR<br>BIN 0x9886E | 4096×3072<br>4:3 | 30 | 504<br>6348 | 190.44 kHz<br>5.251 µs<br>16.131 ms | 958.08<br>D-PHY<br>4 lane | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 4,5<br>0x2B · 10b<br>1024×768 | — | AG-E0<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00<br>AG-E1<br>1–63×<br>0x3548/0x3549 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 354A=1<br>354B=0 354C=0 | 主路 ISO 50–3150<br>短帧 ISO 50–3150<br>16× —<br>1×=50 | 610 写<br>BINNINGLBMF2<br>SHDR · LBMF · BINCROP43 · TWOEXPOSURE |
| M04<br>线性<br>BIN 0x98A86 | 4096×2560<br>8:5 | 30 | 1000<br>3198 | 95.94 kHz<br>10.423 µs<br>26.683 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 4,5<br>0x2B · 10b<br>4096×640 | — | AG<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–3150<br>1× 基线 ISO 50<br>16× — | 610 写<br>BINNING<br>NORMAL · VIDEOSIZE · BINHDR169 |
| M05<br>纯 DCG<br>BIN 0x98C9E | 4096×2560<br>8:5 | 30 | 1012<br>3162 | 94.86 kHz<br>10.542 µs<br>26.987 ms | 684.342857<br>D-PHY<br>4 lane | VC 0,1<br>0x2D · 14b<br>4096×2560<br>起点 0,256 | — | VC 4,5<br>0x2B · 10b<br>1024×640 | — | H<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80<br>L<br>1–15.5×<br>0x3548/0x3549 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 354A=1<br>354B=0 354C=0 | 主路 ISO 50–775<br>HCG ISO 50–775<br>16× —<br>1×=50 | 610 写<br>DCGCOMBINE<br>DCG · VIDEOSIZE · BINHDR169 · ONEEXPOSURE · VARIABLE |
| M06<br>线性<br>BIN 0x98EB6 | 4096×3072<br>4:3 | 60 | 504<br>3174 | 190.44 kHz<br>5.251 µs<br>16.131 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 4,5<br>0x2B · 10b<br>1024×768 | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 610 写<br>BINNING<br>NORMAL |
| M07<br>线性<br>BIN 0x990CE | 4096×2560<br>8:5 | 60 | 504<br>3174 | 190.44 kHz<br>5.251 µs<br>13.443 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 4,5<br>0x2B · 10b<br>1024×640 | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 610 写<br>BINNING<br>NORMAL · VIDEOSIZE |
| M08<br>线性<br>BIN 0x992E6 | 2880×2160<br>4:3 | 30 | 1000<br>3198 | 95.94 kHz<br>10.423 µs<br>22.514 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>2880×2160<br>起点 608,456 | — | VC 4,5<br>0x2B · 10b<br>2880×540 | — | AG<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–3150<br>1× 基线 ISO 50<br>16× — | 610 写<br>BINNING<br>INTERNAL |
| M09<br>线性<br>BIN 0x994FE | 2080×1560<br>4:3 | 30 | 1000<br>3198 | 95.94 kHz<br>10.423 µs<br>16.26 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>2080×1560<br>起点 1008,756 | — | VC 4,5<br>0x2B · 10b<br>2080×390 | — | AG<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–3150<br>1× 基线 ISO 50<br>16× — | 610 写<br>BINNING<br>INTERNAL |
| M10<br>120fps<br>BIN 0x99716 | 1920×1080<br>16:9 | 120 | 647<br>1231 | 147.72 kHz<br>6.77 µs<br>7.311 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>1920×1080<br>起点 64,228 | — | — | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 610 写<br>BINNING<br>HFR · VIDEOSIZE |
| M11<br>120fps<br>BIN 0x9992E | 1280×720<br>16:9 | 120 | 1008<br>792 | 95.04 kHz<br>10.522 µs<br>7.576 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | VC 4,5<br>0x2B · 10b<br>1280×180 | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 610 写<br>BINNING<br>INTERNAL |
| M12<br>120fps<br>BIN 0x99B46 | 1280×720<br>16:9 | 120 | 504<br>792 | 95.04 kHz<br>10.522 µs<br>7.576 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | — | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 610 写<br>BINNING<br>INTERNAL |

### front_a · selector v0 · 9 档

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 短图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP<br>BIN 0x6A999 | 8192×6144<br>4:3 | 15 | 1016<br>6288 | 94.32 kHz<br>10.602 µs<br>65.14 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG<br>2–31×<br>0x3508/0x3509 ← 0x0200–0x1F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 100–1550<br>1× 基线 ISO 50<br>16× — | 606 写<br>FULLRMSC<br>QUADCFA · BINCROP43 |
| M01<br>线性<br>BIN 0x6ABB1 | 4096×3072<br>4:3 | 30 | 1000<br>3198 | 95.94 kHz<br>10.423 µs<br>32.02 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 2,3<br>0x2B · 10b<br>4096×768 | — | AG<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–3150<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>NORMAL · BINCROP43 · ADC 0 |
| M02<br>纯 DCG<br>BIN 0x6ADC9 | 4096×3072<br>4:3 | 30 | 1012<br>3162 | 94.86 kHz<br>10.542 µs<br>32.385 ms | 684.342857<br>D-PHY<br>4 lane | VC 0,1<br>0x2D · 14b<br>4096×3072 | — | VC 2,3<br>0x2B · 10b<br>1024×768 | — | H<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80<br>L<br>1–15.5×<br>0x3548/0x3549 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 354A=1<br>354B=0 354C=0 | 主路 ISO 50–775<br>HCG ISO 50–775<br>16× —<br>1×=50 | 606 写<br>DCGCOMBINE<br>DCG · BINCROP43 · ONEEXPOSURE · VARIABLE |
| M03<br>线性<br>BIN 0x6AFE1 | 4096×2304<br>16:9 | 30 | 1000<br>3198 | 95.94 kHz<br>10.423 µs<br>24.015 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 2,3<br>0x2B · 10b<br>4096×576 | — | AG<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–3150<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>NORMAL · VIDEOSIZE · VIDEOCALL · BINHDR169 |
| M04<br>纯 DCG<br>BIN 0x6B1F9 | 4096×2304<br>16:9 | 30 | 1012<br>3162 | 94.86 kHz<br>10.542 µs<br>24.288 ms | 684.342857<br>D-PHY<br>4 lane | VC 0,1<br>0x2D · 14b<br>4096×2304<br>起点 0,384 | — | VC 2,3<br>0x2B · 10b<br>1024×576 | — | H<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80<br>L<br>1–15.5×<br>0x3548/0x3549 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 354A=1<br>354B=0 354C=0 | 主路 ISO 50–775<br>HCG ISO 50–775<br>16× —<br>1×=50 | 606 写<br>DCGCOMBINE<br>DCG · VIDEOSIZE · BINHDR169 · ONEEXPOSURE · VARIABLE |
| M05<br>线性<br>BIN 0x6B411 | 4096×2304<br>16:9 | 60 | 504<br>3174 | 190.44 kHz<br>5.251 µs<br>12.098 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 2,3<br>0x2B · 10b<br>1024×576 | — | AG<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–3150<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>NORMAL · VIDEOSIZE |
| M06<br>120fps<br>BIN 0x6B629 | 1920×1080<br>16:9 | 120 | 647<br>1231 | 147.72 kHz<br>6.77 µs<br>7.311 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>1920×1080<br>起点 64,228 | — | — | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>HFR · VIDEOSIZE |
| M07<br>120fps<br>BIN 0x6B841 | 1280×720<br>16:9 | 120 | 1008<br>792 | 95.04 kHz<br>10.522 µs<br>7.576 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | VC 2,3<br>0x2B · 10b<br>1280×180 | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>INTERNAL |
| M08<br>240fps<br>BIN 0x6BA59 | 1280×720<br>16:9 | 240 | 504<br>792 | 190.08 kHz<br>5.261 µs<br>3.788 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | — | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>HFR |

### front_b · selector v0 · 9 档

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 短图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP<br>BIN 0x6A8C1 | 8192×6144<br>4:3 | 15 | 1016<br>6288 | 94.32 kHz<br>10.602 µs<br>65.14 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG<br>2–31×<br>0x3508/0x3509 ← 0x0200–0x1F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 100–1550<br>1× 基线 ISO 50<br>16× — | 606 写<br>FULLRMSC<br>QUADCFA · BINCROP43 |
| M01<br>线性<br>BIN 0x6AAD9 | 4096×3072<br>4:3 | 30 | 1000<br>3198 | 95.94 kHz<br>10.423 µs<br>32.02 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 2,3<br>0x2B · 10b<br>4096×768 | — | AG<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–3150<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>NORMAL · BINCROP43 · ADC 0 |
| M02<br>纯 DCG<br>BIN 0x6ACF1 | 4096×3072<br>4:3 | 30 | 1012<br>3162 | 94.86 kHz<br>10.542 µs<br>32.385 ms | 684.342857<br>D-PHY<br>4 lane | VC 0,1<br>0x2D · 14b<br>4096×3072 | — | VC 2,3<br>0x2B · 10b<br>1024×768 | — | H<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80<br>L<br>1–15.5×<br>0x3548/0x3549 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 354A=1<br>354B=0 354C=0 | 主路 ISO 50–775<br>HCG ISO 50–775<br>16× —<br>1×=50 | 606 写<br>DCGCOMBINE<br>DCG · BINCROP43 · ONEEXPOSURE · VARIABLE |
| M03<br>线性<br>BIN 0x6AF09 | 4096×2304<br>16:9 | 30 | 1000<br>3198 | 95.94 kHz<br>10.423 µs<br>24.015 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 2,3<br>0x2B · 10b<br>4096×576 | — | AG<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–3150<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>NORMAL · VIDEOSIZE · VIDEOCALL · BINHDR169 |
| M04<br>纯 DCG<br>BIN 0x6B121 | 4096×2304<br>16:9 | 30 | 1012<br>3162 | 94.86 kHz<br>10.542 µs<br>24.288 ms | 684.342857<br>D-PHY<br>4 lane | VC 0,1<br>0x2D · 14b<br>4096×2304<br>起点 0,384 | — | VC 2,3<br>0x2B · 10b<br>1024×576 | — | H<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80<br>L<br>1–15.5×<br>0x3548/0x3549 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 354A=1<br>354B=0 354C=0 | 主路 ISO 50–775<br>HCG ISO 50–775<br>16× —<br>1×=50 | 606 写<br>DCGCOMBINE<br>DCG · VIDEOSIZE · BINHDR169 · ONEEXPOSURE · VARIABLE |
| M05<br>线性<br>BIN 0x6B339 | 4096×2304<br>16:9 | 60 | 504<br>3174 | 190.44 kHz<br>5.251 µs<br>12.098 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 2,3<br>0x2B · 10b<br>1024×576 | — | AG<br>1–63×<br>0x3508/0x3509 ← 0x0100–0x3F00 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–3150<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>NORMAL · VIDEOSIZE |
| M06<br>120fps<br>BIN 0x6B551 | 1920×1080<br>16:9 | 120 | 647<br>1231 | 147.72 kHz<br>6.77 µs<br>7.311 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>1920×1080<br>起点 64,228 | — | — | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>HFR · VIDEOSIZE |
| M07<br>120fps<br>BIN 0x6B769 | 1280×720<br>16:9 | 120 | 1008<br>792 | 95.04 kHz<br>10.522 µs<br>7.576 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | VC 2,3<br>0x2B · 10b<br>1280×180 | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>INTERNAL |
| M08<br>240fps<br>BIN 0x6B981 | 1280×720<br>16:9 | 240 | 504<br>792 | 190.08 kHz<br>5.261 µs<br>3.788 ms | 958.08<br>D-PHY<br>4 lane | VC 0,1<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | — | — | AG<br>1–15.5×<br>0x3508/0x3509 ← 0x0100–0x0F80 | 1×<br>ABI 0x10000<br>350A=1 350B=0<br>350C=0 | 主路 ISO 50–775<br>1× 基线 ISO 50<br>16× — | 606 写<br>BINNING<br>HFR |


## 增益、ISO、长曝光与 DCG/LOFIC

| 传感器 | 声明 maxAnalogGain | 声明 maxDigitalGain | Fill 实跑模拟 AG | Fill 片上 DG | 声明 miMaxISOSensitivity | DCG 模式 | LOFIC 模式 | ISZ 模式 |
|---|---:|---:|---|---:|---:|---|---|---|
| `madrid_tele_a` | `256.0×` | `1.0×` | `16× M00`；`32× M05/M09`；`64× M01/M02/M06/M07/M10/M13/M15`；`128× M17`；`256× M03/M04/M08/M11/M12/M14/M16` | `1×` | `12800` | `M05,M09` | `无` | `M02,M06,M07,M10,M13,M15` |
| `madrid_tele_b` | `256.0×` | `1.0×` | 同 `madrid_tele_a` | `1×` | `12800` | `M05,M09` | `无` | `M02,M06,M07,M10,M13,M15` |
| `madrid_ultra_a` | `15.9375×` | `1.00393×` | `63× M01/M03/M04/M08/M09`；其余 `15.5×` | `1×` | `12800` | `M02,M05` | `无` | `无` |
| `madrid_front_a` | `15.9375×` | `1.00393×` | `63× M01/M03/M05`；其余 `15.5×` | `1×` | `12800` | `M02,M04` | `无` | `无` |
| `madrid_front_b` | `15.9375×` | `1.00393×` | 同 `madrid_front_a` | `1×` | `12800` | `M02,M04` | `无` | `无` |

上表把 BIN/驱动声明值和 `CalculateExposure → FillExposureSettings` 实跑值严格分列。超广和前摄常规档的模拟 AG 顶为 `63×` 或 `15.5×`；M00 单列，实写 `0x0200–0x1F00`，按本机回放 Q8 码域折算为 `2–31×`，片上 DG 均为 `1×`，不能把声明字段 `15.9375×/1.00393×` 当作 Fill 峰值。Tele A/B 使用 Q5 编码，`M05/M09` 的 AG 码顶为 `0x0400`；`M04/M07` 还分别走 `0x0E12/0x0E20` 双路。Madrid 的原厂预览标尺为 HP5 `ISO 20`、超广和前摄 `ISO 50`。驱动声明 `miMaxISOSensitivity=12800` 并非回调模拟顶；HP5 `256×` 等效 `ISO 5120`，OV 路径的 `63× / 15.5×` 等效 `ISO 3150 / 775`。HP5 的 16× 是 H 的计算回报倍率，不是可独立编程 H 路的 DCG16 饱和边界。

潜望 A/B 有 DCG 模式 `M05/M09`，并有 ISZ 模式 `M02/M06/M07/M10/M13/M15`，没有 LOFIC 模式枚举。超广和前摄各自有 DCG HDR 模式，输出流为 RAW14 图像流加 RAW10 PDAF 流。三类副摄的解码结构均没有 `longCITLShiftAddr`、`longFLLLShiftAddr` 或 `maxLongCitLShift`。

## `.so` 反汇编证据

5 个 `.so` 都是 AArch64 stripped ELF，保留 `GetSensorLibraryAPIs` 导出入口。每个函数的完整反汇编、`.rodata`、readelf、`.gnu_debugdata` 和字符串证据位于 `aux_analysis/so/`。

| 传感器 | GetSensorLibraryAPIs | CalculateExposure | FillExposureSettings | FillSensorModeSwitchSettings | ExposureTimeToLineCount | ConvertTemperature |
|---|---:|---:|---:|---:|---:|---:|
| `madrid_tele_a` | `0x5eb4` | `0x402c` | `0x4d88` | `0x5804` | `0x5550` | `0x576c` |
| `madrid_tele_b` | `0x5eb4` | `0x402c` | `0x4d88` | `0x5804` | `0x5550` | `0x576c` |
| `madrid_ultra_a` | `0x5aa0` | `0x4020` | `0x4b7c` | `0x53d0` | `0x538c` | `0x57b8` |
| `madrid_front_a` | `0x5180` | `0x4020` | `0x4664` | `0x4ab0` | `0x4a7c` | `0x4e98` |
| `madrid_front_b` | `0x517c` | `0x4020` | `0x4664` | `0x4ab0` | `0x4a7c` | `0x4e98` |

`RealToRegisterGain` 没有独立导出符号，也没有同名字符串。增益函数按内联/匿名实现处理，审计 JSON 保留了每颗 DSO 的完整指令文本、API 指针表和立即数列表。

## 原厂 ISO 标定与硬件 LOFIC 边界

| 模组 | AEC 仲裁 index | 浮点偏移（文件） | float32 LE | ISO100Gain | 1× 预览 ISO | ISO 量化节点 |
|---|---:|---:|---|---:|---:|---:|
| `tele_a` | 6 | `0xA22C83` | `00 00 a0 40` | 5.0 | 20 | 31 |
| `tele_b` | 6 | `0xA1F153` | `00 00 a0 40` | 5.0 | 20 | 31 |
| `ultra_a` | 6 | `0x58FD8F` | `00 00 00 40` | 2.0 | 50 | 27 |
| `front_a` | 6 | `0x107613` | `00 00 00 40` | 2.0 | 50 | 27 |
| `front_b` | 6 | `0x10994B` | `00 00 00 40` | 2.0 | 50 | 27 |

每份 QTI `Chromatix 7.0.0` 只有一条 `aecxarbitration → ISO → previewISO100Gain`：目录 hash `0xA6D760AFE8EFA89B`，tuning index `6`，根内偏移 `+0x44`。它不是传感器 `M06`，也不是 `sensorVersion`；没有单独的 8K、200MP、LOFIC 或场景 ISO100Gain 实例。全表套用该 ROM 的预览标尺，传感器全像素 ISO 下限、Android App 档位、EXIF 与小米独立 AEC profile 覆盖不是从这条值推断的。

原版 `camera.qcom.core.so`：`0xF189A8 → 0xF189C0` 装入 `100.0f` 并除以 ISO100Gain；`SensorDevice::PublishPerFrameSensorMetaData` 在 `0xFA5EB4 / 0xFA5EB8` 执行 `(G / ISO100Gain) × 100`。整数分支 `0xFA5FF8` 是 `fcvtas w0,s0`，正值半格向上；等效 ISO 162.5 对应整数 163。浮点公式和整数分支用原始 ARM64 指令回放了 16 组输入。`GetISO100Gain @ 0xF15DC4` 另调 `GetMiISO100Gain @ 0x1052B24`，该虚调用是小米 AEC 路径；这不是把 Chromatix 根对象直接传给该函数的证据。

**18 系列硬件边界：只有 18 Pro Max `wide_c/d (0xBFA1)` 有硬件 LOFIC。** 18（venice）与 18 Pro（hongkong）主摄都为 `0xBF89`，只具备 DCG / DCG+VS，M05/M08 的 `DCGCOMBINEVERYSHORT` 和 `0x0080` 不能冒充溢出电容；18 Pro Max A/B 同样没有。

5 个副摄都没有 LOFIC。HP5 M04/M07 是 LBMF 双曝光，分别写 `0x0E12/0x0E20`，两套模式表的 M05/M09 才是纯 DCG。QTI 通用 HDR 字段与缺失的 MI_AEC 曲线详见主摄报告。

## AISP / SmartAE / Tuning

两套配置目录全量扫描得到 `128` 个文件，关键命中 `112` 个。详细文件级 SHA-256、结构化键路径、文本片段和 JSON 解析状态见 `madrid_aisp_and_tuning_audit.md` 与 `aux_gain_iso_isz_audit.json`。

`aisp.json`、`smartae_*`、`cameracustomize.json`、`cameraopt*.json`、`miSAT*`、`mialgo_*`、`tie.json`、`se_tie.json`、`sr_tie.json`、`tunning_*` 等文件已纳入扫描。配置中出现的副摄身份以 `madrid_tele_a/b`、`madrid_ultra_a`、`madrid_front_a/b` 为主，主摄 wide 的 `madrid_wide_*` 也在同一系统侧扫描结果中保留，用于 Sol-4 的上下文对照。

`aisp.json` 提供 AISP 主链和 50M 变体槽位。`smartae_AlgoType_*_evlist.json` 提供 WIDE/TELE/UW/SLAVE_LIST 的 `sensor_mode` 映射，`HDRSR` 文件把 `BinningNormal`、`ISZQUAD`、`QuardBayerMode`、`RemainingMode` 作为 ADRC 分支。全量文本没有精确命中 `aispsensormodesettings` 或 `dynamic_cg_ratio`。`aiassistae.json` 的 LOFIC 控制为关闭，`camxoverridesettings.txt` 的视频 LOFIC 开关为 1，但质量限制只指向 REAR 档位。

## 交付证据路径

- `aux_decoded_modes.json`，67 个模式的完整解码结果。
- `aux_gain_iso_isz_audit.json`，5 套副摄身份、模式归一化、增益/寄存器、`.so` API/常数/证据路径和配置全量扫描摘要。
- `madrid_aisp_and_tuning_audit.md`，配置目录逐文件扫描和关键字段命中。
- `so/madrid_tele_a.objdump.txt`、`so/madrid_tele_b.objdump.txt`、`so/madrid_ultra_a.objdump.txt`、`so/madrid_front_a.objdump.txt`、`so/madrid_front_b.objdump.txt`，5 份完整 AArch64 反汇编。

## 双语图谱验收

HTML 共 281 行、3934 格；中英文逐模式展开 562 次，按顺序核对 13,684 条 I²C 写入。镜头、模组、selector、能力、搜索、索引跳转、抽屉内切换语言与 390 px 表内横滚通过。`externalRequests: 0`，`brokenLinks: 0`。

| 2160 px 长图 | 宽 × 高 | 行 / 格 | 逐字符检查 | 两个独立 Chrome 进程共同的像素 SHA-256 |
|---|---|---|---|---|
| 中文 | 2160 × 29776 | 173 / 2422 | 54312 | `5260037bfd13ef87d257f3dd9569bfe48b20dc196de0238a0dc5976ece309bd2` |
| EN | 2160 × 29761 | 173 / 2422 | 58174 | `dad5d8aff084ddb64e272a670c4d8a1496430bf82f2a48ba64543de6877246ae` |

两版均 `hits: []`、`exactSecondRender: true`。仅合并同 selector、整表 14 列逐格一致的双供表，合并 108 对行；不表示调优文件、静态寄存器内容或 EEPROM 相同。固件前后 SHA-256 一致：167 / 167。
