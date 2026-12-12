# 小米 17 Pro Max（`popsicle`）逆向思维链日志（含首次真机 MotionCam 实拍实证）

> **语言**：[English](thought-chain.md) | **简体中文**
> **关联文档与源码**：[案例 #4 全套开源源码与图谱](../../../09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/README_项目进度.md) · [思特威 STX9500U 寄存器总档](../../../hardware-database/SmartSens/STX9500U/README.md) · [高通 SM8850 平台笔记](../../../hardware-database/Qualcomm/SM8850/README.md)

---

## 一、现象、目标与基线（Phenomenon & Baseline）

小米 17 Pro Max（`popsicle`，高通 `SM8850`）与小米 17 Pro（`pandora`）共享思特威 `STX9500U` 主摄（光影猎人 950L），采用欧菲（`popsicle_ofilm_stx9500u_wide_i`）与三星电机（`popsicle_semco_stx9500u_wide_ii`）双供应商。本轮基于用户提取的 `popsicle` 主摄原厂 `.so`/`.bin` 及 `aispsensormodesettings.json`，验证两机底层一致性，实现零重启逐帧实时调节 DCG/LOFIC 悬浮窗模块，并在真机上完成排障与首次实拍验证。

---

## 二、锚点定位与推理（Anchors & Deduction）

1. **与 17 Pro 底层 0 差异实锤**：
   - 两份 `popsicle` 主摄 `.so`（均 `51,792 B`）与 `pandora` 逐指令比对，**非字符串指针（`adrp`/`add`）的运算与分支差异为 0**；
   - 两份 `5.49 MB` `popsicle` `sensormodule.bin` 经 CamX v6（`884 B / 472 B`）全量解码，双供互比 **0 差异**，且与 `pandora` 全 39 档（`M00–M38`）尺寸、帧率、LLP/FLL、流组合及逐条寄存器表 **0 差异**；
   - `aispsensormodesettings.json` 同步给出其余三摄 AISP 槽位（超广角 `PhysicalId 3`、5× 潜望超长焦 `PhysicalId 5`、前置 `PhysicalId 17`；`PhysicalId 2` 标注未使用）。
2. **零重启逐帧代码空洞（`0x7C10`）**：在 `PT_LOAD[2]` 16 KB 页尾 1,016 字节全零空洞内植入 481 字节零 PLT/BTI 兼容 ARM64 钩子（5 处挂钩 `0x4374 / 0x44C8 / 0x46DC / 0x4888 / 0x48B8`），每帧直读 `/data/vendor/camera/pandora_dcg_ctrl.bin`，配合原生 `pandora_dcgctl repl` 与苹果圆角悬浮窗实现 `<1 ms` 落盘、下一帧生效。

---

## 三、排坑与真机联合排障（Ruled-Out Paths & Pitfalls）

1. **首次上机“显示未挂载 (原厂)”排障闭环（联合 6.3 Astra 审计，v2.2 根治）**：
   - **直接诱因**：独立悬浮窗 APK 未在 KernelSU 授权 Root，`app.js` 静默丢弃 `ok:false` 并隐藏了挂载/诊断卡片，导致界面伪装成「未挂载 (原厂)」（6.3 Astra 用 Node 注入 `Root denied` 100% 复现，用户实机随即确认是未给控制软件授 Root）。
   - **同步根治的 3 个深层隐患**：`pandora_dcgctl` 改查精确第 5 列 `/proc/1/mountinfo` + 运行中 `vendor.qti.camera.provider-service_64` 映射消除 App 命名空间隔离；`dcg16.sh` 移植 17 Ultra 的 `/data/vendor/camera/.pandora_stage/` 暂存挂载 + `stat -c '%u %g %a %C'` 精确复刻标签（移除 Toybox 报错的 `chcon --reference`）+ `if mount_one` 吞错修复 + `setprop ctl.restart vendor.camera-provider`；`launch-overlay` 按 `versionCode < 220` 自动流式覆盖升级旧版 APK。
2. **副摄诚实边界**：因未提供 17 Pro Max 副摄 `.bin`，文档与图谱中未推算或编造任何副摄帧率与寄存器。

---

## 四、硬件物理墙与待测边界（Hardware Walls & Limits）

1. **三组模式 HCG 上限**：`255×` 组（`M3/11/12/17/18/27`）满血 DCG16 止于 **ISO 796.875**；`96×` 组（`M4/M26`）止于 **ISO 300**；ISZ `63.75×` 组（`M14/M29`）止于 **ISO 199.2**。
2. **核心物理结论——分清“真物理模拟增益”与“片上数字/ISP 假 ISO”**：
   - 17 Ultra（`OV50X`）之所以只有 **ISO 200**（而非 `12800 ÷ 16 = 800`），是因为其传感器模拟增益在 `63.75×`（ISO 3187.5）封顶，后面到 ISO 12800 的 `4×` 是 ISP/数字假 ISO，不改物理放大器。
   - 17 Pro / Pro Max（`STX9500U`）在驱动里直接把最高 `255×`（ISO 12750）写进传感器 `0x3E08/09` 寄存器，按模式分出 `ISO 796.875 / 300 / 199.2` 三档驱动名义上限；**但思特威芯片常在寄存器内拼接前半段真模拟增益（如 `1×–64×`）与后半段片上数字假 ISO（`64×–255×`）**。实机只需在 MotionCam 开 **ISO 800** 对比悬浮窗 **`4.00×` vs `16.00×`**：若 `16×` 暗部仍大幅变干净，则实锤真突破 ISO 200 物理墙；若无改善，则超过 `64×` 为片上假 ISO，真物理满血 DCG16 上限依然为 **ISO 200**。
   - 另需实机补测户外强光原相机 ISP DRC/LTM 与 `mi_tuning [8, 16]` 匹配度、完整 `on → off → on` 哈希可逆验收与副摄 `.bin`。

---

## 五、最小验证闭环（Minimal Verification Loop）

1. **Unicorn ARM64 仿真**：`popsicle` 欧菲与三星电机两份驱动各通过 **2,784 项 DCG/LOFIC/兜底检查 + 145 项非 DCG 回归**（0 偏差、0 FD 泄漏）。
2. **小米 17 Pro Max 首次真机 MotionCam Pro 实拍实证**：
   - 在 **MotionCam Pro（`4096×3072 @ 29.89fps MCRAW`，固定 `ISO 50`、`1/30s`、`WB 5000K`、`LOFIC 底限 1.00×`）** 中，苹果圆角悬浮窗 `P17 DCG` 实时拖动 **`DCG 比率 1.00× ↔ 16.00×`**，免重启相机、零掉帧、下一帧肉眼可见暗部噪点消失，MotionCam 实时 **`低于 SNR 1` 从 `34%–35%` 骤降至 `5%–7%`**；
   - 同 `ISO 50` 133% 强拉暗部静态对比证实，紫绿彩噪雪花被彻底压平为干净均匀暗部。
