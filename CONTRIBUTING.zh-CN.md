> **Language**: [English](CONTRIBUTING.md) | **简体中文**

# Contributing to OpenCamSilicon（社区硬件库与逆向思维链贡献指南）

欢迎通过 **GitHub Fork + Pull Request (PR)** 向 `OpenCamSilicon` 上游仓库贡献新机型的相机硬件数据、实测极限、解锁方案与**逆向思维链日志**！

每合并一台新机型，全社区开发者与 AI Agent（`android-cam-unlock-kb`）都会自动获得一份可复用的跨机型逆向经验。

---

## 一、你可以提交的三类核心内容（+ 强制思维链日志与进度清单）

所有新机型统一放在 `devices/<Brand>/<Model>/`，同平台共性结论沉淀到 `hardware-database/<SoC_Vendor>/<SoC>/`：

```text
OpenCamSilicon/
├── hardware-database/
│   ├── Qualcomm/
│   │   ├── SM8550/README.md
│   │   └── SM8850/README.md
│   └── MediaTek/
│       └── MT6985/README.md
├── devices/
│   ├── vivo/
│   │   └── X90-Pro/
│   │       ├── device.json          # 1. 设备资料（传感器/Camera ID/HAL/固件版本）
│   │       ├── capabilities.json    # 2. 实测成果（帧率/分辨率/位深/行频/硬件墙/验证状态）
│   │       ├── unlock-recipe.md     # 3. 解锁与超频方案（寄存器/补丁思路/可逆模块要点）
│   │       ├── thought-chain.md     # 4. 必填：逆向思维链与排障坑点日志
│   │       └── progress.md          # 5. 必填：项目进度日志（已完成项 + 未完成/未开始项）
│   └── OnePlus/
│       └── Pad-3-Pro/
│           └── ...
├── scripts/
│   └── validate_hardware_db.py      # 本地与 GitHub Actions 共用的自动校验器
└── .github/
    ├── PULL_REQUEST_TEMPLATE.md
    └── workflows/validate-hardware-db.yml
```

---

## 二、铁律红线（CI 会自动拦截）

1. **严禁上传原厂私有二进制与超大录屏**：
   - 禁止提交 `.so`、`.bin`、`.ko`、`.zip`、`.apk`、`.mcraw`、`.raw`、`.dng` 等文件。
   - 只提交纯文本 JSON、Markdown 文档、脱敏寄存器差异、开源构建/补丁脚本。
2. **必须附带逆向思维链日志（`thought-chain.md`）**：
   - **只丢结果不写推导过程（Thought Chain）的 PR 不会合并**。
   - 必须写清楚：**现象 → 假设与物理/HAL 锚点 → 排除的错误路径 → 撞到的真实硬件墙 → 最小复现验证闭环**，让后续人和 AI 都能看懂“为什么这样改”以及“踩过哪些坑”。
3. **必须附带诚实进度日志（`progress.md`：已完成项 + 未完成/未开始项）**：
   - **不写清楚“已完成什么、还有哪些未完成/未开始”的 PR 不会合并**。
   - 相机逆向涉及 RAW 流、视频流、DCG、LOFIC 融合、全像素/ISZ、高帧率、超频与多摄等众多分支，每个机型都必须通过 `progress.md` 诚实列明**已完成（Completed）**与**未完成 / 未开始（Not Started / Remaining）**清单，防止后续用户误解功能范围，也方便社区和 AI 精准接力。
4. **验证状态诚实分级，严禁未经实测标为 `live_verified`**：
   - `unverified_draft`：仅基于公开资料或初步猜想，未做二进制逆向或实机验证。
   - `offline_candidate`：已完成目标机原厂二进制解码/反汇编与理论计算，尚未真机压测。
   - `live_verified`：必须提供完整 `firmwareVersion`、`testEnvironment`、`verificationEvidence` 与实机硬件墙记录（`overclockWalls`），且实测帧率不得低于 `max(retailSpecFps, stockFps)`，不得把 Android `RAW16` 容器直接写成原生 14/16-bit DCG。
5. **隐私与脱敏**：
   - 提交前必须清除个人设备序列号（ADB serial）、IMEI、本机绝对路径（如 `C:\Users\<name>`）。

---

## 三、贡献步骤（人工或 AI Agent 通用）

1. **Fork 本仓库**到你自己的 GitHub 账号并克隆到本地。
2. 按 [HARDWARE_DATABASE_SCHEMA.zh-CN.md](HARDWARE_DATABASE_SCHEMA.zh-CN.md) 在 `devices/<Brand>/<Model>/` 创建/更新 5 个标准文件：
   - `device.json`
   - `capabilities.json`
   - `unlock-recipe.md`
   - `thought-chain.md`
   - `progress.md`（**必填：已完成 + 未完成/未开始进度清单**）（若使用 `android-cam-unlock-kb` Skill，Stage 6 会直接帮你从 `THOUGHT_CHAIN_AND_PITFALLS.md` 和 checkpoint JSON 生成这 5 个文件！）
3. 若该 SoC 平台尚无条目，同步在 `hardware-database/<SoC_Vendor>/<SoC>/README.md` 补充平台级共性特征（如 CamX 版本、HAL 架构、`maxRAWSizes` 行为、已知内核/CSI 边界）。
4. **提交前在本地运行自动校验脚本**（与 GitHub Actions CI 完全一致）：
   ```bash
   python scripts/validate_hardware_db.py
   python 07_Codex_Skills/tests/test_skill_tools.py
   ```
5. 确认两个命令均退出码 `0` 后，推送分支并在 GitHub 发起 **Pull Request**，按 PR 模板勾选清单，等待 CI 变绿与上游审核合并。
