# Xiaomi 13 Pro / 13 Ultra (SM8550 · IMX989) DCG16 50fps Hot-Toggle KernelSU Module (`v1.8`)

> [!IMPORTANT]
> 本目录仅发布**纯源码**（构建脚本、ARM64 `.so` 空洞补丁逻辑、KernelSU 热切换脚本、WebUI 与 SHA-256 清单），**不包含任何小米/高通原厂 `.bin`、`.so` 或打包 `.zip`**。请从自己手机的同版固件提取原厂文件后本地构建。

## 1. 功能与版本状态

- **适用机型与系统**：
  - Xiaomi 13 Pro（`nuwa`，SM8550，IMX989）— HyperOS
  - Xiaomi 13 Ultra（`ishtar`，SM8550，IMX989）— HyperOS & MIUI 14（Android 13）
- **零机型判断**：完全移除 `ro.product.*` 设备名检测，运行时直接根据手机原厂 `sensor.so` 的 `DT_NEEDED` 是否含 `com.xiaomi.camdfx.so` 自动匹配 HyperOS / MIUI 14 偏移与补丁载荷。
- **热切换模式（`v1.8`）**：
  - `50`（默认超频档）：IMX989 `M01` 14-bit 片上融合 DCG16 @ **50 fps**
  - `30`（默认稳健档）：IMX989 `M01` 14-bit 片上融合 DCG16 @ **30 fps**
  - `30pda`（AF 测试 A）：`30 fps` 单变量对照，写入 `0x3087=0x32` + PDAF `Stream[1]` `DT=0x32 / 14-bit`
  - `30pdb`（AF 测试 B）：`30 fps` 单变量对照，写入 `0x3087=0x32` + PDAF `Stream[1]` `DT=0x32 / 10-bit`
  - `off`：一键卸载并恢复原厂
- **关键工程防坑**：
  - `dcg.sh` 全程 `nsenter -t 1 -m` 进入 PID 1 全局挂载命名空间，防止 WebUI 命名空间漂移与重复挂载叠层；
  - 严禁 `mount -o remount,ro,bind`（Android `toybox` 会把整个 backing tmpfs 翻成只读）；
  - 修复 `nuwa` Chromatix v3 `minVBI` 的 `v3_shift (-8)` 偏移，且三套载荷均**不新增 `sec0` 符号**；
  - 实机状态：13 Pro / 13 Ultra 主摄 DCG16 热切换（`50fps` / `30fps`）与无断层画面已跑通；自动对焦跳焦修复（`30pda` / `30pdb`）**尚待实机 A/B 反馈确认**。

## 2. 目录结构

| 路径 | 说明 |
|---|---|
| [scripts/build_mi13_dcg16_ksu.py](scripts/build_mi13_dcg16_ksu.py) | 完整可复现构建脚本：IMX989 `M01` 寄存器覆盖、50fps PLL/OP 时钟超频、Chromatix v3 校验重算、ARM64 `sensor.so` 挂钩与模块打包 |
| [module_src/dcg.sh](module_src/dcg.sh) | KernelSU 热切换、挂载校验、状态检测、远程诊断导出（`diag` / `dumpstock` / `testbin` / `testso`） |
| [module_src/webroot/index.html](module_src/webroot/index.html) | KernelSU WebUI 控制台（支持 `50` / `30` / `off` / `30pda` / `30pdb` 与诊断抓包） |
| [module_src/customize.sh](module_src/customize.sh) / [action.sh](module_src/action.sh) / [service.sh](module_src/service.sh) / [module.prop](module_src/module.prop) | 标准 KernelSU 安装与开机恢复入口 |
| [module_src/payload/SHA256SUMS](module_src/payload/SHA256SUMS) | 本轮 `v1.8` 三套载荷构建产物的 SHA-256 对账清单（仅哈希，无二进制） |

## 3. 本地构建方法

从对应机型的同版固件（或模块内 `dumpstock` 导出）准备原厂 IMX989 文件，放到 `stock/` 子目录（或通过环境变量指定绝对路径）：

```text
stock/
  nuwa_hyperos/
    com.qti.sensormodule.nuwa_semco_imx989_wide.bin
    com.qti.sensor.nuwa_semco_imx989_wide.so
  ishtar_hyperos/
    com.qti.sensormodule.ishtar_semco_imx989_wide.bin
    com.qti.sensor.ishtar_semco_imx989_wide.so
  ishtar_miui14/
    com.qti.sensormodule.ishtar_semco_imx989_wide.bin
    com.qti.sensor.ishtar_semco_imx989_wide.so
```

然后执行：

```bash
python3 scripts/build_mi13_dcg16_ksu.py
```

输出 ZIP 位于 `out/mi13_imx989_dcg16_50fps_v1.8.zip`（可通过 `MI13_STOCK_ROOT` / `MI13_DCG_OUT` 以及各单文件环境变量 `NUWA_HYPEROS_BIN` 等自定义路径）。

## 4. 关联文档

- [Xiaomi 13 Pro 模式分析报告](../offline-mode-atlases/Xiaomi-13-Pro/nuwa_传感器模式与增益分析报告.md)
- [Xiaomi 13 Ultra 模式分析报告](../offline-mode-atlases/Xiaomi-13-Ultra/ishtar_传感器模式与增益分析报告.md)
- [Sony IMX989 移植手册](../02_X90_Pro_项目文档与参考资料/IMX989_DCG_ISZ_移植手册.md)
