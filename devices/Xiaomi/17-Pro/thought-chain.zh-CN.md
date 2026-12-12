# 小米 17 Pro（`pandora`）相机底层离线逆向思维链（`offline_candidate`）

> **语言**：[English](thought-chain.md) | **简体中文**
> **取证边界声明**：本文基于国行 HyperOS `OS4.0.10.0.XBLCNXM` 完整 OTA 固件（ZIP SHA-256 `0040ba6aae274ed51f3a587e50d41d29273ef8b956d1afcbb4203dff52c2325b`）的纯离线静态取证、ARM64 反汇编与 Unicorn 指令级仿真。**尚未连接实机，诚实标注为 `offline_candidate`，绝不冒充 `live_verified`。**
> **关联硬件库**：[思特威 STX9500U 寄存器与三路增益档案](../../../hardware-database/SmartSens/STX9500U/README.md) · [高通 SM8850 平台笔记](../../../hardware-database/Qualcomm/SM8850/README.md)

---

## 一、现象、目标与离线基线（Phenomenon & Baseline）

小米 17 Pro（代号 `pandora`，高通 `SM8850`）配备四颗物理镜头：主摄思特威 `STX9500U`（光影猎人 950L，欧菲 `wide_i` / 舜宇 `wide_ii` 双供）、长焦三星 `S5KJN5`（双供）、超广角豪威 `OV50M` 与前置豪威 `OV50M`。

本次离线逆向解决两大核心任务：
1. 完整解出四摄 128 档模式与 6/6 CRC64，纠正前期离线分析在**真实 DCG 比率分档天花板**、**全 39 档 LOFIC 寄存器严格交集**及**LOFIC 独立增益物理边界**上的三处偏差。
2. 设计可逆、fail-closed、兼容欧菲/舜宇双供的 KernelSU 控制方案，从 v1.0 固定 3 指令锁 DCG16 进一步演进至 **v2.0 免重启相机、逐帧实时调节 DCG 比率（原厂动态 / 1×–16×）与 LOFIC 底限（原厂 1.40× / 1×–4×）**（ARM64 页尾代码空洞 + 原生控制器 + KSU WebUI + 苹果圆角悬浮窗 APK）。

基线注意项：OTA 顶层 metadata 标注 Android 17 / SDK 37，而 `/odm` 分区自身报 Android 16 / SDK 36；所有相机 HAL、sensormodule 与 `.so` 均位于 `/odm`，内核 `camera.ko` 位于 `/vendor_dlkm`。

---

## 二、锚点定位与结构体/指令级推理（Anchors & Deduction）

1. **CamX v6 新结构体步长突破（`884 B / 472 B`）**：沿用旧基线（`788/892 B + 484 B`）会直接错位。通过 Chip ID（`0x3107=0xB77D`）、I²C 地址（`0x20/0x10`）、MCLK（`19.2 MHz`）及有效分辨率锚点，实锤该版布局为 **`SensorDriverData = 884 B`、`ResolutionData = 472 B`**；6 份 sensormodule 共 128 档模式逐档与 `0x3208..0x320F` 寄存器吻合，且 6/6 CRC64 全过。
2. **双供 `.so` `.text` 偏移 100% 一致 & 三路独立 Q7 增益寄存器**：`wide_i.so` 与 `wide_ii.so` 均为 `51,792 B`，核心函数地址完全重合（`CalculateExposure @0x4030`、`FillExposureSettings @0x57D0`、`ConvertSensorCGRatio @0x7530`）。`FillExposureSettings` 实锤三路独立 Q7（`0x0080 = 1.0×`）增益寄存器组：
   - **HCG**：`0x3E07 / 0x3E2C / 0x3E08 / 0x3E09`
   - **LCG**：`0x3E81 / 0x3E90 / 0x3E82 / 0x3E83`
   - **LOFIC**：`0x3E11 / 0x3E3C / 0x3E12 / 0x3E13`
   - OTP 固有比默认值：`sensorCGRatio = 10.0×`（`9.0–11.0×`），`sensorLoficRatio = 11.2×`（`10.08–12.32×`）。
3. **上游 AEC 与零重启代码空洞设计**：`libmiaec.so`（`CalculateLoficExpIdx @0x196C88–0x196DA4`）按 `mi_tuning` 417 行 `dynamic_cg_ratio = [8, 16]` 在 `luxIdx 200→8 / 250→12 / 300→16` 间插值，且 `FillExposureSettings` 无独立片上合成比寄存器。核查 `PT_LOAD[2]`（`R-X`，16 KB 页对齐）尾部 `0x7C08..0x7FFF` 存在 1,016 字节全零填充，扩充 `p_filesz/memsz` 至 `0x4000` 后，可在 `0x7C10` 植入 481 字节零 PLT 依赖的 ARM64 代码空洞，每帧用原生 `openat/read/close` 读取经 `pandora` `vendor_sepolicy.cil` 实证放行的 `/data/vendor/camera/pandora_dcg_ctrl.bin`（`vendor_camera_data_file`）。

---

## 三、排坑与排除路径（Ruled-Out Paths & Pitfalls）

1. **坑点 1（真实 DCG 比率按三组模式分档衰减）**：绝不能拿描述符里的 `255×` 当全模式统一上限。按 `min(16, HCG_AG_max / LCG_AG)`（`ISO = 50 × LCG_AG`）：
   - `255×` 组（`M3/11/12/17/18/27`）：满血 DCG16 最高到 **ISO 796.875**；
   - `96×` 组（`M4` 4:3 LOFIC、`M26` 60fps DCG）：满血 DCG16 仅到 **ISO 300**（ISO 797 处掉至 `6.02×`）；
   - ISZ `63.75×` 组（`M14/M29`）：满血 DCG16 仅到 **ISO 199.2**（ISO 797 处掉至 `4.0×`）。
   - 同时排除尺寸误判：`M27` 是 `3936×2208@60.04`（14+12 LOFIC），全高 `4096×3072@60` 为纯 RAW10 `M23`。
2. **坑点 2（`0x380B` 不是 LOFIC 总开关）**：`(M3→M4) ∩ (M11→M12) ∩ (M17→M18)` 交集共 328 条同向差分，跨 5 档 LOFIC（`M4/12/18/27/38`）零误报核心控制群是 **`0x3E1D=0x1D`**（三态：`0x0F` 普通 / `0xFF` 纯 DCG / `0x1D` LOFIC）、`0x3E15=0x40`、`0x3250=0x7F`、`0x5013=0x83`、`0x5014=0x30`、`0x363F`/`0x3664–68`/`0x372E` 与 30+ 条 `0x33xx/0x34xx`；`0x380B`（`59/5D/5B/56`）仅是流组合选择器。
3. **坑点 3（Pure DCG 第二汇聚点 `0x44C8` 防漏）**：`2.0 <= s9 <= 16.0` 分支经 `0x4304 -> 0x44C4 -> 0x44C8` 绕过 `0x4374`，必须同时挂钩 **`0x4374` + `0x44C8`**（以及 LOFIC 汇聚点 `0x46DC` 和 LOFIC 底限 `0x4888/0x48B8`）才能实现全路径实时接管。
4. **坑点 4（驱动钳位 ≠ 物理线性上限）**：驱动把 LOFIC 增益钳在 `[1.4×, 15.9375×]`，但不代表 `16×` 下高光满阱不崩或纯模拟线性；实用底限参考同代平台建议在 `1.0×–4.0×` 区间实拍验证。

---

## 四、硬件物理墙与离线边界（Hardware Walls & Limits）

1. **HCG 寄存器硬顶**：三组硬顶分别为 `255×`、`96×`、`63.75×`，所有补丁均完整保留原厂下游钳位，杜绝越界死机。
2. **核心物理结论（驱动名义上限 vs 真物理模拟增益 / 防“假 ISO”误判）**：17 Ultra（OV50X）原生模拟增益卡死在 `63.75×`（ISO 3187.5），后续到 12800 为 ISP 数字假 ISO，故满血 DCG16 恒为 **ISO 200**。`STX9500U` 虽在驱动层按模式直接向传感器寄存器写入 `255× / 96× / 63.75×`（算出驱动名义上限 `ISO 796.875 / 300 / 199.2`），但思特威芯片常在 `64×` 以上拼接片上数字增益（片上假 ISO）。实机在 MotionCam 开 **ISO 800** 拨悬浮窗 **`4.00×` vs `16.00×`**：有显著降噪差则真突破 ISO 200，无变化则物理满血 DCG16 上限仍为 **ISO 200**。
3. **强光下原相机 ISP DRC/LTM 匹配边界**：强锁 sensor `16×` 而保留 `mi_tuning [8, 16]` 时，户外强光下若原相机成片反差异常，可按需补做 `[16, 16]` 同步调优（第三方 RAW 应用不受影响）。
4. **未宣称离线超频**：未修改 FLL/LLP，`achievedFps` 均诚实留空（`null`）。

---

## 五、最小验证闭环（Minimal Verification Loop）

1. **反汇编与 ELF 校验**：NDK `clang` 零重定位编译 481 B 代码空洞并注入双供 `.so`，`llvm-objdump` 逐指令核对 5 处挂钩点。
2. **Unicorn ARM64 指令级全量仿真（合计 5,858 项检查）**：在 Unicorn 中通过 `UC_HOOK_INTR` 模拟 AArch64 `openat/read/close`，对 `wide_i.so` 与 `wide_ii.so` 各跑通 2,784 项（缺失文件/Auto/坏魔数/短读/NaN/负数 100% 透传 + `0.5×–32×` DCG 比率全扫 + `1.0×–99×` LOFIC 底限全扫）与 145 项非 DCG 回归，**7,888 次系统调用、0 FD 泄漏、0 偏差**。
3. **控制器、悬浮窗与脚本检验**：`pandora_dcgctl` 零警告编译通过；`Pandora-DCG-Overlay.apk` 通过 `apksigner verify`；4 个 POSIX 脚本 `sh -n` 全部退出码 `0`；Playwright 实测全页 WebUI（`390×844`）与精确 `208×188` 悬浮窗主体零溢出零裁切零 JS 报错。
4. **v2.2 联合 6.3 Astra 真机排障与同主摄 17 Pro Max 实拍实证**：在同主摄兄弟机型 17 Pro Max（`popsicle`，39 档模式与 `.text` 算术逻辑 0 差异）首次上机测试中，联合 6.3 Astra 根治了 4 类工程隐患（未获 Root 报错静音伪装、App 挂载命名空间隔离、`if mount_one` 吞错与 Toybox `chcon --reference`、旧版 APK 不覆盖升级）；授 Root 后在 MotionCam Pro（`4096×3072 @ 29.89fps MCRAW`，`ISO 50`）实测滑块 `1.00× ↔ 16.00×` 免重启下一帧生效，`低于 SNR 1` 从 `34%–35%` 降至 `5%–7%`。完整源码、长图与思维链见 [案例 #4](../../../09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/README_项目进度.md)。
