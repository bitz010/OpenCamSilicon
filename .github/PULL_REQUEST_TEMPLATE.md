## Contribution Type / 贡献类型

- [ ] New device entry / 新增机型条目 (`devices/<Brand>/<Model>/`)
- [ ] Update verified results or unlock recipe / 更新实测成果或解锁方案
- [ ] Add or expand SoC platform doc / 新增或补充 SoC 平台文档 (`hardware-database/<SoC_Vendor>/<SoC>/`)
- [ ] Improve generic guides, tooling, or Codex Skills / 改进通用教程、工具链或 Skills (`docs/`, `01_*`, `07_Codex_Skills/`)

---

## Device & Environment Metadata / 设备与测试环境

- **Brand & Model / 品牌与型号**:
- **SoC Vendor & SoC / 芯片平台**:
- **Firmware & OS Build / 固件与系统版本**:
- **Test Environment / 测试环境** *(Root method, probe tool, thermal/power notes)*:
- **Verification Status / 验证状态**: `unverified_draft` / `offline_candidate` / `live_verified`

---

## Summary & Thought-Chain Highlights / 变更摘要与思维链要点

- **Key Unlocked Capabilities / 核心成果** *(FPS, resolution, native bit-depth, DCG/ISZ, gain/exposure)*:
- **Reverse-Engineering Thought Chain Summary / 逆向思维链摘要** *(also recorded in `thought-chain.md`)*:
  - Phenomenon & stock bottleneck / 现象与原厂卡点:
  - Ruled-out paths & pitfalls / 排除的路径与踩坑:
  - Hardware wall reached / 撞到的真实硬件墙:

---

## Progress Log Summary (Completed vs Not Started) / 进度日志摘要（已完成 vs 未完成）

- **Completed / 已完成** *(also recorded in `progress.md`)*:
- **Not Started / Uncompleted / 未完成与未开始** *(also recorded in `progress.md`)*:

---

## Pre-Merge Checklist / 合并前必检清单

- [ ] Includes all 5 mandatory files: `device.json`, `capabilities.json`, `unlock-recipe.md`, **`thought-chain.md`**, and **`progress.md`** (listing both Completed & Not Started / Uncompleted items)
- [ ] `verificationStatus` is honestly labeled (unverified entries are NOT marked `live_verified`)
- [ ] Zero proprietary OEM binaries (`.so`/`.bin`/`.ko`/`.zip`/`.apk`) or raw captures (`.mcraw`/`.raw`/`.dng`)
- [ ] Device serials, personal accounts, and local workstation paths have been scrubbed
- [ ] Local CI validation passes cleanly:
  - `python scripts/validate_hardware_db.py`
  - `python 07_Codex_Skills/tests/test_skill_tools.py`
