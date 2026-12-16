# CMM-AL00 · Stage 2D / offline_only

## 1. Completed / 已完成（纯离线固件级）

- [x] 比对 Stage 1 清单与 Stage 2A 源表，核查 AL00 六份板图、两份平台清单、14 个驱动；AL10 / AL10P 只用于版本辨识。
- [x] HTML 和报告分开发布常规 12 表与产线 8 表，保留 init、PQ、NO_USE、MODE_MAX 和 ToF；不折叠同名或同分辨率行。
- [x] 对齐原厂静态写序列、CFA 路由、描述表和 Unicorn 探针。按地址宽度与数据宽度核对标量缓冲；块写另列。
- [x] 把 HarmonyOS 身份门槛、ANCO 发布过滤、TCG 旁路注释、ISO 校准依赖和光圈插值分开记录。双语逐格、弹窗、长图像素验收结果见 [verification.json](verification.json)。

- [x] Stage 2C：核对原生 Taihe / NAPI、两个 HAP 的身份、ANCO 117 键与 71 组 282 对值、8 项选模条件及 263 例 ARM64 回放。检查 5 份 EROFS 镜像；在报告第 6–15 节收录完整证据。
- [x] Stage 2D：双语长图按源字段与完整写序归并角色；TP 对照 31 档写序及镜像/翻转不同，另增 M07B。CXW / EX1 依行周期列 4 组，MUF 列 3 组。网页保留 558 行、14 列、全部探针与有序写入。

## 2. Not Started / Uncompleted / 未开始与待实机验证

- [ ] 取得 AL00 实物并确认实际模组、单机 OTP、工作状态 P 与光圈回读；各档关联请求、驱动输出、总线与原始帧。未建立 1× 的 ISO 标尺。
- [ ] 对照普通应用、系统相机与 ANCO 返回的 ID、输出 profile、帧率及 RAW 元数据；区分配置存在、可枚举、可交付。
- [ ] 验证物理 LOFIC 开关、板上 ACK、帧间行为及像素纯净度。未开展刷写或实机解锁，不进入实机硬件库。
