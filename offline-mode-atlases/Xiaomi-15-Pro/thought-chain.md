# Haotian 离线逆向记录 / Offline reverse-engineering record

## 2026-12-13 · 分类更正记录 / Correction log

旧版把 `DCG` 枚举和 `IMAGE_SHORT` 流名拼成了带 `+VS` 的标签，还把 E1 写成极短曝光 ISO。该标注已撤销。原厂没有在这四档声明极短曝光或片上合成；写入第二组 CIT 也不等于第二个物理快门已经生效。

复核顺序与证据如下：先核双供 BIN 的能力和流，再以同画幅 M16/M20 排除窗口差异，按 ELF 的三个分支核对 AISP 与 HAL，最后用独立扰动和跨传感器反例检验通道含义。更正为 **DXG 分离双流 2×10b** 与 **M20 唯一合成 DCG14**。以下记录可复查的输入、输出、偏移与未决实测项。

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

## 现象与基线 / Phenomenon and baseline

同一板级镜头位置可以有多个模组供应商。以完整 OTA 的阶段 1 清单为根，将芯片名、供应商、DFX role、DTBO cell 与二进制三件套一一对齐。冻结目录中的 826 个文件每次复核均使用相同的 `SHA256SUMS.txt`。

The audit starts with the full OTA manifest and joins the module descriptors, DFX roles and DTBO cells. Supplier variants stay distinct throughout the atlas.

## 逆向锚点 / Anchors and deduction

用头部版本和主体长度定容器，再沿 `SensorDriverData` 的 selector 描述符进入实际分辨率数组。按符号引用查每条流和静态写入，再从 `GetSensorLibraryAPIs` 执行注册代码取原厂回调地址。对比输入、回调输出、Fill 实际生成的 I²C 序列，逆向寄存器码的物理意义。校准树以 `aecxarbitration` 的哈希与场景父链为入口。

The header selects the container schema. The selector descriptors resolve mode, stream and static write arrays. Running the API registration yields the actual sensor callbacks. The output register sequence and tuning-tree calibration are separate inputs to the ISO calculation.

前摄 `Fill` 从映射结构 `+0x000/+0x198` 扫描 Group Hold 表。将 BIN 描述符 `0x556A4/0x556AC` 指向的记录按 ABI 编入映射，直接从 Fill 输出取得三次 `0x3208` 写入。 The front callback consumes the group hold records through the register-map ABI and emits three `0x3208` writes.

## 排除路径与踩坑 / Ruled-out paths and pitfalls

按实际头结构使用 v5 校验与记录跨度。按 `FLL × FPS` 还原行频。双流输出只证明存在两路图像。双供运行结果在实际模式、静态写入、调优标尺和回调写入全部对上后才可比较。LOFIC 标签需要能力枚举、独立第三增益和快门证据同时成立。

The v5 header determines the checksum and record stride. The line rate follows the firmware timing pair. A second image stream alone does not identify the HDR circuit. Hardware LOFIC requires the capability, independent third gain and shutter evidence together.

## 硬件边界 / Hardware limits

模拟、数字和 ISP 增益分开记录。回放所得夹限记录的是原厂驱动给定模式与参数下的写码范围。模式描述另给 CSI 图像及伴随流的格式和标称几何。实机的转换增益、RAW 有效码级、噪声、饱和与最大稳定帧率仍需采样。

The replay establishes register limits for the inputs and modes audited. Electrical conversion ratios, effective RAW levels, noise, clipping and stable frame rate require device capture.

OVX9100 M20 两路共享同一 CIT，补偿由输出 ABI `+0x80` 与有效 Q10 比值比较触发。IMX858 DG 分支保留 `0xC0C0/0xC0C8` 请求窗口状态，切换模式后窗内仍可启用片上数字增益。 M20 uses a shared integration time and a compensation threshold based on the effective Q10 ratio. IMX858 retains its digital-gain request window across mode switches.

M20 的模式徽章为「片上合成 DCG14」。差分回放独立改变 `+0x08`，`+0x0C` 保持零填充。次路请求读取 `+0x10/+0x14`。 M20 carries the On-Chip DCG14 badge. The differential replay varied `+0x08` in isolation and left `+0x0C` zero-padded. The secondary request reads `+0x10/+0x14`.

## 最小验证闭环 / Minimal verification loop

离线先固定固件哈希，复跑双解码和 ARM64 回放，再逐格检查双语 HTML 与两张长图、实写抽屉、链接、网络请求与像素哈希。实机阶段需先确认模组供应商和工作场景，固定曝光，逐步扫模拟码和短帧时序，采集实际 I²C/RAW 证据。最后比对读出、数字增益、黑电平和高光转折，分别记录原厂与实测值。

Re-run the hash check, independent decoders, callback replay and browser assertions together. The device loop starts by identifying the installed supplier and mode, then measuring fixed-exposure gain steps and the short-frame timing against the actual bus and RAW outputs.

终审以浏览器实测发现矩阵仍套用旧网格规则。整改后在 1440px 和 390px 分别量第 2 列、折行与横滑端点。第 11 列 CIT 取各模式首个 Fill 工况的实写字节，并从独立回放归档复核主、次路写码。搜索同时核对带前缀和裸地址、抽屉专有地址及跨语言留存关键词。

The audit caught the legacy grid rule in Chrome. The revised checks measure the second track, wrapping and scroll extent at 1440px and 390px. Column 11 uses the actual shutter bytes from each first Fill case, checked against the replay archive. Search tests cover both hexadecimal spellings, drawer-only addresses and search terms retained across language switches.
