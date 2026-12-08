# PD2242 Sony 三芯上电与接收接口

IMX989 使用 C-PHY 三组 trio，IMX758 和 IMX663 使用 D-PHY 四条数据 lane。三颗原厂上电表都请求 **26 MHz**。IMX989 单独存在时钟声明差异，`static_ctx.mclk=24`，上电路径选择名为 `26` 的父时钟，初始化表前两笔为 `0136=1a、0137=00`。移植验收应分别记录声明、父时钟选择和引脚实测频率。[传感器模块][sensor] · [初始化寄存器索引][index]

## 1. 从子驱动入口找到原表

以下地址常数为十六进制节内偏移。对这一份 `imgsensor.ko`，文件偏移等于节内偏移加节起点，`.data=0x1360`、`.rodata=0x15dc0`、`.text=0x25000`。注册数组 `imgsensor_subdrvs` 从 `.rodata+0xb6f8` 开始，前三个指针槽分别重定位到下列入口。BTF `subdrv_entry`（137564，40 字节）的 `+0x10/+0x18/+0x20` 依次为上电表指针、ops 指针、项数。表归属由 `R_AARCH64_ABS64` 目标确定。[传感器模块][sensor] · [配套基础 BTF][btf]

| 芯片 | entry / pw_seq 指针槽（.rodata） | pw_seq 目标（.data） | 项数 × 字节 | init_ctx 实体（.text）→ static_ctx（.rodata） | mode 数组（.data） |
|---|---|---|---|---|---|
| IMX989 | d5c0 / d5d0 | 075c `pw_seq` | 10 × 16 | 2c454 → d5e8 | 1da8 |
| IMX758 | d770 / d780 | 7b88 `pw_seq.819` | 10 × 16 | 2d950 → d798 | 91b8 |
| IMX663 | d920 / d930 | b2a8 `pw_seq.862` | 8 × 16 | 2e734 → d948 | c438 |

## 2. 原厂上电与下电时序

每格为 **十进制 ID 资源 = 原始 val / 上电后等待 ms / 下电等待覆盖 ms**。按列从上往下执行上电，从下往上执行下电。下电调用对应资源的 `unset`，覆盖值 0 表示沿用该项上电等待。BTF `subdrv_pw_seq_entry`（137567）按小端存四个有符号 32 位整数 `id,val,delay,delay_while_off`。资源名由匿名 HW 枚举 137542 与模块的 `hw_id_names` 双重核对，表中省略前缀 `HW_ID_`。[传感器模块][sensor]

| 步 | IMX989 | IMX758 | IMX663 |
|---:|---|---|---|
| 1 | 3 AFVDD = 3100000 / 1 / 0 | 5 AVDD1 = 1 / 1 / 0 | 5 AVDD1 = 1 / 1 / 0 |
| 2 | 5 AVDD1 = 1 / 1 / 0 | 9 MCLK = 26 / 0 / 0 | 2 DOVDD = 1800000 / 1 / 0 |
| 3 | 10 MCLK_DRIVING_CURRENT = 2 / 1 / 0 | 0 AVDD = 2800000 / 1 / 0 | 9 MCLK = 26 / 0 / 0 |
| 4 | 9 MCLK = 26 / 0 / 0 | 22 VINEN = 1 / 0 / 0 | 0 AVDD = 2800000 / 1 / 0 |
| 5 | 0 AVDD = 2950000 / 1 / 0 | 7 PDN = 1 / 0 / 20 | 1 DVDD = 1000000 / 1 / 0 |
| 6 | 1 DVDD = 1 / 1 / 0 | 1 DVDD = 1100000 / 1 / 40 | 3 AFVDD = 2800000 / 1 / 0 |
| 7 | 12 DVDD1 = 1 / 1 / 0 | 2 DOVDD = 1800000 / 15 / 0 | 10 MCLK_DRIVING_CURRENT = 2 / 1 / 0 |
| 8 | 2 DOVDD = 1800000 / 1 / 0 | 10 MCLK_DRIVING_CURRENT = 2 / 1 / 0 | 8 RST = 1 / 5 / 0 |
| 9 | 20 OISVDD = 3100000 / 3 / 0 | 3 AFVDD = 2800000 / 1 / 0 | — |
| 10 | 8 RST = 1 / 15 / 0 | 8 RST = 1 / 10 / 0 | — |

- **电源与引脚。** 普通 regulator 后端 `set_reg` 在 `.text+0x23cc…0x23e0` 把 val 同时传给 `regulator_set_voltage` 的两个电压参数，再使能。比如 AVDD 2950000 对应该后端请求 2.95 V，DOVDD 1800000 对应 1.80 V。`adaptor_hw_init`（0x19cc）还会按板上可用资源注册 pinctrl 后端。AVDD1、989 的 DVDD/DVDD1、VINEN、PDN、RST 等项的原始值 1 要结合各自板级资源解释，单凭表无法给这些电源赋予电压或推出引脚极性。[传感器模块][sensor]
- **时钟与驱动强度。** `set_mclk`（0x20e8）对 val=26 走 0x21b4 分支，经 `clk_names[5]="26"` 和 0x2260 的 `clk_set_parent` 选源。三颗的 ID 10 均为 2，已注册的 `set_state_div2`（0x2744）右移一位，选择 `state_names[1]="mclk_2mA"`。下节的 `isp_driving_current` 是另一个字段。[传感器模块][sensor]
- **执行与计时。** `imgsensor_probe`（0x34ec…0x3524）按项数复制入口表到 `ctx_pw_seq`。`do_hw_power_on/off`（0xc14 / 0x1230）优先使用该副本，空指针回退到入口表。有资源回调才执行该步及等待。上电 0xe34…0xe94、下电 0x13d8…0x1448 把毫秒乘 1000，1～20 ms 走睡眠范围 `[d,2d]`，超过 20 ms 走 `msleep`。表内标称等待合计（上电 / 下电）为 **989 25 / 25 ms、758 30 / 89 ms、663 11 / 11 ms**。758 下电先遇 DVDD 等 40 ms，再遇 PDN 等 20 ms。若存在 ID 23 I²C 后端，框架还会在 RST 上电动作前调用其 set，在 DOVDD 下电动作前调用其 unset 并另等 2～4 ms。表内合计不含这些动作、调度和共享电源开销。[传感器模块][sensor]

## 3. 静态接口与接收端协商

`subdrv_static_ctx`（BTF 137579）的 `+0x30…+0x35` 依次为 mirror、mclk、isp_driving_current、sensor_interface_type、mipi_sensor_type、mipi_lane_num。BTF 枚举 137534、137537、137536 分别给出接口、PHY 和 lane 编码。[传感器模块][sensor] · [基础 BTF][btf]

| 芯片 | 六字节原文 | mclk 声明 / 上电请求（MHz） | ISP 驱动强度枚举原值 | 接口 / PHY 枚举 | lane 编码 → 接收端 |
|---|---|---|---:|---|---|
| IMX989 | `00 18 01 01 02 02` | 24 / 26 | 1 | MIPI(1) / MIPI_CPHY(2) | 2 → C-PHY 3 trio |
| IMX758 | `03 1a 00 01 00 03` | 26 / 26 | 0 | MIPI(1) / MIPI_OPHY_NCSI2(0) | 3 → D-PHY 4 data lanes |
| IMX663 | `00 1a 00 01 00 03` | 26 / 26 | 0 | MIPI(1) / MIPI_OPHY_NCSI2(0) | 3 → D-PHY 4 data lanes |

`common_get_info`（0x168f4）、`imgsensor_g_mbus_config`（0x5984）与接收模块的 `get_mbus_config`（0x4e8b4）可前后对读。传感器端输出 V4L2 bus type 6/5/5、lane 标志 0x4/0x8/0x8，接收端解析为 C/D/D 和 3/4/4。三颗初始化表均从 `0136=1a、0137=00` 开始。接收通道的板级顺序、极性、板上实际电源后端及 pad 电流需由对应板级连线、配置或测量补证，`isp_driving_current` 在此保留原码。[传感器模块][sensor] · [ISP7s 接收模块][rx] · [寄存器索引][index]

## 4. 逐场景 CSI 参数

每格为 **dphy_trail 原码 / mipi_pixel_rate（pixel/s）**，横线表示该芯片没有此 ID。按 `mode + 0xd8 × ID` 寻址，像素率在 `+0x34`，`mtk_csi_param`（BTF 137602，28 字节）在 `+0x90`。三颗的 `ops.get_csi_param`（槽 +0x60）均通向 `common_get_csi_param`（0x17b40），对有效 ID 复制 28 字节。[传感器模块][sensor]

| ID / 场景 | IMX989 | IMX758 | IMX663 |
|---|---|---|---|
| 0 preview | 0x00 / 1955200000 | 0x43 / 826800000 | 0x46 / 559000000 |
| 1 capture | 0x00 / 2103771428 | 0x43 / 826800000 | 0x46 / 559000000 |
| 2 normal_video | 0x00 / 1285885714 | 0x43 / 625733333 | 0x49 / 460200000 |
| 3 highspeed_video | 0x00 / 1466400000 | 0x43 / 826800000 | 0x46 / 559000000 |
| 4 slim_video | 0x00 / 1466400000 | 0x43 / 826800000 | 0x46 / 559000000 |
| 5 custom1 | 0x00 / 1279199999 | 0x41 / 998400000 | 0x46 / 559000000 |
| 6 custom2 | 0x00 / 2139428571 | 0x43 / 826800000 | 0x46 / 371800000 |
| 7 custom3 | 0x00 / 2139428571 | 0x43 / 826800000 | 0x46 / 559000000 |
| 8 custom4 | 0x00 / 1144000000 | 0x43 / 826800000 | 0x46 / 559000000 |
| 9 custom5 | 0x00 / 1955200000 | 0x43 / 826800000 | 0x46 / 559000000 |
| 10 custom6 | 0x00 / 1466400000 | 0x43 / 826800000 | 0x47 / 382200000 |
| 11 custom7 | 0x00 / 760690000 | 0x43 / 826800000 | 0x47 / 371800000 |
| 12 custom8 | 0x00 / 1955200000 | 0x43 / 826800000 | 0x47 / 202800000 |
| 13 custom9 | 0x00 / 1955200000 | 0x43 / 826800000 | 0x47 / 371800000 |
| 14 custom10 | 0x00 / 1527310000 | — | 0x47 / 371800000 |
| 15 custom11 | 0x00 / 1285885714 | — | 0x47 / 371800000 |
| 16 custom12 | 0x00 / 1279199999 | — | 0x47 / 371800000 |
| 17 custom13 | 0x00 / 1818514285 | — | 0x47 / 371800000 |
| 18 custom14 | 0x00 / 1527310000 | — | 0x47 / 200200000 |
| 19 custom15 | 0x00 / 2169142857 | — | 0x46 / 559000000 |
| 20 custom16 | 0x00 / 1955200000 | — | — |

全部 55 个场景的其余七字段均为零。块内 `+0x00/04/08/0c` 为四个 u32，依次是 `dphy_trail/dphy_data_settle/dphy_clk_settle/cphy_settle`。`+0x10/11` 为两个 u8 `legacy_phy/not_fixed_trail_settle`，`+0x14` 为 u32 `dphy_csi2_resync_dmy_cycle`，`+0x18` 为 u8 `not_fixed_dphy_settle`。逐场景 VC、DT、remap、主图和 PDAF 尺寸另见同 ID 的帧描述。[逐场景帧描述][scenes] · [场景 JSON][json]

**零值的接收行为。** ISP7s 的 `config_hw_csi`（0x4f27c）调用 `mtk_cam_seninf_get_csi_param`（0x485b0），常规路径经 `V4L2_CID_MTK_CSI_PARAM` 填充 `seninf_ctx+0x1700`。在 `mtk_cam_seninf_set_csi_mipi`（0x6cfdc）内，按三芯原始零标志运行时，C-PHY 的零 settle 选 0x16，D-PHY 的 data/clock settle 选 0x18/0。参见 0x6d700…0x6d718、0x6d838…0x6d858、0x6d8b0 起的写位域指令。当相应标志改走另一分支时，接收端还可采用板级 DT 属性值。[ISP7s 接收模块][rx]

**D-PHY trail 验算。** 在本版零标志、非零 trail 分支，0x6d99c…0x6da44、0x6dccc…0x6dd08 先求每 lane 的整数速率 `M=floor(pixel_rate × bpp / lane数 / 1000000)`，再取 `T=max(0, floor(224000/M) − dphy_trail)`，将 `ceil(T × 242000000 / 1000000000)` 的低 8 位装入接收寄存器 [15:8]。这里的减数在公式中按 ns 尺度运算，写入字段为换算后的计数。以 RAW10、四 lane、表列像素率为条件，758 preview 得 10，758 custom1 得 6，663 preview 得 22。实际接收路径应同时记录输入速率和选用的 bpp。[ISP7s 接收模块][rx]

## 5. 移植验收

| 检查点 | 通过条件 |
|---|---|
| 离线上下电回放 | 为每个 ID 注入可记录的后端，逐项比对三列的顺序、val、延时参数。反向断言 758 的 DVDD=40 ms、PDN=20 ms，另测 I²C 后端存在和缺失。 |
| 板上供电与 MCLK | 对照板级资源记录 regulator 请求或 pinctrl 状态、各路电压、RST 与 MCLK 相对时刻。989 单列静态 24、父时钟 26、引脚频率三项，取波形确认后再确定目标平台配置。 |
| 协商与逐场景读回 | 捕获 bus type、lane flags 和接收端解析值。对 21/14/20 个有效 ID 比较完整 28 字节和像素率。越界 ID 以哨兵填充输出，原厂 getter 返回 0 并保留哨兵。 |
| 收帧 | 在 758 preview/custom1、663 normal_video/custom6、989 普通与双曝光场景分别查 settle/trail 和接收错误计数。按各 ID 的帧描述逐流核对 VC、DT、尺寸、连续帧及 ECC/CRC/重同步计数增量。989 的 ID 15/16/19 应各见两条主 RAW 和两条 PDAF，IMX663 的 ID 10 主图 CSI 与 TG 均为 3040×2280。仅 ID 11、13–17 的主图 CSI 为 3040×2280，TG 为 2944×2208。 |

以上为离线提取及验收预期。当前证据覆盖驱动请求、分派及接收端计算，尚缺最终板级资源绑定和实测波形、协商日志及各流收包结果。[传感器模块][sensor] · [接收模块][rx] · [分场景帧描述][scenes]

**运行时分册交叉核对。** WB 和温度的芯片归属、地址及方向与寄存器索引相符。989/758 的 `static_ctx+0x17c` 各自给出 Gr/R/B/Gb 基址 `0b8e/0b90/0b92/0b94`，`store_wb_gain` 在 0x1b088 调用 writer，每通道右移一位后发两字节。663 四基址和 writer 槽皆为零。989 由初始化路径按静态字段使能 `0138`、回调读 `013a`。758/663 的静态温度地址均为零，各自回调显式写 `0138=01` 后读 `013a`，663 的 `pre_stream_off` 另写 `0138=00`。三颗的温度边界按各自回调，989 的 `e3 → 0x0ffffff3` 与另两颗的 `80…ff → 0` 都能从指令复核。[运行时分册 §5][runtime] · [寄存器索引][index] · [传感器模块][sensor]

[sensor]: ../analysis-20261117/firmware-snapshot/vendor_dlkm/lib/modules/imgsensor.ko
[btf]: ../analysis-20261117/kernel-vmlinux.btf
[rx]: ../analysis-20261117/vendor_dlkm_active_a/lib/modules/mtk-cam-isp7s.ko
[index]: analysis/Sony三芯_原厂寄存器索引.tsv
[scenes]: Sony_原厂55场景.md
[json]: analysis/Sony_原厂55场景.json
[runtime]: Sony_运行时功能与校准.md
