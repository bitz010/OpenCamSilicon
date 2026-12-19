# 全厂 CMOS 传感器 & SoC 宝宝级一页速查总表（BABY QUICK INDEX）

> **给本地 35B / 中小模型 & 工程师的 1 秒速查卡**：禁止在仓库根目录跑 `Get-ChildItem -Recurse`！95% 的离线图谱判定与真机解锁所需寄存器、跨代陷阱、平台红线都在这一页。需要某颗传感器更深的完整驱动表时，直接点击下方对应直达链接即可。  
> **跨厂商术语防绕晕必读**：分不清 `DCG / DOL / LBMF / VS / LN2 / LOFIC` 在索尼/豪威/三星/思特威各家叫什么、能不能片上合成、以及三代 `LBMF` 步长漂移的，直接先看 **[跨厂商 HDR & 低噪读出术语对照圣经](HDR_READOUT_CROSS_VENDOR_ROSETTA.md)**！

---

## 一、四大 CMOS 厂商核心寄存器一页速查（跨代对照）

| 厂商 | 芯片 ID 寄存器 | 帧长/快门/模拟增益（主路） | 真实片上合成 DCG / LOFIC 铁证寄存器 | 时序错帧 DOL / Stagger 铁证寄存器 | 深度完整圣经直达 |
|---|---|---|---|---|---|
| **OmniVision（豪威）**<br>`OVX9000` / `OVX9100` / `OVX9500` / `OV50X` / `OV50M` / `OV32B40` | `0x300A/0B`<br>（`OVX9000/9100=0x5650`, `OV32B40=0x3242`） | FLL `0x380E/0F`<br>CIT `0x3500–02`<br>AG `0x3508/09`<br>DG `0x350A–0C`<br>第 2 组 `0x3540–49`<br>第 3 组 `0x3580–89` | **片上合成 DCG14（单流 `1×RAW14 DT=0x2D`）**：<br>`0x3823=0x06` + `0x5002=0x41` + `0x6A03=0x41` + `0x3506=0x59` / `0x350D=0x01`<br>**分离双流 Split-DXG（`2×RAW10`）**：<br>`0x3823=0x06` 但 `0x5002=0x00` & `0x6A03=0x00`（片上合成关）<br>**硬件 LOFIC（如 OV50X）**：<br>必须有独立 LOFIC 控制/底码寄存器 + 单曝光无独立短快门 + `DCGCOMBINELOFIC` 枚举 | **2/3 曝光 Stagger**：<br>`0x3823=0x84`（2 曝）或 `0x3823=0xC4`（3 曝）<br>`0x5002=0x00`、`0x6A03=0x00`；多路独立 CIT `0x3501 / 0x3541 / 0x3581` 不同 | [豪威总表](OmniVision/Common-Register-Map/README.md)<br>[OV50X 43 档全解](OmniVision/OV50X/README.md) |
| **Sony（索尼）**<br>`LYT-900` / `LYT-818 (IMX06C)` / `LYT-808` / `LYT-600 (IMX882)` / `IMX989` / `IMX920` / `IMX858` | `0x0016/17`<br>（`LYT-900=0xA18A`, `LYT-818=0xA18C`, `LYT-808=0x9186`, `LYT-600=0x8202`, `IMX989=0x0989`, `IMX920=0x0921`） | FLL `0x0340/41`<br>LLP `0x0342/43`<br>CIT `0x0202/03`<br>AG `0x0204/05`（`LYT-818` 至 `0x3FC0`=256×）<br>DG `0x020E/0F`<br>位深 `0x0112/13`（`0A`=10b, `0C`=12b, `0E`=14b）<br>**LN2/LN4 降噪读出**：LYTIA **`0x3144=01`**（15U/X200U 实证）；旧代 IMX989/920 **`0x31A4=01/02`** | **LYT-900 / IMX989 / IMX966 片上 DCG14**：`0x0112/13=0E/0E` + **`0x3170/71/72 = 01/00/04(或10)`**（LYT-900 伴 `3214=01/3239=01/32F0=03`；IMX989 伴 `321C=02`）<br>**LYT-818 (`IMX06C`) & LYT-808 (`0x9186`) `+0x10` 平移！片上 DCG14/12**：`0x0112=0E(或0C)` + **`0x3180/81/82 = 01/00/10(或04)`** + `0x320B=01`（`LYT-818` 专有伴随 `3006=04`, `320D=01`, `32D8..DB=0F 00 FF C0`）；**分离 Split-DCG**：`0x0112=0A` + **`0x3180/81/82 = 01/01/10(或04)`** + `0x320B=00`（线性 12b 模式 `0x3180=00, 320B=00`！） | **LYT-818 / LYT-808 DOL**：**`0x3190=01`**（`0x3180=00`，平移 `+0x10`！）<br>**LYT-900/IMX989 DOL**：`0x3180/81 = 01/00`(2 曝) / `01/01`(3 曝)<br>**IMX800/IMX866/IMX920 DOL（注意陷阱！）**：**`0x3170/71 = 01/00` / `01/01`** 且**无 `0x3172`**，`0x321C=00`！<br>三槽快门 `0x0202 / 0x3162 / 0x0224`（`LYT-818` 第三槽 `0x3FE0..3FE5`）；LBMF `0x0E10/40/70` | [索尼总表](Sony/Common-Register-Map/README.md)<br>[旗舰寄存器审计](Sony/Common-Register-Map/sony_flagship_register_audit.md)<br>[IMX989](Sony/IMX989/README.md)<br>[LYT-818 (UHCG)](Sony/LYT-818/README.md) |
| **Samsung（三星 ISOCELL）**<br>`S5KGN2` / `S5KHP9` / `S5KHPE` / `S5KGN8` / `S5KJN5` / `S5KJN1` / `S5K3K1` | `0x0000/01`<br>（`GN2=0x08E2`, `HP9=0x1B73`, `JN1=0x38E1`, `JN5=0x38E5`, `3K1=0x30B1`） | 直接 SMIA `0x0000–0x0FFF`；间接地页 `0xFCFC` / `0x6028` / `0x602A` / `0x6F12`；模式/HDR 寄存器 `0x021E`/`0x0262`；预置槽 `0x0B30`；长曝移位 `0x0702/0704` | **片上合成 Smart-ISO Pro / iDCG12 (`S5KGN2`)**：`1×RAW12` + **`0x021E=0x0500`**（伴 `LLP` 翻倍，如小米 11U `M05`）或快切槽 **`0x0B30=0x0100/0x0101`**（`M06` / 60fps `M17` `DCG_Type19`）<br>**片上合成 DCG14 (`S5KHP9`)**：`1×RAW14` + **`0x0B30=0x010F`** + `.so` `SensorFusion_DCG DCGHDRRatio`（vivo X200U `M12/M23`）<br>**片上合成 RAW12 DSG (`S5KJN5`)**：`0x0112=0C0C` + `0x0722=0x1000` + `.so` DSG 回调（17 Pro `M07`、一加 13 `M03/09`）<br>**分离双流 Split-DXG**：`2×RAW10` + `DCG_Type19` 或 HP9 `0x0B30=0x0109` | `2×/3× RAW10` 无 DCG 标志且存在独立短快门（GN2 DOL2/3：`0x021E=0x0400, 0x0262=0x0100/0x0200`；HP9 DOL2：`0x0B30=0x0102`）；若 `0x0702=00` 且单流 `1×RAW10` 则为纯线性 | [三星总表](Samsung/Common-Register-Map/README.md) |
| **SmartSens（思特威）**<br>`STX9500U` / `SC1320CS` / `SC820CS` | `0x3107/08` | `0x32xx` 时序（`0x320E/0F` VTS、`0x326D` 扩展）；`0x3Exx` 曝光与粗/细增益；`0x3812` Group Hold | **三路硬件 DCG+LOFIC（如 17P/17PM `STX9500U`）**：<br>主路 + LOFIC 实写增益与底码分离，单曝光无独立短快门；18PM `0xBFA1` 有真 LOFIC，而 `0xBF89` 仅为 `DCG+VS` | `DCG+VS`（`DCGCOMBINEVERYSHORT`）存在极短快门路径，严禁混称硬件 LOFIC；华为 `TCG_2EXP` 注释含 `Loficbypass` 亦非硬件 LOFIC 开关铁证 | [思特威总表](SmartSens/Common-Register-Map/README.md)<br>[STX9500U 档案](SmartSens/STX9500U/README.md) |

---

## 二、10 大高频跨代翻车红线（违反即错，本地模型必背！）

1. **红线 1 · 索尼 `0x3170` 跨代复用陷阱**：看到索尼传感器写 `0x3170=0x01` **绝不能直接判 DCG**！必须同时检查三件事：① 有没有 `0x3172`（DCG 倍率）和 `0x321C=0x02`；② `FLL (0x0340)` 是否相对线性档减半；③ `0x0202`（长）与 `0x0224 / 0x3162`（中/短）是否写了**不同的快门行数**。若 FLL 减半且快门不同、无 `0x3172`（如 `IMX800` / `IMX866` / `IMX920`），则是 **DOL/Stagger 时序 HDR，不是 DCG**！
2. **红线 2 · 单流 `1× RAW12/14` ≠ 自动 DCG**：豪威 `OVX9000` 16 档单流 RAW14（`3823=04, 5002=00, 6A03=00`）和 `OVX9100 M19` 都是**普通线性高 bit 读出**，与 10-bit 线性档仅差位深寄存器（如 `0x0360`），绝不是 DCG！
3. **红线 3 · 高通 OEM 能力位 `Cap_20 / Cap_21 / Cap_22` ≠ HDR 证据**：不同代小米固件会复用这些自定义能力整数（例如小米 13 `S5K3K1 M00`、`IMX800 M01`、小米 14 `OVX9000 M02` 都带 `Cap_21`，实测全是普通单路线性），**判定必须以寄存器差分 + `.so` 实写为准，严禁看 capability 别名猜表**！
4. **红线 4 · `2× RAW10` 多流 ≠ 片上合成 DCG14**：双路 10-bit 要么是 `SPLIT_DXG_2X10B`（有 `DCG_Type19` 且片上合成关），要么是 `STAGGER2_DOL2`（两套不同快门），永远不能标成 `ON_CHIP_DCG14`。
5. **红线 5 · Chromatix v5 `0x11C` 是 `ADCReadoutTime`，不是最小模拟增益**：CMOS 硬件模拟增益下限恒满足 **`analogGainMin >= 1.0×`**（如 `1×=ISO 50` 时最低就是 `ISO 50`，绝不会出现 `0.5× = ISO 25` 或 `0.8× = ISO 40`）。
6. **红线 6 · 硬件 LOFIC 三重铁证红线**：同时具备「硬件 LOFIC 模式枚举 + 独立 LOFIC 实写增益/底码寄存器 + 单曝光无独立短快门」方可判 `DCG_LOFIC / TCG_LOFIC`；绝不把 `DCG+VS`、HAL 软件别名或 XML 注释当硬件 LOFIC。
7. **红线 7 · 2 亿像素（主摄/长焦通用）2× & 4× ISZ 光学裁切公式与硬/非 RMSC 判定**：
   - **唯一公式**：`ISZ_Zoom = FullW / (W_out × bin_X)`（其中 `FullW = max(W × bin_X)`）。
   - **2 亿像素 16 合 1 传感器（不论 2 亿主摄还是 2 亿潜望长焦，如 `S5KHP9` / `S5KHPE` / `S5KHP2` / `S5KHP3` / `LYT-901`，`FullW ≈ 16320`）必有两档 ISZ**：`bin=4×4` → **1× 全幅**（`128×` AG）；`bin=2×2` → **`2× ISZ`**（`64×` AG）；`bin=1×1` → **`4× ISZ`**（`16×` AG）！50MP 四合一传感器（`FullW ≈ 8192`）为 `bin=2×2`（1×）与 `bin=1×1`（`2× ISZ`）。
   - **什么是硬 RMSC（片上硬件重排列）vs 非 RMSC（软重排列）**：50MP（`2×2` 四合一）和 200MP（`4×4` 十六合一）滤光片物理上是同色像素块、不是标准 `RGGB` 拜耳，把它们重排回标准 `RGGB` 叫 **Remosaic（简称 RMSC，重排列）**。同倍率 ISZ 中：高通 **`Cap 33`（无 `Cap 29`）** = **硬 RMSC（片上硬件重排列）**，传感器芯片内部电路在输出前直接重排成标准 RGGB 拜耳，MotionCam 等第三方 RAW App 开箱直接正常显色（如 15U 主摄 `M03`、潜望 `M38` 2× / `M39` 4×）；**`Cap 29`** = **非 RMSC**，传感器跳过片上重排、直接吐原始 `2×2`/`4×4` 同色块给手机 ISP 软算，第三方直读 RAW 会预览发紫/起网格；再结合 `hasPdafStream` 区分有无对焦。
8. **红线 8 · 联发科 `imgsensor.ko` 框架共享符号陷阱 & `mode_struct` 防串表**：联发科天玑 9300/9400 等平台把所有传感器驱动打包进 `vendor_dlkm/lib/modules/imgsensor.ko`（ELF64 `ET_REL`），其中 `g_sensor_dcg_property` / `do_set_dcg_ae_ctrl` 是**全平台共享内核框架符号**，绝不能当作某颗镜头开了 DCG 的证据！必须直接运行 `ocs_atlas.py`（内置 `mtk-imgsensor-ko` 重定位解码器）按 `.symtab + .rela.rodata + .rela.data` 严格绑定每颗传感器的专属 `static_ctx → mode_struct → *_setting / frame_desc_*`，防串表（如把 `S5KJN1` 20 档误当成 `IMX920` 主摄）；且光学 Binning 必须由 `winsize`（`crop / out`）计算，勿信 `mode_struct +0x68`！
9. **红线 9 · 索尼 `LN2/LN4`（多重相关采样 CMS）硬件判定**：索尼 LYTIA（`LYT-900 / LYT-818 / LYT-808 / LYT-600`）统一用 **`0x3144=0x01`** 开启 LN2（旧代 `IMX989 / IMX920` 用 **`0x31A4=01/02`**），物理上必伴随行长 `LLP` 拉长 ~1.4×~1.65×（实证：15U `LYT-900 M20/29/38/40`、X200U 双 `LYT-818 M06/M17`）。严禁仅凭“12-bit 线性（如一加 13 `LYT-808 M39/41` `0x3239=01` 但 `0x3144=00`、`LLP` 不变）”或“全像素 PDAF 导致的慢行长（如一加 13 `LYT-600 M01` `LLP=7500` 但 `0x3144=00`）”误判成 LN2！一加 13 ColorOS 16 `C.92` 全 43+24 档均写死 `0x3144=0x00`（原厂未开启 LN2）。
10. **红线 10 · 严禁跨 CMOS 传感器厂商硬套寄存器（允许跨手机品牌、仅限同 CMOS 厂商！）**：**可以跨手机品牌对照**（例如小米 `S5KGN2` 对比 vivo `S5KHP9` / 一加 `S5KJN5`，因为同属三星 ISOCELL），**但绝对禁止跨 CMOS 厂商套用私有寄存器**！例如拿索尼的 `0x3172/0x3182` 去判三星 `S5KGN2` 无 DCG（直接漏判 `S5KGN2` 的 `0x021E=0x0500` / `0x0B30=0x0100/0101` Smart-ISO Pro），或拿豪威的 `0x3823/0x5002` 去判索尼/三星 —— `ocs_atlas.py sanity` 已内置硬拦截（`CROSS_CMOS_VENDOR_CONTAMINATION`），违反直接判 FAIL！
11. **红线 11 · `VS ≠ LBMF` 且索尼 `LBMF`（少消隐多帧）跨代步长漂移**：正宗 **`VS`（Very Short 极短曝光）**是豪威/思特威术语（`OV50H/OV50X` 独立 `0x3540`/`0x3580` 通道）；索尼 `IMX989` 原厂只有 `DCG + DOL + LBMF`，**没有独立叫 `VS` 的模式**。索尼 **`LBMF` = `Less Blanking Multi Frame`（少消隐多帧 / 表内称 `EAE-Bracketing`，`0x0E00=0x02`）**，合并后依然是满血 30fps（不会腰斩），但两帧隔着约 `8.4 ms` 读出且不能片上合成；其 Bank 步长在三代旗舰里各不相同（`IMX989/966`: `0E10/40/70` 步长 `0x30`；`LYT-808`: `0E20/60` 步长 `0x40`；`LYT-900`: `0E20/80` 步长 `0x60`）——详见 [跨厂商 HDR & 低噪读出术语对照圣经](HDR_READOUT_CROSS_VENDOR_ROSETTA.md)。

---

## 三、SoC 平台速查（离线解包 & 真机解锁共用）

| SoC 平台 | 代表机型 | 传感器容器 & 校验 | 真机全分辨率解锁第一优先级 | 核心坑点提醒 | 平台文档 |
|---|---|---|---|---|---|
| **Qualcomm SM8475**（8+ Gen 1） | Xiaomi 12S Ultra (`thor`) | `Chromatix v3.4`（CRC32，56B 符号表 `<I32s5I>`，增益在 `0xF4`） | 先试可逆 `resetprop -n persist.vendor.camera.maxRAWSizes 55` | `IMX989` 原厂未开 `0x3170-72` DCG14；`M11` 仅慢行长 `0x0112=0x0A` | [12S Ultra](../offline-mode-atlases/Xiaomi-12S-Ultra/thor_传感器模式与增益分析报告.md) |
| **Qualcomm SM8550**（8 Gen 2） | Xiaomi 13 (`fuxi`) | `Chromatix v3`（CRC32，`resolutionData` 偏移 `-8B`） | 先试可逆 `resetprop -n persist.vendor.camera.maxRAWSizes 55` | `qti_tpg0/1/2.bin` 是测试图生成器；勿信 `Cap_21` 猜 DCG | [SM8550](Qualcomm/SM8550/README.md) |
| **Qualcomm SM8650**（8 Gen 3） | Xiaomi 14 (`houji`), Redmi K70 Pro | `Chromatix v3`（CRC32，增益在 `0x11C`） | 先试 `maxRAWSizes=55`（A/B/A 实测） | 勿在未证实前改 `camera.qcom.core.so` | [SM8650](Qualcomm/SM8650/README.md) |
| **Qualcomm SM8750**（8 Elite） | Xiaomi 15 / 15 Pro / 15U, vivo X200 Ultra (`PD2454`), OnePlus 13 (`PJZ110`) | `Chromatix v5`（小米标准 / vivo `sdd=912B` / 欧加 `sdd=724B` 全自适应，CRC32/CRC64） | 先试 `maxRAWSizes=55` | `0x11C` 为 `ADCReadoutTime` 非 minAG；vivo `DT=0x30` 副流是 QPD；`LYT-818/808` DCG 平移至 `0x3180-82`；欧加 `S5KJN5` `.bin` DCG 上限 `20×` 为 LCG（`.so` ×4 得 HCG `80×`） | [Xiaomi 15](../offline-mode-atlases/Xiaomi-15/dada_传感器模式与增益分析报告.md) · [15U](../offline-mode-atlases/Xiaomi-15-Ultra/xuanyuan_传感器模式与增益分析报告.md) · [X200U](../offline-mode-atlases/vivo-X200-Ultra/PD2454_传感器模式与增益分析报告.md) · [OP13](../offline-mode-atlases/OnePlus-13/PJZ110_传感器模式与增益分析报告.md) |
| **Qualcomm SM8850 / SM8950** | Xiaomi 17/18 系, OnePlus Pad 3 Pro | `Chromatix v6`（CRC64） | 先试 `maxRAWSizes=55` + 保护原厂双 IFE 200MP 路径 | **严禁就地修改共享 `symbolID`**（会污染其他模式！） | [SM8850](Qualcomm/SM8850/README.md) |
| **MediaTek MT6985 / MT6989 等**（天玑） | vivo X90 Pro (`PD2242`), iQOO Neo9 Pro (`PD2339`) | 内核 `vendor_dlkm/lib/modules/imgsensor.ko`（ELF64 `subdrv`，**`ocs_atlas.py` 已内置直解**） / `libmtkcam_metastore.so` | **不用 `maxRAWSizes`**；改静态 metastore + 可逆内核 LKM `kprobe` | 严禁 `dumpsys media.camera \| head`（SIGPIPE 杀进程）；离线勿信框架共享符号 `g_sensor_dcg_property` 猜 DCG | [MT6985](MediaTek/MT6985/README.md) · [Neo9 Pro](../offline-mode-atlases/iQOO-Neo9-Pro/PD2339_传感器模式与增益分析报告.md) |
| **Kirin 9050**（鸿蒙） | Huawei Mate 90 Pro Max | HarmonyOS ANCO / AP+HISP 双层表 | 目前仅 `offline_only` 分析 | AP 层参数不等于 HISP 实写，必须区分 | [Mate 90 Pro Max](../offline-mode-atlases/Huawei-Mate-90-Pro-Max/CMM-AL00_传感器模式与增益分析报告.md) |

---

## 四、按目标能力直达标杆实机案例（真机解锁抄作业用）

- **全镜头高像素（50MP/200MP）+ ISZ + 4K60/120 超频（高通）**：[Xiaomi 17 Ultra 案例](../01_通用移植教程/11_实机完整案例_Xiaomi_17_Ultra_SM8850_OV50X_LOFIC与全镜头解锁.md) · [OnePlus Pad 3 Pro 案例](../01_通用移植教程/10_实机完整案例_OnePlus_Pad3Pro_高通SM8850与思特威超频.md)
- **联发科天玑全镜头 + IMX989 真 DCG16 14-bit**：[vivo X90 Pro 案例](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)
- **实时可调 DCG 比率（1×–16×）+ LOFIC 零重启空洞补丁**：[Xiaomi 17 Pro / Pro Max](../09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/README_项目进度.md)
- **跨厂商 HDR / 低噪术语、片上合成边界与控制地址总表**：[HDR_READOUT_CROSS_VENDOR_ROSETTA.md](HDR_READOUT_CROSS_VENDOR_ROSETTA.md)
- **厂商私有会话表（新重点方向 · 无 Root 调起 DCG / ISZ / LN2 / 全像素）**：通过逆向各厂 `chi.override.so` + 模式选择 JSON（如 vivo `PD2454.json`）+ `opMode` / `SessionParameters` / Vendor Tag 映射，梳理**无需 Root** 即可经 Camera2 API 触发片上 DCG14、Split DCG、硬 RMSC ISZ、LN2、DOL2、50MP/200MP 的私有会话表（首台完整档案：[vivo X200 Ultra 私有会话与无 Root 调起表](../offline-mode-atlases/vivo-X200-Ultra/PD2454_厂商私有会话与无Root调起表.md)）。
- **纯离线 19 台机型全镜头 14 列图谱**：[offline-mode-atlases/README.md](../offline-mode-atlases/README.md)
