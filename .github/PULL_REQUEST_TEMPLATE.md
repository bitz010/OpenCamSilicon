## 贡献类型（Contribution Type）

- [ ] 新增机型条目（`devices/<Brand>/<Model>/`）
- [ ] 更新已有设备实测成果 / 解锁方案
- [ ] 新增或补充 SoC 平台共性文档（`hardware-database/<SoC_Vendor>/<SoC>/`）
- [ ] 改进通用逆向教程、工具链或 Codex Skills（`01_*` / `07_Codex_Skills/`）

---

## 设备与环境信息（Device & Test Metadata）

- **设备品牌与型号（Brand / Model）**：
- **SoC 平台（SoC Vendor / SoC）**：
- **固件与 Android 版本（Firmware / OS Build）**：
- **测试环境（Root / 压测工具 / 温度或供电条件）**：
- **验证状态（Verification Status）**：`unverified_draft` / `offline_candidate` / `live_verified`

---

## 变更摘要（Summary）

- **解锁/实测核心成果**：（如分辨率、实际帧率、RAW 位深、DCG/ISZ、模拟增益/长曝光等）
- **关键逆向思维链要点（必填，同步记录于 `thought-chain.md`）**：
  - 现象与原厂卡点：
  - 排除的错误路径 / 踩坑：
  - 撞到的真实硬件墙：

---

## 合并前自检清单（Mandatory Checklist）

- [ ] 已包含 `device.json`、`capabilities.json`、`unlock-recipe.md` 与 **必填的 `thought-chain.md`（逆向思维链日志）**
- [ ] 所有数据均已如实标注 `verificationStatus`（未经实机验证的内容未标记为 `live_verified`）
- [ ] 未包含任何原厂私有二进制（`.so` / `.bin` / `.ko` / `.zip` / `.apk`）或大体积原始样片（`.mcraw` / `.raw` / `.dng`）
- [ ] 已脱敏设备序列号、个人账号与本机绝对路径
- [ ] 已在本地通过自动校验：
  - `python scripts/validate_hardware_db.py`
  - `python 07_Codex_Skills/tests/test_skill_tools.py`
