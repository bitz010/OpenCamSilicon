# Xiaomi 13 (fuxi) 离线分析进度 / Progress

## 已完成 / Completed

- [x] 6 颗模组 Chromatix v3 确定性解码与 CRC32 校验（45 档全模式）
- [x] 跨模式寄存器 diff（0x3170/0x0202/0x0224/0x0340/0x0342/0x0702）与 4 重交叉核验
- [x] 双供 SUPPLIER_PARITY 核验（wide/tele 均 100% 一致）
- [x] 严格防幻觉 sanity 门禁与双语 14 列网页渲染

## 未完成 / Not Started & Uncompleted

- [ ] 实机 Camera2 RAW10 采集与 I2C 寄存器回读验证
- [ ] 索尼 IMX800 / 三星 S5K3K1 官方 spec 离线未核验（vendor spec unverified offline）
