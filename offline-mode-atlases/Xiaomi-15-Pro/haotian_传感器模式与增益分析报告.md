# 小米 15 Pro 传感器模式与增益分析 / Xiaomi 15 Pro sensor modes and gain

**haotian · SM8750 · OS4.0.5.0.XOBCNXM · offline_only**

固件为中国区官方完整 OTA，构建指纹为 `Xiaomi/haotian/haotian:17/CP2A.260605.016/17OS4.0.261124.205007941.QCPECN.S:user/release-keys`。阶段 1 装配的 `dtbo`、`odm`、`vendor` 三个分区均匹配 payload 清单的分区哈希。阶段 2 用冻结的 826 项 SHA-256 清单复核原件。

The source is the China-region full OTA. Phase 1 verified the reconstructed DTBO, ODM and vendor partitions against the payload manifest. Phase 2 checks all 826 frozen files against the SHA-256 manifest.

板级共四个镜头位置、六个模组版本。另有 `qti_tpg0/1/2` 三套测试图发生器，排除在物理镜头统计外。

The board has four lens positions and six physical module variants. Three test-pattern generator modules are excluded from the lens counts.

## 原件与板级证据 / Source integrity and board topology

冻结清单 `SHA256SUMS.txt` 的 SHA-256 为 `d364fcf9001d36ebf250165ec3afbc86706bdbb1e9f60553653ff3a7a74eccd9`。相机 HAL 在 ODM 的 `camera.qcom.sm8750.so` 与 `camera.qcom.so`。Vendor 的 `camera.qcom.so` 指到 ODM 同名文件。阶段 1 清单中没有单独的 `camera.qcom.core.so`。

The camera HAL uses the two ODM ELF files listed below. The vendor-side path resolves to the ODM copy. The partition inventory has no separate core-named ELF.

直接从冻结的 DTB 读取 big-endian FDT 节点，并与同批次 DTS 的节点和属性逐项比对。下表给出 DFX 的 `roleID` 与板级 `cell-index` 的关联。带 `qcom,cam-i2c-sensor` 的节点直接声明 7 位 `reg`。CCI 两个节点给出控制器与 PHY 索引，I²C 探测地址由模组描述符补足。

DTB nodes were parsed from the flattened binary and cross-checked against the frozen DTS. DFX role IDs identify module variants. The direct I²C nodes declare a 7-bit address and the two CCI nodes identify the controller and PHY. The module descriptor supplies the CCI probe addresses.

| 镜头 / Lens | DFX roleID | DTBO fragment | DTS line | Cell | CSIPHY | Bus | DTBO reg |
|---|---:|---:|---:|---:|---:|---|---|
| 主摄 / Wide | 0 | 117 | 16108 | 0 | 1 | `cam_cci0`, master 1 | — |
| 5× 潜望 / Periscope | 23 | 119 | 16295 | 3 | 0 | `cam_cci1`, master 0 | — |
| 超广 / Ultra-wide | 21 | 120 | 16376 | 2 | 2 | `qupv3_se8_i2c` | 0x3D |
| 前置 / Front | 1 | 118 | 16158 | 1 | 4 | `qupv3_se9_i2c` | 0x10 |

四个节点均声明 `clock-rates=0x0124F800`（19.2 MHz）。这是板级 MCLK。表中的 `OP MHz` 来自各模式的 `outputPixelClock`。

All four nodes declare a 19.2 MHz board MCLK. The mode tables show the per-mode output pixel clock in the OP MHz column.

### 原件散列 / Frozen source hashes

| 模组 / Module | 原件 / Source | SHA-256 |
| --- | --- | --- |
| wide_a | `com.qti.sensor.haotian_ofilm_ovx9100_wide_i.so` | 5a44139e99f01061230efb2c0456b810c46c1ba753562d1a5a0a253d993f0e84 |
| wide_a | `com.qti.tuned.haotian_ofilm_ovx9100_wide_i.bin` | 8df6bd0ab6b053151551be16dd06fea2259cad4d2eb85e3f04c5c390bc3bdd96 |
| wide_b | `com.qti.sensor.haotian_semco_ovx9100_wide_ii.so` | b2b0444b49e58ccc3f999142dca56279e58d911aa76e13ccf2e99d780fabe519 |
| wide_b | `com.qti.tuned.haotian_semco_ovx9100_wide_ii.bin` | a6fd5bdc8361a7242cd2972127f51bda255f8cb4fb0ce514265ff44d4b778363 |
| tele5x_a | `com.qti.sensor.haotian_semco_imx858_tele5x_i.so` | b012a1170dda5b756414ed5963333b8260b23009b875a83f3441224f521cdf00 |
| tele5x_a | `com.qti.tuned.haotian_semco_imx858_tele5x_i.bin` | 2d87cb7f91eead67bbcc49c600acb98641a761d50d387279072af69dc060fa5d |
| tele5x_b | `com.qti.sensor.haotian_sunny_imx858_tele5x_ii.so` | 58d3f5bed63e2df6dac9a29f1eadff586ac4059add96cbc6a29d796a17dcae33 |
| tele5x_b | `com.qti.tuned.haotian_sunny_imx858_tele5x_ii.bin` | 9afddd4bf463d6a11c652db25939ce3c120f23f45ab9b7954575c6e634208b75 |
| ultra_a | `com.qti.sensor.haotian_ofilm_s5kjn1_ultra_i.so` | 888c3a9904118026b19c2fa81a5c367205aca796d546ef882094126f49dff668 |
| ultra_a | `com.qti.tuned.haotian_ofilm_s5kjn1_ultra_i.bin` | 688768c767c8026c5796cd2bf53507fdb16e3c2b8f11512bee5c9ac44dd0037e |
| front_a | `com.qti.sensor.haotian_sunny_ov32b40_front_i.so` | ad9cfdfb467883973d421479ab8663fda77df9160ed86a9a5d05d1b05ec69641 |
| front_a | `com.qti.tuned.haotian_sunny_ov32b40_front_i.bin` | dd69934f68f74dd545d3ecf536636df30852cecbba6f45f3e8a858df3f3102a4 |
| Board/HAL | `dtbo/dtbo_00_id0_rev0.dtb` | 8313676174d519a691412a0907310429c2f51d84033622aa86e17b4acf768a43 |
| Board/HAL | `dtbo/dtbo_00_id0_rev0.dts` | daebb89cca7f7b92e23460cab458ac454430f15f2bb1286e46dbaaa4f94031d1 |
| Board/HAL | `odm/etc/camera/cameradfx_config.json` | 702df61d7125786f9a9655a6cf3d8cf86623e0ff20c400377968a60d38f64b1e |
| Board/HAL | `odm/lib64/hw/camera.qcom.sm8750.so` | 6a5b7bdafce3da6176172fa6e9565d8a080154ac64a675b00d5911a4313eeaaf |
| Board/HAL | `odm/lib64/hw/camera.qcom.so` | ca8347e45ce5a2170590a16636ce83464e9619065421d2e1ec733e271a3a8740 |


## 容器、Selector 与双供差分 / Containers, selectors and suppliers

六份模组的头声明 Chromatix 5.0.0，解析器标识为 Parameter Parser V5.2.1。头部长度字段位于 `+0x1C`，文件总长等于声明主体长度加 4。尾部保存 little-endian CRC32，六份与对完整主体重算的 CRC32 逐一匹配。CRC64 在该版模组容器尾部没有存储字段。

All six sensor modules declare Chromatix 5.0.0. The outer checksum is the little-endian CRC32 after the declared body. The stored and recomputed values match in all six files. The CRC64 tuning-block keys are separate evidence.

每个 `SensorDriverData+0x144` 指向 16 字节 selector 描述符数组。逐份按头部计数遍历，只有 v0，分辨率记录跨度为 400 字节，流记录跨度为 84 字节。保留 VC 数组原顺序，每条静态记录的地址、值序列、地址宽度、数据宽度、操作及延时均独立计入比对。

Each 16-byte selector descriptor points to a 400-byte-per-mode array. There is one selector per module. The 84-byte stream records preserve their VC arrays in source order.

| 模组 / Module | Selector (modes) | Streams | Static writes | CRC32 offset | CRC32 | SHA-256 |
| --- | --- | --- | --- | --- | --- | --- |
| wide_a | v0 (32) | 68 | 14344 | 0x247861 | 0x71928EA4 | 195ea60870b1549d90da75f63ada38e7ec1f6fc32bbc8728e98d0b479d9fe3c9 |
| wide_b | v0 (32) | 68 | 14344 | 0x247865 | 0xEF86EDAF | 2ba3d4238adc316e279a4bca12c6f2721208473a9b04fbd9c9e871df170d7667 |
| tele5x_a | v0 (18) | 34 | 2338 | 0x62824 | 0x70C78442 | a29252e9225214bfa970425a8dd34550d4ea35ab2a5c2994bb115c1e1e5c2f8f |
| tele5x_b | v0 (18) | 34 | 2338 | 0x633CE | 0x5366FC07 | 3e7de06a3911cab78e9c939836a88c10d16297f8cffe875e49d0f7a804d13b8e |
| ultra_a | v0 (11) | 18 | 3066 | 0x70307 | 0x93D30D87 | ebe4fb59e5e7d180c6e07c3b988f226358b7cc49396ece1850e153e843100070 |
| front_a | v0 (8) | 10 | 2061 | 0x91535 | 0xDAF6B200 | 09474c2001a8e13a64bf6af005538800cc404c4fd534b522d09e28dad5ae1a76 |


OVX9100 双供的 32 对模式字段、静态写序列与上下电记录一致，初始化表有 53 条写入差异。IMX858 双供的 18 对模式字段与静态写序列一致，上下电记录和执行器、OIS、EEPROM 配置有差异。两个语言版本均完整保留六个模组。

The OVX9100 pair matches for all 32 modes and the power sequences. The IMX858 pair matches for all 18 modes. Wide variants differ in 53 initialization writes. Tele variants differ in power and the actuator, OIS and EEPROM components. Both atlas languages retain all six variants.

### OmniVision 静态寄存器对照 / OmniVision static register cross-check

下表记录 `resSettings` 直接出现的值。同一地址的重复值按原顺序排列。`0x5000/0x5002` 和 `0x3280` 取自 OmniVision 家族地图与 OV50X 的对照锚点，OVX9100 的位义须由本机证据闭环。

Repeated addresses are shown in source order. OV50X supplies comparison addresses. Interpretation of the OVX9100 fields depends on the Haotian records and callbacks.

| OVX9100 wide_a v0 | 0x3508 | 0x3509 | 0x3548 | 0x3549 | 0x3588 | 0x3589 | 0x5000 | 0x5002 | 0x3280 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00, M02, M03, M07, M09, M10, M14, M18, M24, M26, M30 | 0x01 | 0x00 | — | — | — | — | 0x5B | 0x00 | — |
| M01, M08, M15, M19, M21, M25, M27, M29, M31 | 0x01 | 0x00 | — | — | — | — | 0x2B | 0x00 | — |
| M04, M05, M11, M12, M16, M17, M22, M23 | 0x01 | 0x00 | 0x01 | 0x00 | — | — | 0x2B | 0x00 | — |
| M06, M13 | 0x01 | 0x00 | 0x01 | 0x00 | — | — | 0x5B | 0x00 | — |
| M20 | 0x01 | 0x00 | 0x01 | 0x00 | — | — | 0x2B | 0x41 | — |
| M28 | — | — | — | — | — | — | 0x2B | 0x00 | — |

## OVX9100：读出架构、输出与快门 / Readout, output and shutter

**要单路、已合成的 14-bit DCG RAW，原厂路径只有 M20。** 同一主摄模式在 Ofilm 和 Semco 各出现一次；32 档按模式号计，不把供应商重复计数。六个模组均没有硬件 LOFIC 的完整证据。

| 模式 / Modes | 原厂定义 | 图像输出 | 判定 / Classification |
|---|---|---|---|
| M20 | VIDEONIGHT + DCGCOMBINE | 1×RAW14 · DT 0x2D | 唯一片上合成 DCG14 / On-Chip DCG14 |
| M04/11/16/22 | Type 19 DCG | 2×RAW10 | DXG 分离双流 / Split DXG · 片上合成关闭 |
| M05/12/17/23 | SHDR | 2×RAW10 | Stagger2 · DOL2 错位双曝光，非 DCG |
| M06/13 | INTERNAL | 2×RAW10 | Quad + DOL2，非 DCG |
| M19 | VIDEONIGHT | 1×RAW14 | 普通单路 RAW14，非 DCG |
| M01/08/15/21/25/27/28/29/31 | 普通、视频或 HFR | 1×RAW10 | 单路，无合成 |
| M00/02/03/07/09/10/14/18/24/26/30 | Quad、ISZ、全像素等 | 1×RAW10 | 单路，无合成 |

Per supplier: one combined mode, four split modes, six staggered exposures, one ordinary RAW14 mode and twenty single-stream RAW10 modes. `IMAGE_SHORT` is a stream identifier. Neither the stream name nor separate driver writes establish two different physical integration windows.

### 同画幅对照 / Matched geometry

以 M20 为参照，按原始顺序逐项比较 451 条地址与数据，不去重。四档分离模式与 M20 共用 `0x3823=06`、`3506/3546/3586=59`、`350D=01`、LLP 1912、FLL 1306。`3700–37F6` 的 50/50 个地址、`C200–CA19` 的 162/162 个地址均一致。96.45%–98.67% 是写表一致率，不是硬件同快门的概率。

| 对照 M20 | M04 | M11 | M16 | M22 | M05 | M06 |
|---|---:|---:|---:|---:|---:|---:|
| 相同 / 451 | 439 | 440 | 445 | 435 | 287 | 186 |
| 差异 | 12 | 11 | 6 | 16 | 164 | 265 |
| 相同率 | 97.34% | 97.56% | 98.67% | 96.45% | 63.64% | 41.24% |

M16 与 M20 同为 4096×2560，**445/451** 条相同。六处静态差异如下；OP Clock 是另列的模式描述字段，不是第七条寄存器写入。

| M16 → M20 | 0360 | 3680 | 369A | 4547 | 5002 | 6A03 | OP Clock |
|---|---|---|---|---|---|---|---|
| 值 | 09→0B | 00→01 | 00→08 | 7A→70 | 00→41 | 00→41 | 2304.8064 MHz → 1614 MHz |

Ofilm BIN 中 M04 的 `5002/6A03` 描述符在 `0x17AD90/0x17AF18`，均指向 `0x157ED0=00`；M20 对应 `0x1E8EA0/0x1E9028`，均指向 `0x161530=41`。M20 标称 4096×2560 @30（30.035 fps）。**静态 5002=41 + 6A03=41、动态 5006=02 + 501A/B/D/E（AG×4）** 与 RAW14 流和同 CIT 同时成立。单改 `5002`，甚至连同 `6A03` 一起改，也没有切换其余静态配置、输出时钟、流描述、积分约束和动态计算。

### 固件分支与反例 / Firmware checks

| 原厂日志 | Ofilm 字符串起点 | Semco 起点 | Ofilm 引用 | Calculate 判别 |
|---|---|---|---|---|
| Stagger2 | 0x1FD8 | 0x1FD8 | 0x66C8–66CC | 0x6008–600C · 0x00823060 |
| DXG timing | 0x21FD | 0x227C | 0x68E8–68EC | 0x608C–6094 · 0x00410810 |
| DXG combine | 0x2980 | 0x2981 | 0x6FBC–6FC0 | 0x6140 · mode == 0x14 |

- `CalculateExposure@0x5DB0`：分离档在 `0x6810/0x6814` 将次路请求 `+0x14` 写到输出 `+0x40`；M20 在 `0x6EEC` 复制主积分，强制两路 CIT 相等。wide_a 原回放 153/153 组相等。相同的是行数，补偿触发后两路 AG 可以不同。
- `FillExposureSettings@0x7250`：`0x7298` 读 `+0x34`，`0x74F4–7514` 只对 M20 生成 `5006=02`。`0x7618–762C` 的掩码 `0x00D33870` 含 4 档分离、6 档 Stagger2 和 M20。`0x76AC–76F4` 由映射 `+0x35C` 写 `0x3540–42`，`0x7704/7740` 经 `+0x360/+0x364` 写 E1 AG/DG；仅 M20 在 `0x7798–77F4` 再写 `501A/501B/501D/501E`。
- 小米 `aispsensormodesettings.json` 第 26/31/36 行分别列出 dxg timing → 1 `[4,11,104,111]`、DOL2 + binning → 5 `[5,12,105,112]`、quad + DOL2 → 11 `[6,13,106,113]`。该段直接列的是 M04/11，M16/22 由 Type 19 和驱动掩码确认。
- `camera.qcom.so@0x3948F8`（PublishSOFQTimerTimeStamp）比较 `w12,#0x13`，`0x394904` 置 `isDCGMode=1`，跳过 `0x394B34–394B5C` 的非 DCG 短路 SOF 偏移计算。日志在 `0x1175E2`。`VideoNightConfigurations=6@24` 与 `8@24`、`enableDCG14bitOfflinePreview=TRUE` 说明支持夜景预览，不能证明夜景每次选 M20。

独立扰动审计固定主积分 1000 行、请求 8×/4×、转换比 Q10=5908，M20 另设 16× 补偿种子。下表为 ARM64 回调产生的写表，不是实机总线采样。请求行数为十进制，写码为十六进制。

| 模式 | E1 请求 | 3500–02 | 3540–42 | 3508/3548 | 5006 | 501A:B / 501D:E |
|---|---:|---|---|---|---|---|
| M04 | 101 | 0003E8 | 000065 | 0162/0400 | 00 | — |
| M04 | 509 | 0003E8 | 0001FD | 0162/0400 | 00 | — |
| M05 / M06 | 101 | 0003E8 | 000065 | 0800/0400 | 00 | — |
| M19 | 101 | 0003E8 | — | 0800/— | 00 | — |
| M20 | 101 或 509 | 0003E8 | 0003E8 | 1620/0800 | 02 | 5880/2000 |

M04 的 `0x3508` 经约 5.77× 转换比补偿：`8 ÷ (5908/1024) ≈ 1.387×`，量化后写 `0162`，而 M05 写 `0800`。分离档更符合共同 DCG 前端的双增益读出，不能直接把 E1 定义为极短曝光。**待实拍验证：** 固定照明、主 CIT 与双路增益，只改变次路 CIT，同步采两路原始像素和总线写码，对比未饱和区域的黑电平校正信号，判断 `0x3823=06` 时硬件是否强制同快门。

### 五颗豪威跨代对照 / Five-sensor comparison

均为十六进制；`i` 为初始化写入，`—` 为该样本无直接写入，`?` 为资料未披露。未披露不等于 00。型号及模式对应本次审计样本，不外推到其他固件。

| 传感器 · 样本 | 输出 | 3823 | 3506/3546/3586 | 350D | 5000 | 5002 | 6A03 | 5006 动态 |
|---|---|---|---|---|---|---|---|---|
| OVX9100 · 15P M04 | 10+10 | 06 | 59/59/59 | 01 | 2B | 00 | 00 | 00 |
| OVX9100 · 15P M20 | 14 | 06 | 59/59/59 | 01 | 2B | 41 | 41 | 02 |
| OVX9100 · 15P M05 | 10+10 | 84 | F8/F8/F8 | 00 | 2B | 00 | 00 | 00 |
| OVX9100 · 15P M06 | 10+10 | 84 | 78/78/78 | 01 | 5B | 00 | 00 | 00 |
| OVX9500 · 小米 17 M03 | 14 | 06 | 1B/19/98 | 01 | 2F | 71 | — | — |
| OVX9500 · 小米 17 M04 | 10+10 | 84 | F8/F8/F8 | 00 | 0F | 40 | — | — |
| OV50X · 17U M06 | 10+10 | ? | ?/5D/7C | ? | 2F | 40 | ? | ? |
| OV50X · 17U M04 | 14 | ? | ?/5D/7C | ? | 2F | 75 | ? | ? |
| OV50M · 17P/17U（17P Sunny M03） | 14 | 06 | 30i/30i/— | — | 35 | 0F | 75i | — |
| OV51D · 18PM M02/M05 | DCGCOMBINE | 06 | 5B/59/? | 01 | 2F | 71 | ? | ? |

| 样本 | 3500/3508/350A | 3540/3548/354A | 3580/3588/358A |
|---|---|---|---|
| OVX9100 分离 | 主 CIT、AG、DG | 独立写次 CIT、AG、DG | 已定义，常规 Fill 未更新 |
| OVX9100 M20 | 主 CIT、AG、DG | 复制主 CIT，另算增益 | 未更新 |
| OVX9500 DCG14 | HCG CIT、AG、DG | 不写 CIT，只写 LCG AG、DG | 已定义，未更新 |
| OVX9500 双曝光 | 主 CIT、AG、DG | 独立 CIT、AG、DG | 未更新 |
| OV50X DCG | HCG | 三路模式的 LOFIC | LCG |
| OV50M M03 | 主 CIT、AG、DG | 同主 CIT，第二组增益 | 未声明第三槽 |
| OV51D M02/M05 | ? | ? | ? |

1. **地址不能代替通道身份。** OV50X 用 `3508+3588` 配对，`3548` 给 LOFIC；OVX9100 使用 `3508+3548`。OVX9100 与 OVX9500 在 `300A` 都探测到 `5650`，两字节相同不证明 ISP/ADC 兼容。
2. **`5002 bit0` 不是全系开关。** OV50X 数据库记录 `7D→7C` 改变高光拐点；OV50M 普通 RAW10 也有 `5002=0F`。合成样本的 `41/71/75` 不能互抄。
3. **`6A03` 不独有。** OV50M 初始化 BIN `0xE2134` 地址字段 `03 6A 00 00`，值在 `0x97509`，为 `75 00 00 00`。OVX9100 的特征是 M20 里它与 `5002` 同步从 `00` 变 `41`。

跨库审计来源：pudding 双供解码、OV50X 硬件数据库、pandora Sunny OV50M BIN 与驱动反汇编、madrid 辅摄解码。原审计记录：双供静态 32/32 一致，独立扰动 96/96 通过，wide_a 2,179 组；OVX9500 两家各 25,548 条、OV50M 7,853 条地址与数据核对。上述跨库计数不并入本交付的 6,348 组回放。

**English summary.** Type 19 identifies DXG timing, not a completed merge. At `0x3823=06`, the driver programs E1 separately; only a two-stream pixel test can show whether silicon forces a common shutter. M20 alone combines both paths on-chip. Its six static changes, output clock, RAW14 descriptor, shared CIT and dynamic gain mapping must be considered together. Channel assignments, bit 0 of `5002` and the presence of `6A03` are not universal classifiers.

## 探测与 ARM64 回放 / Probe data and ARM64 replay

探测寄存器、掩码及地址来自模组内 `SlaveInfo`。两条直接 I²C 地址与 DTBO 一致。回放执行 `GetSensorLibraryAPIs`，取其 `+0x38` 和 `+0x40` 指针。Calculate 输出填入 Fill ABI，再以模组地址表还原 I²C 数据。下表地址均为目标 ELF 的 VA 或文件偏移。

The module supplies its probe values and slave addresses. The direct I²C slots match DTBO. The original API registration provided both function pointers. Fill received the Calculate result, then used the register map decoded from the same module.

| Module | Supplier | 芯片 ID @ 探测寄存器 / Mask | I²C 7 / 8 位 | SlaveInfo file offset | GetSensorLibraryAPIs | Calculate VA | Fill VA | .text end → .plt file offsets |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| wide_a | ofilm | 0x5650 @ 0x300A / 0xFFFF | 0x10 / 0x20 | 0x1573A8 | 0x9210 | 0x5DB0 | 0x7250 | 0x928C–0x9290 · 4 B |
| ultra_a | ofilm | 0x38E1 @ 0x0000 / 0xFFFFFFFF | 0x3D / 0x7A | 0x4188C | 0x6850 | 0x5DA0 | 0x5FA0 | 0x6894–0x68A0 · 12 B |
| tele5x_a | semco | 0x0858 @ 0x0016 / 0xFFFF | 0x33 / 0x66 | 0x39AF8 | 0x6F70 | 0x5CD0 | 0x6050 | 0x6FD8–0x6FE0 · 8 B |
| wide_b | semco | 0x5650 @ 0x300A / 0xFFFF | 0x10 / 0x20 | 0x1573A8 | 0x9210 | 0x5DB0 | 0x7250 | 0x928C–0x9290 · 4 B |
| tele5x_b | sunny | 0x0858 @ 0x0016 / 0xFFFF | 0x33 / 0x66 | 0x3A0D8 | 0x6F40 | 0x5CD0 | 0x6050 | 0x6FA8–0x6FB0 · 8 B |
| front_a | sunny | 0x3242 @ 0x300B / 0xFFFFFFFF | 0x10 / 0x20 | 0x554E8 | 0x7250 | 0x5CD0 | 0x61D0 | 0x7298–0x72A0 · 8 B |


回放共 `6348` 组，两个入口成功返回且执行错误为零。六份 `.text → .plt` 间距为 4–12 字节，全部为零。

All 6348 callback pairs returned success. The six .text-to-.plt gaps span 4–12 bytes and are zero-filled.

### 实写增益与 HDR 证据 / Written gain and HDR evidence

| Module | 原厂回调路径 / Replay path | Modes |
| --- | --- | --- |
| wide_a | 单路曝光编程 / One programmed exposure | M00, M01, M02, M03, M07, M08, M09, M10, M14, M15, M18, M21, M24, M25, M26, M27, M28, M29, M30, M31 |
| wide_a | DXG 分离双流 · 2×RAW10，增益目标联动 / Split DXG · 2×RAW10, coupled gain targets | M04, M11, M16, M22 |
| wide_a | Stagger2 · DOL2 错位双曝光，非 DCG / Stagger2 · SHDR, not DCG | M05, M12, M17, M23 |
| wide_a | Quad + DOL2，非 DCG / Quad + DOL2, not DCG | M06, M13 |
| wide_a | 普通单路 RAW14，非 DCG / Single RAW14, not DCG | M19 |
| wide_a | 片上合成 DCG14 · 同快门与条件补偿 / On-Chip DCG14 · shared CIT, conditional compensation | M20 |
| wide_b | 单路曝光编程 / One programmed exposure | M00, M01, M02, M03, M07, M08, M09, M10, M14, M15, M18, M21, M24, M25, M26, M27, M28, M29, M30, M31 |
| wide_b | DXG 分离双流 · 2×RAW10，增益目标联动 / Split DXG · 2×RAW10, coupled gain targets | M04, M11, M16, M22 |
| wide_b | Stagger2 · DOL2 错位双曝光，非 DCG / Stagger2 · SHDR, not DCG | M05, M12, M17, M23 |
| wide_b | Quad + DOL2，非 DCG / Quad + DOL2, not DCG | M06, M13 |
| wide_b | 普通单路 RAW14，非 DCG / Single RAW14, not DCG | M19 |
| wide_b | 片上合成 DCG14 · 同快门与条件补偿 / On-Chip DCG14 · shared CIT, conditional compensation | M20 |
| tele5x_a | 单路曝光编程 / One programmed exposure | M00, M01, M02, M03, M04, M07, M08, M09, M10, M13, M14, M15, M16, M17 |
| tele5x_a | 双流 · 单写AG / Dual-Stream · 1-Bank AG | M05, M11 |
| tele5x_a | LBMF 模式配置，回调写一路曝光 / LBMF mode setup, one exposure bank in callback | M06, M12 |
| tele5x_b | 单路曝光编程 / One programmed exposure | M00, M01, M02, M03, M04, M07, M08, M09, M10, M13, M14, M15, M16, M17 |
| tele5x_b | 双流 · 单写AG / Dual-Stream · 1-Bank AG | M05, M11 |
| tele5x_b | LBMF 模式配置，回调写一路曝光 / LBMF mode setup, one exposure bank in callback | M06, M12 |
| ultra_a | 单路曝光编程 / One programmed exposure | M00, M01, M02, M03, M04, M05, M06, M07, M08, M09, M10 |
| front_a | 单路曝光编程 / One programmed exposure | M00, M01, M03, M05, M06 |
| front_a | 独立双曝光 / Independent dual exposure | M02, M04 |
| front_a | 静态第三曝光组配置，回调写一路曝光 / Static third-bank setup, one exposure bank in callback | M07 |


`OVX9100` 的 M04/M11/M16/M22 列出 `DCG` 能力，并实写 `0x3500–0x3502` 与 `0x3540–0x3542` 两组 CIT，不能据此断言物理快门不同。M05/M12/M17/M23 列出 `SHDR`，独立改变短路输入时 `0x3548/49` 随短路动而主路保持。M19 为单路动态 RAW14。M20 枚举 `DCGCOMBINE`、两套模拟写码默认相等，并动态写两套快门。六份模组无 LOFIC 枚举与独立第三增益实写闭环。

The ratio-coupled OVX9100 modes declare DCG and write two shutter banks. The SHDR modes can vary the short gain independently. RAW14 M19 writes one dynamic gain bank. RAW14 M20 declares DCGCOMBINE and its default two analog codes track one another. No mode meets the three-part hardware LOFIC criterion.

DXG 分离双流：主路 ISO 50–3188，次路 E1 ISO 50–3188。R1–16× 约束两路目标比，在 ~5.77× 转换比下两路分别封顶。M20 的 R16 临界值对应同快门第一组增益补偿。

Split DXG writes Main ISO 50–3188 and Sec E1 ISO 50–3188. R1–16× couples the gain targets, with separate caps at a conversion ratio of about 5.77×. The M20 R16 boundary applies to its same-shutter first-bank boost.

IMX858 的 M05/M11 原生 `INTERNAL` 且有 `IMAGE_SHORT`，动态只写一组 AG，标为双流 · 单写AG。

IMX858 M05/M11 declare `INTERNAL` and `IMAGE_SHORT`. The callbacks write one dynamic AG bank, labelled Dual-Stream · 1-Bank AG.

IMX858 的 M06/M12 有 LBMF 静态 LUT 配置。该曝光回调只输出主路增益与快门，静态第二档不提供动态 ISO 区间。Sony 实写换算是 `1024/(1024 − code)`，S5KJN1 是 `code/32`，两款 OmniVision 是 `code/256`。IMX858 的 M01 在饱和时，回调报 `0x03D2`，实际下发 `0x03DF`。

The IMX858 M06/M12 include static LBMF LUTs. The replay programs one dynamic exposure bank. The written analog encoding is reciprocal for Sony, code/32 for Samsung and code/256 for OmniVision. In IMX858 M01 the callback plateaus at 0x03D2 while Fill emits 0x03DF.

E0/E1 标识寄存器组，不预设物理快门关系。OMNI 数字码以 ABI 标尺列出，实际寄存器字节由原厂 Fill 序列提供。图谱的实写抽屉展示低端、常用、高端、写码端点和能区分路径的测试工况。每个工况保留所有 Fill 写记录及顺序。

E0/E1 identify register banks, not physical shutter timing. The drawer includes full ordered writes for the endpoint, nominal and branch-discriminating test cases.

模式表第 11 列的 CIT 示例来自 `callback_fill_replay.json` 中各模式首工况（#0）的 Fill 实写快门码。示例码按各寄存器组的实际字节拼接，对应抽屉首工况的输入行数和输出序列。

Column 11 shows CIT examples assembled from the shutter register bytes actually written by Fill in each mode’s first case (#0) in `callback_fill_replay.json`. The drawer shows the corresponding requested line counts and output sequence.

OV32B40 在 `0x5D00–0x5D10` 用模式掩码 `0x94` 选择 M02/M04/M07。请求增益超过 15.9375× 时，DG 取请求增益 ÷ AG，最高 5×。主路检查在 `0x5E34–0x5E50`，次路在 `0x5F64–0x5F80`。

The OV32B40 mode check at `0x5D00–0x5D10` uses mask `0x94` for M02/M04/M07. Above a 15.9375× request, DG is request gain ÷ AG, capped at 5×. The primary and secondary checks are at `0x5E34–0x5E50` and `0x5F64–0x5F80`.

### 广角分支与转换比 / Wide exposure branches and conversion ratio

差分试验独立改变 `+0x08`，`+0x0C` 保持零填充。内存访问轨迹证实两个槽位均未被读取；次路增益和 CIT 分别来自 `+0x10/+0x14`。M05 的短路增益独立，M11 的两路目标联动。

The differential tests varied `+0x08` in isolation while `+0x0C` stayed zero-padded. Memory-access traces confirm neither slot was read, and secondary gain and CIT came from `+0x10/+0x14`, respectively. M05 varies short gain independently. M11 couples the two gain targets.

| Module | Mode | Sample | Fill AG words |
| --- | --- | --- | --- |
| wide_a | M05 | 123 | 0x0800 / 0x0400 |
| wide_a | M05 | 124 | 0x0800 / 0x0400 |
| wide_a | M05 | 125 | 0x0800 / 0x3000 |
| wide_a | M11 | 123 | 0x0162 / 0x0400 |
| wide_a | M11 | 124 | 0x0162 / 0x0400 |
| wide_a | M11 | 125 | 0x0850 / 0x3000 |
| wide_b | M05 | 123 | 0x0800 / 0x0400 |
| wide_b | M05 | 124 | 0x0800 / 0x0400 |
| wide_b | M05 | 125 | 0x0800 / 0x3000 |
| wide_b | M11 | 123 | 0x0162 / 0x0400 |
| wide_b | M11 | 124 | 0x0162 / 0x0400 |
| wide_b | M11 | 125 | 0x0850 / 0x3000 |


`Calculate input +0x6C` 为无符号 Q10，`0x5E00–0x5E3C` 接受 5318–6499，范围外回退到 `float32(5.77)`。DXG 分离双流的 E0/E1 目标比另在 `0x6284–0x63A8` 限制为 1×–16×，随后量化写码。

`Calculate input +0x6C` supplies unsigned Q10. The check at `0x5E00–0x5E3C` accepts 5318–6499 and falls back to `float32(5.77)`. Split DXG clamps the E0/E1 target ratio to 1×–16× at `0x6284–0x63A8` before gain quantization.

M19 的 Fill 写 `0x5006=0`。M20 的静态表写 `0x5002=0x41`，Fill 写 `0x5006=2`。E0、E1 的实际 AG 分别写入 `0x3508/0x3509`、`0x3548/0x3549`。`0x501A/0x501B` 与 `0x501D/0x501E` 分别写入辅助映射码（AG 原码左移两位，即 × 4）。`0x3FC0 × 4 = 0xFF00`，实际增益为 63.75×，不是 255×。默认两组 CIT 和 AG 相等。`0x6F10–0x6F50` 读取 Calculate **输出** `+0x80` 的 float32 种子。种子超过有效转换比时，E0 目标乘以种子除以转换比，至 `0x3FC0` 封顶。HAL 种子的生产位置和取值范围仍待绑定。

M19 writes `0x5006=0`. M20 has static `0x5002=0x41` and writes `0x5006=2` in Fill. E0 and E1 AG codes go to `0x3508/0x3509` and `0x3548/0x3549`. `0x501A/0x501B` and `0x501D/0x501E` hold the respective auxiliary codes (raw AG shifted left two bits, × 4). `0x3FC0 × 4 = 0xFF00` represents 63.75×, not 255×. Both banks default to equal CIT and AG. The code at `0x6F10–0x6F50` reads the float32 seed from Calculate **output** `+0x80`. Above the effective conversion ratio, E0 is multiplied by seed ÷ ratio and capped at `0x3FC0`. The production HAL seed source and permitted values remain open.

M20 在 Q10 5908、输出种子 16× 时，E0 首次在 23× 请求限幅，按 ISO100Gain = 2 换算为 ISO 1150。

At Q10 5908 with a 16× output seed, E0 first clips at a 23× request, which maps to ISO 1150 with ISO100Gain = 2.

| Module | M20 sample | Request gain | Fill E0 AG | Fill E1 AG |
| --- | --- | --- | --- | --- |
| wide_a | 126 | 22.999998092651367 | 0x3F40 | 0x16E0 |
| wide_a | 127 | 23.0 | 0x3FC0 | 0x1700 |
| wide_b | 126 | 22.999998092651367 | 0x3F40 | 0x16E0 |
| wide_b | 127 | 23.0 | 0x3FC0 | 0x1700 |


### IMX858 片上 DG 请求窗口 / IMX858 on-chip DG request window

`Calculate input +0x50` 是请求 ID。`+0x68=1` 将窗口设为 [ID, ID+1]（含两端），窗口保存在驱动状态 `0xC0C0/0xC0C8`，切换模式后继续生效。窗内且 `+0x74=0` 时，饱和请求从 `0x020E/0x020F` 实写 `0x0F00`（15×）。抓拍和窗外请求实写 `0x0100`（1×）。按 1× 基线 ISO 50，仅 DG 等效 ISO 50–750。

`Calculate input +0x50` carries the request ID. Setting `+0x68=1` seeds the inclusive [ID, ID+1] window in driver state at `0xC0C0/0xC0C8`, which persists across modes. A saturated in-window request with `+0x74=0` writes `0x0F00` (15×) at `0x020E/0x020F`. Capture and out-of-window requests write `0x0100` (1×). At a 1× baseline of ISO 50, DG alone corresponds to ISO 50–750.

请求增益还须超过该模式组的门槛。掩码 `0x575D` 对应的组为 8×（`0x5ED0–0x5EDC`），另一组为 32×（`0x6014–0x6018`，float32 `0x42000000`）。

The request must also exceed the mode group's input gain threshold. The `0x575D` resIndex mask selects 8× (`0x5ED0–0x5EDC`). The other group uses 32× (`0x6014–0x6018`, float32 `0x42000000`).

| Module | Step | Mode | Sample | Request ID | Seed flag | Capture selector | Fill DG | Fill FLL / CIT |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| tele5x_a | 0 | M05 | 43 | 100 | 1 | 1 | 0x0100 | 3148 / 1000 |
| tele5x_a | 1 | M05 | 44 | 100 | 0 | 0 | 0x0F00 | 3148 / 1000 |
| tele5x_a | 2 | M11 | 43 | 101 | 0 | 0 | 0x0F00 | 2882 / 1000 |
| tele5x_a | 3 | M17 | 36 | 102 | 0 | 0 | 0x0100 | 906 / 250 |
| tele5x_a | 4 | M17 | 37 | 200 | 1 | 0 | 0x0F00 | 906 / 250 |
| tele5x_a | 5 | M11 | 44 | 201 | 0 | 0 | 0x0F00 | 2882 / 1000 |
| tele5x_a | 6 | M05 | 45 | 202 | 0 | 0 | 0x0100 | 3148 / 1000 |
| tele5x_a | 7 | M05 | 46 | 202 | 0 | 1 | 0x0100 | 3148 / 1000 |
| tele5x_b | 0 | M05 | 43 | 100 | 1 | 1 | 0x0100 | 3148 / 1000 |
| tele5x_b | 1 | M05 | 44 | 100 | 0 | 0 | 0x0F00 | 3148 / 1000 |
| tele5x_b | 2 | M11 | 43 | 101 | 0 | 0 | 0x0F00 | 2882 / 1000 |
| tele5x_b | 3 | M17 | 36 | 102 | 0 | 0 | 0x0100 | 906 / 250 |
| tele5x_b | 4 | M17 | 37 | 200 | 1 | 0 | 0x0F00 | 906 / 250 |
| tele5x_b | 5 | M11 | 44 | 201 | 0 | 0 | 0x0F00 | 2882 / 1000 |
| tele5x_b | 6 | M05 | 45 | 202 | 0 | 0 | 0x0100 | 3148 / 1000 |
| tele5x_b | 7 | M05 | 46 | 202 | 0 | 1 | 0x0100 | 3148 / 1000 |


### 分支地址与寄存器编码 / Branch addresses and register encodings

| Wide mode | Native capability and runtime behavior |
|---|---|
| M04/11/16/22 | Split DXG · `DCG` with `IMAGE_SHORT`. Calculate couples E0 to E1, then divides by the conversion ratio before quantization. M04 samples 123–125 at 8× yield `0x0162/0x0400`, `0x0162/0x0400`, `0x0850/0x3000` when varying +0x08 and +0x10 separately. Separate CIT writes do not establish different physical shutter times. |
| M05/12/17/23 | `SHDR` with an `IMAGE_SHORT` stream. The same three probes on M05 give `0x0800/0x0400`, `0x0800/0x0400`, `0x0800/0x3000`. Each bank caps at 63.75× analog. |
| M06/13 | `INTERNAL` with an `IMAGE_SHORT` stream. M06 gives `0x0800/0x0400`, `0x0800/0x0400`, `0x0800/0x0ff0`. Both analog banks cap at 15.9375×. |
| M19 | `VIDEONIGHT` RAW14 (0x2d). Calculate outputs one exposure and Fill writes one bank. The asymmetric probes leave the output at `0x0800` with no second code. Fill writes `0x5006=0` on the baseline path. |
| M20 | `VIDEONIGHT + DCGCOMBINE` RAW14 (`0x2D`) with same-shutter dual gain + conditional compensation. Static `0x5002=0x41`. The two AG codes are equal by default and both banks use the same CIT. Calculate `0x6F10–0x6F50` scales the first target by `output +0x80 / conversion ratio` when the float32 seed exceeds that ratio. At R16 and Q10 5908, requests of 22.99999809× and 23.0× emit `0x3F40/0x16E0` and `0x3FC0/0x1700`. The first bank reaches its cap at a request equivalent to ISO 1150 on the base ISO 50 scale. Fill emits `0x5006=2` and auxiliary codes at `0x501A/1B` and `0x501D/1E`. |

The wide conversion ratio comes from Calculate input +0x6c as unsigned Q10. VAs `0x5e00–0x5e3c` accept integers 5318–6499 and fall back to float32 5.77 outside the embedded real bounds 5.193 and 6.347. M04 samples 119–122 test integers 5317, 5318, 6499, 6500 and return long codes 2128, 2352, 1936, 2128. The separate long/short target window on M04/11/16/22 is 1×–16× before quantization at `0x6284–0x63a8`. The M20 seed path uses the same validated conversion ratio and independently saturates the first analog code at `0x3fc0`. The output seed is a replay input. Its real HAL producer and allowed range remain unverified.

| Sensor | Register encoding and observed endpoints |
|---|---|
| OVX9100 | Analog at `0x3508/09` and `0x3548/49`, big-endian Q8, code `0x0100–0x0ff0` or `0x0100–0x3fc0` by mode. On the ratio-coupled path the reported effective first gain includes the conversion ratio. DG at `0x350a–0x350c` and `0x354a–0x354c` is Q10 left-aligned by 6 bits in three bytes. All observed DG codes are `0x0400` (1×). |
| S5KJN1 | Analog at `0x0204/05`, big-endian Q5, code `0x0020–0x0200` (16×) or `0x0020–0x0800` (64×). DG at `0x020e/0f`, big-endian Q8, held at `0x0100` (1×). |
| IMX858 | Analog at `0x0204/05`, big-endian Sony code with gain `1024/(1024−code)`. Calculate reaches `0x0380` (8×) or `0x03d2` (22.26087×). Fill preserves `0x0000–0x0380` in one group. Its other path decodes the Calculate code, multiplies the gain by 1.4301675977653632 and re-encodes, giving `0x0134–0x03df`. DG at `0x020e/0f` is Q8 `0x0100–0x0f00` (1×–15×). |
| OV32B40 | Analog at `0x3508/09` and, on M02/04, `0x3548/49`, big-endian Q8 `0x0100–0x0ff0`. The DG groups at `0x3510–0x3512` and `0x3550–0x3552` use the same three-byte Q10 packing as the wide. M02/04 and M07 reach `0x1400` (5×). The other modes plateau at `0x0407` (1.0068359375×). |

Both IMX858 variants reproduce 991 code units in M01 at sample 30. Calculate trace 133 returns 978 (`0x03D2`). Fill trace 134 executes the mode branch at `0x67B4`, the scale load and multiply at `0x64B4/0x64C0`, the re-encode truncation at `0x6528`, then the byte stores at `0x6668/0x668C`. The ordered I²C rows are `0x0204=0x03` and `0x0205=0xDF`. The composed code is 991, corresponding to 31.0303× in the register-code domain.

In IMX858 Calculate, `input +0x50` carries the 64-bit request ID. A `+0x68` value of 1 records the inclusive window `[ID, ID+1]`. DG may rise above 1× inside that window when `+0x74=0` and the request exceeds 8× in the `0x575D` mode mask or 32× in the other modes. Capture (`+0x74=1`) and requests outside the window emit `0x0100`. The non-Capture branch reaches `0x0F00` in continuous mode switches, equivalent to ISO 750 on the base ISO 50 scale when counting digital gain alone. M05/M11 declare `INTERNAL` and carry `IMAGE_SHORT`, with one dynamically written AG bank.

The OV32B40 Group Hold descriptors at `0x556A4/0x556AC` resolve to records at `0x7327D/0x732B5/0x732ED`. Fill reads the tables at map `+0x000/+0x198` and writes `0x3208=0x03` before the body, then `0x3208=0x13` and `0x3208=0xA3`. The 192 single-exposure and 78 dual-exposure samples contain 13 and 21 writes per sample, respectively.

IMX858 M06/M12 include two image streams and the static LBMF register block starting with `0x0e00=2`, `0x0e01=3`. The replayed sensor callbacks emit the primary bank only. OV32B40 M07 is `AONFDMIPI` and has static third-bank writes at `0x3580–0x3589` plus `0x5006=4`. Its runtime callback emits only the primary bank. The third-bank writes establish the static path. A LOFIC architecture claim remains unverified.

#### 中文

| 广角模式 | 原生能力和实跑分支 |
|---|---|
| M04/11/16/22 | DXG 分离双流。原生 `DCG`，带 `IMAGE_SHORT`，Fill 分别写两组 CIT、AG、DG。Calculate 用 E1 请求限制 E0 目标，再除以转换比并量化。M04 样本 123–125 把结果从 `0x0162/0x0400` 变到 `0x0850/0x3000`。物理同快门待测。 |
| M05/12/17/23 | 原生 `SHDR`，带 `IMAGE_SHORT`。同一探针中长码保持 `0x0800`，短码从 `0x0400` 变到 `0x3000`。两路各自封顶 63.75×。 |
| M06/13 | 原生 `INTERNAL`，带 `IMAGE_SHORT`。长码保持 `0x0800`，短码从 `0x0400` 变到 `0x0ff0`。两路各自封顶 15.9375×。 |
| M19 | 原生 `VIDEONIGHT`，RAW14。回调只生成一组曝光。基线写 `0x5006=0`。 |
| M20 | 原生 `VIDEONIGHT + DCGCOMBINE`，RAW14，静态 `0x5002=0x41`。同快门双增益默认 1:1。输出 `+0x80` 的 float32 补偿超过有效转换比时，`0x6F10–0x6F50` 抬高第一组。R16、Q10 5908 下，`22.99999809× → 0x3F40/0x16E0`，`23.0× → 0x3FC0/0x1700`。第一组首次封顶对应请求 ISO 1150。`+0x80` 的 HAL 生产路径待实机绑定。 |

广角计算输入 +0x6c 的转换比是无符号 Q10，接受 5318–6499，范围外回退到 5.77。M04/11/16/22 的长短目标比在量化前限制为 1×–16×，与转换比字段是两个参数。M20 第一组增益码封顶 `0x3fc0`。

OVX9100 和 OV32B40 的 AG 用两字节大端 Q8，DG 用三字节大端 Q10 左移 6 位。S5KJN1 的 AG 是 Q5，DG 是 Q8 且固定为 1×。两颗 IMX858 的 M01 样本 30 都实跑得到 `0x0204=0x03`、`0x0205=0xDF`，合成 991 码。Calculate 返回 978，Fill 乘以 1.4301675977653632 后重新编码，证据为轨迹 133 和 134。

IMX858 的 `+0x50` 为 64 位请求 ID，`+0x68=1` 登记闭区间 `[ID, ID+1]`。窗口内 `+0x74=0` 且请求超过模式增益门槛时，可启用片上 DG 1–15×（`0x0100–0x0F00`）。`0x575D` 模式掩码内的门槛为 8×，其余为 32×。Capture（`+0x74=1`）和窗外请求固定 1×。ISO 50 基线下，仅按数字域折算的 DG 上限为 ISO 750。M05/M11 是 `INTERNAL` 双图像流，动态只写一组 AG。

前摄 `Fill` 读映射 `+0x000/+0x198` 的 Group Hold 表。BIN 描述符 `0x556A4/0x556AC` 对应记录 `0x7327D/0x732B5/0x732ED`。192 组单曝光每组 13 条，78 组双曝光每组 21 条，均以 `0x3208=0x03` 起始，再以 `0x3208=0x13`、`0x3208=0xA3` 收尾。

IMX858 M06/M12 的双图像流和 `0x0e00=2`、`0x0e01=3` 证明固件含 LBMF 模式配置，回放只捕获主曝光组的动态写入。OV32B40 M07 是 `AONFDMIPI`，静态表写第三曝光组和 `0x5006=4`，动态回放写主组。LOFIC 电路结构未从这些固件证据确认。



## 校准树与 HAL 换算 / Tuning tree and HAL conversion

`aecxarbitration` 的 CRC64 键为 `0xa6d760afe8efa89b`。v5 目录保存模块名，用 CRC64 定位条目后，逐条沿 24 字节场景记录回溯到默认根。下表列出默认节点和所有场景覆盖，显示 `ISO100Gain` 的原始小端字节和对应 1× 标尺。

The v5 directory stores the module name. The CRC64 selects the arbitration entries. Each listed scene record was walked to its default root through the parent references.

hongkong 的具名 schema 将 `previewISO100Gain` 定在记录 `+0x44`。把 haotian v5 的 53 条记录接入可读的 pudding 记录布局，对每条分别测试原值、替换 `+0x20`、替换 `+0x28`。159 次差分中仅替换 `+0x28` 改变标尺。pudding 的读、写指令位于 `0x7101FC` 和 `0x71020C`。haotian 取值器以测试桩供应模块对象，`LDR S0, [X0,#0x78]` 由原厂指令执行。

The named hongkong schema locates previewISO100Gain at +0x44. The pudding loader replay distinguished +0x28 from the adjacent +0x20 word in 159 trials over all 53 reframed Haotian records. The target getter executed the native load from object +0x78 with a stubbed module lookup.

同版 OTA 以 ODM 清单和 payload 清单定位并补提 7 个 ELF，含 `libcamxofehwl.so` 和 `libhwliqinterface2.so`。补充库单独校验 SHA-256，共用原 OTA 身份。

Seven ELF files, including `libcamxofehwl.so` and `libhwliqinterface2.so`, were streamed from the same ODM payload and verified separately. `libcamxcoreutils.so` exports `CamX::TuningDataManager` and has SHA-256 `cd057da18524f1fafa52ea8349463bbbd25cd5a0f0e8731bc5a6e2afaf44e2e8`.

| HAL call VA | Provider vtable | Slot | Resolved target VA |
| --- | --- | --- | --- |
| 0x568228 | 0x5582a0 | 0x28 | 0x109280 |
| 0x568244 | 0x55eb88 | 0x10 | 0x4138f0 |
| 0x568260 | 0x55eb88 | 0x18 | 0x413b10 |


`camera.qcom.so@0x568260` 经虚表 `+0x18` 进入 `libcamxcoreutils.so@0x413b10`。反序列化器在 `0x4141ec` 读记录 `+0x28`，在 `0x4141f4` 写对象 `+0x78`。HAL getter `0x6a4520` 读取同一字段。

The deserializer reads record +0x28 at `0x4141ec` and writes object +0x78 at `0x4141f4`. The HAL getter loads the field at `0x6a4520`.

同版 ARM64 回放覆盖 53 个原始目录条目，45 条独立记录执行字段写入，8 个别名复用原对象。6 个默认 getter 均沿原厂查找路径读回 `2.0`。回放只执行 `aecxarbitration` 相关分派，并模拟系统库依赖。

Same-build ARM64 replay followed 53 original directory entries. 45 distinct records copied the field, and 8 aliases reused their original object. All 6 native default getters returned `2.0`. The harness scoped the dispatch to `aecxarbitration` and modeled system-library dependencies.

| Module | CRC32 | Mode index | Scene path | ISO100Gain offset | LE bytes | ISO100Gain | 1× ISO |
| --- | --- | --- | --- | --- | --- | --- | --- |
| wide_a | 0xbdbb0e1f | 6 | Default | 0x83EE7E | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 10779 | 1=1 / 2=1 / 3=0 / 4=81 | 0x87ABCA | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 10821 | 1=1 / 2=1 / 3=0 / 4=145 | 0x87B2B6 | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 18381 | 1=101 / 2=1 / 3=0 / 4=81 | 0x892322 | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 18423 | 1=101 / 2=1 / 3=0 / 4=145 | 0x892322 | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 25899 | 1=104 / 2=1 / 3=0 / 4=81 | 0x8BC47F | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 25941 | 1=104 / 2=1 / 3=0 / 4=145 | 0x892322 | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 32913 | 1=15 / 2=1 | 0x83EE7E | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 39717 | 1=2 / 2=1 / 3=0 / 4=145 | 0x8FF570 | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 51813 | 1=4 / 2=1 / 3=0 / 4=81 | 0x92C457 | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 51855 | 1=4 / 2=1 / 3=0 / 4=145 | 0x92CB1B | 00000040 | 2.0 | 50.0 |
| wide_a | 0xbdbb0e1f | 54459 | 1=7 / 2=1 / 3=0 / 4=145 | 0x9338F3 | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 6 | Default | 0x83D0B2 | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 10779 | 1=1 / 2=1 / 3=0 / 4=81 | 0x878DFE | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 10821 | 1=1 / 2=1 / 3=0 / 4=145 | 0x8794EA | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 18381 | 1=101 / 2=1 / 3=0 / 4=81 | 0x890556 | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 18423 | 1=101 / 2=1 / 3=0 / 4=145 | 0x890556 | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 25899 | 1=104 / 2=1 / 3=0 / 4=81 | 0x8BA6B3 | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 25941 | 1=104 / 2=1 / 3=0 / 4=145 | 0x890556 | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 32913 | 1=15 / 2=1 | 0x83D0B2 | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 39717 | 1=2 / 2=1 / 3=0 / 4=145 | 0x8FD8C4 | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 51813 | 1=4 / 2=1 / 3=0 / 4=81 | 0x92A7AB | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 51855 | 1=4 / 2=1 / 3=0 / 4=145 | 0x92AE6F | 00000040 | 2.0 | 50.0 |
| wide_b | 0x7c5fdb0a | 54459 | 1=7 / 2=1 / 3=0 / 4=145 | 0x931C47 | 00000040 | 2.0 | 50.0 |
| tele5x_a | 0x451048bc | 6 | Default | 0x474096 | 00000040 | 2.0 | 50.0 |
| tele5x_a | 0x451048bc | 4857 | 1=1 / 2=1 / 3=0 / 4=81 | 0x496C6E | 00000040 | 2.0 | 50.0 |
| tele5x_a | 0x451048bc | 4899 | 1=1 / 2=1 / 3=0 / 4=145 | 0x496FE6 | 00000040 | 2.0 | 50.0 |
| tele5x_a | 0x451048bc | 11325 | 1=101 / 2=1 / 3=0 / 4=81 | 0x4AA35D | 00000040 | 2.0 | 50.0 |
| tele5x_a | 0x451048bc | 11367 | 1=101 / 2=1 / 3=0 / 4=145 | 0x4AA931 | 00000040 | 2.0 | 50.0 |
| tele5x_a | 0x451048bc | 14118 | 1=102 / 2=1 / 3=0 / 4=81 | 0x4B5C19 | 00000040 | 2.0 | 50.0 |
| tele5x_a | 0x451048bc | 14160 | 1=102 / 2=1 / 3=0 / 4=145 | 0x4B6125 | 00000040 | 2.0 | 50.0 |
| tele5x_a | 0x451048bc | 15420 | 1=103 / 2=1 / 3=0 / 4=145 | 0x4BECB9 | 00000040 | 2.0 | 50.0 |
| tele5x_a | 0x451048bc | 15903 | 1=104 / 2=1 / 3=0 / 4=145 | 0x4C2309 | 00000040 | 2.0 | 50.0 |
| tele5x_a | 0x451048bc | 24597 | 1=3 / 2=1 / 3=0 / 4=145 | 0x4E668E | 00000040 | 2.0 | 50.0 |
| tele5x_b | 0xf0b76bb9 | 6 | Default | 0x47335A | 00000040 | 2.0 | 50.0 |
| tele5x_b | 0xf0b76bb9 | 4857 | 1=1 / 2=1 / 3=0 / 4=81 | 0x495F32 | 00000040 | 2.0 | 50.0 |
| tele5x_b | 0xf0b76bb9 | 4899 | 1=1 / 2=1 / 3=0 / 4=145 | 0x4962AA | 00000040 | 2.0 | 50.0 |
| tele5x_b | 0xf0b76bb9 | 11325 | 1=101 / 2=1 / 3=0 / 4=81 | 0x4A9621 | 00000040 | 2.0 | 50.0 |
| tele5x_b | 0xf0b76bb9 | 11367 | 1=101 / 2=1 / 3=0 / 4=145 | 0x4A9BF5 | 00000040 | 2.0 | 50.0 |
| tele5x_b | 0xf0b76bb9 | 14118 | 1=102 / 2=1 / 3=0 / 4=81 | 0x4B4EDD | 00000040 | 2.0 | 50.0 |
| tele5x_b | 0xf0b76bb9 | 14160 | 1=102 / 2=1 / 3=0 / 4=145 | 0x4B53E9 | 00000040 | 2.0 | 50.0 |
| tele5x_b | 0xf0b76bb9 | 15420 | 1=103 / 2=1 / 3=0 / 4=145 | 0x4BDF7D | 00000040 | 2.0 | 50.0 |
| tele5x_b | 0xf0b76bb9 | 15903 | 1=104 / 2=1 / 3=0 / 4=145 | 0x4C15CD | 00000040 | 2.0 | 50.0 |
| tele5x_b | 0xf0b76bb9 | 24597 | 1=3 / 2=1 / 3=0 / 4=145 | 0x4E5852 | 00000040 | 2.0 | 50.0 |
| ultra_a | 0xbeb531c8 | 6 | Default | 0x34C7DA | 00000040 | 2.0 | 50.0 |
| ultra_a | 0xbeb531c8 | 5214 | 1=1 / 2=1 / 3=36 / 4=61 | 0x365656 | 00000040 | 2.0 | 50.0 |
| ultra_a | 0xbeb531c8 | 5298 | 1=1 / 2=1 / 3=36 / 4=54 | 0x366B74 | 00000040 | 2.0 | 50.0 |
| ultra_a | 0xbeb531c8 | 5466 | 1=1 / 2=1 / 3=36 / 4=81 | 0x3690B6 | 00000040 | 2.0 | 50.0 |
| ultra_a | 0xbeb531c8 | 10317 | 1=101 / 2=1 / 3=36 / 4=61 | 0x365656 | 00000040 | 2.0 | 50.0 |
| ultra_a | 0xbeb531c8 | 10401 | 1=101 / 2=1 / 3=36 / 4=54 | 0x366B74 | 00000040 | 2.0 | 50.0 |
| ultra_a | 0xbeb531c8 | 10569 | 1=101 / 2=1 / 3=36 / 4=81 | 0x37A15B | 00000040 | 2.0 | 50.0 |
| ultra_a | 0xbeb531c8 | 10611 | 1=101 / 2=1 / 3=36 / 4=145 | 0x37A7E3 | 00000040 | 2.0 | 50.0 |
| front_a | 0xf5680e17 | 6 | Default | 0x136262 | 00000040 | 2.0 | 50.0 |


通用 HAL 在 `0x6A4520` 从调优对象 `+0x78` 读取标尺。报告按 `FDIV`、`FMUL`、`FCVTAS` 的单精度语义计算 `round_away((AG / ISO100Gain) × 100)`。ISO 列只纳入片上模拟增益。数字增益和 ISP 乘数另列。

The generic HAL reads the runtime tuning object at offset +0x78. The ISO cells use single-precision divide and multiply, then round ties away from zero as observed at FCVTAS. Digital and ISP gains are separate.

#### `camera.qcom.sm8750.so` · `tuningLoadAndBuild`

```asm
0x386574  c07a50f9  ldr x0, [x22, #0x20f0]
0x386578  e1432591  add x1, sp, #0x950
0x38657c  dd632e94  bl #0xf1f4f0
0x386580  40080035  cbnz w0, #0x386688
0x386584  c07a50f9  ldr x0, [x22, #0x20f0]
0x386588  e0632e94  bl #0xf1f508
```

#### `camera.qcom.sm8750.so` · `tuningBuildWithPath`

```asm
0x386674  f61f40f9  ldr x22, [sp, #0x38]
0x386678  e1432591  add x1, sp, #0x950
0x38667c  c07a50f9  ldr x0, [x22, #0x20f0]
0x386680  96632e94  bl #0xf1f4d8
0x386684  400a0034  cbz w0, #0x3867cc
```

#### `camera.qcom.so` · `v5ModuleFactoryAndDeserialize`

```asm
0x5681bc  604244f9  ldr x0, [x19, #0x880]
0x5681c0  03e4006f  movi v3.2d, #0000000000000000
0x5681c4  1a8840b9  ldr w26, [x0, #0x88]
0x5681c8  a38f3cad  stp q3, q3, [x29, #-0x70]
0x5681cc  a38f3dad  stp q3, q3, [x29, #-0x50]
0x5681d0  ff021aeb  cmp x23, x26
0x5681d4  02110054  b.hs #0x5683f4
0x5681d8  104040f9  ldr x16, [x0, #0x80]
0x5681dc  1b7a77f8  ldr x27, [x16, x23, lsl #3]
0x5681e0  bb1000b4  cbz x27, #0x5683f4
0x5681e4  620340b9  ldr w2, [x27]
0x5681e8  a1c301d1  sub x1, x29, #0x70
0x5681ec  23008052  mov w3, #1
0x5681f0  90260094  bl #0x571c30
0x5681f4  a00f0036  tbz w0, #0, #0x5683e8
0x5681f8  7c366639  ldrb w28, [x19, #0x98d]
0x5681fc  dc000034  cbz w28, #0x568214
0x568200  6cc341f8  ldur x12, [x27, #0x1c]
0x568204  80354039  ldrb w0, [x12, #0xd]
0x568208  1f000071  cmp w0, #0
0x56820c  fc079f1a  cset w28, ne
0x568210  02000014  b #0x568218
0x568214  3c008052  mov w28, #1
0x568218  6d0240f9  ldr x13, [x19]
0x56821c  e00313aa  mov x0, x19
0x568220  610740f9  ldr x1, [x27, #8]
0x568224  a81540f9  ldr x8, [x13, #0x28]
0x568228  00013fd6  blr x8
0x56822c  000200b4  cbz x0, #0x56826c
0x568230  e20300aa  mov x2, x0
0x568234  000040f9  ldr x0, [x0]
0x568238  e1031baa  mov x1, x27
0x56823c  0f0040f9  ldr x15, [x0]
0x568240  e40940f9  ldr x4, [x15, #0x10]
0x568244  80003fd6  blr x4
0x568248  200300b4  cbz x0, #0x5682ac
0x56824c  fc050034  cbz w28, #0x568308
0x568250  160040f9  ldr x22, [x0]
0x568254  a10359f8  ldur x1, [x29, #-0x70]
0x568258  c20e40f9  ldr x2, [x22, #0x18]
0x56825c  f60300aa  mov x22, x0
0x568260  40003fd6  blr x2
0x568264  e00316aa  mov x0, x22
```

#### `camera.qcom.so` · `getTunedISO100Gain`

```asm
0x6a44d0  3f2303d5  paciasp
0x6a44d4  fd7bbda9  stp x29, x30, [sp, #-0x30]!
0x6a44d8  fc5701a9  stp x28, x21, [sp, #0x10]
0x6a44dc  f44f02a9  stp x20, x19, [sp, #0x20]
0x6a44e0  fd030091  mov x29, sp
0x6a44e4  ff4308d1  sub sp, sp, #0x210
0x6a44e8  55d03bd5  mrs x21, tpidr_el0
0x6a44ec  a81640f9  ldr x8, [x21, #0x28]
0x6a44f0  a8831ff8  stur x8, [x29, #-8]
0x6a44f4  e00100b4  cbz x0, #0x6a4530
0x6a44f8  f30302aa  mov x19, x2
0x6a44fc  f40301aa  mov x20, x1
0x6a4500  b2430a94  bl #0x9353c8
0x6a4504  81d7ffb0  adrp x1, #0x195000
0x6a4508  21842791  add x1, x1, #0x9e1
0x6a450c  e20314aa  mov x2, x20
0x6a4510  23008052  mov w3, #1
0x6a4514  e4031faa  mov x4, xzr
0x6a4518  4a11fb97  bl #0x568a40
0x6a451c  600700b4  cbz x0, #0x6a4608
0x6a4520  007840bd  ldr s0, [x0, #0x78]
0x6a4524  e0031f2a  mov w0, wzr
0x6a4528  600200bd  str s0, [x19]
0x6a452c  50000014  b #0x6a466c
```

#### `camera.qcom.so` · `requestSensitivityToGain`

```asm
0x685a3c  0d59a852  mov w13, #0x42c80000
0x685a40  13106e1e  fmov d19, #1.00000000
0x685a44  b001271e  fmov s16, w13
0x685a48  111a281e  fdiv s17, s16, s8
0x685a4c  90fd40fd  ldr d16, [x12, #0x1f8]
0x685a50  2ca34039  ldrb w12, [x25, #0x28]
0x685a54  27c2221e  fcvt d7, s17
0x685a58  110a671e  fmul d17, d16, d7
0x685a5c  7219711e  fdiv d18, d11, d17
0x685a60  4022731e  fcmp d18, d19
0x685a64  694e721e  fcsel d9, d19, d18, mi
```

#### `camera.qcom.so` · `gainToSensitivity`

```asm
0x714184  647241f9  ldr x4, [x19, #0x2e0]
0x714188  617642b9  ldr w1, [x19, #0x274]
0x71418c  8f3040bd  ldr s15, [x4, #0x30]
0x714190  5cc0fd97  bl #0x684300
0x714194  76ee4dbd  ldr s22, [x19, #0xdec]
0x714198  0059a852  mov w0, #0x42c80000
0x71419c  141200d0  adrp x20, #0x956000
0x7141a0  ff5301f9  str xzr, [sp, #0x2a0]
0x7141a4  ff2b01f9  str xzr, [sp, #0x250]
0x7141a8  0c40201e  fmov s12, s0
0x7141ac  1800271e  fmov s24, w0
0x7141b0  ff2701f9  str xzr, [sp, #0x248]
0x7141b4  d71a201e  fdiv s23, s22, s0
0x7141b8  943643f9  ldr x20, [x20, #0x668]
0x7141bc  ff0b01f9  str xzr, [sp, #0x210]
0x7141c0  ffc301b9  str wzr, [sp, #0x1c0]
0x7141c4  90a24039  ldrb w16, [x20, #0x28]
0x7141c8  f90a381e  fmul s25, s23, s24
0x7141cc  3c03241e  fcvtas w28, s25
0x7141d0  fce301b9  str w28, [sp, #0x1e0]
0x7141d4  fca301b9  str w28, [sp, #0x1a0]
```

## 名义读出与帧周期 / Nominal readout and frame period

OVX9100 每家 22 档 H > FLL。M00（H=6144, FLL=3248 · T_read=62.915 ms > T_frame=33.26 ms）。该结果是固件名义时序比值，实机单帧扫描上限待测。

OVX9100 has 22 H > FLL modes per supplier. Example M00 (H=6144, FLL=3248 · T_read=62.915 ms > T_frame=33.26 ms). This is a nominal timing ratio from firmware. The single-frame scan limit requires device measurement.

## 全模组模式表（中文）

### wide_a · v0

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 次图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP | 8192×6144<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>62.915 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 16<br>QUADCFA<br>Init A≠B |
| M01<br>SHDR | 4096×3072<br>4:3 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>36.864 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 0,1<br>0x19 · 10b<br>4096×768 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |
| M02<br>ISZ | 4096×3072<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>31.457 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | VC 0,1<br>0x19 · 10b<br>2048×1536 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Init A≠B |
| M03<br>ISZ | 4096×3072<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>31.457 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | VC 0,1<br>0x19 · 10b<br>2048×1536 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M04<br>DXG 分离双流 | 4096×3072<br>4:3 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>78.316 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x19 · 10b<br>4096×768 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>次路 E1 ISO 50–3188<br>R1–16× 耦合 · ~5.77× 转换比下各自封顶<br>1×=50 | 451 写<br>Type 19<br>DCG<br>Init A≠B<br>DXG timing · 分离 2×RAW10，片上合成关闭。驱动独立写 0x3540–42；0x3823=06 下硬件是否强制同快门，待实拍像素验证 |
| M05<br>Stagger2 · 双曝光 | 4096×3072<br>4:3 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>82.575 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x19 · 10b<br>4096×768 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>短帧 ISO 50–3188<br>1×=50 | 451 写<br>Type 2<br>SHDR<br>Init A≠B<br>DOL2 错位双曝光 · 0x3823=84 · 增益独立，非 DCG |
| M06<br>Quad + DOL2 · 双曝光 | 4096×3072<br>4:3 | 30.00192 | 720<br>1736 | 52.083 kHz<br>19.2 µs<br>58.982 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | VC 2,3<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–797<br>短帧 ISO 50–797<br>1×=50 | 451 写<br>Type 12<br>INTERNAL<br>Init A≠B<br>Stagger2 · 0x3823=84 · 非 DCG |
| M07<br>50MP | 8192×6144<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>62.915 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Init A≠B |
| M08<br>SHDR | 4096×2304<br>16:9 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>27.648 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |
| M09<br>ISZ | 4096×2304<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>23.593 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | VC 0,1<br>0x19 · 10b<br>2048×1152 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Init A≠B |
| M10<br>ISZ | 4096×2304<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>23.593 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | VC 0,1<br>0x19 · 10b<br>2048×1152 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M11<br>DXG 分离双流 | 4096×2304<br>16:9 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>58.737 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | VC 0,1<br>0x19 · 10b<br>4096×576 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>次路 E1 ISO 50–3188<br>R1–16× 耦合 · ~5.77× 转换比下各自封顶<br>1×=50 | 451 写<br>Type 19<br>DCG<br>Init A≠B<br>DXG timing · 分离 2×RAW10，片上合成关闭。驱动独立写 0x3540–42；0x3823=06 下硬件是否强制同快门，待实拍像素验证 |
| M12<br>Stagger2 · 双曝光 | 4096×2304<br>16:9 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>61.932 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>短帧 ISO 50–3188<br>1×=50 | 451 写<br>Type 2<br>SHDR<br>Init A≠B<br>DOL2 错位双曝光 · 0x3823=84 · 增益独立，非 DCG |
| M13<br>Quad + DOL2 · 双曝光 | 4096×2304<br>16:9 | 30.00192 | 720<br>1736 | 52.083 kHz<br>19.2 µs<br>44.237 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–797<br>短帧 ISO 50–797<br>1×=50 | 451 写<br>Type 12<br>INTERNAL<br>Init A≠B<br>Stagger2 · 0x3823=84 · 非 DCG |
| M14<br>线性 | 8192×4608<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>47.186 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×4608<br>起点 0,768 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Init A≠B |
| M15<br>SHDR | 4096×2560<br>8:5 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>30.72 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>NORMAL<br>SHDR<br>VIDEOSIZE<br>THIRDAPP169<br>Init A≠B |
| M16<br>DXG 分离双流 | 4096×2560<br>8:5 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>65.263 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | VC 2,3<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | VC 0,1<br>0x19 · 10b<br>4096×640 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>次路 E1 ISO 50–3188<br>R1–16× 耦合 · ~5.77× 转换比下各自封顶<br>1×=50 | 451 写<br>Type 19<br>DCG<br>VIDEOSIZE<br>Init A≠B<br>DXG timing · 分离 2×RAW10，片上合成关闭。驱动独立写 0x3540–42；0x3823=06 下硬件是否强制同快门，待实拍像素验证 |
| M17<br>Stagger2 · 双曝光 | 4096×2560<br>8:5 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>68.813 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | VC 2,3<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>短帧 ISO 50–3188<br>1×=50 | 451 写<br>SHDR<br>VIDEOSIZE<br>Init A≠B<br>DOL2 错位双曝光 · 0x3823=84 · 增益独立，非 DCG |
| M18<br>ISZ | 4096×2560<br>8:5 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>26.214 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 2048,1792 | — | VC 0,1<br>0x19 · 10b<br>2048×1280 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M19<br>单路 RAW14 | 4096×2560<br>8:5 | 30.04808 | 960<br>2600 | 78.125 kHz<br>12.8 µs<br>32.768 ms | 1614<br>C-PHY<br>3 trios | VC 0,1<br>0x2D · 14b<br>4096×2560<br>起点 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>VIDEONIGHT<br>RAW14<br>Init A≠B<br>普通单路 RAW14，非 DCG |
| M20<br>片上合成 DCG14 | 4096×2560<br>8:5 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>65.263 ms | 1614<br>C-PHY<br>3 trios | VC 0,1<br>0x2D · 14b<br>4096×2560<br>起点 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x03E8 | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>E1 同快门 ISO 50–3188<br>默认同快门、同 AG<br>16× 补偿 E0 首次限幅 · 请求 ISO 1150<br>1×=50 | 451 写<br>VIDEONIGHT<br>DCGCOMBINE<br>RAW14<br>Init A≠B<br>DXG combine · 唯一片上合成 · 1×RAW14 · 0x6EEC 锁同快门 |
| M21<br>SHDR | 4096×1840<br>256:115 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>22.08 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>起点 0,616 | — | VC 0,1<br>0x19 · 10b<br>4096×460 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>SHDR<br>VIDEOSIZE<br>Init A≠B |
| M22<br>DXG 分离双流 | 4096×1840<br>256:115 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>46.908 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>起点 0,616 | VC 2,3<br>0x2B · 10b<br>4096×1840<br>起点 0,616 | VC 0,1<br>0x19 · 10b<br>4096×460 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>次路 E1 ISO 50–3188<br>R1–16× 耦合 · ~5.77× 转换比下各自封顶<br>1×=50 | 451 写<br>Type 19<br>DCG<br>VIDEOSIZE<br>Init A≠B<br>DXG timing · 分离 2×RAW10，片上合成关闭。驱动独立写 0x3540–42；0x3823=06 下硬件是否强制同快门，待实拍像素验证 |
| M23<br>Stagger2 · 双曝光 | 4096×1840<br>256:115 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>49.459 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>起点 0,616 | VC 2,3<br>0x2B · 10b<br>4096×1840<br>起点 0,616 | VC 0,1<br>0x19 · 10b<br>4096×460 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>短帧 ISO 50–3188<br>1×=50 | 451 写<br>SHDR<br>VIDEOSIZE<br>Init A≠B<br>DOL2 错位双曝光 · 0x3823=84 · 增益独立，非 DCG |
| M24<br>线性 | 2880×2160<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>22.118 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>2880×2160<br>起点 2656,1992 | — | VC 0<br>0x19 · 10b<br>1440×1080 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 11<br>QUADCFA<br>Init A≠B |
| M25<br>线性 | 4096×2560<br>8:5 | 60 | 900<br>1386 | 83.16 kHz<br>12.025 µs<br>30.784 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 0<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>NORMAL<br>VIDEOSIZE<br>THIRDAPP169<br>Init A≠B |
| M26<br>8K | 7680×4320<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>44.237 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>7680×4320<br>起点 256,912 | — | VC 0<br>0x19 · 10b<br>3840×2160 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>QUADCFA<br>VIDEOSIZE<br>Init A≠B |
| M27<br>240fps | 1920×1080<br>16:9 | 240 | 900<br>346 | 83.04 kHz<br>12.042 µs<br>13.006 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1920×1080<br>起点 64,228 | — | VC 0<br>0x19 · 10b<br>1920×540 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x00FA | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>HFR<br>Init A≠B |
| M28<br>240fps | 1280×720<br>16:9 | 240 | 900<br>346 | 83.04 kHz<br>12.042 µs<br>8.671 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | VC 0<br>0x19 · 10b<br>1280×360 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x00FA | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 443 写<br>HFR<br>Init A≠B |
| M29<br>480fps | 1088×612<br>16:9 | 480 | 908<br>172 | 82.56 kHz<br>12.112 µs<br>7.413 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1088×612<br>起点 480,462 | — | VC 0<br>0x19 · 10b<br>1088×306 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x008A | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>HFR<br>Init A≠B |
| M30<br>50MP | 8192×6144<br>4:3 | 12 | 1924<br>3248 | 38.976 kHz<br>25.657 µs<br>157.635 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 16<br>QUADCFA<br>RAWFULL<br>Init A≠B |
| M31<br>SHDR | 4096×2304<br>16:9 | 60 | 900<br>1386 | 83.16 kHz<br>12.025 µs<br>27.706 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |


### wide_b · v0

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 次图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP | 8192×6144<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>62.915 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 16<br>QUADCFA<br>Init A≠B |
| M01<br>SHDR | 4096×3072<br>4:3 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>36.864 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 0,1<br>0x19 · 10b<br>4096×768 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |
| M02<br>ISZ | 4096×3072<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>31.457 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | VC 0,1<br>0x19 · 10b<br>2048×1536 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Init A≠B |
| M03<br>ISZ | 4096×3072<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>31.457 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | VC 0,1<br>0x19 · 10b<br>2048×1536 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M04<br>DXG 分离双流 | 4096×3072<br>4:3 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>78.316 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x19 · 10b<br>4096×768 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>次路 E1 ISO 50–3188<br>R1–16× 耦合 · ~5.77× 转换比下各自封顶<br>1×=50 | 451 写<br>Type 19<br>DCG<br>Init A≠B<br>DXG timing · 分离 2×RAW10，片上合成关闭。驱动独立写 0x3540–42；0x3823=06 下硬件是否强制同快门，待实拍像素验证 |
| M05<br>Stagger2 · 双曝光 | 4096×3072<br>4:3 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>82.575 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x19 · 10b<br>4096×768 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>短帧 ISO 50–3188<br>1×=50 | 451 写<br>Type 2<br>SHDR<br>Init A≠B<br>DOL2 错位双曝光 · 0x3823=84 · 增益独立，非 DCG |
| M06<br>Quad + DOL2 · 双曝光 | 4096×3072<br>4:3 | 30.00192 | 720<br>1736 | 52.083 kHz<br>19.2 µs<br>58.982 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | VC 2,3<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–797<br>短帧 ISO 50–797<br>1×=50 | 451 写<br>Type 12<br>INTERNAL<br>Init A≠B<br>Stagger2 · 0x3823=84 · 非 DCG |
| M07<br>50MP | 8192×6144<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>62.915 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Init A≠B |
| M08<br>SHDR | 4096×2304<br>16:9 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>27.648 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |
| M09<br>ISZ | 4096×2304<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>23.593 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | VC 0,1<br>0x19 · 10b<br>2048×1152 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Init A≠B |
| M10<br>ISZ | 4096×2304<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>23.593 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | VC 0,1<br>0x19 · 10b<br>2048×1152 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M11<br>DXG 分离双流 | 4096×2304<br>16:9 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>58.737 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | VC 0,1<br>0x19 · 10b<br>4096×576 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>次路 E1 ISO 50–3188<br>R1–16× 耦合 · ~5.77× 转换比下各自封顶<br>1×=50 | 451 写<br>Type 19<br>DCG<br>Init A≠B<br>DXG timing · 分离 2×RAW10，片上合成关闭。驱动独立写 0x3540–42；0x3823=06 下硬件是否强制同快门，待实拍像素验证 |
| M12<br>Stagger2 · 双曝光 | 4096×2304<br>16:9 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>61.932 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>短帧 ISO 50–3188<br>1×=50 | 451 写<br>Type 2<br>SHDR<br>Init A≠B<br>DOL2 错位双曝光 · 0x3823=84 · 增益独立，非 DCG |
| M13<br>Quad + DOL2 · 双曝光 | 4096×2304<br>16:9 | 30.00192 | 720<br>1736 | 52.083 kHz<br>19.2 µs<br>44.237 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–797<br>短帧 ISO 50–797<br>1×=50 | 451 写<br>Type 12<br>INTERNAL<br>Init A≠B<br>Stagger2 · 0x3823=84 · 非 DCG |
| M14<br>线性 | 8192×4608<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>47.186 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×4608<br>起点 0,768 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Init A≠B |
| M15<br>SHDR | 4096×2560<br>8:5 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>30.72 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>NORMAL<br>SHDR<br>VIDEOSIZE<br>THIRDAPP169<br>Init A≠B |
| M16<br>DXG 分离双流 | 4096×2560<br>8:5 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>65.263 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | VC 2,3<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | VC 0,1<br>0x19 · 10b<br>4096×640 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>次路 E1 ISO 50–3188<br>R1–16× 耦合 · ~5.77× 转换比下各自封顶<br>1×=50 | 451 写<br>Type 19<br>DCG<br>VIDEOSIZE<br>Init A≠B<br>DXG timing · 分离 2×RAW10，片上合成关闭。驱动独立写 0x3540–42；0x3823=06 下硬件是否强制同快门，待实拍像素验证 |
| M17<br>Stagger2 · 双曝光 | 4096×2560<br>8:5 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>68.813 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | VC 2,3<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>短帧 ISO 50–3188<br>1×=50 | 451 写<br>SHDR<br>VIDEOSIZE<br>Init A≠B<br>DOL2 错位双曝光 · 0x3823=84 · 增益独立，非 DCG |
| M18<br>ISZ | 4096×2560<br>8:5 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>26.214 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 2048,1792 | — | VC 0,1<br>0x19 · 10b<br>2048×1280 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M19<br>单路 RAW14 | 4096×2560<br>8:5 | 30.04808 | 960<br>2600 | 78.125 kHz<br>12.8 µs<br>32.768 ms | 1614<br>C-PHY<br>3 trios | VC 0,1<br>0x2D · 14b<br>4096×2560<br>起点 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>VIDEONIGHT<br>RAW14<br>Init A≠B<br>普通单路 RAW14，非 DCG |
| M20<br>片上合成 DCG14 | 4096×2560<br>8:5 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>65.263 ms | 1614<br>C-PHY<br>3 trios | VC 0,1<br>0x2D · 14b<br>4096×2560<br>起点 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x03E8 | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>E1 同快门 ISO 50–3188<br>默认同快门、同 AG<br>16× 补偿 E0 首次限幅 · 请求 ISO 1150<br>1×=50 | 451 写<br>VIDEONIGHT<br>DCGCOMBINE<br>RAW14<br>Init A≠B<br>DXG combine · 唯一片上合成 · 1×RAW14 · 0x6EEC 锁同快门 |
| M21<br>SHDR | 4096×1840<br>256:115 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>22.08 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>起点 0,616 | — | VC 0,1<br>0x19 · 10b<br>4096×460 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>SHDR<br>VIDEOSIZE<br>Init A≠B |
| M22<br>DXG 分离双流 | 4096×1840<br>256:115 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>46.908 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>起点 0,616 | VC 2,3<br>0x2B · 10b<br>4096×1840<br>起点 0,616 | VC 0,1<br>0x19 · 10b<br>4096×460 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>次路 E1 ISO 50–3188<br>R1–16× 耦合 · ~5.77× 转换比下各自封顶<br>1×=50 | 451 写<br>Type 19<br>DCG<br>VIDEOSIZE<br>Init A≠B<br>DXG timing · 分离 2×RAW10，片上合成关闭。驱动独立写 0x3540–42；0x3823=06 下硬件是否强制同快门，待实拍像素验证 |
| M23<br>Stagger2 · 双曝光 | 4096×1840<br>256:115 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>49.459 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>起点 0,616 | VC 2,3<br>0x2B · 10b<br>4096×1840<br>起点 0,616 | VC 0,1<br>0x19 · 10b<br>4096×460 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | 主路 ISO 50–3188<br>短帧 ISO 50–3188<br>1×=50 | 451 写<br>SHDR<br>VIDEOSIZE<br>Init A≠B<br>DOL2 错位双曝光 · 0x3823=84 · 增益独立，非 DCG |
| M24<br>线性 | 2880×2160<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>22.118 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>2880×2160<br>起点 2656,1992 | — | VC 0<br>0x19 · 10b<br>1440×1080 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 11<br>QUADCFA<br>Init A≠B |
| M25<br>线性 | 4096×2560<br>8:5 | 60 | 900<br>1386 | 83.16 kHz<br>12.025 µs<br>30.784 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 0<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>NORMAL<br>VIDEOSIZE<br>THIRDAPP169<br>Init A≠B |
| M26<br>8K | 7680×4320<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>44.237 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>7680×4320<br>起点 256,912 | — | VC 0<br>0x19 · 10b<br>3840×2160 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>QUADCFA<br>VIDEOSIZE<br>Init A≠B |
| M27<br>240fps | 1920×1080<br>16:9 | 240 | 900<br>346 | 83.04 kHz<br>12.042 µs<br>13.006 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1920×1080<br>起点 64,228 | — | VC 0<br>0x19 · 10b<br>1920×540 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x00FA | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>HFR<br>Init A≠B |
| M28<br>240fps | 1280×720<br>16:9 | 240 | 900<br>346 | 83.04 kHz<br>12.042 µs<br>8.671 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | VC 0<br>0x19 · 10b<br>1280×360 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x00FA | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 443 写<br>HFR<br>Init A≠B |
| M29<br>480fps | 1088×612<br>16:9 | 480 | 908<br>172 | 82.56 kHz<br>12.112 µs<br>7.413 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1088×612<br>起点 480,462 | — | VC 0<br>0x19 · 10b<br>1088×306 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x008A | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>HFR<br>Init A≠B |
| M30<br>50MP | 8192×6144<br>4:3 | 12 | 1924<br>3248 | 38.976 kHz<br>25.657 µs<br>157.635 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 447 写<br>Type 16<br>QUADCFA<br>RAWFULL<br>Init A≠B |
| M31<br>SHDR | 4096×2304<br>16:9 | 60 | 900<br>1386 | 83.16 kHz<br>12.025 µs<br>27.706 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | 主路 ISO 50–3188<br>1× 基线 ISO 50 | 447 写<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |


### tele5x_a · v0

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 次图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP | 8192×6144<br>4:3 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>62.692 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | VC 0,1<br>0x30 · 10b<br>4096×3072 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 16<br>QUADCFA<br>Power / aux A≠B |
| M01<br>线性 | 4096×3072<br>4:3 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>26.246 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 0,1<br>0x30 · 10b<br>4096×768 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>Type 0<br>NORMAL<br>Power / aux A≠B |
| M02<br>ISZ | 4096×3072<br>4:3 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>31.368 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | VC 0,1<br>0x30 · 10b<br>2048×1536 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M03<br>ISZ | 4096×3072<br>4:3 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>31.368 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | VC 0,1<br>0x30 · 10b<br>2048×1536 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Power / aux A≠B |
| M04<br>50MP | 8192×6144<br>4:3 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>62.692 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | VC 0,1<br>0x30 · 10b<br>4096×3072 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Power / aux A≠B |
| M05<br>双流 · 单写AG | 4096×3072<br>4:3 | 27.476 | 5076<br>3148 | 86.494 kHz<br>11.561 µs<br>35.517 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 125 写<br>Type 2<br>INTERNAL<br>Power / aux A≠B<br>双图像流，回调只写一组 AG |
| M06<br>LBMF | 4096×3072<br>4:3 | 15.293 | 8960<br>6408 | 97.998 kHz<br>10.204 µs<br>31.348 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | VC 2,3<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 183 写<br>Type 14<br>INTERNAL<br>LBMF LUT<br>Power / aux A≠B |
| M07<br>线性 | 4096×2304<br>16:9 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>19.685 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 0,1<br>0x30 · 10b<br>4096×576 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>Type 0<br>NORMAL<br>Power / aux A≠B |
| M08<br>ISZ | 4096×2304<br>16:9 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>23.526 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | VC 0,1<br>0x30 · 10b<br>2048×1152 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M09<br>ISZ | 4096×2304<br>16:9 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>23.526 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | VC 0,1<br>0x30 · 10b<br>2048×1152 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Power / aux A≠B |
| M10<br>线性 | 8192×4608<br>16:9 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>47.019 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×4608<br>起点 0,768 | — | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Power / aux A≠B |
| M11<br>双流 · 单写AG | 4096×2304<br>16:9 | 30.012 | 5076<br>2882 | 86.495 kHz<br>11.561 µs<br>26.638 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 125 写<br>Type 2<br>INTERNAL<br>Power / aux A≠B<br>双图像流，回调只写一组 AG |
| M12<br>LBMF | 4096×2304<br>16:9 | 20.115 | 8960<br>4872 | 98 kHz<br>10.204 µs<br>23.51 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 183 写<br>Type 14<br>INTERNAL<br>LBMF LUT<br>Power / aux A≠B |
| M13<br>线性 | 4096×2560<br>8:5 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>21.872 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 0,1<br>0x30 · 10b<br>4096×640 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>NORMAL<br>VIDEOSIZE<br>Power / aux A≠B |
| M14<br>ISZ | 4096×2560<br>8:5 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>26.14 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 2048,1792 | — | VC 0,1<br>0x30 · 10b<br>2048×1280 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M15<br>线性 | 4096×2560<br>8:5 | 60.1 | 4616<br>3163 | 190.096 kHz<br>5.26 µs<br>13.467 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 0<br>0x30 · 10b<br>508×640 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>NORMAL<br>VIDEOSIZE<br>Power / aux A≠B |
| M16<br>240fps | 1920×1080<br>16:9 | 240.4 | 2468<br>1478 | 355.311 kHz<br>2.814 µs<br>3.04 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1920×1080<br>起点 64,228 | — | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>HFR<br>Power / aux A≠B |
| M17<br>240fps | 1280×720<br>16:9 | 240.4 | 4024<br>906 | 217.802 kHz<br>4.591 µs<br>3.306 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | VC 0<br>0x30 · 10b<br>1280×180 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x00FA | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>HFR<br>Power / aux A≠B |


### tele5x_b · v0

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 次图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP | 8192×6144<br>4:3 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>62.692 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | VC 0,1<br>0x30 · 10b<br>4096×3072 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 16<br>QUADCFA<br>Power / aux A≠B |
| M01<br>线性 | 4096×3072<br>4:3 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>26.246 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 0,1<br>0x30 · 10b<br>4096×768 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>Type 0<br>NORMAL<br>Power / aux A≠B |
| M02<br>ISZ | 4096×3072<br>4:3 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>31.368 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | VC 0,1<br>0x30 · 10b<br>2048×1536 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M03<br>ISZ | 4096×3072<br>4:3 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>31.368 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | VC 0,1<br>0x30 · 10b<br>2048×1536 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Power / aux A≠B |
| M04<br>50MP | 8192×6144<br>4:3 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>62.692 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | VC 0,1<br>0x30 · 10b<br>4096×3072 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Power / aux A≠B |
| M05<br>双流 · 单写AG | 4096×3072<br>4:3 | 27.476 | 5076<br>3148 | 86.494 kHz<br>11.561 µs<br>35.517 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 125 写<br>Type 2<br>INTERNAL<br>Power / aux A≠B<br>双图像流，回调只写一组 AG |
| M06<br>LBMF | 4096×3072<br>4:3 | 15.293 | 8960<br>6408 | 97.998 kHz<br>10.204 µs<br>31.348 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | VC 2,3<br>0x2B · 10b<br>4096×3072<br>起点 2048,1536 | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 183 写<br>Type 14<br>INTERNAL<br>LBMF LUT<br>Power / aux A≠B |
| M07<br>线性 | 4096×2304<br>16:9 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>19.685 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | VC 0,1<br>0x30 · 10b<br>4096×576 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>Type 0<br>NORMAL<br>Power / aux A≠B |
| M08<br>ISZ | 4096×2304<br>16:9 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>23.526 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | VC 0,1<br>0x30 · 10b<br>2048×1152 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M09<br>ISZ | 4096×2304<br>16:9 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>23.526 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | VC 0,1<br>0x30 · 10b<br>2048×1152 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Power / aux A≠B |
| M10<br>线性 | 8192×4608<br>16:9 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>47.019 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×4608<br>起点 0,768 | — | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Power / aux A≠B |
| M11<br>双流 · 单写AG | 4096×2304<br>16:9 | 30.012 | 5076<br>2882 | 86.495 kHz<br>11.561 µs<br>26.638 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>起点 0,384 | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 125 写<br>Type 2<br>INTERNAL<br>Power / aux A≠B<br>双图像流，回调只写一组 AG |
| M12<br>LBMF | 4096×2304<br>16:9 | 20.115 | 8960<br>4872 | 98 kHz<br>10.204 µs<br>23.51 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>起点 2048,1920 | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 183 写<br>Type 14<br>INTERNAL<br>LBMF LUT<br>Power / aux A≠B |
| M13<br>线性 | 4096×2560<br>8:5 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>21.872 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 0,1<br>0x30 · 10b<br>4096×640 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>NORMAL<br>VIDEOSIZE<br>Power / aux A≠B |
| M14<br>ISZ | 4096×2560<br>8:5 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>26.14 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>起点 2048,1792 | — | VC 0,1<br>0x30 · 10b<br>2048×1280 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;8×<br>Capture 固定 1× | 主路 ISO 50–400<br>1× 基线 ISO 50 | 123 写<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M15<br>线性 | 4096×2560<br>8:5 | 60.1 | 4616<br>3163 | 190.096 kHz<br>5.26 µs<br>13.467 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>4096×2560<br>起点 0,256 | — | VC 0<br>0x30 · 10b<br>508×640 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>NORMAL<br>VIDEOSIZE<br>Power / aux A≠B |
| M16<br>240fps | 1920×1080<br>16:9 | 240.4 | 2468<br>1478 | 355.311 kHz<br>2.814 µs<br>3.04 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1920×1080<br>起点 64,228 | — | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>HFR<br>Power / aux A≠B |
| M17<br>240fps | 1280×720<br>16:9 | 240.4 | 4024<br>906 | 217.802 kHz<br>4.591 µs<br>3.306 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1280×720<br>起点 384,408 | — | VC 0<br>0x30 · 10b<br>1280×180 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x00FA | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>仅 DG 等效 ISO 50–750<br>非 Capture 窗内 · 请求 &gt;32×<br>Capture 固定 1× | 主路 ISO 72–1552<br>1× 基线 ISO 50 | 123 写<br>HFR<br>Power / aux A≠B |


### ultra_a · v0

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 次图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP | 8160×6144<br>85:64 | 10.13 | 8688<br>6400 | 64.832 kHz<br>15.424 µs<br>94.768 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>8160×6144 | — | — | — | AG 1–16×<br>0x0204/0x0205 ← 0x0020–0x0200<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–800<br>1× 基线 ISO 50 | 279 写<br>Type 17<br>QUADCFA |
| M01<br>线性 | 4080×3072<br>85:64 | 30.051 | 4584<br>4089 | 122.879 kHz<br>8.138 µs<br>25 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>4080×3072 | — | VC 1<br>0x30 · 10b<br>508×3056 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–3200<br>1× 基线 ISO 50 | 279 写<br>Type 0<br>NORMAL |
| M02<br>线性 | 4080×2296<br>510:287 | 30.051 | 4584<br>4089 | 122.879 kHz<br>8.138 µs<br>18.685 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>4080×2296<br>起点 0,388 | — | VC 1<br>0x30 · 10b<br>508×2288 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–3200<br>1× 基线 ISO 50 | 279 写<br>NORMAL |
| M03<br>线性 | 3456×2160<br>8:5 | 30.05 | 4096<br>4576 | 137.509 kHz<br>7.272 µs<br>15.708 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>3456×2160<br>起点 312,456 | — | VC 1<br>0x30 · 10b<br>432×2144 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–3200<br>1× 基线 ISO 50 | 279 写<br>NORMAL<br>VIDEOSIZE |
| M04<br>线性 | 3456×2160<br>8:5 | 60.102 | 4096<br>2288 | 137.513 kHz<br>7.272 µs<br>15.708 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>3456×2160<br>起点 312,456 | — | VC 1<br>0x30 · 10b<br>432×2144 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–3200<br>1× 基线 ISO 50 | 279 写<br>NORMAL<br>VIDEOSIZE |
| M05<br>线性 | 3680×2760<br>4:3 | 30.051 | 4584<br>4088 | 122.848 kHz<br>8.14 µs<br>22.467 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>3680×2760<br>起点 200,156 | — | VC 1<br>0x30 · 10b<br>460×2752 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–3200<br>1× 基线 ISO 50 | 279 写<br>Type 0<br>BOKEHSBIN |
| M06<br>线性 | 4080×3072<br>85:64 | 21.17 | 8192<br>3248 | 68.76 kHz<br>14.543 µs<br>44.677 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>4080×3072<br>起点 2040,1536 | — | — | — | AG 1–16×<br>0x0204/0x0205 ← 0x0020–0x0200<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–800<br>1× 基线 ISO 50 | 279 写<br>Type 11<br>QUADCFA |
| M07<br>线性 | 2560×1920<br>4:3 | 30.01 | 8688<br>2160 | 64.822 kHz<br>15.427 µs<br>29.62 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>2560×1920<br>起点 2800,2112 | — | — | — | AG 1–16×<br>0x0204/0x0205 ← 0x0020–0x0200<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–800<br>1× 基线 ISO 50 | 279 写<br>Type 11<br>QUADCFA |
| M08<br>240fps | 1920×1080<br>16:9 | 240.423 | 2072<br>1199 | 288.267 kHz<br>3.469 µs<br>3.747 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>1920×1080<br>起点 60,228 | — | VC 1<br>0x30 · 10b<br>480×536 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–3200<br>1× 基线 ISO 50 | 279 写<br>HFR |
| M09<br>线性 | 1440×1080<br>4:3 | 10.07 | 12288<br>4550 | 45.819 kHz<br>21.825 µs<br>23.571 ms | 160<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>1440×1080 | — | — | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–3200<br>1× 基线 ISO 50 | 278 写<br>AONFDMIPI |
| M10<br>线性 | 1840×1380<br>4:3 | 30.08 | 4584<br>4084 | 122.847 kHz<br>8.14 µs<br>11.234 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>1840×1380<br>起点 1120,846 | — | VC 1<br>0x30 · 10b<br>232×1360 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | 主路 ISO 50–3200<br>1× 基线 ISO 50 | 277 写<br>Type 0<br>BOKEHSBIN |


### front_a · v0

| 模式 / 能力 | 输出 / 比例 | FPS | LLP / FLL | 行频 / 行周期 / 读出 | OP MHz / PHY | 主图像 | 次图像 | PDAF | META | 模拟增益 / 寄存器与码 | 片上 DG | 实写 ISO 区间 / DCG16 | 静态写数 / 标志 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>线性 | 6528×4896<br>4:3 | 15 | 1440<br>5332 | 79.98 kHz<br>12.503 µs<br>61.215 ms | 673.92<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>6528×4896 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–1.0068359×<br>0x0400–0x0407<br>3510=01 3511=00 3512=00<br>3510=01 3511=01 3512=C0 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 202 写<br>QUADCFA |
| M01<br>SHDR | 3264×2448<br>4:3 | 30.05 | 720<br>5324 | 159.986 kHz<br>6.251 µs<br>15.301 ms | 673.92<br>D-PHY<br>4 lanes | VC 2,3<br>0x2B · 10b<br>3264×2448 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–1.0068359×<br>0x0400–0x0407<br>3510=01 3511=00 3512=00<br>3510=01 3511=01 3512=C0 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 213 写<br>Type 0<br>NORMAL<br>SHDR |
| M02<br>双曝光 · SHDR | 3264×2448<br>4:3 | 30.05 | 720<br>2662 | 79.993 kHz<br>12.501 µs<br>30.603 ms | 673.92<br>D-PHY<br>4 lanes | VC 2,3<br>0x2B · 10b<br>3264×2448 | VC 0,1<br>0x2B · 10b<br>3264×2448 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1–5×<br>0x0400–0x1400<br>3510=01 3511=00 3512=00<br>3510=05 3511=00 3512=00<br>E1 1–5×<br>0x0400–0x1400<br>3550=01 3551=00 3552=00<br>3550=05 3551=00 3552=00<br>请求 &gt;15.9375× 时启用 | 主路 ISO 50–797<br>短帧 ISO 50–797<br>1×=50 | 214 写<br>Type 2<br>SHDR |
| M03<br>SHDR | 3264×1836<br>16:9 | 30.05 | 720<br>5324 | 159.986 kHz<br>6.251 µs<br>11.476 ms | 673.92<br>D-PHY<br>4 lanes | VC 2,3<br>0x2B · 10b<br>3264×1836<br>起点 0,608 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–1.0068359×<br>0x0400–0x0407<br>3510=01 3511=00 3512=00<br>3510=01 3511=01 3512=C0 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 213 写<br>Type 0<br>NORMAL<br>VIDEOCALL<br>SHDR<br>VIDEOSIZE<br>THIRDAPP169 |
| M04<br>双曝光 · SHDR | 3264×1836<br>16:9 | 30.05 | 720<br>2662 | 79.993 kHz<br>12.501 µs<br>22.952 ms | 673.92<br>D-PHY<br>4 lanes | VC 2,3<br>0x2B · 10b<br>3264×1836<br>起点 0,608 | VC 0,1<br>0x2B · 10b<br>3264×1836<br>起点 0,608 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1–5×<br>0x0400–0x1400<br>3510=01 3511=00 3512=00<br>3510=05 3511=00 3512=00<br>E1 1–5×<br>0x0400–0x1400<br>3550=01 3551=00 3552=00<br>3550=05 3551=00 3552=00<br>请求 &gt;15.9375× 时启用 | 主路 ISO 50–797<br>短帧 ISO 50–797<br>1×=50 | 213 写<br>Type 2<br>SHDR<br>VIDEOSIZE |
| M05<br>线性 | 3264×1836<br>16:9 | 60 | 720<br>2662 | 159.72 kHz<br>6.261 µs<br>11.495 ms | 673.92<br>D-PHY<br>4 lanes | VC 2<br>0x2B · 10b<br>3264×1836<br>起点 0,608 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–1.0068359×<br>0x0400–0x0407<br>3510=01 3511=00 3512=00<br>3510=01 3511=01 3512=C0 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 202 写<br>NORMAL<br>VIDEOSIZE<br>THIRDAPP169 |
| M06<br>120fps | 1632×918<br>16:9 | 120.21 | 360<br>2662 | 319.999 kHz<br>3.125 µs<br>2.869 ms | 673.92<br>D-PHY<br>4 lanes | VC 2<br>0x2B · 10b<br>1632×918<br>起点 0,608 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–1.0068359×<br>0x0400–0x0407<br>3510=01 3511=00 3512=00<br>3510=01 3511=01 3512=C0 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 202 写<br>HFR |
| M07<br>线性 | 1632×1224<br>4:3 | 10 | 2736<br>3368 | 33.68 kHz<br>29.691 µs<br>36.342 ms | 80<br>D-PHY<br>1 lane | VC 0<br>0x2B · 10b<br>1632×1224 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–5×<br>0x0400–0x1400<br>3510=01 3511=00 3512=00<br>3510=05 3511=00 3512=00<br>请求 &gt;15.9375× 时启用 | 主路 ISO 50–797<br>1× 基线 ISO 50 | 602 写<br>AONFDMIPI |


## All Physical Module Modes (English)

### wide_a · v0

| Mode / flags | Output / ratio | FPS | LLP / FLL | Line rate / time / readout | OP MHz / PHY | Main image | Secondary image | PDAF | META | Analog gain / register codes | On-chip DG | Written ISO / DCG16 | Writes / flags |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP | 8192×6144<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>62.915 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 16<br>QUADCFA<br>Init A≠B |
| M01<br>SHDR | 4096×3072<br>4:3 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>36.864 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 0,1<br>0x19 · 10b<br>4096×768 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |
| M02<br>ISZ | 4096×3072<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>31.457 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | VC 0,1<br>0x19 · 10b<br>2048×1536 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Init A≠B |
| M03<br>ISZ | 4096×3072<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>31.457 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | VC 0,1<br>0x19 · 10b<br>2048×1536 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M04<br>Split DXG | 4096×3072<br>4:3 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>78.316 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x19 · 10b<br>4096×768 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Sec E1 ISO 50–3188<br>R1–16× coupled targets · separate caps at ~5.77× conversion<br>1×=50 | 451 writes<br>Type 19<br>DCG<br>Init A≠B<br>DXG timing · split 2×RAW10, merge off. Independent 0x3540–42 writes; at 0x3823=06, a hardware shutter lock needs a RAW pixel test |
| M05<br>Stagger2 · Dual exp. | 4096×3072<br>4:3 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>82.575 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x19 · 10b<br>4096×768 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Short ISO 50–3188<br>1×=50 | 451 writes<br>Type 2<br>SHDR<br>Init A≠B<br>DOL2 staggered exposures · 0x3823=84 · independent gains, not DCG |
| M06<br>Quad + DOL2 · Dual exp. | 4096×3072<br>4:3 | 30.00192 | 720<br>1736 | 52.083 kHz<br>19.2 µs<br>58.982 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | VC 2,3<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–797<br>Short ISO 50–797<br>1×=50 | 451 writes<br>Type 12<br>INTERNAL<br>Init A≠B<br>Stagger2 · 0x3823=84 · not DCG |
| M07<br>50MP | 8192×6144<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>62.915 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Init A≠B |
| M08<br>SHDR | 4096×2304<br>16:9 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>27.648 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | — | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |
| M09<br>ISZ | 4096×2304<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>23.593 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | VC 0,1<br>0x19 · 10b<br>2048×1152 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Init A≠B |
| M10<br>ISZ | 4096×2304<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>23.593 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | VC 0,1<br>0x19 · 10b<br>2048×1152 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M11<br>Split DXG | 4096×2304<br>16:9 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>58.737 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | VC 0,1<br>0x19 · 10b<br>4096×576 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Sec E1 ISO 50–3188<br>R1–16× coupled targets · separate caps at ~5.77× conversion<br>1×=50 | 451 writes<br>Type 19<br>DCG<br>Init A≠B<br>DXG timing · split 2×RAW10, merge off. Independent 0x3540–42 writes; at 0x3823=06, a hardware shutter lock needs a RAW pixel test |
| M12<br>Stagger2 · Dual exp. | 4096×2304<br>16:9 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>61.932 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Short ISO 50–3188<br>1×=50 | 451 writes<br>Type 2<br>SHDR<br>Init A≠B<br>DOL2 staggered exposures · 0x3823=84 · independent gains, not DCG |
| M13<br>Quad + DOL2 · Dual exp. | 4096×2304<br>16:9 | 30.00192 | 720<br>1736 | 52.083 kHz<br>19.2 µs<br>44.237 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–797<br>Short ISO 50–797<br>1×=50 | 451 writes<br>Type 12<br>INTERNAL<br>Init A≠B<br>Stagger2 · 0x3823=84 · not DCG |
| M14<br>Linear | 8192×4608<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>47.186 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×4608<br>ROI 0,768 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Init A≠B |
| M15<br>SHDR | 4096×2560<br>8:5 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>30.72 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>NORMAL<br>SHDR<br>VIDEOSIZE<br>THIRDAPP169<br>Init A≠B |
| M16<br>Split DXG | 4096×2560<br>8:5 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>65.263 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | VC 2,3<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | VC 0,1<br>0x19 · 10b<br>4096×640 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Sec E1 ISO 50–3188<br>R1–16× coupled targets · separate caps at ~5.77× conversion<br>1×=50 | 451 writes<br>Type 19<br>DCG<br>VIDEOSIZE<br>Init A≠B<br>DXG timing · split 2×RAW10, merge off. Independent 0x3540–42 writes; at 0x3823=06, a hardware shutter lock needs a RAW pixel test |
| M17<br>Stagger2 · Dual exp. | 4096×2560<br>8:5 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>68.813 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | VC 2,3<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Short ISO 50–3188<br>1×=50 | 451 writes<br>SHDR<br>VIDEOSIZE<br>Init A≠B<br>DOL2 staggered exposures · 0x3823=84 · independent gains, not DCG |
| M18<br>ISZ | 4096×2560<br>8:5 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>26.214 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 2048,1792 | — | VC 0,1<br>0x19 · 10b<br>2048×1280 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M19<br>Single RAW14 | 4096×2560<br>8:5 | 30.04808 | 960<br>2600 | 78.125 kHz<br>12.8 µs<br>32.768 ms | 1614<br>C-PHY<br>3 trios | VC 0,1<br>0x2D · 14b<br>4096×2560<br>ROI 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>VIDEONIGHT<br>RAW14<br>Init A≠B<br>Single RAW14, not DCG |
| M20<br>On-Chip DCG14 | 4096×2560<br>8:5 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>65.263 ms | 1614<br>C-PHY<br>3 trios | VC 0,1<br>0x2D · 14b<br>4096×2560<br>ROI 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x03E8 | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>E1 same shutter ISO 50–3188<br>Default: same shutter, same AG<br>16× compensation: E0 clips at request ISO 1150<br>1×=50 | 451 writes<br>VIDEONIGHT<br>DCGCOMBINE<br>RAW14<br>Init A≠B<br>DXG combine · only on-chip merge · 1×RAW14 · 0x6EEC locks CIT |
| M21<br>SHDR | 4096×1840<br>256:115 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>22.08 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>ROI 0,616 | — | VC 0,1<br>0x19 · 10b<br>4096×460 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>SHDR<br>VIDEOSIZE<br>Init A≠B |
| M22<br>Split DXG | 4096×1840<br>256:115 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>46.908 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>ROI 0,616 | VC 2,3<br>0x2B · 10b<br>4096×1840<br>ROI 0,616 | VC 0,1<br>0x19 · 10b<br>4096×460 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Sec E1 ISO 50–3188<br>R1–16× coupled targets · separate caps at ~5.77× conversion<br>1×=50 | 451 writes<br>Type 19<br>DCG<br>VIDEOSIZE<br>Init A≠B<br>DXG timing · split 2×RAW10, merge off. Independent 0x3540–42 writes; at 0x3823=06, a hardware shutter lock needs a RAW pixel test |
| M23<br>Stagger2 · Dual exp. | 4096×1840<br>256:115 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>49.459 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>ROI 0,616 | VC 2,3<br>0x2B · 10b<br>4096×1840<br>ROI 0,616 | VC 0,1<br>0x19 · 10b<br>4096×460 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Short ISO 50–3188<br>1×=50 | 451 writes<br>SHDR<br>VIDEOSIZE<br>Init A≠B<br>DOL2 staggered exposures · 0x3823=84 · independent gains, not DCG |
| M24<br>Linear | 2880×2160<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>22.118 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>2880×2160<br>ROI 2656,1992 | — | VC 0<br>0x19 · 10b<br>1440×1080 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 11<br>QUADCFA<br>Init A≠B |
| M25<br>Linear | 4096×2560<br>8:5 | 60 | 900<br>1386 | 83.16 kHz<br>12.025 µs<br>30.784 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | — | VC 0<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>NORMAL<br>VIDEOSIZE<br>THIRDAPP169<br>Init A≠B |
| M26<br>8K | 7680×4320<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>44.237 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>7680×4320<br>ROI 256,912 | — | VC 0<br>0x19 · 10b<br>3840×2160 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>QUADCFA<br>VIDEOSIZE<br>Init A≠B |
| M27<br>240fps | 1920×1080<br>16:9 | 240 | 900<br>346 | 83.04 kHz<br>12.042 µs<br>13.006 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1920×1080<br>ROI 64,228 | — | VC 0<br>0x19 · 10b<br>1920×540 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x00FA | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>HFR<br>Init A≠B |
| M28<br>240fps | 1280×720<br>16:9 | 240 | 900<br>346 | 83.04 kHz<br>12.042 µs<br>8.671 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1280×720<br>ROI 384,408 | — | VC 0<br>0x19 · 10b<br>1280×360 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x00FA | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 443 writes<br>HFR<br>Init A≠B |
| M29<br>480fps | 1088×612<br>16:9 | 480 | 908<br>172 | 82.56 kHz<br>12.112 µs<br>7.413 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1088×612<br>ROI 480,462 | — | VC 0<br>0x19 · 10b<br>1088×306 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x008A | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>HFR<br>Init A≠B |
| M30<br>50MP | 8192×6144<br>4:3 | 12 | 1924<br>3248 | 38.976 kHz<br>25.657 µs<br>157.635 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 16<br>QUADCFA<br>RAWFULL<br>Init A≠B |
| M31<br>SHDR | 4096×2304<br>16:9 | 60 | 900<br>1386 | 83.16 kHz<br>12.025 µs<br>27.706 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | — | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |


### wide_b · v0

| Mode / flags | Output / ratio | FPS | LLP / FLL | Line rate / time / readout | OP MHz / PHY | Main image | Secondary image | PDAF | META | Analog gain / register codes | On-chip DG | Written ISO / DCG16 | Writes / flags |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP | 8192×6144<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>62.915 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 16<br>QUADCFA<br>Init A≠B |
| M01<br>SHDR | 4096×3072<br>4:3 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>36.864 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 0,1<br>0x19 · 10b<br>4096×768 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |
| M02<br>ISZ | 4096×3072<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>31.457 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | VC 0,1<br>0x19 · 10b<br>2048×1536 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Init A≠B |
| M03<br>ISZ | 4096×3072<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>31.457 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | VC 0,1<br>0x19 · 10b<br>2048×1536 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M04<br>Split DXG | 4096×3072<br>4:3 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>78.316 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x19 · 10b<br>4096×768 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Sec E1 ISO 50–3188<br>R1–16× coupled targets · separate caps at ~5.77× conversion<br>1×=50 | 451 writes<br>Type 19<br>DCG<br>Init A≠B<br>DXG timing · split 2×RAW10, merge off. Independent 0x3540–42 writes; at 0x3823=06, a hardware shutter lock needs a RAW pixel test |
| M05<br>Stagger2 · Dual exp. | 4096×3072<br>4:3 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>82.575 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | VC 0,1<br>0x19 · 10b<br>4096×768 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Short ISO 50–3188<br>1×=50 | 451 writes<br>Type 2<br>SHDR<br>Init A≠B<br>DOL2 staggered exposures · 0x3823=84 · independent gains, not DCG |
| M06<br>Quad + DOL2 · Dual exp. | 4096×3072<br>4:3 | 30.00192 | 720<br>1736 | 52.083 kHz<br>19.2 µs<br>58.982 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | VC 2,3<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–797<br>Short ISO 50–797<br>1×=50 | 451 writes<br>Type 12<br>INTERNAL<br>Init A≠B<br>Stagger2 · 0x3823=84 · not DCG |
| M07<br>50MP | 8192×6144<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>62.915 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Init A≠B |
| M08<br>SHDR | 4096×2304<br>16:9 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>27.648 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | — | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |
| M09<br>ISZ | 4096×2304<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>23.593 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | VC 0,1<br>0x19 · 10b<br>2048×1152 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Init A≠B |
| M10<br>ISZ | 4096×2304<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>23.593 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | VC 0,1<br>0x19 · 10b<br>2048×1152 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M11<br>Split DXG | 4096×2304<br>16:9 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>58.737 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | VC 0,1<br>0x19 · 10b<br>4096×576 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Sec E1 ISO 50–3188<br>R1–16× coupled targets · separate caps at ~5.77× conversion<br>1×=50 | 451 writes<br>Type 19<br>DCG<br>Init A≠B<br>DXG timing · split 2×RAW10, merge off. Independent 0x3540–42 writes; at 0x3823=06, a hardware shutter lock needs a RAW pixel test |
| M12<br>Stagger2 · Dual exp. | 4096×2304<br>16:9 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>61.932 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Short ISO 50–3188<br>1×=50 | 451 writes<br>Type 2<br>SHDR<br>Init A≠B<br>DOL2 staggered exposures · 0x3823=84 · independent gains, not DCG |
| M13<br>Quad + DOL2 · Dual exp. | 4096×2304<br>16:9 | 30.00192 | 720<br>1736 | 52.083 kHz<br>19.2 µs<br>44.237 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–797<br>Short ISO 50–797<br>1×=50 | 451 writes<br>Type 12<br>INTERNAL<br>Init A≠B<br>Stagger2 · 0x3823=84 · not DCG |
| M14<br>Linear | 8192×4608<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>47.186 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×4608<br>ROI 0,768 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Init A≠B |
| M15<br>SHDR | 4096×2560<br>8:5 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>30.72 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>NORMAL<br>SHDR<br>VIDEOSIZE<br>THIRDAPP169<br>Init A≠B |
| M16<br>Split DXG | 4096×2560<br>8:5 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>65.263 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | VC 2,3<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | VC 0,1<br>0x19 · 10b<br>4096×640 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Sec E1 ISO 50–3188<br>R1–16× coupled targets · separate caps at ~5.77× conversion<br>1×=50 | 451 writes<br>Type 19<br>DCG<br>VIDEOSIZE<br>Init A≠B<br>DXG timing · split 2×RAW10, merge off. Independent 0x3540–42 writes; at 0x3823=06, a hardware shutter lock needs a RAW pixel test |
| M17<br>Stagger2 · Dual exp. | 4096×2560<br>8:5 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>68.813 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | VC 2,3<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Short ISO 50–3188<br>1×=50 | 451 writes<br>SHDR<br>VIDEOSIZE<br>Init A≠B<br>DOL2 staggered exposures · 0x3823=84 · independent gains, not DCG |
| M18<br>ISZ | 4096×2560<br>8:5 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>26.214 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 2048,1792 | — | VC 0,1<br>0x19 · 10b<br>2048×1280 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>QUADCFA<br>INSENSORZOOM<br>Init A≠B |
| M19<br>Single RAW14 | 4096×2560<br>8:5 | 30.04808 | 960<br>2600 | 78.125 kHz<br>12.8 µs<br>32.768 ms | 1614<br>C-PHY<br>3 trios | VC 0,1<br>0x2D · 14b<br>4096×2560<br>ROI 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>VIDEONIGHT<br>RAW14<br>Init A≠B<br>Single RAW14, not DCG |
| M20<br>On-Chip DCG14 | 4096×2560<br>8:5 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>65.263 ms | 1614<br>C-PHY<br>3 trios | VC 0,1<br>0x2D · 14b<br>4096×2560<br>ROI 0,256 | — | VC 0,1<br>0x19 · 10b<br>4096×640 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x03E8 | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>E1 same shutter ISO 50–3188<br>Default: same shutter, same AG<br>16× compensation: E0 clips at request ISO 1150<br>1×=50 | 451 writes<br>VIDEONIGHT<br>DCGCOMBINE<br>RAW14<br>Init A≠B<br>DXG combine · only on-chip merge · 1×RAW14 · 0x6EEC locks CIT |
| M21<br>SHDR | 4096×1840<br>256:115 | 30.04086 | 900<br>2774 | 83.333 kHz<br>12 µs<br>22.08 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>ROI 0,616 | — | VC 0,1<br>0x19 · 10b<br>4096×460 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>SHDR<br>VIDEOSIZE<br>Init A≠B |
| M22<br>Split DXG | 4096×1840<br>256:115 | 30.03518 | 1912<br>1306 | 39.226 kHz<br>25.493 µs<br>46.908 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>ROI 0,616 | VC 2,3<br>0x2B · 10b<br>4096×1840<br>ROI 0,616 | VC 0,1<br>0x19 · 10b<br>4096×460 | — | E0 AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>E1 AG 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Sec E1 ISO 50–3188<br>R1–16× coupled targets · separate caps at ~5.77× conversion<br>1×=50 | 451 writes<br>Type 19<br>DCG<br>VIDEOSIZE<br>Init A≠B<br>DXG timing · split 2×RAW10, merge off. Independent 0x3540–42 writes; at 0x3823=06, a hardware shutter lock needs a RAW pixel test |
| M23<br>Stagger2 · Dual exp. | 4096×1840<br>256:115 | 30.05039 | 2016<br>1238 | 37.202 kHz<br>26.88 µs<br>49.459 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×1840<br>ROI 0,616 | VC 2,3<br>0x2B · 10b<br>4096×1840<br>ROI 0,616 | VC 0,1<br>0x19 · 10b<br>4096×460 | — | AG-E0 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>AG-E1 1–63.75×<br>0x3548/0x3549 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1× · 0x0400<br>350A=01 350B=00 350C=00<br>E1 1× · 0x0400<br>354A=01 354B=00 354C=00 | Main ISO 50–3188<br>Short ISO 50–3188<br>1×=50 | 451 writes<br>SHDR<br>VIDEOSIZE<br>Init A≠B<br>DOL2 staggered exposures · 0x3823=84 · independent gains, not DCG |
| M24<br>Linear | 2880×2160<br>4:3 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>22.118 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>2880×2160<br>ROI 2656,1992 | — | VC 0<br>0x19 · 10b<br>1440×1080 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 11<br>QUADCFA<br>Init A≠B |
| M25<br>Linear | 4096×2560<br>8:5 | 60 | 900<br>1386 | 83.16 kHz<br>12.025 µs<br>30.784 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | — | VC 0<br>0x19 · 10b<br>4096×640 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>NORMAL<br>VIDEOSIZE<br>THIRDAPP169<br>Init A≠B |
| M26<br>8K | 7680×4320<br>16:9 | 30.06658 | 768<br>3248 | 97.656 kHz<br>10.24 µs<br>44.237 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>7680×4320<br>ROI 256,912 | — | VC 0<br>0x19 · 10b<br>3840×2160 | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>QUADCFA<br>VIDEOSIZE<br>Init A≠B |
| M27<br>240fps | 1920×1080<br>16:9 | 240 | 900<br>346 | 83.04 kHz<br>12.042 µs<br>13.006 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1920×1080<br>ROI 64,228 | — | VC 0<br>0x19 · 10b<br>1920×540 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x00FA | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>HFR<br>Init A≠B |
| M28<br>240fps | 1280×720<br>16:9 | 240 | 900<br>346 | 83.04 kHz<br>12.042 µs<br>8.671 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1280×720<br>ROI 384,408 | — | VC 0<br>0x19 · 10b<br>1280×360 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x00FA | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 443 writes<br>HFR<br>Init A≠B |
| M29<br>480fps | 1088×612<br>16:9 | 480 | 908<br>172 | 82.56 kHz<br>12.112 µs<br>7.413 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1088×612<br>ROI 480,462 | — | VC 0<br>0x19 · 10b<br>1088×306 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x008A | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>HFR<br>Init A≠B |
| M30<br>50MP | 8192×6144<br>4:3 | 12 | 1924<br>3248 | 38.976 kHz<br>25.657 µs<br>157.635 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–797<br>1× Base ISO 50 | 447 writes<br>Type 16<br>QUADCFA<br>RAWFULL<br>Init A≠B |
| M31<br>SHDR | 4096×2304<br>16:9 | 60 | 900<br>1386 | 83.16 kHz<br>12.025 µs<br>27.706 ms | 2304.8064<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | — | VC 0,1<br>0x19 · 10b<br>4096×576 | — | AG 1–63.75×<br>0x3508/0x3509 ← 0x0100–0x3FC0<br>CIT 0x3500 ← 0x03E8 | 1× · 0x0400<br>350A=01 350B=00 350C=00 | Main ISO 50–3188<br>1× Base ISO 50 | 447 writes<br>Type 0<br>NORMAL<br>SHDR<br>Init A≠B |


### tele5x_a · v0

| Mode / flags | Output / ratio | FPS | LLP / FLL | Line rate / time / readout | OP MHz / PHY | Main image | Secondary image | PDAF | META | Analog gain / register codes | On-chip DG | Written ISO / DCG16 | Writes / flags |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP | 8192×6144<br>4:3 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>62.692 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | VC 0,1<br>0x30 · 10b<br>4096×3072 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 16<br>QUADCFA<br>Power / aux A≠B |
| M01<br>Linear | 4096×3072<br>4:3 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>26.246 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 0,1<br>0x30 · 10b<br>4096×768 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>Type 0<br>NORMAL<br>Power / aux A≠B |
| M02<br>ISZ | 4096×3072<br>4:3 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>31.368 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | VC 0,1<br>0x30 · 10b<br>2048×1536 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M03<br>ISZ | 4096×3072<br>4:3 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>31.368 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | VC 0,1<br>0x30 · 10b<br>2048×1536 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Power / aux A≠B |
| M04<br>50MP | 8192×6144<br>4:3 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>62.692 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | VC 0,1<br>0x30 · 10b<br>4096×3072 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Power / aux A≠B |
| M05<br>Dual-Stream · 1-Bank AG | 4096×3072<br>4:3 | 27.476 | 5076<br>3148 | 86.494 kHz<br>11.561 µs<br>35.517 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 125 writes<br>Type 2<br>INTERNAL<br>Power / aux A≠B<br>Two image streams, one dynamically written AG bank |
| M06<br>LBMF | 4096×3072<br>4:3 | 15.293 | 8960<br>6408 | 97.998 kHz<br>10.204 µs<br>31.348 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | VC 2,3<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 183 writes<br>Type 14<br>INTERNAL<br>LBMF LUT<br>Power / aux A≠B |
| M07<br>Linear | 4096×2304<br>16:9 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>19.685 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | — | VC 0,1<br>0x30 · 10b<br>4096×576 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>Type 0<br>NORMAL<br>Power / aux A≠B |
| M08<br>ISZ | 4096×2304<br>16:9 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>23.526 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | VC 0,1<br>0x30 · 10b<br>2048×1152 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M09<br>ISZ | 4096×2304<br>16:9 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>23.526 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | VC 0,1<br>0x30 · 10b<br>2048×1152 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Power / aux A≠B |
| M10<br>Linear | 8192×4608<br>16:9 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>47.019 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×4608<br>ROI 0,768 | — | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Power / aux A≠B |
| M11<br>Dual-Stream · 1-Bank AG | 4096×2304<br>16:9 | 30.012 | 5076<br>2882 | 86.495 kHz<br>11.561 µs<br>26.638 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 125 writes<br>Type 2<br>INTERNAL<br>Power / aux A≠B<br>Two image streams, one dynamically written AG bank |
| M12<br>LBMF | 4096×2304<br>16:9 | 20.115 | 8960<br>4872 | 98 kHz<br>10.204 µs<br>23.51 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 183 writes<br>Type 14<br>INTERNAL<br>LBMF LUT<br>Power / aux A≠B |
| M13<br>Linear | 4096×2560<br>8:5 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>21.872 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | — | VC 0,1<br>0x30 · 10b<br>4096×640 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>NORMAL<br>VIDEOSIZE<br>Power / aux A≠B |
| M14<br>ISZ | 4096×2560<br>8:5 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>26.14 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 2048,1792 | — | VC 0,1<br>0x30 · 10b<br>2048×1280 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M15<br>Linear | 4096×2560<br>8:5 | 60.1 | 4616<br>3163 | 190.096 kHz<br>5.26 µs<br>13.467 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | — | VC 0<br>0x30 · 10b<br>508×640 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>NORMAL<br>VIDEOSIZE<br>Power / aux A≠B |
| M16<br>240fps | 1920×1080<br>16:9 | 240.4 | 2468<br>1478 | 355.311 kHz<br>2.814 µs<br>3.04 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1920×1080<br>ROI 64,228 | — | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>HFR<br>Power / aux A≠B |
| M17<br>240fps | 1280×720<br>16:9 | 240.4 | 4024<br>906 | 217.802 kHz<br>4.591 µs<br>3.306 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1280×720<br>ROI 384,408 | — | VC 0<br>0x30 · 10b<br>1280×180 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x00FA | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>HFR<br>Power / aux A≠B |


### tele5x_b · v0

| Mode / flags | Output / ratio | FPS | LLP / FLL | Line rate / time / readout | OP MHz / PHY | Main image | Secondary image | PDAF | META | Analog gain / register codes | On-chip DG | Written ISO / DCG16 | Writes / flags |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP | 8192×6144<br>4:3 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>62.692 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | VC 0,1<br>0x30 · 10b<br>4096×3072 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 16<br>QUADCFA<br>Power / aux A≠B |
| M01<br>Linear | 4096×3072<br>4:3 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>26.246 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | — | VC 0,1<br>0x30 · 10b<br>4096×768 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>Type 0<br>NORMAL<br>Power / aux A≠B |
| M02<br>ISZ | 4096×3072<br>4:3 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>31.368 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | VC 0,1<br>0x30 · 10b<br>2048×1536 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M03<br>ISZ | 4096×3072<br>4:3 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>31.368 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | VC 0,1<br>0x30 · 10b<br>2048×1536 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Power / aux A≠B |
| M04<br>50MP | 8192×6144<br>4:3 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>62.692 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×6144 | — | VC 0,1<br>0x30 · 10b<br>4096×3072 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Power / aux A≠B |
| M05<br>Dual-Stream · 1-Bank AG | 4096×3072<br>4:3 | 27.476 | 5076<br>3148 | 86.494 kHz<br>11.561 µs<br>35.517 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072 | VC 2,3<br>0x2B · 10b<br>4096×3072 | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 125 writes<br>Type 2<br>INTERNAL<br>Power / aux A≠B<br>Two image streams, one dynamically written AG bank |
| M06<br>LBMF | 4096×3072<br>4:3 | 15.293 | 8960<br>6408 | 97.998 kHz<br>10.204 µs<br>31.348 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | VC 2,3<br>0x2B · 10b<br>4096×3072<br>ROI 2048,1536 | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 183 writes<br>Type 14<br>INTERNAL<br>LBMF LUT<br>Power / aux A≠B |
| M07<br>Linear | 4096×2304<br>16:9 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>19.685 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | — | VC 0,1<br>0x30 · 10b<br>4096×576 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>Type 0<br>NORMAL<br>Power / aux A≠B |
| M08<br>ISZ | 4096×2304<br>16:9 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>23.526 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | VC 0,1<br>0x30 · 10b<br>2048×1152 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 6<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M09<br>ISZ | 4096×2304<br>16:9 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>23.526 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | VC 0,1<br>0x30 · 10b<br>2048×1152 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 11<br>QUADCFA<br>QNOREMOSAIC<br>INSENSORZOOM<br>Power / aux A≠B |
| M10<br>Linear | 8192×4608<br>16:9 | 15.008 | 8960<br>6530 | 98.002 kHz<br>10.204 µs<br>47.019 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>8192×4608<br>ROI 0,768 | — | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>Type 17<br>QUADCFA<br>QNOREMOSAIC<br>Power / aux A≠B |
| M11<br>Dual-Stream · 1-Bank AG | 4096×2304<br>16:9 | 30.012 | 5076<br>2882 | 86.495 kHz<br>11.561 µs<br>26.638 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>ROI 0,384 | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 125 writes<br>Type 2<br>INTERNAL<br>Power / aux A≠B<br>Two image streams, one dynamically written AG bank |
| M12<br>LBMF | 4096×2304<br>16:9 | 20.115 | 8960<br>4872 | 98 kHz<br>10.204 µs<br>23.51 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | VC 2,3<br>0x2B · 10b<br>4096×2304<br>ROI 2048,1920 | — | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 183 writes<br>Type 14<br>INTERNAL<br>LBMF LUT<br>Power / aux A≠B |
| M13<br>Linear | 4096×2560<br>8:5 | 30.05 | 7500<br>3895 | 117.045 kHz<br>8.544 µs<br>21.872 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | — | VC 0,1<br>0x30 · 10b<br>4096×640 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>NORMAL<br>VIDEOSIZE<br>Power / aux A≠B |
| M14<br>ISZ | 4096×2560<br>8:5 | 30.05 | 8960<br>3259 | 97.933 kHz<br>10.211 µs<br>26.14 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0,1<br>0x2B · 10b<br>4096×2560<br>ROI 2048,1792 | — | VC 0,1<br>0x30 · 10b<br>2048×1280 | — | AG 1–8×<br>0x0204/0x0205 ← 0x0000–0x0380<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;8×<br>Capture holds 1× | Main ISO 50–400<br>1× Base ISO 50 | 123 writes<br>QUADCFA<br>INSENSORZOOM<br>Power / aux A≠B |
| M15<br>Linear | 4096×2560<br>8:5 | 60.1 | 4616<br>3163 | 190.096 kHz<br>5.26 µs<br>13.467 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>4096×2560<br>ROI 0,256 | — | VC 0<br>0x30 · 10b<br>508×640 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>NORMAL<br>VIDEOSIZE<br>Power / aux A≠B |
| M16<br>240fps | 1920×1080<br>16:9 | 240.4 | 2468<br>1478 | 355.311 kHz<br>2.814 µs<br>3.04 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1920×1080<br>ROI 64,228 | — | — | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x03E8 | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>HFR<br>Power / aux A≠B |
| M17<br>240fps | 1280×720<br>16:9 | 240.4 | 4024<br>906 | 217.802 kHz<br>4.591 µs<br>3.306 ms | 1709.89056<br>C-PHY<br>3 trios | VC 0<br>0x2B · 10b<br>1280×720<br>ROI 384,408 | — | VC 0<br>0x30 · 10b<br>1280×180 | — | AG 1.4301676–31.030303×<br>0x0204/0x0205 ← 0x0134–0x03DF<br>CIT 0x0202 ← 0x00FA | E0 1–15×<br>0x0100–0x0F00<br>020E=01 020F=00<br>020E=0F 020F=00<br>DG-only equivalent ISO 50–750<br>Non-Capture in window · request &gt;32×<br>Capture holds 1× | Main ISO 72–1552<br>1× Base ISO 50 | 123 writes<br>HFR<br>Power / aux A≠B |


### ultra_a · v0

| Mode / flags | Output / ratio | FPS | LLP / FLL | Line rate / time / readout | OP MHz / PHY | Main image | Secondary image | PDAF | META | Analog gain / register codes | On-chip DG | Written ISO / DCG16 | Writes / flags |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>50MP | 8160×6144<br>85:64 | 10.13 | 8688<br>6400 | 64.832 kHz<br>15.424 µs<br>94.768 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>8160×6144 | — | — | — | AG 1–16×<br>0x0204/0x0205 ← 0x0020–0x0200<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–800<br>1× Base ISO 50 | 279 writes<br>Type 17<br>QUADCFA |
| M01<br>Linear | 4080×3072<br>85:64 | 30.051 | 4584<br>4089 | 122.879 kHz<br>8.138 µs<br>25 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>4080×3072 | — | VC 1<br>0x30 · 10b<br>508×3056 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–3200<br>1× Base ISO 50 | 279 writes<br>Type 0<br>NORMAL |
| M02<br>Linear | 4080×2296<br>510:287 | 30.051 | 4584<br>4089 | 122.879 kHz<br>8.138 µs<br>18.685 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>4080×2296<br>ROI 0,388 | — | VC 1<br>0x30 · 10b<br>508×2288 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–3200<br>1× Base ISO 50 | 279 writes<br>NORMAL |
| M03<br>Linear | 3456×2160<br>8:5 | 30.05 | 4096<br>4576 | 137.509 kHz<br>7.272 µs<br>15.708 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>3456×2160<br>ROI 312,456 | — | VC 1<br>0x30 · 10b<br>432×2144 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–3200<br>1× Base ISO 50 | 279 writes<br>NORMAL<br>VIDEOSIZE |
| M04<br>Linear | 3456×2160<br>8:5 | 60.102 | 4096<br>2288 | 137.513 kHz<br>7.272 µs<br>15.708 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>3456×2160<br>ROI 312,456 | — | VC 1<br>0x30 · 10b<br>432×2144 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–3200<br>1× Base ISO 50 | 279 writes<br>NORMAL<br>VIDEOSIZE |
| M05<br>Linear | 3680×2760<br>4:3 | 30.051 | 4584<br>4088 | 122.848 kHz<br>8.14 µs<br>22.467 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>3680×2760<br>ROI 200,156 | — | VC 1<br>0x30 · 10b<br>460×2752 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–3200<br>1× Base ISO 50 | 279 writes<br>Type 0<br>BOKEHSBIN |
| M06<br>Linear | 4080×3072<br>85:64 | 21.17 | 8192<br>3248 | 68.76 kHz<br>14.543 µs<br>44.677 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>4080×3072<br>ROI 2040,1536 | — | — | — | AG 1–16×<br>0x0204/0x0205 ← 0x0020–0x0200<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–800<br>1× Base ISO 50 | 279 writes<br>Type 11<br>QUADCFA |
| M07<br>Linear | 2560×1920<br>4:3 | 30.01 | 8688<br>2160 | 64.822 kHz<br>15.427 µs<br>29.62 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>2560×1920<br>ROI 2800,2112 | — | — | — | AG 1–16×<br>0x0204/0x0205 ← 0x0020–0x0200<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–800<br>1× Base ISO 50 | 279 writes<br>Type 11<br>QUADCFA |
| M08<br>240fps | 1920×1080<br>16:9 | 240.423 | 2072<br>1199 | 288.267 kHz<br>3.469 µs<br>3.747 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>1920×1080<br>ROI 60,228 | — | VC 1<br>0x30 · 10b<br>480×536 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–3200<br>1× Base ISO 50 | 279 writes<br>HFR |
| M09<br>Linear | 1440×1080<br>4:3 | 10.07 | 12288<br>4550 | 45.819 kHz<br>21.825 µs<br>23.571 ms | 160<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>1440×1080 | — | — | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–3200<br>1× Base ISO 50 | 278 writes<br>AONFDMIPI |
| M10<br>Linear | 1840×1380<br>4:3 | 30.08 | 4584<br>4084 | 122.847 kHz<br>8.14 µs<br>11.234 ms | 788.48<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>1840×1380<br>ROI 1120,846 | — | VC 1<br>0x30 · 10b<br>232×1360 | — | AG 1–64×<br>0x0204/0x0205 ← 0x0020–0x0800<br>CIT 0x0202 ← 0x03E8 | 1× · 0x0100<br>020E=01 020F=00 | Main ISO 50–3200<br>1× Base ISO 50 | 277 writes<br>Type 0<br>BOKEHSBIN |


### front_a · v0

| Mode / flags | Output / ratio | FPS | LLP / FLL | Line rate / time / readout | OP MHz / PHY | Main image | Secondary image | PDAF | META | Analog gain / register codes | On-chip DG | Written ISO / DCG16 | Writes / flags |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M00<br>Linear | 6528×4896<br>4:3 | 15 | 1440<br>5332 | 79.98 kHz<br>12.503 µs<br>61.215 ms | 673.92<br>D-PHY<br>4 lanes | VC 0<br>0x2B · 10b<br>6528×4896 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–1.0068359×<br>0x0400–0x0407<br>3510=01 3511=00 3512=00<br>3510=01 3511=01 3512=C0 | Main ISO 50–797<br>1× Base ISO 50 | 202 writes<br>QUADCFA |
| M01<br>SHDR | 3264×2448<br>4:3 | 30.05 | 720<br>5324 | 159.986 kHz<br>6.251 µs<br>15.301 ms | 673.92<br>D-PHY<br>4 lanes | VC 2,3<br>0x2B · 10b<br>3264×2448 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–1.0068359×<br>0x0400–0x0407<br>3510=01 3511=00 3512=00<br>3510=01 3511=01 3512=C0 | Main ISO 50–797<br>1× Base ISO 50 | 213 writes<br>Type 0<br>NORMAL<br>SHDR |
| M02<br>Dual exp. · SHDR | 3264×2448<br>4:3 | 30.05 | 720<br>2662 | 79.993 kHz<br>12.501 µs<br>30.603 ms | 673.92<br>D-PHY<br>4 lanes | VC 2,3<br>0x2B · 10b<br>3264×2448 | VC 0,1<br>0x2B · 10b<br>3264×2448 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1–5×<br>0x0400–0x1400<br>3510=01 3511=00 3512=00<br>3510=05 3511=00 3512=00<br>E1 1–5×<br>0x0400–0x1400<br>3550=01 3551=00 3552=00<br>3550=05 3551=00 3552=00<br>Enabled above 15.9375× request | Main ISO 50–797<br>Short ISO 50–797<br>1×=50 | 214 writes<br>Type 2<br>SHDR |
| M03<br>SHDR | 3264×1836<br>16:9 | 30.05 | 720<br>5324 | 159.986 kHz<br>6.251 µs<br>11.476 ms | 673.92<br>D-PHY<br>4 lanes | VC 2,3<br>0x2B · 10b<br>3264×1836<br>ROI 0,608 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–1.0068359×<br>0x0400–0x0407<br>3510=01 3511=00 3512=00<br>3510=01 3511=01 3512=C0 | Main ISO 50–797<br>1× Base ISO 50 | 213 writes<br>Type 0<br>NORMAL<br>VIDEOCALL<br>SHDR<br>VIDEOSIZE<br>THIRDAPP169 |
| M04<br>Dual exp. · SHDR | 3264×1836<br>16:9 | 30.05 | 720<br>2662 | 79.993 kHz<br>12.501 µs<br>22.952 ms | 673.92<br>D-PHY<br>4 lanes | VC 2,3<br>0x2B · 10b<br>3264×1836<br>ROI 0,608 | VC 0,1<br>0x2B · 10b<br>3264×1836<br>ROI 0,608 | — | — | AG-E0 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>AG-E1 1–15.9375×<br>0x3548/0x3549 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8<br>CIT 0x3540 ← 0x01FD | E0 1–5×<br>0x0400–0x1400<br>3510=01 3511=00 3512=00<br>3510=05 3511=00 3512=00<br>E1 1–5×<br>0x0400–0x1400<br>3550=01 3551=00 3552=00<br>3550=05 3551=00 3552=00<br>Enabled above 15.9375× request | Main ISO 50–797<br>Short ISO 50–797<br>1×=50 | 213 writes<br>Type 2<br>SHDR<br>VIDEOSIZE |
| M05<br>Linear | 3264×1836<br>16:9 | 60 | 720<br>2662 | 159.72 kHz<br>6.261 µs<br>11.495 ms | 673.92<br>D-PHY<br>4 lanes | VC 2<br>0x2B · 10b<br>3264×1836<br>ROI 0,608 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–1.0068359×<br>0x0400–0x0407<br>3510=01 3511=00 3512=00<br>3510=01 3511=01 3512=C0 | Main ISO 50–797<br>1× Base ISO 50 | 202 writes<br>NORMAL<br>VIDEOSIZE<br>THIRDAPP169 |
| M06<br>120fps | 1632×918<br>16:9 | 120.21 | 360<br>2662 | 319.999 kHz<br>3.125 µs<br>2.869 ms | 673.92<br>D-PHY<br>4 lanes | VC 2<br>0x2B · 10b<br>1632×918<br>ROI 0,608 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–1.0068359×<br>0x0400–0x0407<br>3510=01 3511=00 3512=00<br>3510=01 3511=01 3512=C0 | Main ISO 50–797<br>1× Base ISO 50 | 202 writes<br>HFR |
| M07<br>Linear | 1632×1224<br>4:3 | 10 | 2736<br>3368 | 33.68 kHz<br>29.691 µs<br>36.342 ms | 80<br>D-PHY<br>1 lane | VC 0<br>0x2B · 10b<br>1632×1224 | — | — | — | AG 1–15.9375×<br>0x3508/0x3509 ← 0x0100–0x0FF0<br>CIT 0x3500 ← 0x03E8 | E0 1–5×<br>0x0400–0x1400<br>3510=01 3511=00 3512=00<br>3510=05 3511=00 3512=00<br>Enabled above 15.9375× request | Main ISO 50–797<br>1× Base ISO 50 | 602 writes<br>AONFDMIPI |

