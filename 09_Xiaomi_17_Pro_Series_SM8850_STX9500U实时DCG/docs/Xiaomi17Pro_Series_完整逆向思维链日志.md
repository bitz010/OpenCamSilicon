# 小米 17 Pro（`pandora`）& 17 Pro Max（`popsicle`）· STX9500U 实时 DCG/LOFIC 完整逆向思维链日志

> **覆盖机型**：Xiaomi 17 Pro（`pandora`，国行 `OS4.0.10.0.XBLCNXM`）与 Xiaomi 17 Pro Max（`popsicle`，Ofilm `wide_i` + SEMCO `wide_ii`）
> **硬件平台**：高通 `SM8850`（Qualcomm CamX v6 / CHI）· 主摄思特威 `STX9500U`（光影猎人 950L）
> **关联源码与图谱**：[项目进度与源码总览](../README_项目进度.md) · [STX9500U 寄存器总档](../../hardware-database/SmartSens/STX9500U/README.md) · [SM8850 平台笔记](../../hardware-database/Qualcomm/SM8850/README.md)

---

## 阶段 0：现象、目标与离线取证基线（Phenomenon & Baseline）

本项目的起点是**在手头没有实机的情况下**，直接从小米 17 Pro 国行完整 OTA 固件（`OS4.0.10.0.XBLCNXM`，ZIP SHA-256 `0040ba6aae274ed51f3a587e50d41d29273ef8b956d1afcbb4203dff52c2325b`）出发，完成两件事：
1. 挖透思特威 `STX9500U`（光影猎人 950L）的 14+12 LOFIC+DCG 寄存器控制群、三路独立模拟增益通道及全部 128 档模式真实天花板，并同步适配同主摄的小米 17 Pro Max（`popsicle`）。
2. 做出一套**零刷分区、可逆、免重启相机、支持 WebUI + 苹果圆角悬浮窗逐帧实时调节 DCG 比率（`Auto` / `1×–16×`）与 LOFIC 底限（`原厂 1.40×` / `1×–4×`）**的 KernelSU 工具链，并最终在真实手机上跑通实拍闭环。

**基线版本标识注意点**：`pandora` OTA 顶层 metadata 报 Android 17 / SDK 37，而 `/odm` 分区自身报 Android 16 / SDK 36；全部相机 HAL、sensormodule 与驱动 `.so` 均位于 `/odm`，内核 `camera.ko` 位于 `/vendor_dlkm`。

---

## 阶段 1：CamX v6 新结构体布局突破与双机 0 差异实锤（Anchors & Deduction）

### 1.1 `884 B / 472 B` 容器步长定位
沿用高通 SM8850 历史解析基线（`SensorDriverData = 788 B` 或 `892 B`，`ResolutionData = 484 B`）会直接错位。通过 Chip ID（`0x3107 = 0xB77D`）、I²C 地址（`0x20` 8-bit / `0x10` 7-bit）、MCLK（`19.2 MHz`）及有效分辨率（`8192×6144` / `4096×3072`）作为锚点，精确推导出本代容器布局为：
- **`SensorDriverData = 884 B`**
- **`ResolutionData = 472 B`**

按此步长解码，17 Pro 全部 6 份 sensormodule（128 档模式）与 `0x3208..0x320F` 寄存器宽/高/LLP/FLL 逐档吻合，且 6/6 CRC64 全过。

### 1.2 三路独立硬件模拟增益通道（`FillExposureSettings @0x57D0`）
反汇编欧菲 `wide_i.so` 与舜宇 `wide_ii.so`（同为 `51,792 B`）确认 `.text` 偏移 100% 一致（`CalculateExposure @0x4030`、`FillExposureSettings @0x57D0`、`ConvertSensorCGRatio @0x7530`），且三路模拟增益均以 **Q7（`0x0080 = 1.0×`）** 写入完全独立的硬件寄存器组：

| 通道 | CamX 曝光槽位 | I²C 寄存器组（高→低位拼接） | 驱动代码范围 |
|---|---|---|---|
| **HCG（高增益 / 暗部）** | 纯 DCG：`short` `[+0x14]`；LOFIC：`middle` `[+0x24]` | `0x3E07[22:18] / 0x3E2C[17:16] / 0x3E08[15:8] / 0x3E09[7:0]` | `255× (0x7F80)` / `96× (0x3000)` / `63.75× (0x1FE0)` |
| **LCG（低增益 / 基线）** | 两类档位均为 `long` `[+0x04]` | `0x3E81[22:18] / 0x3E90[17:16] / 0x3E82[15:8] / 0x3E83[7:0]` | `1–128×` / `1–48×` / `1(2.5)–31.875×` |
| **LOFIC（溢出电容 / 极高光）** | LOFIC 14+12：`short` `[+0x14]`；`M38`：`long` `[+0x04]` | `0x3E11[22:18] / 0x3E3C[17:16] / 0x3E12[15:8] / 0x3E13[7:0]` | `0x00B3 (1.40×)` .. `0x07F8 (15.9375×)` |

OTP 固有电容比标称：`sensorCGRatio = 10.0×`（`9.0–11.0×`），`sensorLoficRatio = 11.2×`（`10.08–12.32×`）。

### 1.3 小米 17 Pro Max（`popsicle`）同主摄零差异验证
解包用户提供的 17 Pro Max 欧菲 `popsicle_ofilm_stx9500u_wide_i.{bin,so}` 与三星电机 `popsicle_semco_stx9500u_wide_ii.{bin,so}` 以及 `aispsensormodesettings.json`：
1. 两份 `popsicle` `.so` 均为 `51,792 B`，与 `pandora` 逐条反汇编比对，**非字符串指针（`adrp`/`add`）的运算与分支差异为 0**（仅因 `"popsicle"` 比 `"pandora"` 多 1 个字母导致 `.rodata` 日志偏移平移）。
2. 两份 `popsicle` `.bin` 互相对比 **0 差异**，与 `pandora` 全 39 档（`M00–M38`）的尺寸、帧率、LLP/FLL、流组合及每一条寄存器写入同样 **0 差异**。
3. 通过 `aispsensormodesettings.json` 同时提取了 17 Pro Max 其余三颗镜头槽位（超广角 `PhysicalId 3`、5× 潜望超长焦 `PhysicalId 5`、前置 `PhysicalId 17`，诚实标明副摄 `.bin` 暂缺）。

---

## 阶段 2：排坑与纠正前期离线分析的三大误区（Ruled-Out Paths & Pitfalls）

### 坑点 1：真实 DCG 比率必须按三组模式分档核算，并严分“驱动名义上限”与“物理真模拟上限（防假 ISO 误判）”
绝不能直接拿描述符 `maxAnalogGain = 255×` 或 OTP `10.0×` 当全模式统一上限。按驱动真实公式 `满血 DCG16 最高 ISO = HCG 上限 ÷ 16 × 50`（`ISO100Gain = 2.0×`，即 `1× = ISO 50`）：
- **先对比 17 Ultra（豪威 OV50X）为何恒定是 ISO 200（而非 `12800 ÷ 16 = 800`）**：OV50X 驱动在传感器模拟增益这一级卡死在 **`63.75×`（ISO 3187.5 ≈ 3200）**；后续飙到 ISO 12800 的 4 倍属于 **ISP/数字增益（假 ISO，不改变传感器物理放大器）**，因此真实满血 DCG16 最高就是 `3200 ÷ 16 ≈ ISO 200`。
- **为何 17 Pro / 17 Pro Max（思特威 STX9500U）出现三档不一样的驱动上限**：小米在 `CalculateExposure` 里并非把高增益交给高通 ISP，而是按模式组直接给传感器 HCG 增益寄存器（`0x3E08/09`）硬编码了 3 个不同的写值天花板：
  - **A 组（`255×` / `0x7F80`，ISO 12750）** — `M12/M18/M27`（14+12 LOFIC）与 `M3/M11/M17`（纯 14b DCG）：驱动名义满血 DCG16 可达 **ISO 796.875（≈ 800）**（ISO 1600 降至 `8×`，ISO 3200 降至 `4×`）。
  - **B 组（`96×` / `0x3000`，ISO 4800）** — `M4`（4:3 LOFIC）与 `M26`（60fps 纯 DCG）：驱动名义满血 DCG16 止于 **ISO 300**（ISO 797 处掉至 **`6.02×`**）。
  - **C 组（`63.75×` / `0x1FE0`，`0x3E1B=0x77`，ISO 3187.5）** — `M14` / `M29`（ISZ 14b DCG，`M29` 最低 ISO 125）：满血 DCG16 止于 **ISO 199.2（≈ 200，与 OV50X 相同）**（ISO 797 处掉至 **`4.0×`**）。
- **核心物理边界结论（驱动允许写 `255×` ≠ 芯片真模拟增益到 `255×`）**：思特威芯片常把**前半段真物理模拟增益（如 `1×–64×`）**与**后半段片上数字增益（假 ISO，如 `64×–255×`）**拼接在同一套增益寄存器内（相当于把“假 ISO”从高通 ISP 挪进了传感器片上数字乘法器）。仅靠静态反汇编无法判定 `64×→255×` 是否为纯模拟增益；**实机 10 秒黄金判别法**：在 MotionCam 固定 **ISO 800（或 797）**，用悬浮窗对比 **`DCG 4.00×` vs `16.00×`**——若 `16×` 暗部噪点与 `低于 SNR 1` 仍继续显著下降，则实锤 `STX9500U` 真突破了 ISO 200 物理墙；若 `16×` 与 `4×` 噪点无改善，则 `64×` 以上属于片上假 ISO，物理满血 DCG16 上限仍与 17U 同为 **ISO 200**。
- 同时纠偏：`M27` 是 `3936×2208@60.04`（14+12 LOFIC），不是 `4096×3072@60`（全高 60fps 是 RAW10 `M23`）。

### 坑点 2：`0x380B` 不是 LOFIC 总开关，真正控制群靠 39 档严格交集定位
对 `(M3→M4) ∩ (M11→M12) ∩ (M17→M18)` 求交集得 **328 条同向差分**，再交叉过滤 `M27` 与单路 RAW12 工厂档 `M38`，要求 5 档 LOFIC 100% 命中、其余 34 档 0 误报，筛出核心控制群：
- **`0x3E1D = 0x1D`**（最干净三态位：普通 `0x0F` / 纯 DCG `0xFF` / 全部 5 档 LOFIC `0x1D`）
- **`0x3E15 = 0x40`**、**`0x3250 = 0x7F`**、**`0x5013 = 0x83`**、**`0x5014 = 0x30`**、`0x363F`、`0x3664–3668`、`0x372E` 与 30+ 条 `0x33xx/0x34xx` 模拟偏置；
- **`0x380B`**（`0x59` 单流 / `0x5D` 双 RAW10 / `0x5B` 14+12 / `0x56` 单 RAW12）仅是输出流选择器，单写它无法开启物理 LOFIC。

### 坑点 3：驱动 LOFIC 钳位 `15.9375×` ≠ 物理纯模拟线性上限
`CalculateExposure @0x47E0–0x48D0` 把 LOFIC 模拟增益钳位在 `[1.4×, 15.9375×]`（`0x00B3..0x07F8`），但软件上限不等于物理线性不失真，且拉高 LOFIC 增益会吃掉高光满阱余量；参考 17 Ultra 经验，实用底限调节范围定在 `1.00×–4.00×`（可下探解锁 `1.00×`）。

---

## 阶段 3：从 v1.0 静态锁 16× 到 v2.0 零重启 ARM64 代码空洞

1. **为什么能免重启、逐帧生效**：
   - 上游 `libmiaec.so`（`CalculateLoficExpIdx @0x196C88–0x196DA4`）会按 `mi_tuning` 417 行 `dynamic_cg_ratio = [8, 16]` 在白天强光压低 DCG 比，而下游 `FillExposureSettings` **不写单独的片上合成比寄存器**——硬件完全听 `CalculateExposure` 算出的 HCG/LCG 增益比。
   - 检查全部 4 份 `.so` 的 ELF 程序头确认：`PT_LOAD[2]`（`R-X`，16 KB 页对齐 `0x4000`）止于 `0x7C08`，其后 **`0x7C08..0x7FFF` 存在 1,016 字节全零填充**。仅将 `PHDR[2]` `p_filesz/memsz` 从 `0x3C08` 扩至 `0x4000`（零节区/重定位偏移变动），即可在 `0x7C10` 植入 **481 字节零 PLT、BTI 兼容的位置无关 ARM64 代码空洞**（`pandora_dcg_cave.S`），通过原生 Linux AArch64 `openat(56)/read(63)/close(57)` 每帧读取 `/data/vendor/camera/pandora_dcg_ctrl.bin`（已核查 `pandora` `vendor_file_contexts:702` & `vendor_sepolicy.cil:6485–6486` 原生放行 `hal_camera` 读 `vendor_camera_data_file`）。
2. **关键防漏坑（Pure DCG 第二汇聚点 `0x44C8`）**：
   - 反汇编排查发现，Pure DCG 在 `2.0 <= s9 <= 16.0` 正常区间走 `0x4304 -> 0x44C4 (fmov s8, s9) -> 0x44C8 (ldr s6, [x21]) -> 0x4380`，完全绕过 `0x4374`！
   - 必须同时挂钩 **`0x4374` + `0x44C8`**（`bl 0x7C10 cave_dcg_s8`）、LOFIC 汇聚点 **`0x46DC`**（`bl 0x7C28 cave_dcg_s9`），以及 LOFIC 底限 **`0x4888`**（`bl 0x7C40 cave_lofic_min`）+ **`0x48B8`**（`cmp w13, #0xb3 → cmp w13, w11`），才能 100% 覆盖全部路径且在 `Auto` 或异常时 100% 透传原厂行为。
3. **Unicorn 全量指令级仿真**：在 Unicorn 中用 `UC_HOOK_INTR` 模拟 AArch64 `openat/read/close`，四份驱动（17 Pro × 2 + 17 Pro Max × 2）累计跑通 **11,716 项检查（含缺文件/Auto/坏魔数/截断/NaN/负数兜底 + `0.5×–32×` DCG 扫频 + `1.0×–99×` LOFIC 底限扫频 + 29 档非 DCG 零回归）、15,776 次系统调用、0 FD 泄漏、0 偏差**。

---

## 阶段 4：真机排障闭环——与 6.3 Astra 联合审计根治“显示未挂载”（v2.2）

在首次上真机时，用户打开独立悬浮窗 App 发现状态栏显示 `未挂载 (原厂)`。我们立即调动 **6.3 Astra** 对全部脚本、C 控制器、Java 桥接与前端 JS 做联合只读严审，一举揪出 4 个独立真凶并在 **v2.2** 一次性根治：

1. **真凶 1（独立 APK 未授权 Root 时错误被静音伪装成「未挂载 (原厂)」）**：
   - `app.js` 初始默认渲染 `mounted: false`，当 Java 桥接返回 `{"ok":false,"error":"Root denied"}` 时 `applyFromResponse()` 直接 `return` 丢弃，既不弹 Toast 也不标红；同时 `style.css` 在独立 APK 里把挂载按钮与诊断日志隐藏了。
   - 6.3 Astra 用 Node 注入 `Root denied` 100% 复现了截图界面，随后用户实机亲证“**确实是没给控制软件授 Root 权限**”！
   - **修复**：`app.js` 明确区分 `未获 Root / 连接失败`（红标 + 弹出原始报错）、`未挂载 (原厂)`、`待重载相机服务` 与 `已挂载生效`，并在独立 APK 里直接开放一键挂载/卸载与实时诊断日志；`ControlView.java` 增加 4s/18s `Future.get` 超时防止 `su` 阻塞卡死。
2. **真凶 2（Mount Namespace 隔离）**：
   - `dcg16.sh` 在 PID 1 全局命名空间挂载，但 `pandora_dcgctl.c` 读的是 `/proc/self/mountinfo`（独立 APK 的 `su -c` 在 KernelSU 默认 Inherited Profile 下处于 App 隔离命名空间），且用宽松 `strstr` 匹配。
   - **修复**：`pandora_dcgctl.c` 改为精确第 5 列解析 `/proc/1/mountinfo` + 扫描运行中 `vendor.qti.camera.provider-service_64` 的 `/proc/<pid>/mountinfo` 与 `/proc/<pid>/maps` 可执行映射，同时严查 `fsync/chmod/setxattr/rename` 返回值并原子写入 `.ctrl_state`。
3. **真凶 3（`if mount_one` 吞 `set -e` + Toybox 拒认 `chcon --reference` + 直接挂 `/data/adb`）**：
   - POSIX `sh` 在 `if func; then` 内会禁用 `set -e`，且 `mount_one` 末尾硬返回 `0`，导致 `mount` 失败也报成功；实测 Android Toybox 0.8.11 对 `chcon --reference` 报 `Unknown option`。
   - **修复**：完整移植 17 Ultra 已实机验证的暂存挂载链——将 `.so` 复制到 `/data/vendor/camera/.pandora_stage/`，按目标原厂 `stat -c '%u %g %a %C'` 精确复刻 `uid:gid/mode/context`，显式检查 `mount --bind` + 挂载后 `/proc/1/mountinfo` 与 SHA-256，失败自动回滚；用 `setprop ctl.restart vendor.camera-provider` 优雅重启而非粗暴 `kill cameraserver`。
4. **真凶 4（旧版 APK 不自动覆盖升级 + `service.sh` 静默吞日志）**：
   - `launch-overlay` 原来只查 `pm path`，旧版 v2.0 存在时不会升级；`service.sh` 把错误全丢进 `/dev/null`。
   - **修复**：比对 `dumpsys package` 的 `versionCode < 220` 自动流式 `pm install -r -S` 升级；开机脚本等待 `vendor.camera-provider` 并最多重试 3 次，写入单次开机截断日志 `/data/vendor/camera/pandora_dcg_boot.log`（绝不膨胀磁盘）。

---

## 阶段 5：小米 17 Pro Max 真机实拍验证闭环（Live Proof & Hardware Walls）

### 5.1 真机 MotionCam Pro 首次实拍实证（2026-12-12）
用户给「17P/PM DCG 悬浮控」授予 Root 权限后，在 **小米 17 Pro Max（`popsicle`）** 真机上直接实拍验证：
- **测试条件**：MotionCam Pro `4096×3072 @ 29.89fps MCRAW`，手动固定 `ISO 50`、`1/30s`、`WB 5000K`，悬浮窗设定 `LOFIC 底限 = 1.00× (自定义)`。
- **动态视频实测（零重启、逐帧生效）**：
  - 苹果圆角悬浮窗 `P17 DCG`（绿点 `实时已连`）直接浮于 MotionCam 取景界面上方，**帧率稳锁 29.89 fps、零崩溃、零重启相机**；
  - 拖动 `DCG 比率` 在 **`1.00× ↔ 16.00×`** 间实时切换，暗部噪点下一帧肉眼立消；
  - MotionCam 左下角实时底噪统计同步实锤：**`1.00×` 时 `低于 SNR 1 = 34%–35%`，切回 `16.00×` 直接骤降至 `5%–7%`**！
- **同参数静态暗部 133% 强拉对照（`ISO 50`，12MP）**：
  - `1.00×`：笔记本黑屏、桌底抽屉与窗帘布满紫绿彩噪雪花；
  - `16.00×`：笔记本屏幕呈干净均匀炭黑，窗帘褶皱平滑无块状彩噪，暗部可用动态范围直观暴涨。

### 5.2 仍待实机补齐的物理边界（升级 `live_verified` 前置项）
1. **高增益段 `64×–255×` 纯模拟验证**：在 MotionCam 下依次测 `ISO 200 → ISO 400 → ISO 797` 的 `1× ↔ 16×` SNR 差值与 PTC 曲线，最终判定 `STX9500U` 超过 `64×` 后是否保持纯模拟线性增益。
2. **白天强光原相机 ISP DRC/LTM 兼容性**：核查户外强光（`luxIdx < 300`）下原相机是否因 `mi_tuning [8, 16]` 出现色调偏移，按需决定是否补做 `[16, 16]` 同步调优。
3. **完整 `on → off → on` 可逆哈希复核 + 17 Pro Max 副摄 `.bin` 补齐**：待补齐长焦/超广角/前置 `.bin` 与完整启停复核后，将 `devices/Xiaomi/17-Pro-Max/` 正式升级为 `live_verified`。
