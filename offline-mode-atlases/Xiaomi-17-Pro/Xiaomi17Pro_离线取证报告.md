# 小米 17 Pro 国行 `pandora`：相机固件离线取证

**取证日期：2026-12-12（中国标准时间）。范围：原厂 OTA 静态分析，未连接手机，未写入设备。**
**关联文档**：完整逆向思维链日志（`Xiaomi17Pro_思维链日志.md`） · 全镜头交互模式表（`Xiaomi17Pro_全镜头模式表.html`） · DCG16 锁定 KSU 模块说明（`ksu_dcg16_lock/module/README.md`）

## 固件与校验

- 截至取证日，国行目录中找到的最新完整包为 `OS4.0.10.0.XBLCNXM`，不是 `nezha`（小米 17 Ultra）。本地目录快照（`source-2.html`） 同时列出上一版 `OS4.0.8.0.XBLCNXM`；实际下载走小米 CDN `cdnorg.d.miui.com`，对象响应头（`analysis/cdn-headers.txt`） `Last-Modified` 为 2026-12-10 09:23:17 UTC。
- 完整 OTA ZIP（`pandora-ota_full-OS4.0.10.0.XBLCNXM-user-17.0-2d898abc2b.zip`）：`9,329,250,095` 字节，ZIP 成员 CRC 全部通过。ZIP SHA-256：`0040ba6aae274ed51f3a587e50d41d29273ef8b956d1afcbb4203dff52c2325b`。
- OTA metadata（`metadata`） 指定 `pre-device=pandora`；payload 校验（`analysis/rom-verify.txt`） 与固件内 `FILE_HASH` / `METADATA_HASH` 匹配。OTA 顶层 fingerprint 与 ODM fingerprint 的 Android 版本字段不同：前者为 17/SDK 37，ODM 本身报 16/SDK 36；不拿 ODM 单分区版本冒充 OTA 顶层版本。
- 从 A/B payload 重建 `odm`、`vendor`、`vendor_dlkm` 和 `dtbo`，每个镜像的 SHA-256 均与 OTA manifest 的目标分区哈希匹配。见 分区表（`ota-manifest.txt`）、校验日志（`extract-odm.log`） 和 DTBO/SM8850 记录（`analysis/dtbo-camera-00.txt`）。相机 HAL/传感器主数据在 `/odm`；内核 `camera.ko` 在 `vendor_dlkm`。

## 主摄 LOFIC：确认了什么

欧菲 `pandora_ofilm_stx9500u_wide_i` 和舜宇 `pandora_sunny_stx9500u_wide_ii` 均使用 `STX9500U`。两份 sensormodule 的 39 档主表、模式辅助寄存器表和 1,636 项初始化写入的内容分别一致，虽然文件偏移和其他模组数据不完全相同。芯片探测为 `0x3107 = 0xB77D`（mask `0xFFFF`）；I²C `0x20`（8-bit）/ `0x10`（7-bit），MCLK 19.2 MHz，活动区 `8192×6144`。

| 原厂模式 | 传感器输出 | ROM 标称 fps | LLP / FLL | Sunny 的主寄存器表文件偏移 |
|---|---|---:|---:|---:|
| M4 | `4096×3072` | 30.02230 | 464 / 9648 | `0x2E3CC9` |
| M12 | `4096×2560` | 30.08359 | 538 / 8304 | `0x365B4F` |
| M18 | `4096×2304` | 30.08359 | 538 / 8304 | `0x3C7E1E` |
| M27 | `3936×2208` | 60.04460 | 464 / 7236 | `0x42C352` |

四档均是三组 C-PHY trio，两路同尺寸主图像流 `DT=0x2D RAW14` 与 `DT=0x2C RAW12`，另有低高度辅助流。`0x3208/09` 与 `0x320A/0B` 的尺寸、`0x320C/0D` 与 `0x320E/0F` 的 LLP/FLL 均与 CamX 描述符逐档相等。**M27 不是 `4096×3072@60`：该全高 60 fps 档是 M23 的 RAW10，不能当成 14+12 LOFIC。** M38 虽然和 M4 同尺寸同帧时，却是单路 RAW12。

### 三条互相对得上的证据（含 39 档 LOFIC 寄存器全交集复核）

1. **核心 LOFIC 硬件控制群（全 39 档严格交集，5 个 LOFIC 档 100% 命中、其余 34 档 0 误报）：** 对 `M3→M4`、`M11→M12`、`M17→M18` 做严格交集并与 `M27`（60fps LOFIC）和 `M38`（单路 RAW12 LOFIC 工厂档）交叉过滤，共 328 条同向变化。其中跨全部 5 个 LOFIC 档（`M4/M12/M18/M27/M38`）独有、零误报的核心寄存器包括：
   - **增益/模式状态位 (`0x3Exx`)**：**`0x3E1D = 0x1D`**（最干净三态特征：普通模式 `0x0F` → 纯 14-bit DCG `0xFF` → 全部 5 个 LOFIC 档 `0x1D`），以及 **`0x3E15 = 0x40`**（DCG/LOFIC 共用标志，普通模式 `0x00`）。
   - **前端模拟与像素阵列控制 (`0x32xx / 0x33xx / 0x34xx / 0x36xx / 0x37xx`)**：**`0x3250 = 0x7F`**（`M4/M12/M18/M27/M38` 为 `0x7F`，非 LOFIC 为 `0x00`，仅 `M37=0xFF`）、`0x3281=0x11`、`0x3287=0x12`、`0x329D=0x86`、30+ 条 `0x33xx` 模拟读出偏置（`0x3307/3312/3314/331A/331C/333F/3353/336C/336D/33B2/33B3` 等）、`0x3400=0x13`、`0x340F=0x04`、`0x3476=0xC0`、`0x3484=0xF0`、`0x3486=0x2F`，以及 14+12 与 M38 区分的 **`0x363F` (`DCG=D6 → LOFIC14+12=9F / M38=DF`)**、**`0x3664–3668` (`FD/DD → C0/D0`)**、**`0x372E` (`00 → 48/08`)**。
   - **片上管线与标定块 (`0x1Cxx–20xx / 0x4Dxx / 0x50xx / 0x52xx / 0x5Fxx`)**：**`0x5013 = 0x83`**（普通 `0x01` / 纯 DCG `0x81` / LOFIC `0x83` / 双 RAW10 `0x8F`）、**`0x5014 = 0x30`**（普通 `0x00` / 纯 DCG `0x10` / LOFIC `0x30` / 双 RAW10 `0x50`）、`0x5040=0x09`、`0x5080=0x48`、`0x1EB2/1ECB=0x7F`、`0x520E–52E5`、`0x5F8E–5FE2`。
2. **流组合签名 `0x380B`（非独立 LOFIC 开关）：** `0x380B` 仅编码输出流通道组合——`0x59`（单主流，含普通 RAW10 和纯 14-bit DCG）、`0x5D`（双曝光 RAW10）、**`0x5B`（四档 14+12 LOFIC `M4/M12/M18/M27`）**、**`0x56`（单路 RAW12 LOFIC `M38`）**。Sunny `M3→M4` 记录 `0x2DA7B9 → 0x2EA67D`（475 条完整差分见 逐条差分（`analysis/stx9500u-mode-diffs.tsv`））。切 LOFIC 必须整套加载模式表，单写 `0x380B` 或 `0x3250` 均不可开启物理 LOFIC。
3. **三路独立模拟增益硬件绑定与 OEM 策略证实：** 欧菲 `wide_i.so` 与舜宇 `wide_ii.so` 的 `.text` 运算/分支指令地址 100% 一致（仅 `.rodata` 厂商日志字符串偏移不同）。`FillExposureSettings @0x57D0` 实锤将三路模拟增益（均为 **Q7：`1.0× = 0x0080`**）分别写入独立 I²C 寄存器组：
   - **HCG（高增益 / 暗部）**：`0x3E07[22:18] / 0x3E2C[17:16] / 0x3E08[15:8] / 0x3E09[7:0]`（LOFIC 档为 `middle`，纯 DCG 档为 `short`）；
   - **LCG（低增益 / 基线）**：`0x3E81[22:18] / 0x3E90[17:16] / 0x3E82[15:8] / 0x3E83[7:0]`（两类档位均为 `long`）；
   - **LOFIC（极高光溢出电容）**：`0x3E11[22:18] / 0x3E3C[17:16] / 0x3E12[15:8] / 0x3E13[7:0]`（LOFIC 档为 `short`，单路工厂档 `M38` 为 `long`）。
   `/odm/etc/camera/camxoverridesettings.txt` 同步配置 `supportVideoLofic=1`、`selectDCGSensorOutputBitWidth=5`（14+12）。

### 曝光、时序、校准

- 传感器描述符给出 `0x320E`（FLL）、`0x3E00`（主粗积分）、额外积分入口 `0x3E50` / `0x3E04`，以及 `0x3E08`（主模拟增益）、额外增益入口 `0x3E58` / `0x3E12`。`FillExposureSettings` 的分支另有 `0x326D`、`0x3230/31`、`0x3E07`、`0x3E2C`、`0x3E3C`、`0x3E81–83`、`0x3E90` 等实际写地址；它们属于不同运行时分支，不是一套每帧通写的固定表。描述符里的最大模拟增益 `255×` 等是配置字段，不是每种模式实际增益上限。
- 模块有 `0x0100=01` 的开流序列；停流序列为 `0x0100=00`，随后 `0x3106=08→00`。同一 JSON 也保存了模式辅助表（例如 `0x32B7` / `0x3800` 序列）；未把未知字段强行命名成 LOFIC 开关。
- 比例回调 `0x7530`：缓冲长度不足时写 `CG=10.0`、`LOFIC=11.2`，返回 0；长缓冲路径读输入 `+0x4001…+0x4004`，非负偏移分支用 `(base_BE16 + offset_BE16)/1024`；LOFIC 不在约 `10.08–12.32` 时回退 `11.2`。这些是**回调输入缓冲偏移，不是传感器 I²C 地址**。欧菲与舜宇分别打包不同 EEPROM 解析库；这份 ROM 没有替代具体机器的校准读数。

## 四个物理镜头的全模式盘点

| 模组 | 记录数 | 探测 ID 寄存器→值 | ROM 部分声明（不等于 App 可选） |
|---|---:|---|---|
| 主摄 `STX9500U`，欧菲 / 舜宇 | 39 × 2 | `0x3107 → 0xB77D` | 满幅 `8192×6144@25.01`；另有 `7680×4320@30.09`、`3840×2160@120.04`、`1920×1080@240.46`、`1280×720@480.92`。这些高帧档为 RAW10 传感器输出，不代表 RAW10 App 输出。 |
| 长焦 `S5KJN5`，欧菲 / 舜宇 | 15 × 2 | `0x0000 → 0x38E5` | `8192×6144@15.13`、`4096×2560@60`、`1920×1080@240.58`。 |
| 超广角 `OV50M`，舜宇 | 12 | `0x300B → 0x504D` | `8192×6144@12`、`4096×3072@60`、`1920×1080@120`。 |
| 前摄 `OV50M`，舜宇 | 8 | `0x300B → 0x504D` | `8192×6144@11.5`、`4096×2304@60`、`1920×1080@120`。 |

合计 **6 个 sensormodule / 128 条模式 / 6 个 CRC64 全部通过**。基线解析器只认识 788/892 字节的 CamX v6 SensorDriverData；本包为 `884` 字节 + `472` 字节 mode，保留原始偏移，在工作目录写了限定该布局的解析器，没有改 OpenCamSilicon。JSON 中对未知字段和 44 字节尾部记录保留原始内容，不给它们编造语义。

## ISZ、HDR 与模拟增益：逐档复跑

| 镜头 | ISZ · 1×1（模式号） | 专用曝光路径（模式号） |
|---|---|---|
| 主摄，两份模组 | M2/M7/M10/M14/M16/M21/M25/M29/M32 | DCG 14-bit：M3/M11/M14/M17/M26/M29；DCG+LOFIC：M4/M12/M18/M27；双曝光：M6/M7/M20/M21；专用单路 RAW12、机制未定：M38 |
| 长焦，两份模组 | M2/M6/M9 | 驱动明确称 DSG：M7；双曝光、LBMF 路由：M3/M10 |
| 超广 | M9 | M3：同积分两套增益已证，DAG 命名推定 |
| 前摄 | 无 | M3：双增益计算已证，DAG 命名推定 |

- **ISZ 不等于凡是 1×1 子尺寸都算。** 主摄舜宇 M14 的模式记录在 `com.qti.sensormodule.pandora_sunny_stx9500u_wide_ii.bin +0x2A1331`，capability 引用字段 `+0x2A1461`。`0x3200..07` 的原始窗口 `(2048,1792)–(6207,4415)`，`0x3215=0x11` 的值在 `+0x2B3C5A`，`0x3220=0x00` 的值在 `+0x29F95D`；同输出 M9 是 `0x3215=0x22 / 0x3220=0x22` 的全宽 2×2。M14 同时为 ISZ 和 DCG，不互斥。M25/M29 不借用别档窗口寄存器；长焦 M6 的描述符 X=0，只确认 `0x0B30=0x0106`、1×1 与 capability 的组合，不填物理 X 起点。全宽裁高（主摄 M22、长焦 M11）和主摄 8K 窗口 M34 不算 ISZ。
- **`0x0A` 是 capability 值，不是旧 modeClass。** 原厂 `camera.qcom.core.so @0x670560` 将模式记录 `+0x130` 的 count/symbol 加载到运行时 `+0x36C/+0x378`，与 BIN 原始数组逐条相符；按跨镜头窗口、采样与预载切换的一致性把 `0x0A` 映射给 ISZ，没把推断写成枚举全名。原厂 `camxoverridesettings.txt` 也有 `enableInSensorZoom=TRUE`、`ISZSupportedCase=0x3F`，但那是策略，不是逐档清单。
- **DCG、DSG 不靠位宽猜。** 主摄 `CalculateExposure @0x4030` 的 `0x24024808` 掩码命中单路 14-bit 六档，日志含 `max 14bit CG ratio`，`FillExposureSettings @0x57D0` 也用同一掩码。M11/M26 主流位宽 14 但原始 DT 为 `0x02`，保留原值。长焦 M7 的 `FillSensorModeSwitchSettings @0x4900` 在 `0x4A28` 比较模式号、在 `0x4A8C` 引用 `DSG ModeSwitch: Image VC`。
- **ISO 当量不是档位的 App ISO 范围。** 128 档各用原厂 `CalculateExposure` 跑 21 点；HAL 基准 `ISO100Gain` 从 `aecxarbitration` 找到，主摄/超广/前摄为 2×（ISO50/×），长焦为 4×（ISO25/×）。`camera.qcom.core.so @0x12F5650–0x12F5670` 用 `gain / ISO100Gain × 100` 后取整；逐帧另一条路径还用 CG 比和数字增益。例：主摄 M14 主模拟 1–31.875× → ISO 50–1593.75；M29 为 2.5–31.875× → ISO 125–1593.75。把 CG 比输入换成 4/8/16 重跑 12 条 DCG14 记录，16 下主模拟饱和值没变，未找到 App 固定 1:16 的 ISO 200 上限。四档 LOFIC 的短路编码饱和 `0x7F8`（15.9375× → ISO 796.875），不是整档 ISO 800 上限。长焦 M7 主模拟等效 ISO 25–500。超广/前摄 M3 在输入比例 2.5 下，6.375× 的请求已使主模拟编码达到 `0xFF0`，请求侧对应 ISO 318.75，继续加的请求由 ISP 补增益。

原始记录：逐档证据 TSV（`analysis/mode-evidence.tsv`） · 曝光回放（`analysis/exposure-replay.json`） · ISO 基准（`analysis/iso-tuning.json`） · capability 回放（`analysis/core-mode-caps.json`）。

### 真实 DCG 比率核算、LOFIC 独立模拟增益与动态 CG 曲线

1. **真实 DCG 比率公式（与小米 17 Ultra OV50X 同口径对比）**：
   `CalculateExposure @0x4030` 将 CG 倍率钳位在 `2–16×` 并硬性限制 `HCG_reg ≤ 16 × LCG_reg`（`0x4518`/`0x4714`）。随着 ISO（即 LCG 增益）升高，**真实可用 DCG 倍率 = `min(16, HCG_AG_max ÷ LCG_AG)`**，能够维持满血 **DCG16** 的最高 ISO 为 `(HCG_AG_max ÷ 16) × 50`：

| 镜头 / 档位 | LCG 上限 (`0x3E82`) | HCG 上限 (`0x3E08`) | **满血 DCG16 最高 ISO** | **ISO 797（`15.94×`）真实 DCG** | LCG 满格剩余 DCG |
|---|---:|---:|---:|---:|---:|
| 主摄 **M12 / M18 / M27**（14+12 LOFIC）<br>主摄 **M3 / M11 / M17**（14-bit DCG 2×2） | `128×` (ISO 6400) | **`255×`** (`0x7F80`, ISO 12750) | **ISO 796.875 (≈797)** | **16.0×（满血 DCG16）** | ISO 1600→8× / ISO 3200→4× / ISO 6400→**1.99×** |
| 主摄 **M4**（4:3 LOFIC）& **M26**（60fps DCG） | `48×` (ISO 2400) | **`96×`** (`0x3000`, ISO 4800) | **ISO 300** | **6.02×（DCG6）** | ISO 1200→4× / ISO 2400→**2.0×** |
| 主摄 **M14 / M29**（1×1 ISZ DCG；M29 起步 `2.5×`=ISO 125） | `31.875×` (ISO 1594) | **`63.75×`** (`0x1FE0`, ISO 3187.5) | **ISO 199.2 (≈200)** | **4.0×（DCG4）** | ISO 1594→**2.0×** |
| 超广 / 前摄 **OV50M M3**（14-bit 双增益） | `6.375×` (ISO 319) | `15.9375×` (`0xFF0`, ISO 797) | 固定 **`2.5×`**（饱和 ISO 319） | — | 固定 **2.5×** |
| 长焦 **S5KJN5 M7**（DSG） | 单路 `20×` (ISO 500) | 无独立双寄存器 | 片上固定（离线不可读） | — | 上限 ISO 500 |

   *离线严谨注：* `STX9500U` `255×`（`0x7F80`）完全落在 `0x3E08/09` 16-bit 寄存器内（`0x3E07/3E2C=0`），驱动协议层比 17U `OV50X`（`63.75×`）高两档；但 64× 以上片上是否含内部数字增益段须实机抓 RAW 噪声曲线确认。OTP 标定本征 `sensorCGRatio = 10.0×`（9.0–11.0×）、`sensorLoficRatio = 11.2×`（10.08–12.32×）。

2. **LOFIC 独立模拟增益通道（完整覆盖 17U 的 1–4× 调节区间）**：
   - `M4 / M12 / M18 / M27` 及工厂档 `M38` 均将 LOFIC 短路模拟增益写入独立通道 **`0x3E11 / 0x3E3C / 0x3E12 / 0x3E13`**，原厂硬范围 **`1.3984375× ~ 15.9375×`**（`0x00B3 ~ 0x07F8`，饱和 **ISO 796.875 ≈ 797**），且驱动内置 `hdrDeclineRatio`（`[x19+0x98]`，公式 `LOFIC_AG = clamp(ShortTG / hdrDeclineRatio, 1.4, 15.9375)`）。
   - 与 17U `OV50X` 写死 `1.7734375×` 下限同理，17 Pro 的 `1.4×` 下限硬编码在 `CalculateExposure @0x4868`（`float 0x3FB33333`）、`@0x4874`（`w11 = #0xB3`）及 `@0x48b8`（`cmp w13, #0xB3`）（以及 `M38 @0x49f0/0x49fc/0x4a40`），改为 `1.0f / 0x80` 即可解锁 **`1.0× ~ 15.9375×`**，完全支持 17U 同款 `1–4×` LOFIC 增益控制。

3. **原厂 `libmiaec.so` 动态 CG 曲线（及强制锁死 DCG16 原理）**：
   - 在 `odm/etc/camera/mi_tuning/pandora_{sunny,ofilm}_stx9500u_*.bin` 各读取 417 条非空 `AEC_Arrangement` CG 曲线，全部为 **`dynamic_cg_ratio = [8, 16]`**（`luxIdx` 节点 `[200,300]` / `[210,250]` / `[110,150]`），`MI_AEC::Arrangement::CalculateLoficExpIdx @0x196C88–0x196DA4` 跑出 `luxIdx 200→8、250→12、300→16`。
   - 若要强制主摄全部 10 个 DCG/LOFIC 档（`M3/M4/M11/M12/M14/M17/M18/M26/M27/M29`）永久锁定 **DCG 16×**（不受 AE 降档到 8× 影响），仅需在两份 `.so` 的 `CalculateExposure` 中修补 3 条完全同偏移的指令：`@0x4214`（纯 DCG 6 档 `b.le 0x42fc → b 0x4374`）、`@0x4440`（LOFIC 4 档 `fmov s9, #2.0 → fmov s9, #16.0`）与 `@0x4448`（`b.pl 0x46d8 → b 0x46dc`），即可在保留每档原厂 HCG 硬件安全天花板的前提下，强行把全部 DCG 目标比锁死在 `16.0×`。

复跑入口：MI AE 解析及插值回放（`replay_miaec_cg.py`） · 原始配置及偏移 JSON（`analysis/miaec-cg-tuning.json`） · 执行日志（`analysis/miaec-cg-tuning.log`）。

## 取证文件

- 完整模式 TSV（`analysis/modes.tsv`）：尺寸、帧率、LLP/FLL、输出时钟、PHY、每路声明格式、寄存器数量和偏移。
- 六个完整解码 JSON（`analysis/decoded`）：包含模式表、传感器初始化、已识别的辅助表、原始描述记录、PDAF 尺寸项、电源序列和校验信息。
- STX9500U 对照表（`analysis/stx9500u-mode-diffs.tsv`） / 两版差异摘要（`analysis/stx9500u-register-summary.txt`） / 独立复核日志（`analysis/verified-camera.txt`）。
- 驱动反汇编目录（`analysis/driver`） / 原厂配置（`odm-camera/etc/camera/camxoverridesettings.txt`） / ODM 相机文件索引（`analysis/odm-camera-index.txt`） / 文件哈希（`analysis/camera-artifacts.sha256`）。调校、EEPROM、马达、HAL、Provider 文件均可定位；文件索引不等于这些厂商私有结构全部可解释。
- 解析脚本（`pandora_layout.py`） / 复核脚本（`verify_camera.py`）。

**离线不能填的项目：** 实机选中的模组和 EEPROM 内容、Camera2 逻辑/物理 ID 与 APP 可见的 RAW/YUV 枚举、实测白黑电平、位深保真、稳态帧率、原厂相机兼容性，以及独立开关某个位后的硬件读回和实拍。没有生成刷机模块，也没有把静态结果写成 `live_verified`。