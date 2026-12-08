# X90 三颗 Sony 传感器的运行时功能与校准移植手册

适用样本为 vivo X90 Pro / PD2242 的 IMX989、IMX758、IMX663。本文给出的功能是这份原厂内核模块注册、查询或尝试写入的行为。实机总线应答、校准内容、帧同步效果和输出画质均未在本次离线核查中测量。工程内试验模块的寄存器值不计入原厂证据。

| 原厂驱动 | 表中角色字符串 | 自定义 feature 表项 | 全部非空 ops / 22 | 静态函数指针非空 / 5 | 自定义回调槽位合计¹ | PDAF 能力 / 带 PDAF 描述符 / 总场景 | 有 seamless 表的场景 |
|---|---|---:|---:|---:|---:|---:|---:|
| IMX989 | rear / main | 3 | 16 | 4 | 13 | 20 / 20 / 21 | 6 |
| IMX758 | rear / tele | 3 | 16 | 4 | 12 | 12 / 12 / 14 | 3 |
| IMX663 | rear / wide | 1 | 16 | 3 | 9 | 20 / 14 / 20 | 0 |

¹ 计入 feature 表、ops 中非 `common_*` 的函数及静态上下文的非空函数。按注册位置共 **34 项**，按 `.text` 实体去重 **31 个函数**。其中 feature 表 **7 项、6 个不同实体、3 个不同 ID**。角色来自各芯片的 `sensorOtpInfo.Position_type / Module_type`，Camera2 ID 未由该表建立。下文的移植验证均可先接模拟 I²C 和 SOF 计数器。凡列为预期总线事件或测试向量，均供移植后验收。

## 1. 从注册入口定位回调

原厂文件为 AArch64 小端 ET_REL，791,984 字节，SHA-256 为 `ca0c770784ece2e76354a7d4333edf71a86500d115f3f0134bbd93de74750c64`。下文数值使用**节内偏移**。本文涉及的 `.text`、`.rodata`、`.data` 文件起点分别为 `0x25000`、`0x15dc0`、`0x1360`。例如 IMX989 测试图函数体可在文件 `0x51e58` 找到。[原厂 imgsensor.ko](../../analysis-20261117/firmware-snapshot/vendor_dlkm/lib/modules/imgsensor.ko) · [基础 BTF](../../analysis-20261117/kernel-vmlinux.btf) · [已有离线解析器](../../analysis-20261117/all-lens-sensor-inventory.py)

1. `imgsensor_subdrvs` 位于 `.rodata+0xb6f8`，4 个 ABS64 指针中前三项指向 Sony。按 entry 的 `ops` 跟到 `init_ctx`。实际函数中 `ADRP/ADD` 的重定位指向本芯片 `static_ctx`，`memcpy(ctx+0x578, static_ctx, 0x188)` 后调用 `subdrv_ctx_init`。
2. 在该 392 字节静态上下文取 `list@0x168` 和 `list_len@0x170`。BTF 类型 `subdrv_feature_control` 长 16 字节，`feature_id@0`、`func@8`。ID 名由本模块的 `ACDK_SENSOR_FEATURE_ENUM` 解出。
3. 在 `.data` 表项的 `+8` 解析 `R_AARCH64_ABS64` 到 CFI 跳板，再取跳板 **+4** 的 `R_AARCH64_JUMP26` 到函数体。CFI 符号声明长度可跨相邻槽位，不能用整段范围确定归属。RELA 节的目标节按 `sh_info` 识别。
4. 三颗的 `ops.feature_control` 都指向 `common_feature_control`（`.text+0x16fbc`）。`+0x58…+0xc0` 优先按长度扫描私表并调用 `func(ctx, para, len)`，未命中才进公共跳表。公共表以 ID 3002 为基数，目标为 `0x170a8 + s32(.rodata[0xae18 + 4*(id-3002)])`，适用范围 3002…3159。公共收尾可返回 0，调用返回值不能证明发生了总线写入。[注册链和场景清单](../../analysis-20261117/all-lens-sensor-inventory.json) · [已核对的公共 setter 分支](../../analysis-20261117/imgsensor-remaining-setters.md)

| 芯片 | entry @ .rodata | ops @ .data | init_ctx @ .text | static_ctx @ .rodata | feature 表 @ .data |
|---|---|---|---|---|---|
| 989 | `0xd5c0` | `ops +0x800` | `init_ctx +0x2c454` | `static_ctx +0xd5e8` | `feature_control_list +0x2f60`，48 B |
| 758 | `0xd770` | `ops.820 +0x7c28` | `init_ctx.821 +0x2d950` | `static_ctx.826 +0xd798` | `feature_control_list.833 +0x9d88`，48 B |
| 663 | `0xd920` | `ops.863 +0xb328` | `init_ctx.864 +0x2e734` | `static_ctx.869 +0xd948` | `feature_control_list.874 +0xd518`，16 B |

### 七个 feature 注册项

此表每行给出**函数指针所在位置**，向前 8 字节可读 ID。后两列均为 `.text` 偏移。用途、移植步骤和验证见对应芯片小节。

| 芯片 | ID / SENSOR_FEATURE_ 后缀 | 指针 @ .data | CFI 跳板 | 实体 @ .text |
|---|---|---|---|---|
| 989 | 3043 SET_TEST_PATTERN | `0x2f68` | `0x30048` | `imx989pd2242_set_test_pattern` `0x2ce58` |
| 989 | 3142 SEAMLESS_SWITCH | `0x2f78` | `0x30050` | `imx989pd2242_seamless_switch` `0x2d044` |
| 989 | 3085 SET_AWB_GAIN | `0x2f88` | `0x30040` | `adaptor_vivo_store_wb_gain` `0x1b004` |
| 758 | 3043 SET_TEST_PATTERN | `0x9d90` | `0x30058` | `imx758pd2242_set_test_pattern` `0x2dfec` |
| 758 | 3142 SEAMLESS_SWITCH | `0x9da0` | `0x30060` | `imx758td2204_seamless_switch` `0x2e134` |
| 758 | 3085 SET_AWB_GAIN | `0x9db0` | `0x30040` | `adaptor_vivo_store_wb_gain` `0x1b004` |
| 663 | 3043 SET_TEST_PATTERN | `0xd520` | `0x30068` | `imx663pd2242_set_test_pattern` `0x2ec48` |

`td2204` 是 IMX758 的原始函数名。此处的归属由 PD2242 的表项直接证明。同一 ELF 的三星 `feature_control_list.911` 才注册 3149 → `s5kgd2pd2242_set_test_pattern_data`。三个 Sony 表均没有 3149。

## 2. IMX989（13 个自定义槽位）

| 槽位和原厂实体（.text） | 原厂用途及移植步骤 | 验证方法与判据 |
|---|---|---|
| `ops.get_id` → `adaptor_vivo_get_id_by_match_seq` `0x1a19c` | 保留自定义 match 序列和每地址重试。`static_ctx+8` → `.compoundliteral.2` → 一组一项。表中 ID `0x989`，项为 I²C 写地址 `0x34`、寄存器 `0x0016`、地址类型 2、匹配值 `0x0989`、数据类型 2。helper 为 `adaptor_vivo_match_seq`。 | 模拟匹配、第一次失败第二次匹配、持续不匹配三条路径。核对成功输出 `0x989`，耗尽后输出 `0xffffffff`。 |
| `ops.init_ctx` → `init_ctx` `0x2c454` | 复制本芯片静态上下文，初始化通用字段，再存入 client 与 write ID。 | 比对 `ctx.s_ctx.list`、`mode`、`g_gain2reg` 与本芯片表，确认 I²C write ID 使用传入值。 |
| `3043` → `imx989pd2242_set_test_pattern` `0x2ce58` | 读取首个 u32。请求 5 首写 `0x020e=0`；其余请求首写 `0x0601=请求低字节`。旧值非零且发生变化时，旧值 5 加写 `0x020e=1`，其余旧值遇请求 0 加写 `0x0601=0`。最后缓存低字节到 `ctx.test_pattern`。 | `0→2` 写 `0601=02`，`2→5` 写 `020e=00`，`5→0` 依次写 `0601=00、020e=01`。`2→0` 两次写 `0601=00`。同值请求仍经过首写路径。按线上字节序解码，栈上立即数 `0x0106` 表示线上 `06 01`。 |
| `3142` → `imx989pd2242_seamless_switch` `0x2d044` | 输入为目标 scenario 和可选 AE 指针两个 64 位槽。移植同组切换、目标时序更新、group hold、fast 寄存器、切换表、可选 AE、SOF 清理的完整顺序。该函数内直接调用通用 vivo AE 计算；其条件分支还有 PRSH 写入（下文）。 | 逐方向验证 6 个同组有向切换，另测跨组、越界、空 AE。跨组应无切换写表。复核本帧与下一 SOF 的寄存器顺序，不能用函数返回 0 作为成功判据。 |
| `3085` → `adaptor_vivo_store_wb_gain` `0x1b004` | 接收 `Gr,R,B,Gb` 四个连续 u32，复制到 `ctx+0x718` 并直接调用写函数。 | 用四个不同输入检查缓存和总线同时更新，验证向量见第 5 节。 |
| `ops.write_wb_gain` → `adaptor_vivo_write_wb_gain` `0x1acc8` | 取本片四个地址，按通道右移一位，发送 16 位数据。 | 核对 `0x0b8e/90/92/94` 的寄存器顺序、地址及数据高低字节。 |
| `ops.vsync_notify` → `vsync_notify` `0x2c4b8` | 仅在 `fast_mode_on && sof_cnt > ref_sof_cnt` 清状态，再排队清 `0x3010` 和 `0x3056`，提交 I²C 缓冲。 | 连续输入参考 SOF、参考值+1、参考值+2。期望仅第二次发出这组清零，且 `ref_sof_cnt` 归零。 |
| `ops.get_sensor_tableinfo` → `imx989pd2242GetSensorTableInfo` `0x2c6dc` | 非空输出指针取得 `imx989pd2242_sensortableinfo`（`.data+0x5d8`），含 OTP/RAW 元数据。 | 核对 387 字节布局和 `rear/main`，再读第 6 节中本片的 OTP 地址、大小和分块字段。 |
| `ops.calculate_shutter_and_gain` → `adaptor_vivo_calculate_shutter_and_gain_imx989` `0x2c700` | 根据 `sensor_mode_ptr` 的 pclk、行长、最小积分行和步长处理最多五个 AE 槽，按换算后的曝光补偿增益并限幅。`+0x1b8…+0x1d4` 有本片专属校正。 | 输入非零曝光且模式最小行为 6，覆盖对齐结果 8、12，分别再减 2 成 6、10；另测空曝光槽、最小/最大增益和无效行长。 |
| `g_temp` → `get_sensor_temperature` `0x2cac8` | `sensor_init` 可按静态地址 `0x0138` 写 1，读温回调使用 `0x013a`。保留第 5 节的原厂阈值与异常返回。 | 模拟 `60/61/7f/80/e2/e3/ff`（十六进制）和读失败，逐项比对原始 32 位结果。 |
| `g_gain2reg` → `get_gain2reg` `0x2cc18` | 以 1024 代表 1×，正输入的寄存器码为 `16384 − floor(16777216 / gain)`。 | 1×、4×、64× 对应 `0000、3000、3f00`，同时测场景覆盖的上限。 |
| `s_gph` → `set_group_hold` `0x2cc34` | 缓冲 `0x0104` 与布尔 1/0，缓冲逼满时先提交，fast 状态有跳过入队的分支。 | 模拟空缓冲、接近满和 fast 三种状态，检查 hold 的成对提交以及曝光、增益的相对顺序。 |
| `s_cali` → `set_sensor_cali` `0x2cd04` | QSC 支持标志、预加载指针、大小和目标地址有效时，用 `adaptor_i2c_wr_seq_p8` 写 3072 B 到 `0x1000`，随后 `0x3206=1`。未看到对块写返回值的成功检查。 | 在模拟 EEPROM 中给首尾字节不同值，核对 `0x1000…0x1bff` 连续和使能写。空缓冲应无写。注入块写失败时单独记录是否随后仍发使能。 |

**场景与帧时序。** `seamless_switch_group` 的 1 组为 2↔15，2 组为 5↔16，3 组为 0↔13。对应目标切换表长度按顺序为 46/38、50/42、50/46 个 u16，每对 u16 表示一条地址/值。`3146` 的扩帧标志会被消费，缺标志分支可记日志并继续检查。切换时 `0x0104=1`，可向缓冲加入 `0x3010=2`，再发目标表。AE 非空时复制 `0xb8` 字节，按目标 HDR 枚举走单曝光或多曝光分支。PRSH 支路（`+0x5c4…+0x620`）比较计算值与曝光值加 `0x48`，满足条件时写 `0x3056=1` 和 `0x3058/0x305a` 的高、低段。释放 hold 并记录参考 SOF 后，由本片 vsync 回调清理。验证时应分别记录入队、实际总线提交和 SOF；静态顺序不能确定图像在哪一帧稳定。[原厂切换函数反汇编](../../analysis-20261117/camera-seamless-output-followup/imx989pd2242_seamless_switch.asm) · [分组和帧描述符](../../analysis-20261117/all-lens-sensor-inventory.json)

**PDAF、镜像与校准。** `pdaf_type=7`（CAMSV_QPD）。仅 scenario 9 能力为 0 且无 PDAF 描述符；其余 20 项有 `pdaf_cap=1` 和 DT `0x30`。15/16/19 同时列 VC0 和 VC1 的 PDAF 项。移植时按场景选择普通、`_2bining`、`_fullsize`、`_shdr` 四种 PD 信息对象。默认镜像 0。校准静态表 `eeprom_info` 位于 `.data+0x8b0`，仅 QSC 启用，源写地址 `0xa0`，EEPROM 地址 `0x1a3a…0x2639`。本片没有 PDC、LRC、XTALK 应用项或 DPC 私有 handler。原厂不提供逐通道测试图数据设置，详见第 7 节。

## 3. IMX758（12 个自定义槽位）

| 槽位和原厂实体（.text） | 原厂用途及移植步骤 | 验证方法与判据 |
|---|---|---|
| `ops.init_ctx` → `init_ctx.821` `0x2d950` | 复制 `static_ctx.826` 后调用通用初始化，再存 client 与写地址。ID 探测另走 `common_get_imgsensor_id`，本片地址表首项 `0x20`，ID 寄存器为 `0x0016、0x0017`。 | 让模拟总线返回 `07 58`，核对 ID、`eeprom_info.827` 和 `feature_control_list.833` 归属。 |
| `3043` → `imx758pd2242_set_test_pattern` `0x2dfec` | 首次从旧模式 0 进入任意模式时仅更新缓存。旧值等于请求也无写；旧值 5 切换到其他值写 `0x0601=2`；旧非零非 5 切到 0 写 `0x0601=0`。其他转换仅更新缓存。本体中未见进入 2 或 5 时的直接开启写入。 | 重置缓存后依次测 `0→2→5→0`，预期总线写次数 `0、0、1`，末次写值 **2**。另测 `0→2→0` 末次写 0。可见图案仍需画面验证。 |
| `3142` → `imx758td2204_seamless_switch` `0x2e134` | 保留同组校验、目标时序、`0x0104=1`、直写 `0x3010=2`、本片切换表、可选 AE、释放 hold 和 SOF 标记。缺扩帧标志可记录后继续；跨组或空表走早退。 | 只对 0、12、13 做组内两两切换，共 6 个有向用例。再测 `0→1` 应无切换表。用事件序列对比切换前后曝光及 fast 清理。 |
| `3085` → `adaptor_vivo_store_wb_gain` `0x1b004` | 与 989 指向同一实体。缓存 `Gr,R,B,Gb` 后调用写函数。 | 用非对称四通道向量核对 `ctx.wb_gain` 和写事务。 |
| `ops.write_wb_gain` → `adaptor_vivo_write_wb_gain` `0x1acc8` | 此片独立静态 WB 地址也为 `0x0b8e/90/92/94`，可复用同一写函数。 | 按第 5 节的输入、顺序和右移规则比对；切换模式后检查上层是否重新下发。 |
| `ops.vsync_notify` → `vsync_notify.822` `0x2d9b4` | fast 有效且当前 SOF 严格大于参考值时清状态，只排队 `0x3010=0` 并提交。 | 输入相同、递增和重复 SOF，检查仅一次写 `3010=00`。此路径没有 989 的 `3056` 清零。 |
| `ops.get_sensor_tableinfo` → `imx758pd2242GetSensorTableInfo` `0x2db40` | 返回 `.data+0x7a04` 的 `imx758pd2242_sensortableinfo`。OTP 目录带 `0x8000` 基址。 | 比对 `rear/tele`、`OTP_size=0x25fa`、`TableRotation=3`。目录偏移和 QSC/LRC 的绝对 EEPROM 地址分别核算。 |
| `ops.calculate_shutter_and_gain` → `adaptor_vivo_calculate_shutter_and_gain` `0x1a798` | 通用 vivo 算法使用当前模式时钟、行长、最小曝光/增益和量化步长，按有效曝光槽回算增益。 | 以同一请求分别代入普通场景与 9/12/13 的上限，对比量化后行数与增益。校验空曝光槽及零行长处理。 |
| `g_temp` → `get_sensor_temperature.828` `0x2db64` | 本体显式写 `0x0138=1`，再读 `0x013a`。静态温度寄存器两字段都为 0，移植须保留回调。 | 覆盖 `4f/50/7f/80/ff`、写失败及读失败。预期转换见第 5 节。 |
| `g_gain2reg` → `get_gain2reg.829` `0x2dd80` | 正输入编码 `1024 − floor(1048576 / gain)`，静态范围上限 32×。 | 1×、4×、32× 依次得 `0000、0300、03e0`。 |
| `s_gph` → `set_group_hold.830` `0x2dd9c` | 本片实体把布尔值与 `0x0104` 入队。保留缓冲容量判断和 fast 守卫。 | 检查普通 AE 请求 hold→写参数→release 的提交顺序，再构造 fast 状态核对跳过入队。 |
| `s_cali` → `set_sensor_cali.831` `0x2de6c` | 独立检查 QSC 与 LRC。QSC 写一块。LRC 长度折半，源 `buf` 和 `buf+0xc0` 分别写到表给出的首地址和函数硬编码的 `0x7f00`。 | 见下方四个地址区间。用不同标记区分两半；分别清空 QSC 或 LRC 预加载指针，检查另一块仍可写。本体没有 989 的 `3206=1` 尾写。 |

**QSC 和 LRC 的地址。** `eeprom_info.827` 在 `.data+0x7cd8`，该项写地址 `0xac`。QSC 从 EEPROM `0x9a0b…0xa30a` 读 2304 B，写 sensor `0xc200…0xcaff`。LRC 从 EEPROM `0xa31b…0xa49a` 读 384 B，前 192 B 写 sensor `0x7e00…0x7ebf`，后 192 B 写 `0x7f00…0x7fbf`。两段目标间有空洞。PDC 与 XTALK 标志均为 0。验证以整块长度、首尾值和两半的独立摘要为准。

**场景差异。** 唯一 seamless 组 1 为 scenario 0、12、13，切换表长依次 58、56、54 个 u16。`pdaf_type=2`（CAMSV），9 和 13 无 PDAF 能力和描述符。其余 12 个场景带 `VC0/DT 0x30`，12 使用 `imgsensor_pd_info_fullsize.849`，其他带 PD 的场景用 `imgsensor_pd_info.843`。从 12 切到 13 时，要同时验证 PD 流消失和主图继续。默认镜像 3。本片无 3149 或 DPC 私有 handler。[场景、VC 与尺寸](../../analysis-20261117/all-lens-sensor-inventory.json)

## 4. IMX663（9 个自定义槽位）

| 槽位和原厂实体（.text） | 原厂用途及移植步骤 | 验证方法与判据 |
|---|---|---|
| `ops.init_ctx` → `init_ctx.864` `0x2e734` | 复制 `static_ctx.869`，调用通用初始化，存 client 和 write ID。`common_get_imgsensor_id` 使用表首地址 `0x34`、寄存器 `0x0016、0x0017`。 | 模拟返回 `06 63`。确认本片 `list_len=1`，`eeprom_info=NULL`，温度与 pre_stream_off 回调仍存在。 |
| `3043` → `imx663pd2242_set_test_pattern` `0x2ec48` | 本片独立反汇编得到与 758 相同的转换条件。在请求不同且旧值 5 时写 `0x0601=2`，旧非零非 5 切到 0 写 0。无条件更新缓存的公共尾部可在无 I²C 时到达。 | `0→5` 无写，`5→2` 写 2，`2→2` 无写，`2→0` 写 0。该芯片没有颜色通道数据 handler。 |
| `ops.vsync_notify` → `vsync_notify.865` `0x2e798` | 有调试条件时记录 SOF、参考 SOF 和 fast 状态，返回 0。没有 I²C 调用或状态清理。 | 传入参考值上下的 SOF，区分本槽日志和 `common_update_sof_cnt` 的缓存更新；本槽预期无写。 |
| `ops.get_sensor_tableinfo` → `imx663pd2242GetSensorTableInfo` `0x2e810` | 返回 `.data+0xb124` 的 `imx663pd2242_sensortableinfo`，内含 `rear/wide` 与 AF/AWB/LSC/PDAF OTP 目录。 | 按第 6 节解析 `0xa8`、`0x1a3f`；检验 PDAF 第二区的 checksum 地址正好是目录最后一个字节。 |
| `ops.pre_stream_off` → `pre_stream_off` `0x2e834` | 停流前的私有钩子组出三字节事务 `01 38 00`，关闭温度使能。本体可在传输出错后记日志并返回 0。 | 模拟使能读温、执行停流前钩子、再次读温，预期使能寄存器经历 `1→0→1`。核对停流控制器确实调到此槽。 |
| `ops.calculate_shutter_and_gain` → `adaptor_vivo_calculate_shutter_and_gain` `0x1a798` | 与 758 共用已注册算法。把模式输入、最小积分和本片 8× 增益上限连到本片上下文。 | 覆盖 4 行与相邻值、1× 和 8×，检查计算输出；写总线另由公共曝光和增益路径完成。 |
| `g_temp` → `get_sensor_temperature.870` `0x2e940` | 本体包含 `0138=01`、读 `013a` 及本片原始值映射。静态温度寄存器字段均为 0。 | 除第 5 节的温度边界值外，注入读失败，检查输出可为 0，并保留传输错误记录。 |
| `g_gain2reg` → `get_gain2reg.871` `0x2eb5c` | 本片反汇编为 `1024 − floor(1048576 / gain)`。 | 1×、4×、8× 依次为 `0000、0300、0380`，本片上限与 758 分开测。 |
| `s_gph` → `set_group_hold.872` `0x2eb78` | 将 `0x0104` 和布尔值写入公共 I²C 缓冲，保留容量与 fast 条件。 | 核对开启、关闭、近满提交和 fast 跳过四种路径，防止在移植中多发或漏发 release。 |

**PDAF。** `pdaf_type=5`（CAMSV_DUALPD）。20/20 个场景设 `pdaf_cap=1` 且都有 PD 信息指针；scenario 6 使用 `imgsensor_pd_info_two`，其他 19 项使用 `imgsensor_pd_info.876`。仅 14 个场景有 `VC0/DT 0x30` 的 PDAF 描述符。**1、3、4、7、8、9** 六项缺少该描述符。验收时先查询能力与 PD 几何，再按实际 scenario 检查接收端可订阅的 VC/DT。第一项通过不能替代第二项。[逐场景帧描述符](../../analysis-20261117/all-lens-sensor-inventory.json)

**seamless、AWB 与校准。** `seamless_switch_support=1`，但 20 项的组号、切换表指针、长度均为零，3142 无私表项，`vsync_notify.865` 只记日志。同组查询无候选时公共函数回填 `0xff`。移植验证应得到空候选，不能承诺能切换。3085 无私表项，公共分支直接收尾，`ops.write_wb_gain=NULL` 且四个 WB 寄存器字段全零。默认镜像 0。`eeprom_num=0`、`g_cali=s_cali=NULL`，未建立本片 QSC/PDC/LRC/XTALK 写入或 DPC 控制。vivo OTP 读取、ISP 白平衡和 sensor 侧写入是不同阶段，本片 OTP 目录仍可单独移植。

## 5. 共用框架中三颗芯片真正采用的参数

### 增益、曝光和镜像

下表的增益单位是 1×=1024，曝光和帧长以行为单位。模拟增益/曝光的模式内最小值、步长、上限应从当前 scenario 再取一次。三颗的 `ops.set_shutter_and_gain` 均为空，公共 `set_gain`、`set_shutter_frame_length` 和有效模式下的多曝光写入另有实现。`calculate_shutter_and_gain` 输出的是计算结果。

| 静态字段或寄存器 | IMX989 | IMX758 | IMX663 |
|---|---|---|---|
| 模拟增益 min / def / max，最低 ISO 声明 | 1024 / 4096 / 65536，50 | 1024 / 4096 / 32768，100 | 1024 / 4096 / 8192，100 |
| 曝光 min / def / max，step / margin | 8 / 976 / 33,527,808，4 / 48 | 6 / 976 / 8,380,288，1 / 64 | 4 / 976 / 8,387,456，1 / 8 |
| 帧长上限 / 长曝光移位寄存器 | 65532 / `3150` | 65535 / `3100` | 65535 / `3100` |
| 曝光寄存器对（按静态数组槽序） | `0202/03、3162/63、0224/25` | `0202/03` | `0202/03` |
| 模拟增益寄存器对（同序） | `0204/05、3164/65、0216/17` | `0204/05` | `0204/05` |
| `reg_addr_auto_extend` | 0 | 0 | `0350` |
| 镜像寄存器 / 模式控制后的默认值 | `0101` / 0 | `0101` / 3 | `0101` / 0 |

三颗 `reg_addr_frame_length` 均以 `0340/0341` 为高低字节，长曝光支持标志均为 1。`ae_effective_frame` 和 `frame_time_delay_frame` 均为 2。三颗静态 `dig_gain_min/max/step` 和数字增益寄存器数组均为零。989 的测试图 handler 可直接动 `020e`，其专用途径不能作通用多路数字增益已经接通的证据。每芯的模拟增益查询表均长 4040 B，1010 个 u32，尾值均为 65536；758 和 663 的有效上限仍分别为 32768 和 8192。989 的 9、11、12、13、17 场景另声明最大增益 16384；758 的 9、12、13 为 8192。接收端应测试查询上限、输入裁剪、写码和回算四项。[原厂增益写函数反汇编](../../analysis-20261117/pd2242-gain-writers.disasm.txt) · [静态上下文字段布局](../../analysis-20261117/pd2242-camera-btf-types.json)

`common_control+0x2b4…0x2bc` 取 `s_ctx.mirror` 再调 `set_mirror_flip`（`.text+0xfd58`）。在三芯采用的配置中，该函数读 `0101`，保留 bit7…2，按 0/1/2/3 合入低两位。模拟初值 `0xac` 时，989/758/663 默认结果依次应为 `ac/af/ac`。除寄存器值外，还应核对相应场景的 CFA、图像方位和 PDAF 位置。此处确认了模式控制时应用默认镜像；外部任意改变方向所需的独立私有 feature 未在三表中注册。

### 温度的原始返回值

三颗 `temperature_support=1`、`ops.get_temp=common_get_temp`。后者通过 `g_temp` 把 32 位返回字写入输出。Feature 3063 也有 `get_temperature_value` 后端。建议将总线状态与输出数值分开保存，避免错误值混入温度统计。

| 原始输入 | IMX989 `get_sensor_temperature` | IMX758 `.828` / IMX663 `.870` |
|---|---|---|
| 有效读取 `r` | `00…60` 原值；`61…7f` 返回 97；`80…e2` 返回 −30；`e3…ff` 执行 `r OR 0x0ffffff0` | `00…4f` 原值；`50…7f` 返回 80；`80…ff` 返回 0 |
| 读错误 | 直接返回 `0x0fffffff`；无 client 亦可走此支路 | 先置 `r=0xff`，再按上行折算为 0 |
| 可定位的指令 | `.text+0x2cb74` 的指令字 `321c5e88` 为 `orr w8,w20,#0xffffff0`；`0x2cb9c` 装入 `0x0fffffff` | 两个实体分别在 `+0x3c`、`+0x8c` 装入 I²C 地址字节，`+0x104…+0x114` 选择返回值 |

989 的高段按机器码计算，例如 `r=0xe3` 得 `0x0ffffff3`。其物理温度解释未知。758 和 663 的 0 同时可能来自正常原始零值、高半区或失败。本地 MTK IMX989 参考 C 文件使用 85/−20 的另一套阈值。三芯的验收向量均以对应固件函数为准。[原厂模块](../../analysis-20261117/firmware-snapshot/vendor_dlkm/lib/modules/imgsensor.ko) · [仅供对照的 IMX989 源码](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c)

### 白平衡和帧同步

- **白平衡。** 989/758 实际注册 `adaptor_vivo_store_wb_gain → adaptor_vivo_write_wb_gain`。示例输入 `Gr,R,B,Gb=(512,768,1024,1280)`，预期四笔 16 位写为 `0b8e=0100、0b90=0180、0b92=0200、0b94=0280`。写函数按槽位跳过地址 0；若两个绿色地址相同，代码先对两个已右移的绿色值取均值。989/758 的四个地址彼此不同。663 的同一请求在本模块无自定义 writer。OTP 的 AWB 目录也不构成实时 AWB 写入。
- **帧同步。** 三颗 `ops.update_sof_cnt` 都指向 `common_update_sof_cnt`（`.text+0x17bdc`），`+0x40` 更新 `ctx.sof_cnt`。三颗自己的 vsync 行为分别是清两个寄存器、清一个、只记日志。模块另有 `notify_fsync_mgr_vsync`、`notify_fsync_mgr_set_shutter`、`cb_fsync_mgr_set_framelength` 等框架函数。移植时分别记录帧号、帧长请求、实际提交和清 fast 的帧。三颗私表里都无硬件同步主从配置；3117/3118/3119 在原厂公共跳表都指向 `.text+0x177bc`。外同步引脚、电平、主从能力和多机相位误差仍未知。
- **PDAF。** 3087/3090 分别查询模式 PD 信息及能力；3094 的 `set_pdaf`（`.text+0x1598c`）写 `ctx.pdaf_mode`。3102/3103 可走读/写调用者指定的寄存器对；3088 的 PDAF DATA 在本样本公共分派直接收尾。移植时分别比对几何结构、VC、DT、尺寸和真正收到的辅助流。三芯的 55 个场景中，52 项有能力声明，46 项带标记为 PDAF 的描述符，共 49 条描述符。[逐场景证据](../../analysis-20261117/all-lens-sensor-inventory.json) · [原厂 PDAF setter 边界](../../analysis-20261117/imgsensor-remaining-setters.md)

## 6. 两种校准接口与数据来源

**通用预读、芯片专用写入。** 三芯的 `g_cali` 均为 NULL。Feature 3148 经 `preload_eeprom_data`（`.text+0x15ac4`）先回填入口时的 `is_read_preload_eeprom`，需要读取时走 `read_sensor_Cali`（`0x104b8`）。它按当前 `eeprom_index` 和 104 字节描述项取支持标志、长度、源地址与缓存。989/758 各有一项，初始 `qsc_table`、`lrc_table` 以及各 preload 指针为空；有该项且无内置表时可从 EEPROM 逐字节读取。已有缓存时可复用。`common_open`（`0x167a8`）调用 `sensor_init` 后经 `ctx+0x640` 调 `s_cali`。要移植这条链，应先准备本模组数据，再允许 open 后的块写。用 mock 单独记录第一次预读、重复预读、缺缓冲和失败读；缓存标志和“已写”日志不能单独证明字节有效。两份描述的 `header_id`、`addr_header_id` 在本样本都为 0，参考源码中 `0x010b00ff@0x000b` 的配置不能沿用。[原厂 KO](../../analysis-20261117/firmware-snapshot/vendor_dlkm/lib/modules/imgsensor.ko) · [参考 EEPROM 表](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c)

**vivo 模组 OTP 目录。** 三颗的 `get_sensor_tableinfo` 分别返回 387 B 的 `IMGSENSOR_SENSOR_TABLEINFO`，由 369 B 的 `sensorOtpInfo` 和 18 B 的 `sensorRawInfo` 组成。`imgsensor_probe` 在 `.text+0x33f8` 间接调用该回调（实体内 `+0x71c`），随后取 `psensor_tableInfo` 并调用外部 `find_OTP_by_idx`。条件路径有四个 `otp_read` 调用点。`otp_read`（`0x7098`）按设备传入的写地址右移 1，以 16 位子地址、单次至多 `0xfd` 字节读取。`g_sensor_tableinfo`（`0xd050`）可复制整张描述表。上述链说明有读取途径；三份文件中的 `otpData` 初始为空，外部供应的数据、每块 checksum 算法与单颗模组实测值未知。

下表的 `起始 / checksum` 是 **OTP 描述表字段原值**，不含基址，也不据此推导区间内每个字节都是有效负载。758 查实际 EEPROM 字节时应计入 `0x8000`；第三节中 QSC/LRC 的绝对源地址已经包含地址定位，不再叠加。写地址与 7 位地址分别列出，防止适配器重复移位。

| OTP 字段 | IMX989 | IMX758 | IMX663 |
|---|---|---|---|
| 写地址 / 7 位，基址，大小 B | `a0/50`，`0000`，`4000`（16384） | `ac/56`，`8000`，`25fa`（9722） | `a8/54`，`0000`，`1a3f`（6719） |
| 模组 / Fuse / SN 起始与 checksum | `0000/001f、0020/0044、0045/0065` | 同左 | 同左 |
| AF 起始 / checksum | `0066/008b` | `0066/008b` | `0066/008b` |
| AWB 起始 / checksum | `008c/00c1` | `008c/00c1` | `0cab/0ce0` |
| LSC 起始 / checksum | `00c2/081f` | `0cab/1408` | `0ce1/143e` |
| PDAF proc1 起始 / checksum | `0820/0a20` | `1409/160a` | `143f/1640` |
| PDAF proc2 起始 / checksum | `0a21/0e18` | `160b/1a08` | `1641/1a3e` |
| OIS 起始 / checksum | `2650/26af` | `24aa/25bb` | 两字段均 0，未建立此块 |
| `MtkLscType / PixId / TableRotation` | 2 / 3 / 0 | 2 / 3 / 3 | 2 / 3 / 0 |

三份 OTP 目录的 QSC/PDC/LRC/XTALK 地址与大小字段均为 0；989/758 的片上 QSC、758 的 LRC 取自另一份 `eeprom_info_struct`。通用 4CELL 查询 `get_feature_get_4cell_data` 要求 EEPROM 项、XTALK 标志和相应 preload 数据，三芯的静态配置均未提供这组条件。对 AF/AWB/LSC/PDAF/OIS，可以移植目录解析并校验边界；除已列出的 QSC/LRC 外，本分册没有建立这些数据逐块写入 sensor 的路径。

## 7. 未实现项与参考实现

| 功能 | 原厂三芯结论 | 移植时可验证的边界 |
|---|---|---|
| 可编程 test data，3149 | 三张私表均缺项。原厂公共分支 `.text+0x17610` 调 `set_test_pattern_data`（`0x14c28`），本体仅有条件日志，无通道写入。3062 返回的静态 checksum 三者均为 `0xaf3e324f`。 | 传四个不同通道，观察有无通道写事务。固定 checksum 和 `ctx.test_pattern` 都不能证明生成了特定颜色。 |
| IMX989 同芯参考 test data / C-PHY LRTE | 本地 MTK 参考私表另注册 `imx989_set_test_pattern_data`、`imx989_cphy_lrte_mode`。PD2242 的 989 三项都已在第 1 节穷举。这两个参考 handler 的目标机注册数为 0。 | 参考 test data 将输入右移 22 位取 10 位；源码把 B 两次写到 `0606`、Gb 两次写到 `0608`。芯片地址定义及通道低字节需独立确认，不能直接照抄。LRTE 的参考实现同样不能据此列为本机功能。 |
| DPC（坏点校正） | 989、758、663 各自的 feature 表和 static_ctx/ops 均无 DPC 控制；本版 216 B `subdrv_mode_struct` 无 `dpc_enabled` 字段，本模块功能枚举无 DPC 项。PDC 校准字段与 DPC 是两个名字不同的项目。 | 有证据边界是“无该运行时接口”。各芯内部默认坏点处理、未命名模式寄存器、ISP 端 DPC 及效果未知。参考 IMX989 的 `mode.dpc_enabled=true` 被参考公共代码拷入 `SensorDpcEnabled`，只可作另一版元数据设计参考。 |
| 其他校准与控制 | 3030 通用校准、3116 LSC 下发表均到原厂公共收尾 `0x177bc`，三颗未覆盖。3085 在 663 也到此处。三颗的 `ops.power_on / power_off / set_shutter_and_gain / FineIntegrationExpToLineCount / LineCountToExposure` 均为空；989/758 的 `pre_stream_off` 为空。 | 保留目标 ABI 的空槽。框架上电、通用 AE、OTP 目录、ISP 处理仍应按各自路径核查。 |
| 其余共用 ops | 三芯共用的非空槽见本表下方。差异化的 `get_id/init_ctx/vsync_notify/get_sensor_tableinfo/pre_stream_off/calculate_shutter_and_gain/write_wb_gain` 均已在分芯表内列出。 | 可依第 8 节重放所有 ops 指针。把有符号、已注册、执行有硬件动作三者分别验收。 |

三芯相同的非空 ops 为 `common_open`、`common_get_info`、`common_get_resolution`、`common_feature_control`、`common_control`、`common_close`、`common_get_frame_desc`、`common_get_temp`、`common_update_sof_cnt`、`common_get_csi_param`。758/663 另共用 `common_get_imgsensor_id`。公开参考仅用于说明分歧，以上注册与原厂公共分支均由目标 KO 单独解得。[MTK IMX989 参考传感器源码](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c) · [参考公共层](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c) · [目标固件 BTF 与模式索引](../../analysis-20261117/all-lens-sensor-inventory.json)


## 8. 离线复算与独立自检

**本次自检结果。** 第一遍用现有解析器加载基础/模块 BTF 并恢复 ABS64、CFI 跳转和 AArch64 函数；第二遍用本机 NDK 的 `llvm-readelf -SW/-sW/-rW` 从同一原件独立解析节、符号和 RELA，按 `sh_info` 定位目标节。两遍逐项核对 **66 个 ops 槽（48 非空）、15 个静态函数槽（11 非空）、7 条 feature 映射**。`llvm-objdump -d --disassemble-symbols=…` 对 31 个去重自定义函数完整覆盖 **3373 个 A64 指令字**，逐字与 ELF 文件内容相符。按三个注册入口重新读取了 55 个场景的能力、描述符和 seamless 组。结果为 **3/3/1 个 feature，13/12/9 个自定义槽，6/6/0 个组内有向切换候选**。表项、函数范围及计数均通过断言。候选切换数按同组不同场景的有向对计算。

以下 Python 从本分册所在目录运行，只读依赖为同级来源目录的模块、基础 BTF 和既有解析脚本。它输出各芯片注册的 feature、全部 ops、五个静态槽，以及每芯四项计数。用 `python -B` 执行可避免生成字节码缓存。

```python
from pathlib import Path
import hashlib, runpy

src = Path("../analysis-20261117")
ns = runpy.run_path(str(src / "all-lens-sensor-inventory.py"))
e, b = ns["load"]()
assert hashlib.sha256(e.data).hexdigest() == ns["EXPECTED_SOURCE_SHA256"]
registry = e.sym("imgsensor_subdrvs")

def target(ptr):
    return ptr["target_section"], ptr["target_offset"]

def body(ptr):
    return ns["callback"](e, ptr)[0]["name"] if ptr else None

for i in range(3):
    es, ea = target(e.ptr(registry["section"], registry["value"] + 8*i))
    sid = e.unpack(es, ea + b.off("subdrv_entry", "id"), "I")[0]
    os, oa = target(e.ptr(es, ea + b.off("subdrv_entry", "ops")))
    ops = {m["name"]: body(e.ptr(os, oa + m["offset_bits"]//8))
           for m in b.named("subdrv_ops")["members"]}
    init = e.sym(ops["init_ctx"])
    cs, ca = target(e.relocs[(init["section"], init["value"] + 0x1c)])
    assert (cs, ca) == target(e.relocs[(init["section"], init["value"] + 0x2c)])
    fs, fa = target(e.ptr(cs, ca + b.off("subdrv_static_ctx", "list")))
    count = e.unpack(cs, ca + b.off("subdrv_static_ctx", "list_len"), "I")[0]
    stride = b.named("subdrv_feature_control")["size_type"]
    features = [(e.unpack(fs, fa+j*stride, "I")[0],
                 body(e.ptr(fs, fa+j*stride+b.off("subdrv_feature_control", "func"))))
                for j in range(count)]
    hooks = {k: body(e.ptr(cs, ca+b.off("subdrv_static_ctx", k)))
             for k in ("g_temp", "g_gain2reg", "g_cali", "s_gph", "s_cali")}
    print(hex(sid), features)
    print("ops", ops, "static", hooks)
    private = [v for v in ops.values() if v and not v.startswith("common_")]
    print("counts", count, sum(bool(v) for v in ops.values()),
          sum(bool(v) for v in hooks.values()),
          len(private) + count + sum(bool(v) for v in hooks.values()))
```

复算计数输出依次应为 `counts 3 16 4 13`、`counts 3 16 4 12`、`counts 1 16 3 9`。独立检查单项时，可用 LLVM 列出 `.rela.data` 对应目标节的记录，再按上表查找跳板 +4 的 JUMP26，最后指定函数反汇编。例如 758 的 `.data+0x9da0 → .text+0x30060`，`.text+0x30064 → .text+0x2e134`。路径均相对于本分册；不依赖手机或运行中的驱动。

## 9. 原厂 common_feature_control 分派索引

按 ID 查公共落点、后端和三芯私表覆盖，见 [PD2242 原厂功能分派索引](../05_实验数据与备份/analysis/PD2242_原厂功能分派索引.tsv)。原厂先查当前芯片私表，未命中时按 `.text+0x170a8 + s32(.rodata[0xae18 + 4 × (ID − 3002)])` 分派。表内 3002…3159 共 158 槽、62 个不同落点。96 槽直达 `.text+0x177bc` 公共收尾，其余 62 槽中仅 3141 与 3152 共用一个落点。另列 3000、3001、3160 三个表外枚举。IMX989、IMX758、IMX663 各有 3、3、1 个私表项。例如 3085 的公共路径直接收尾，989 和 758 优先调用白平衡回调，663 走公共收尾。

[MTK 参考源码的 73 个 case](../05_实验数据与备份/analysis/MTK_参考功能分派索引.tsv) 中有 64 个与原厂表内枚举同名，61 个落入公共处理分支，3084、3085、3158 直达公共收尾，另 9 个名称未见于该原厂枚举。原厂 3140 有独立的交错 HDR 目标场景查询分支。

[原厂寄存器索引](../05_实验数据与备份/analysis/Sony三芯_原厂寄存器索引.tsv)的两处抽查均与模块相符。758 的 11 张去重静态表共 1058 对，QSC 目标窗口命中 0 次，校准回调在预载有效时向 `0xc200…0xcaff` 顺写 2304 字节。663 的 20 个场景中，`0x3081=1` 的 14 个均声明 VC0/DT `0x30` 的 PDAF 附流，其余 6 个写 0 且无该描述符。离线证据覆盖写入路径和场景关联，实机校准字节、总线应答及 PDAF 开关的硬件因果仍待测。
