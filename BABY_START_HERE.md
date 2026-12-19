# OpenCamSilicon 宝宝级总入口（BABY START HERE）

> **专为本地 35B / 中小模型 & 人类开发者设计的 1 页导航卡**
> **铁律**：不要在仓库根目录执行 `Get-ChildItem -Recurse` 或通读几十万字文档！根据你当前要干的活，直接跳进下面唯一对应的入口卡片即可。

---

## 一、你要干什么？（按场景 1 秒路由）

| 你的任务场景 | 第一步直接打开的文件（只读这 1 份入口！） | 适用模型 / 硬件 |
|---|---|---|
| **场景 1A · 本地 35B 小模型纯离线分析 OTA 固件（低上下文 / 0 Token 硬门禁）** | [07_Codex_Skills/android-cam-offline-atlas/SKILL.md](07_Codex_Skills/android-cam-offline-atlas/SKILL.md) | 本地 Qwen4-35B-A3B（64K~256K）单会话全自动闭环（极简 47 行路由 + 自动 `RAW12/14` / `GAIN_AUDIT` / `DCG LCG-HCG` 侦探） |
| **场景 1B · 1M 商业大模型深度硅片取证（ARM64 `.so` 反汇编 + 全库跨代核对 + 99 分自审）** | [07_Codex_Skills/android-cam-offline-atlas-pro/SKILL.md](07_Codex_Skills/android-cam-offline-atlas-pro/SKILL.md) | DeepSeek V4.1F / Claude / Gemini Pro / GPT 等 1M 商业模型（内置 `ocs_so_audit.py` 自动反汇编 `.so` 曝光/增益/DCG 比率） |
| **场景 2 · 拿一台已 Root 真机，让本地模型全自动解锁全镜头全分辨率 / 高帧率 / DCG / LOFIC** | [07_Codex_Skills/android-cam-unlock-kb/SKILL.md](07_Codex_Skills/android-cam-unlock-kb/SKILL.md) | 本地 35B / 云端模型 + ADB + KernelSU / Magisk |
| **场景 3 · 秒查某颗传感器的寄存器 / 判断双流或 14-bit 是不是真 DCG / 避开跨代大坑** | [hardware-database/BABY_QUICK_INDEX.md](hardware-database/BABY_QUICK_INDEX.md) | 1 页涵盖索尼 / 豪威 / 三星 / 思特威 + 8 大陷阱 + 高通/联发科 SoC 速查 |
| **场景 4 · 直接看已做好的 16 台机型全镜头 14 列交互模式表与超清长图** | [offline-mode-atlases/README.md](offline-mode-atlases/README.md) | 华为 Mate 90 PM / vivo X200 Ultra / 一加 13 / **iQOO Neo9 Pro（天玑 9300）** / 小米 12S Ultra ~ 18 全系双语 `v2_unified` |
| **场景 5 · 查看已实机解锁通过的标杆机型配方与源码** | [devices/](devices/) · [01_通用移植教程/案例索引.md](01_通用移植教程/案例索引.md) | vivo X90 Pro / Pad 3 Pro / Xiaomi 17 Ultra / Redmi K70 Pro 等 |

---

## 二、真机测试本地模型“全镜头全能力解锁”极速发令词模板

以后你插上一台已 Root（KernelSU / Magisk）并开启 ADB 调试的新手机，把下面这段话直接发给本地 Qwen4（Codex CLI，单会话运行）：

```text
请为这台已连接 ADB 的手机执行全镜头、全分辨率、高帧率与硬件 HDR/DCG/LOFIC 能力解锁（可逆 KernelSU 模块）：
1. 先只读入口路由卡：07_Codex_Skills/android-cam-unlock-kb/SKILL.md
2. 再只读一页速查表：hardware-database/BABY_QUICK_INDEX.md
3. 工作目录放在仓库外的大空间磁盘（如 G:\live_unlock_<机型代号>\），禁止在仓库根目录跑全盘递归搜索！
4. 严格按 Card A → Card B → Card C 顺序推进，每过一关必须跑 audit_gate.py 拿到 VERDICT=PASS 才能进入下一关。
5. 高通平台优先实测可逆 persist.vendor.camera.maxRAWSizes=55；严禁直接刷 /vendor；严禁对共享 symbolID 就地修改；遇到未知结构或黑屏崩溃严格执行 Card D 一键回滚 + 3 轮熔断并输出 HANDOFF.md。
```

---

## 三、本地工作区防干扰提示（给开发者）

- 本仓库根目录下**永远不要提交**原厂 `.bin` / `.so` / `.ko` / `.img` / `.zip` / `.raw` / `.mcraw` 或零散临时探测脚本（如 `_api.py`、`_clean*.py`、`probe*.py`）。
- 建议把个人解包固件和临时跑测脚本统一放到仓库目录之外（例如 `G:\Xiaomi_13_fuxi\`、`G:\live_unlock_<device>\`），这样本地模型在仓库内检索时 100% 干净、永不卡死、永不被旧草稿带偏。
- 每次提交前跑这两条命令，全绿即可放心推送：
  ```bash
  python scripts/validate_hardware_db.py
  python 07_Codex_Skills/tests/test_skill_tools.py
  ```
