**JohnTheFarm3r 的补丁只在 SEMCO 主摄的 M04、M26，把 `CalculateExposure` 本次计算使用的 ADRC 比例强制为 `16.0`。** 原厂代码已经支持 2～16；补丁固定了工作点。它没有提高模拟增益上限、延长曝光、改写 OTP 标定，也没有给 `0x3588` 增加 LOFIC 写入。M15 虽然同属 RAW14 DCG，仍走原厂算法，是最好的对照组。原厂 ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so`) · John 版 ELF (`corpus/sony/x17u_all_lenses/odm_bins/dcg16_nezha_main/root/odm/lib64/camera/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so`)

**本次连接的 nezha 正在运行 `OS4.0.4.0.XPACNXM`，相机 provider 实际映射的是原厂 SEMCO 文件。** 我从 PID `20299` 的 `/proc/20299/map_files/750cc14000-750cc18000` 算得原厂 SHA-256，并核对了映射 inode。手机上的 John 模块有 `disable` 标记。Camera9 的 `payload/sensor.so` 是第三个二进制，针对 M05 有独立控制分支，哈希也不同。本次做了实机只读核验，未切换模块或采集补丁开关两组 RAW，因此不能把当前画面归因于 John 版。Camera9 绑定目标 (`corpus/sony/x17u_all_lenses/hal_modules/x17_camera9_os4/daemon.sh:230`) · Camera9 载荷 (`corpus/sony/x17u_all_lenses/hal_modules/x17_camera9_os4/payload/sensor.so`)

## 一、主摄逐字节结果

【二进制实锤】两文件均为 **51,864 字节**，全文件共 **34 个字节不同**。下表覆盖全部差异。偏移均为文件偏移，本样本中两处代码偏移也等于 ELF 相对 VA。

| 文件偏移 | 原厂 → John 版，小端字节 | 作用 |
|---|---|---|
| `0x00D0–00D1` | `F8 38` → `20 3A` | RX `PT_LOAD.p_filesz` 从 `0x38F8` 扩到 `0x3A20` |
| `0x00D8–00D9` | `F8 38` → `20 3A` | 同段 `p_memsz` 同步扩展，新增代码落入可执行映射 |
| `0x4198–419B` | `20 21 2B 1E` → `1A 0E 00 14` | `fcmp s9,s11` → `b 0x7A00` |
| `0x7A00–7A0F` | 原全零 → `7F 12 00 71 A0 00 00 54 7F 6A 00 71 60 00 00 54` | 比较 `w19==4`、`w19==26`，任一命中跳到 `0x7A18` |
| `0x7A10–7A1F` | 原全零 → `20 21 2B 1E E2 F1 FF 17 09 10 26 1E 5B F2 FF 17` | 未命中则补做原比较并回 `0x419C`；命中则 `fmov s9,#16` 并跳到 `0x4388` |

新增区占 32 字节，其中 26 字节由零变为非零，故总数是 `4 + 4 + 26 = 34`。两版连 GNU build-id 都相同，辨别装载版本应使用完整 SHA-256。原厂 ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so`) · John 版 ELF (`corpus/sony/x17u_all_lenses/odm_bins/dcg16_nezha_main/root/odm/lib64/camera/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so`)

| SEMCO 文件 | SHA-256 |
|---|---|
| 原厂，也是本次 provider 实际映射 | `67825267b6ffbf7b8126cab4e28dd504807c59d6ad8d13727381e04160370b6b` |
| John `dcg16_nezha_main` | `6f7e2702c1bc89e90dc3cb8baebe218700e3ccfa067c1c3b38e2d76dfef84ca3` |
| 手机及本地 Camera9 `payload/sensor.so` | `97670c1d36cb8c9d97ce7b9efd6da4e5a5436c3179ea44b629153d613f2409ea` |

### `16.0` 如何到达模拟增益寄存器

【二进制＋固件实锤】`0x406C` 从 `[x1+0x18]` 取模式号。`0x40AC–40C0` 用掩码 `0x340680D0` 选入 M04/06/07/15/17/18/26/28/29。`0x418C` 读 `[x0+0x6C]`，原厂将其限制在 2～16。`[x0+0x78]` 则提供独立的 `sensorCGRatio`。这两个量在原厂日志中分别显示为 `ADRC` 和 `sensorCGRatio`。OTP 回调 `ConvertSensorCGRatio@0x7160` 完整保留，其缺省 CG 比例约为 **5.45**，与补丁的 **16.0** 含义不同。SEMCO 驱动 (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so`) · OS4 CamX core (`corpus/xiaomi/os4/odm_unpacked/lib64/hw/camera.qcom.core.so`)

对 M04/M26 的正常正值输入，沿 `CalculateExposure → CamX FillExposureArray → FillExposureSettings`，按当前基础地址表和已实测的模拟通道映射，可还原为下式。`Q` 是驱动的分段向下量化，`G` 是请求增益，`C` 是该模组的 `sensorCGRatio`。

```text
R       = 原厂 clamp(ADRC, 2, 16)，John 固定为 16
A_HCG   = clamp(Q(G), 1, 15.9375)
A_LCG   = clamp(Q(max(R × A_HCG, C) / C), 1, 63.75)

0x3548:49 ← Q8(A_HCG)     Calculate 输出 +0x04 → Fill 输入 +0x08
0x3508:09 ← Q8(A_LCG)     Calculate 输出 +0x14 → Fill 输入 +0x24
```

关键写点是 `0x4624`、`0x4654`、`0x47F4`。CamX 在 `0x12A17F0/0x12A1808` 搬运两路码值；驱动在 `0x5BB0/0x5C90` 从地址表取两路目的地址。这个两路分支未生成 `0x3588:89` 的第三路模拟增益记录。**因此可以检验一个具体预测**：取 `G=1`、`C=5.45`，原厂 `ADRC=2` 时两路均为 `0x0100`；John 版预期 `0x3548:49=0x0100`、`0x3508:09=0x02EC`。这是静态算例，实机应代入该颗模组的 OTP 值。`16` 不等于某个寄存器直接写 `0x1000`。CamX 搬运代码 (`corpus/xiaomi/os4/odm_unpacked/lib64/hw/camera.qcom.core.so`) · [本机既有三路映射实测](../ov50x/OV50X_FULL_CHIP_MASTER_HANDBOOK_20261209.md#L53)

| 主摄模式 | 主图像、标称帧率 | LLP / FLL | John 版行为 |
|---|---|---:|---|
| **M04** | 4096×3072 RAW14，30.058 fps | 1880 / 1699 | 强制 16 |
| **M26** | 4096×2560 RAW14，60.0806 fps | 1880 / 850 | 强制 16 |
| **M15** | 4096×2304 RAW14，30.058 fps | 1880 / 1699 | 同族，保留原厂比例 |
| **M05 / M16 / M27 / M41** | RAW14 主图＋RAW10 附加图像流 | 随模式 | 不经过新增分支 |
| **M00 / M11** | 8192×6144 RAW10，30 fps | 1296 / 2469 | 全分辨率维持原厂路径 |

用 `行时间 = 1/(fps × FLL)` 交叉核算，M04、M26 都约 **19.582 μs/行**。两者填表均取 `FLL=max(请求FLL, 积分行数+10)`。保持标称帧长时，M04 可容 **1689 行，约 33.073 ms**；M26 可容 **840 行，约 16.448 ms**。跨过这条线会要求伸长帧，不应把帧率变化算到 DCG 比例上。[主摄 43 模式表](../OV50X/ov50x_wide_i_summary.txt) · 主摄 ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so`)

**副作用有一项可从代码直接确定**：目标模式失去原厂逐请求调低 `R` 的能力。且 `0x4890` 的调试日志会重新读取原始 `[x0+0x6C]`，所以日志里可能仍显示 AE 原先请求的 ADRC，实际分配已经使用 16。高光饱和、融合交接处亮度或噪声是否变化，需要 RAW 对照；若原厂当帧已请求 16，两版按此路径应产生相同增益码。John 版计算及日志路径 (`corpus/sony/x17u_all_lenses/odm_bins/dcg16_nezha_main/root/odm/lib64/camera/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so`)

## 二、全部原厂 ELF 和曝光边界

目录实际含 **5 份原厂 ELF＋1 份 John ELF**。五份原厂 ELF 的已定义动态导出都只有 `GetSensorLibraryAPIs`。下表其余名称取自 `.gnu_debugdata` 和注册表，地址为各文件自身的相对 VA。两份主摄的关键回调同址，但 `.text` 有 **293 字节**不同；John 包只覆盖 SEMCO `wide_i` 路径。原厂及补丁目录 (`corpus/sony/x17u_all_lenses/odm_bins`)

| 原厂驱动 | API 导出 | `CalculateExposure` | `FillExposureSettings` | 时间转行数 | 模式切换 |
|---|---:|---:|---:|---:|---:|
| OV50X SEMCO `wide_i` | `73F0` | `4030` | `55D0` | `6A50` | `6A90` |
| OV50X OFILM `wide_ii` | `73F0` | `4030` | `55D0` | `6A50` | `6A90` |
| S5KHPE 长焦 | `74C0` | `4030` | `54A0` | `6690` | `6A10` |
| S5KJN5 超广 | `5DF0` | `4130` | `4A70` | `4030` | `55B0` |
| OV50M 前置 | `55A0` | `4020` | `45A0` | `4CC0` | `4D00` |

曝光上限有三个不同层次。本版 892 字节 `SensorDriverData` 的全局控制块可读出默认 AG/DG、垂直余量和最大行数；模式和回调可以另行限幅。手机 `dumpsys media.camera -v 2` 又给出了下列 Android 与小米私有接口上限。**私有元数据是声明值，本次没有进行数十秒的长曝光测量。** 原始模式固件 (`corpus/sony/x17u_all_lenses/odm_bins`) · CamX `GetMaxLineCount` (`corpus/xiaomi/os4/odm_unpacked/lib64/hw/camera.qcom.core.so`)

| 镜头 / 实机 HAL ID | 固件默认最大 AG / DG | 默认垂直余量 / 最大积分行数 | Android 曝光上限 | 小米私有曝光上限 |
|---|---:|---:|---:|---:|
| OV50X 主摄 / 2 | 255× / 1× | 10 / 12,111,182 | 1 s | 179.744 s |
| S5KHPE 长焦 / 4 | 128× / 1× | 74 / 10,619,000 | 1 s | 36.207 s |
| S5KJN5 超广 / 3 | 160× / 1× | 40 / 16,777,175 | 1 s | 99.912 s |
| OV50M 前置 / 1 | 15.9375× / 1× | 32 / 16,777,199 | 1 s | 111.684 s |

### S5KHPE 长焦：DCG 选择与双路 AEB 有不同的写表入口

【二进制／固件实锤】**M00** 是 16320×12288 RAW10、7.5 fps，LLP/FLL `16832/13941`，约 **9.564 μs/行**。**M06** 是 4080×3072 RAW14、30.05 fps，`9152/6400`，约 **5.200 μs/行**；**M28** 是 4080×2560 RAW14、60.13 fps。主图明确声明 RAW14 的是 **M06/07/17/18/23/28/29**。M24 的 `FCFC=4000` 页写 `0270=2D2D、0272=2D10`，流描述却报 RAW10，必须以线上 CSI DT 定案。HPE 模式固件解码 (`corpus/sony/x17u_all_lenses/decoded/s5khpe_tele_i_full.json`)

- **DCG 路径。** M06/07/17/18/23/24/28/29/36 进入 `Fill@0x55F0`。`fillIn+0x140` 的 `hcgLcgInfo==2` 时生成 `0x0722←0x0100`，其余值生成 `0x0400`。随后写 `0x020A←0`、`0x0202←CIT`、`0x0204←AG`。这条路径能定位一个二选一控制，不能从 `0100/0400` 推出 1×/4× 物理比例。SDD 里另有 `0226/0206`，但本分支实际取 `+0x33C/+0x344` 两个地址槽。HPE ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_semco_s5khpe_tele_i.so`)
- **增益与曝光。** 正常请求的模拟码以 **32 码/倍**量化。M00/06/12/17/23/28 的计算上限为 **16×**；M04/05/15/16/22/27/32/34/35 有 **256×** 计算分支，其余普通分支为 **64×**。M07/18/24/29 尤其要保留原逻辑：请求 `>16×` 时回落到 **8×**，而 `8<G≤16` 时生成码与回算增益的 8× 限幅可能分离。单改一个浮点常量会使传感器码与 ISP 增益分摊失配。长帧 `FLL≥65536` 时，该驱动使用右移 8 位和 12 行补偿。HPE ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_semco_s5khpe_tele_i.so`)
- **【高概率可验证方案】** 手动双路先用 **M05**。M05/10/16/21 的 AEB/LBMF 路径生成两套 `CIT/AG`，分别是 `0E10/0E12`、`0E26/0E28`；四槽分支还使用 `0E3C/0E3E`、`0E52/0E54`。在 `Calculate@0x4030` 分别提供请求并核对这两套记录，可以验证独立增益。若目标是**同次曝光的高比例 DCG**，应在 M06 追 `hcgLcgInfo→0722` 和实际 RAW 响应。M00 的 200MP 路径尚无第二路同曝光输出证据。HPE ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_semco_s5khpe_tele_i.so`) · [HPE 模式表](../../Samsung/S5KHPE/s5khpe_tele_i_summary.txt)

### S5KJN5 超广：RAW12 与双 RAW10 要分别验证

【官方规格实锤】三星明确区分 JN5 的 Smart-ISO HDR 和低照度 DSG：前者利用不同转换增益形成 HDR，后者把单次曝光的模拟信号放大两次再转换。官方材料确认芯片能力，但没有给出本机模式号、可编程比例或寄存器地址。citeturn167889view0

- **【固件实锤】** **M00** 是 8192×6144 RAW10、12 fps，`9600/8000`，约 **10.417 μs/行**。**M03/07/14** 主图是 RAW12，分别输出 4096×3072、4096×2560、4096×2304，三者均为 `9568/3204`、30.06 fps。**M02/M05** 则声明两路完整 RAW10 图像流，各有独立曝光行数和增益输入。[JN5 模式表](../../Samsung/S5KJN5/s5kjn5_ultra_i_summary.txt)
- **【二进制实锤】** `Calculate@0x4130` 的普通路径为 `AGcode=floor(32×clamp(G,1,C))`。M00 的 `C=16`，M03/07/14 为 **20**，其余为 **160**。这三个 RAW12 模式的 `20` 是模拟增益上限。普通写表由 `0x5048/0x5064` 取地址，生成 `0202←CIT`、`0204←AG`。长帧 `FLL≥65536` 时采用右移 **7** 位、FLL 加 **16**，`0702/0704←0700`，与 HPE 的实现不同。JN5 ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_ofilm_s5kjn5_ultra_i.so`)
- **【高概率可验证方案】** 手动双路可直接利用 M02/M05 的分支 `0x415C–416C`。两路独立量化，`Fill@0x4C4C` 分别取行数和增益，生成长路 `0E10/0E12`、短路 `0E1C/0E1E`，各自帧长条目为 `0E14/0E20`。先固定两路 CIT 相同，再单独改变一路 AG，分别采集两条 VC。这个试验能验证独立寻址；要判定同次曝光的 DSG，还需在 M03/07/14 上取得读出或时域证据。M00 全分辨率仅声明 RAW10。JN5 ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_ofilm_s5kjn5_ultra_i.so`) · JN5 固件 (`corpus/sony/x17u_all_lenses/decoded/s5kjn5_ultra_i_full.json`)

### OV50M 前置：M03 已有可计算的双路比例

【二进制／固件实锤】8 个模式中，**M03 是唯一明确声明 RAW14 的模式**：4096×2304、30 fps。**M00** 为 8192×6144 RAW10、11.5 fps；**M06** 为 1920×1080 RAW10、120.2 fps。M03 描述符为 `HTS/FLL=768/3124`，初始化寄存器却写 `768/3129`；M00 也有 `13040` 对 `12512` 的 FLL 差异。算实际快门时应读取生效帧的 `3840:380E:380F` 和帧周期。OV50M 固件 (`corpus/sony/x17u_all_lenses/decoded/ov50m_front_i_full.json`)

- `Calculate@0x4050–407C` 明确计算 **`R=max(ADRC,2.5)`**。两路量化前目标为 `min(G,15.9375/R)` 与 `min(G×R,15.9375)`，各自量化、限幅，传感器数字增益均为 1×。M03 的两套 CIT 基址为 `3500/3540`，AG 基址为 `3508/3548`，DG 基址为 `350A/354A`。这颗芯片的 HCG/LCG 物理命名仍需本机单路阶跃确认，不能直接套 OV50X 的命名。OV50M ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_sunny_ov50m_front_i.so`)
- 回调的模拟增益上限为 **M00/M04 7.96875×，M01/M02/M05 63.75×，M03/M06/M07 15.9375×**。M04 的模式描述另报 15.9375×，所以只改描述符不能解除回调内的 7.96875× 限幅。M03 在 `fillIn+0x134` 对应路径生效时还会取 `FLL=max(3500,CIT+16)`；用初始 VTS 推算持续帧率可能出错。OV50M ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_sunny_ov50m_front_i.so`) · OV50M 模式固件 (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensormodule.nezha_sunny_ov50m_front_i.bin`)
- **【高概率可验证方案】** 三颗副摄里，前置 M03 最适合先验证手动双路比例。改点在 `0x4068–407C` 的目标分配，保留后续分段量化、Q8 编码、行数与填表。单把 `2.5` 改成 `16` 会令一条支路很快顶到 15.9375×、另一条落到 1×下限；按现有编码，两路模拟码比最高 **15.9375∶1**。M00 的全分辨率路径没有对应的双路分配分支。OV50M ELF (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_sunny_ov50m_front_i.so`)

## 三、验证顺序与硬件边界

1. **主摄先做能证伪的 A/B。** 每轮从 provider 的 `map_files` 核对完整 SHA，固定场景、光源、积分行数、请求总增益及数字增益。先取原厂 `ADRC<16`，分别记录 M04、M26 的 `3508:09 / 3548:49 / 3588:89`、FLL、RAW 黑电平、灰阶斜率和高光饱和点。M15 做模式阴性对照；原厂已经请求 16 的 M04 做算法等价对照。把同一 `requestId` 的计算码、写表码和生效帧对齐。主摄驱动 (`corpus/sony/x17u_all_lenses/odm_bins/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so`)
2. **副摄分开验“独立增益”和“同次曝光”。** 前置 M03 固定 CIT，单步改变一个 AG；长焦 M05、超广 M02 固定两槽 CIT，逐槽改变 AG 并分别取 RAW。再用短脉冲光源检验两路的曝光时间窗是否重合。对于长焦 M06 的 `0722` 和超广 M03 的 RAW12 路径，测灰阶斜率、输入折算噪声和饱和点，才能把选择位或输出位宽落实为物理转换增益。长焦模式 (`corpus/sony/x17u_all_lenses/decoded/s5khpe_tele_i_full.json`) · 超广模式 (`corpus/sony/x17u_all_lenses/decoded/s5kjn5_ultra_i_full.json`) · 前置模式 (`corpus/sony/x17u_all_lenses/decoded/ov50m_front_i_full.json`)
3. **【硬件硬墙】本次没有证据证明这三颗副摄在全分辨率下绝对做不到双增益。** 已确定的边界是：HPE 200MP、JN5 50MP、OV50M 50MP 的本版 M00 均只声明 RAW10 主图，现有曝光回调没有展示与各自低分 HDR 模式等价的第二路读出。要把结论推进到全分硬件能力，至少要同时取得全分传感器时序、CSI 的 VC/DT 或片上融合输出，以及固定曝光下的双增益响应。现阶段有证据支持的改动都可以在原厂模式、原厂时钟下验证。全镜头模式与寄存器表 (`corpus/sony/x17u_all_lenses/decoded`)
