# Sony IMX989 参考模式与功能

本册的编号属于 Motorola / MediaTek 的 IMX989 V4L2 子驱动。按其 `mode_struct[]` 的实际顺序，可编入 **33 个常规场景**，另有 **1 个条件 DVT 场景**。查一个模式时，从下表同一行依次看场景、CSI 帧描述、全量寄存器表；热切换另有目标短表。X90 Pro（PD2242）原厂只有 21 个场景，两边同号经常指向不同的读出方式。X90 的原厂项、项目实录及小米 13 Ultra 的 CAMX 旁证列在后文。 [参考数组](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L979) · [编译条件](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L23) · [X90 原厂场景](../../analysis-20261117/pd2242-imx989-driver-contract.json)

**读数口径。** fps 为 `max_framerate / 10` 的驱动声明；寄存器地址、字节值与 CSI DT 用十六进制，VC、像素、帧率及行数用十进制。`raw_cnt` 是输出主图路数，`exp_cnt` 是驱动的曝光或增益分量数。PDAF 单列，注释中的流不计入。行号按本地存档，四份 MTK 源文件的版本与 SHA-256 可复核。 [来源清单](../../analysis-20261117/reference/mtk/source-provenance.json) · [格式及饱和度继承](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2777)

## 1　逐场景目录

“主图”列写 VC、DT 和驱动格式。**HW** 表示继承 `SENSOR_OUTPUT_FORMAT_RAW_4CELL_HW_BAYER_R`，**4C** 表示显式 `RAW_4CELL_R`；**R8/R12/R14** 表示该位深的 `RAW*_R`。两种 4CELL 声明均可能走 DT 2B，CFA 与重排位置仍需通过实帧确认。“PD”列写 VC、DT 及单路统计尺寸。源列中“场、流、表、切”依次跳到模式项、启用的帧描述、冷启动表、同组无缝目标表。 [全局格式](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2801) · [两套 PD 几何](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L59) · [帧描述复制](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L3703)

| 索引 | 场景 | 用途 | 像素 @ fps | 主图 VC、DT、格式 · raw/exp | PD VC、DT、单路尺寸 | 组与源码 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | preview | 4∶3 合并预览，共同比较基线 | 4096×3072 @ 30 | VC0 2B HW · 1/1 | VC0 30 4096×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L980)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L166)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L341)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L10678) |
| 1 | capture | 4∶3 合并静态拍摄，与 preview 的全量写序相同 | 4096×3072 @ 30 | VC0 2B HW · 1/1 | VC0 30 4096×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1029)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L187)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L641)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L10782) |
| 2 | normal_video | 16∶9 合并视频，G2 基线 | 4096×2304 @ 30 | VC0 2B HW · 1/1 | VC0 30 4096×576 | G2 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1078)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L208)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L941)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L12031) |
| 3 | hs_video | 16∶9 高速、无 PD | 4096×2304 @ 120 | VC0 2B HW · 1/1 | — | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1127)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L229)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L1241) |
| 4 | slim_video | 1080p 慢动作，V2H2 | 1920×1080 @ 240 | VC0 2B HW · 1/1 | — | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1176)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L240)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L1541) |
| 5 | custom1 | 720p 超高速，V2H2 | 1280×720 @ 960 | VC0 2B HW · 1/1 | — | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1225)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L251)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L1841) |
| 6 | custom2 | 1080p 超高速，V2H2 | 1920×1080 @ 480 | VC0 2B HW · 1/1 | — | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1274)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L262)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L2144) |
| 7 | custom3 | 720p 慢动作，V2H2 | 1280×720 @ 480 | VC0 2B HW · 1/1 | — | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1323)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L273)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L2447) |
| 8 | custom4 | 16∶9 DCG 4× 片上合成 | 4096×2304 @ 30 | VC0 2C R12 · 1/2 | VC0 31 4096×576 | G2 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1372)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L284)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L2747)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L12120) |
| 9 | custom5 | 16∶9 DCG 16× 片上合成 | 4096×2304 @ 30 | VC0 2D R14 · 1/2 | VC0 32 4096×576 | G2 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1435)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L306)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L3047)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L12209) |
| 10 | custom6 | 16∶9 双曝光手动 LBMF | 4096×2304 @ 30 | VC0/1 2B HW · 2/2 | VC0 30 4096×576 | G2 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1498)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L328)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L3347)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L12298) |
| 11 | custom7 | 16∶9 双曝光 DOL | 4096×2304 @ 30 | VC0/1 2B HW · 2/2 | VC0/1 30 4096×576 | G2 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1552)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L368)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L3647)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L12387) |
| 12 | custom8 | 16∶9 合并 60 fps，有 PD | 4096×2304 @ 60 | VC0 2B HW · 1/1 | VC0 30 4096×576 | G2 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1604)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L408)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L3947)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L12476) |
| 13 | custom9 | 16∶9 中心原像素，4CELL | 4096×2304 @ 60 | VC0 2B 4C · 1/1 | VC0 30 2048×576 | G2 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1653)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L429)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L4247)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L12565) |
| 14 | custom10 | 4∶3 中心原像素，HW Bayer | 4096×3072 @ 30 | VC0 2B HW · 1/1 | VC0 30 2048×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1704)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L450)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L4547)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L10886) |
| 15 | custom11 | 4∶3 中心原像素，4CELL | 4096×3072 @ 30 | VC0 2B 4C · 1/1 | VC0 30 2048×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1754)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L471)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L4847)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L10990) |
| 16 | custom12 | 全幅 50 MP，HW Bayer | 8192×6144 @ 24 | VC0 2B HW · 1/1 | VC0 30 4096×1536 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1805)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L492)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L5147)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L11094) |
| 17 | custom13 | 全幅 50 MP，4CELL | 8192×6144 @ 24 | VC0 2B 4C · 1/1 | VC0 30 4096×1536 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1855)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L513)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L5447)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L11198) |
| 18 | custom14 | 4∶3 双曝光 DOL | 4096×3072 @ 30 | VC0/1 2B HW · 2/2 | VC0/1 30 4096×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1906)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L534)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L5747)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L11302) |
| 19 | custom15 | 4∶3 三曝光 DOL | 4096×3072 @ 30 | VC0/1/2 2B HW · 3/3 | VC0/1 30 4096×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1958)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L574)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L6047)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L11406) |
| 20 | custom16 | 4∶3 DCG 4× 片上合成 | 4096×3072 @ 30 | VC0 2C R12 · 1/2 | VC0 31 4096×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2012)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L634)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L6347)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L11510) |
| 21 | custom17 | 4∶3 DCG 16× 片上合成 | 4096×3072 @ 30 | VC0 2D R14 · 1/2 | VC0 32 4096×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2075)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L656)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L6647)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L11614) |
| 22 | custom18 | 4∶3 双曝光手动 LBMF | 4096×3072 @ 30 | VC0/1 2B HW · 2/2 | VC0 30 4096×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2138)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L678)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L6947)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L11718) |
| 23 | custom19 | 4∶3 合并 60 fps，有 PD | 4096×3072 @ 60 | VC0 2B HW · 1/1 | VC0 30 4096×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2192)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L718)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L7247)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L11822) |
| 24 | custom20 | 8K UHD，1∶1 裁剪 4CELL | 7680×4320 @ 30 | VC0 2B 4C · 1/1 | VC0 30 3840×1080 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2241)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L739)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L7547)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L11926) |
| 25 | custom21 | 4∶3 合并，独立时序 | 4096×3072 @ 30 | VC0 2B HW · 1/1 | VC0 30 4096×768 | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2292)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L760)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L7847) |
| 26 | custom22 | 16∶9 合并 30 fps，独立时序 | 4096×2304 @ 30 | VC0 2B HW · 1/1 | VC0 30 4096×576 | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2341)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L781)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L8147) |
| 27 | custom23 | 16∶9 合并 60 fps，独立时序 | 4096×2304 @ 60 | VC0 2B HW · 1/1 | VC0 30 4096×576 | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2390)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L802)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L8447) |
| 28 | custom24 | 16∶9 DCG 4× 双 RAW 分路 | 4096×2304 @ 30 | VC0/1 2B HW · 2/2 | VC0 30 4096×576 | G2 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2439)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L823)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L8747)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L12654) |
| 29 | custom25 | 4∶3 DCG 4× 双 RAW 分路 | 4096×3072 @ 30 | VC0/1 2B HW · 2/2 | VC0 30 4096×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2501)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L853)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L9047)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L12743) |
| 30 | custom26 | 1080p60 DCG 4× 双 RAW 分路 | 1920×1080 @ 60 | VC0/1 2B HW · 2/2 | VC0 30 1920×270 | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2563)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L883)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L9347) |
| 31 | custom27 | 16∶9 60 fps、有 PD，高速时钟 | 4096×2304 @ 60 | VC0 2B HW · 1/1 | VC0 30 4096×576 | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2624)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L913)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L9647) |
| 32 | custom28 | 4∶3 中心裁剪双曝光手动 LBMF | 4096×3072 @ 28.9 | VC0/1 2B HW · 2/2 | VC0 30 2048×768 | G1 [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2673)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L934)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L9947)/[切](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L12848) |
| 33 | custom29 | 条件 DVT，三 trio LRTE、720p RAW8 | 1280×720 @ 960 | VC0 2A R8 · 1/1 | — | — [场](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2730)/[流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L966)/[表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L10247) |

默认构建启用的 33 项含 43 条主图和 31 条 PDAF 描述，共 74 条。DVT 另增 1 条 RAW8 主图；总计 34 个场景有 75 条有效描述，其中 28 个场景有 PDAF。默认 20 个 `HDR_NONE`，其余 13 个为 3 个 DOL、3 个 LBMF、4 个 DCG 合成、3 个 DCG 分路。DVT 自身声明 `HDR_NONE`。头文件先 `#undef IMX989_CPHY_LRTE_DVT`，以留存源码直接构建时，帧描述、表与模式项的三个条件块均排除；单独在外部加 `-D` 仍会被此处取消定义。 [宏与 VC 注释](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L23) · [DVT 帧描述](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L965) · [DVT 模式项](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2729) · [DVT 全量表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L10246)

## 2　按用途选择基线与查寄存器

“基线”取同尺寸、同类读出或同用途的参考场景，便于复现差异。`改/+增/−缺` 分别为两表相同地址第 n 次写入的值不同、仅目标有、仅基线有；严格按完整表统计，包含重复写。`LL/FL` 为 `0342/43` 与 `0340/41` 拼出的寄存器行长／帧长，均用十进制。DOL/LBMF 的 C 端逻辑总帧长在下一表另列。右列选出最能识别用途的写项，完整差分见文末。 [寄存器字段及排列](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L341) · [留存逐笔索引](../05_实验数据与备份/analysis/imx989-register-audit.tsv)

| 目标 | 基线 | 改/+增/−缺 | 目标写数 | LL/FL | 关键寄存器（基线→目标） |
| --- | --- | --- | --- | --- | --- |
| preview | preview | 0/+0/−0 | 279 | 11168/12144 | 0112/13=0A/0A，0900/01/02=01/22/08，主积分 0202/03=2F40 |
| capture | preview | 0/+0/−0 | 279 | 11168/12144 | 包括重复写在内两表完全相同 |
| normal_video | preview | 10/+0/−0 | 279 | 11168/9624 | ROI y 起点 0000→0300，034E/F=0C00→0900 |
| hs_video | normal_video | 13/+0/−0 | 279 | 11168/3272 | 3104=01→00，084F=1F→29，0202/03=2568→0C98 |
| slim_video | hs_video | 44/+0/−0 | 279 | 7168/2528 | 0901=22→44，0408/09=0000→0010，034C/D=1000→0780 |
| custom1 | slim_video | 28/+2/−0 | 281 | 3584/864 | 0408/09=0010→0150；末尾新增 0100=01、00 |
| custom2 | slim_video | 13/+2/−0 | 281 | 3584/1776 | 0342/43=1C00→0E00，084F=1F→29；末尾新增 0100=01、00 |
| custom3 | custom1 | 8/+0/−2 | 279 | 7168/864 | 0342/43=0E00→1C00，084F=29→1F；无基线末尾 0100 开/关 |
| custom4 | normal_video | 22/+0/−0 | 279 | 42400/2528 | 0112/13=0A→0C（各字节），3170=00→01，321C=00→01 |
| custom5 | custom4 | 5/+0/−0 | 279 | 42400/2528 | 0112/13=0C→0E，3172=04→10，321C=01→02，3087=31→32 |
| custom6 | normal_video | 49/+0/−0 | 279 | 11168/4808 | 0E00/01/02=00/00/00→02/03/08，3241=00→01 |
| custom7 | normal_video | 18/+0/−0 | 279 | 11168/4808 | 3180=00→01，3104=01→03，0224/25=01F4→0208 |
| custom8 | normal_video | 4/+0/−0 | 279 | 11168/4808 | 仅 0340/41 和 0202/03 变，主积分 2568→1298 |
| custom9 | custom8 | 26/+0/−0 | 279 | 21536/2496 | 0900/01/02=01/22/08→00/11/0A，0408/09=0000→0800 |
| custom10 | preview | 26/+0/−0 | 279 | 21536/6296 | 0901=22→11，0408/09=0000→0800，3205/06=00/00→01/01 |
| custom11 | custom10 | 2/+0/−0 | 279 | 21536/6296 | 仅 3205/06=01/01→00/00 |
| custom12 | preview | 27/+0/−0 | 279 | 21536/7872 | 0901=22→11，034C/D=1000→2000，3205/06=00/00→01/01 |
| custom13 | custom12 | 2/+0/−0 | 279 | 21536/7872 | 仅 3205/06=01/01→00/00 |
| custom14 | preview | 18/+0/−0 | 279 | 11168/6072 | 3180=00→01，3104=01→03，0224/25=01F4→0298 |
| custom15 | custom14 | 19/+0/−0 | 279 | 11168/4048 | 3181=00→01，3104=03→07，3162/63=01F4→0180 |
| custom16 | preview | 22/+0/−0 | 279 | 42400/3200 | 0112/13=0A→0C，3170=00→01，321C=00→01 |
| custom17 | custom16 | 5/+0/−0 | 279 | 42400/3200 | 0112/13=0C→0E，3172=04→10，321C=01→02，3087=31→32 |
| custom18 | preview | 49/+0/−0 | 279 | 11168/6072 | 0E00/01/02=00/00/00→02/03/08，0E18/19=0000→17B8 |
| custom19 | preview | 4/+0/−0 | 279 | 11168/6072 | 仅 0340/41 和 0202/03 变，主积分 2F40→1788 |
| custom20 | custom11 | 17/+0/−0 | 279 | 21536/6712 | 034C/D=1000→1E00，034E/F=0C00→10E0，0408/09=0800→0100 |
| custom21 | preview | 16/+0/−0 | 279 | 22336/4888 | 0342/43=2BA0→5740，0307=3E→00，38B9=F0→30 |
| custom22 | normal_video | 17/+0/−0 | 279 | 22336/4888 | 0342/43=2BA0→5740，0306/07=00FC→0100 |
| custom23 | custom8 | 17/+0/−0 | 279 | 22336/2480 | 0342/43=2BA0→5740，0306/07=00FC→0104 |
| custom24 | custom4 | 5/+0/−0 | 279 | 42400/2528 | 0112/13=0C→0A，320B=01→00，321C=01→00，3087=31→30 |
| custom25 | custom16 | 5/+0/−0 | 279 | 42400/3200 | 0112/13=0C→0A，320B=01→00，321C=01→00，3087=31→30 |
| custom26 | custom25 | 17/+0/−0 | 279 | 42400/1600 | 034C/D=1000→0780，0408/09=0000→0440；主积分初值相同 |
| custom27 | hs_video | 5/+0/−0 | 279 | 11168/6552 | 0340/41=0CC8→1998，0202/03=0C98→1968，3104=00→01 |
| custom28 | custom11 | 65/+0/−0 | 279 | 21536/3264 | 0344/45=0000→0700，0408/09=0800→0100，0E00=00→02 |
| custom29 | custom1 | 49/+165/−39 | 407 | 3584/1272 | 0112/13=0A→08，新增 0860–0863=80/6E/00/28，0E00=00→03 |

<details>
<summary>逐模式时钟、裁剪和 AE 边界（迁移时对表）</summary>

PCLK 单位 MHz，MIPI 为驱动 `mipi_pixel_rate` 的像素/秒。ROI 为全阵列坐标 `(x0,y0) 宽×高`，之后是缩放尺寸和数字裁剪起点 `(x1,y1)`，输出尺寸见目录。几何寄存器 `0344–034B` 的末坐标含端点，`0408–040F` 为数字裁剪，`034C–034F` 为输出。逻辑 FL 用 C 端值；读出/余量为 `readout_length/read_margin`，最后两列对应帧长步进、粗积分步进、LE 最小行数和带符号 `fine_integ_line`。全表 `ae_binning_ratio=1000`、`delay_frame=3`；AE 报告的 binning ratio 不能代替 `0900–0902` 或 ROI。 [场景定义](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L979) · [AE 比例查询](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2519)

| 场景 | PCLK / MIPI | 物理 ROI | 缩放尺寸 · 数字裁剪起点 | 逻辑 FL | 读出/余量 | FL步/CIT步/LE最小 | fine |
| --- | --- | --- | --- | --- | --- | --- | --- |
| preview | 4070.4 / 2445531428 | (0,0) 8192×6144 | 4096×3072 · (0,0) | 12144 | 0/64 | 8/4/8 | -982 |
| capture | 4070.4 / 2445531428 | (0,0) 8192×6144 | 4096×3072 · (0,0) | 12144 | 0/64 | 8/4/8 | -982 |
| normal_video | 3225.6 / 2445531428 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 9624 | 0/64 | 8/4/8 | -982 |
| hs_video | 4390.4 / 3085714286 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 3272 | 0/64 | 8/4/8 | -982 |
| slim_video | 4352 / 2445531428 | (192,896) 7808×4352 | 1952×1088 · (16,4) | 2528 | 0/64 | 8/8/16 | -1486 |
| custom1 | 2982.4 / 3085714286 | (192,1632) 7808×2880 | 1952×720 · (336,0) | 864 | 0/64 | 8/8/16 | -2973 |
| custom2 | 3059.2 / 3085714286 | (192,896) 7808×4352 | 1952×1088 · (16,4) | 1776 | 0/64 | 8/8/16 | -2973 |
| custom3 | 2995.2 / 2445531428 | (192,1632) 7808×2880 | 1952×720 · (336,0) | 864 | 0/64 | 8/8/16 | -1486 |
| custom4 | 3225.6 / 2037942857 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 2528 | 0/64 | 8/2/12 | -436 |
| custom5 | 3225.6 / 1746808163 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 2528 | 0/64 | 8/2/12 | -436 |
| custom6 | 3225.6 / 2445531428 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 9616 | 2304/128 | 8/4/8 | -982 |
| custom7 | 3225.6 / 2445531428 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 9616 | 4848/64 | 16/16/16 | -982 |
| custom8 | 3225.6 / 2445531428 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 4808 | 0/64 | 8/4/8 | -982 |
| custom9 | 3225.6 / 2445531428 | (0,1920) 8192×2304 | 8192×2304 · (2048,0) | 2496 | 0/64 | 8/2/6 | -484 |
| custom10 | 4070.4 / 2445531428 | (0,1536) 8192×3072 | 8192×3072 · (2048,0) | 6296 | 0/64 | 8/2/6 | -484 |
| custom11 | 4070.4 / 2445531428 | (0,1536) 8192×3072 | 8192×3072 · (2048,0) | 6296 | 0/64 | 8/2/6 | -484 |
| custom12 | 4070.4 / 2445531428 | (0,0) 8192×6144 | 8192×6144 · (0,0) | 7872 | 0/64 | 8/2/6 | -484 |
| custom13 | 4070.4 / 2445531428 | (0,0) 8192×6144 | 8192×6144 · (0,0) | 7872 | 0/64 | 8/2/6 | -484 |
| custom14 | 4070.4 / 2445531428 | (0,0) 8192×6144 | 4096×3072 · (0,0) | 12144 | 6384/64 | 16/16/16 | -982 |
| custom15 | 4070.4 / 2445531428 | (0,0) 8192×6144 | 4096×3072 · (0,0) | 12144 | 9576/64 | 24/24/24 | -982 |
| custom16 | 4070.4 / 2037942857 | (0,0) 8192×6144 | 4096×3072 · (0,0) | 3200 | 0/64 | 8/2/12 | -436 |
| custom17 | 4070.4 / 1746808163 | (0,0) 8192×6144 | 4096×3072 · (0,0) | 3200 | 0/64 | 8/2/12 | -436 |
| custom18 | 4070.4 / 2445531428 | (0,0) 8192×6144 | 4096×3072 · (0,0) | 12144 | 3072/128 | 8/4/8 | -982 |
| custom19 | 4070.4 / 2445531428 | (0,0) 8192×6144 | 4096×3072 · (0,0) | 6072 | 0/64 | 8/4/8 | -982 |
| custom20 | 4339.2 / 2445531428 | (0,896) 8192×4352 | 8192×4352 · (256,16) | 6712 | 0/64 | 8/2/6 | -484 |
| custom21 | 3276.8 / 2445531428 | (0,0) 8192×6144 | 4096×3072 · (0,0) | 4888 | 0/64 | 8/4/8 | -491 |
| custom22 | 3276.8 / 2445531428 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 4888 | 0/64 | 8/4/8 | -491 |
| custom23 | 3328 / 2445531428 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 2480 | 0/64 | 8/4/8 | -491 |
| custom24 | 3225.6 / 2445531428 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 2528 | 0/64 | 8/4/8 | -436 |
| custom25 | 4070.4 / 2445531428 | (0,0) 8192×6144 | 4096×3072 · (0,0) | 3200 | 0/64 | 8/4/8 | -436 |
| custom26 | 4070.4 / 2445531428 | (0,1984) 8192×2176 | 4096×1088 · (1088,4) | 1600 | 0/64 | 4/4/8 | -436 |
| custom27 | 4390.4 / 3085714286 | (0,768) 8192×4608 | 4096×2304 · (0,0) | 6552 | 0/64 | 8/4/8 | -982 |
| custom28 | 4070.4 / 2445531428 | (1792,1536) 4608×3072 | 4608×3072 · (256,0) | 6528 | 3136/128 | 8/2/6 | -484 |
| custom29 | 4390.4 / 3850971428 | (192,1632) 7808×2880 | 1952×720 · (336,0) | 1272 | 0/64 | 8/4/8 | -2973 |

</details>

## 3　同尺寸下的 HDR 与接收契约

### DOL 交错曝光

`custom7`（16∶9）和 `custom14`（4∶3）各给 VC0/1 两张 RAW10 主图及 VC0/1 两张 PD。`custom15` 在 4∶3 下加 VC2 短曝光主图；其 VC2 的第三路 PD 在源码中被注释，注释说明 MRAW 硬件数量不足。双曝光描述名为 NE/ME，三曝光为 NE/ME/SE。头文件注释另建议双曝光 LE/SE 用 VC0/2，并提到 `3070/3080`；移植接收器时以所选场景真实的 `frame_desc` 为起点，再用实际包头核对曝光归属。 [2-DOL 流](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L368) · [3-DOL 流及注释](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L574) · [头文件注释](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L25)

从普通模式到 2-DOL，`3180/81` 由 `00/00` 到 `01/00`，`3104` 由 `01` 到 `03`。从 2-DOL 到 3-DOL，前者变为 `01/01`，后者为 `07`。`custom7/14/15` 的寄存器 FL 分别为 4808、6072、4048，逻辑帧期分别按 2、2、3 倍计。通用多快门代码在双曝光把输入 0/1 除以 2 后写到硬件槽 0/2，即 `0202/03` 与 `0224/25`；三曝光才使用中槽 `3162/63`。DOL 的帧长和粗积分步进分别为双曝 16 行、三曝 24 行。验收时逐槽改变积分，以同一采集周期的各路直方图、SOF 和图像亮度验证其对应关系。 [DOL 全表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L3647) · [三曝光约束](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1958) · [快门槽分配](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L1297) · [帧长换算](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L348)

### LBMF 手动曝光序列

`custom6/18/28` 都是 `HDR_RAW_LBMF`、双主图、手动 LUT、`SE_FIRST`。传输描述仍用 VC0/1 的 NE/ME，只有 VC0 有 PD。驱动按短曝光在 LUT A、长曝光在 B 的次序安排快门。C 中给出的第三套 LUT C 属于公共寄存器映射，这份模式表没有三曝光 LBMF 场景。`custom28` 还组合了中心原像素裁剪，数字裁剪前宽 4608，使用 fullsize 的 PD 几何。 [16∶9 LBMF](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1498) · [4∶3 LBMF](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2138) · [中心裁剪 LBMF](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2673) · [LUT 排序](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L1418)

| LUT 字段 | A 槽 | B 槽 | C 槽映射 |
|---|---|---|---|
| 粗积分 | 0E10/11 | 0E40/41 | 0E70/71 |
| 模拟增益 | 0E12/13 | 0E42/43 | 0E72/73 |
| 数字增益 | 0E14/15 | 0E44/45 | 0E74/75 |
| 槽帧长 | 0E18/19 | 0E48/49 | 0E78/79 |

三张表的 `0E00/01/02=02/03/08`、`3241=01`、`3180/81=00/00`。各槽初始帧长分别为 4808、6072、3264，对应逻辑总帧长 9616、12144、6528 行。手动更新还计入另一槽的积分、曝光余量、当前读出长度和总帧预算。验收应分别改 A、B 的快门与增益，记录两路帧号与曝光先后，并检查 A+B 帧期。在 `custom28` 上同时检查视场和 28.9 fps。 [LUT 地址](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2840) · [EAE 表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L3347) · [LUT 帧期计算](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L1440) · [LUT 增益](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L1749)

### DCG 固定倍率，分路或片上合成

| 参考模式 | 驱动声明，主图数/分量数 | 线格式¹ | 3170/71/72 · 321C · 320B | PD |
|---|---|---|---|---|
| custom4/16 | DCG_COMPOSE，1/2，4× | 0C/0C，VC0 DT 2C | 01/00/04 · 01 · 01 | VC0 DT 31，remap RAW12，有效 10 bit |
| custom5/17 | DCG_COMPOSE，1/2，16× | 0E/0E，VC0 DT 2D | 01/00/10 · 02 · 01 | VC0 DT 32，remap RAW14，有效 10 bit |
| custom24/25/26 | DCG_RAW，2/2，4× | 0A/0A，VC0、1 各 DT 2B | 01/00/04 · 00 · 00 | 仅 VC0 DT 30，remap RAW10 |

¹ 线格式列给出 `0112/0113` 与主图的 CSI 类型。三组都是 `IMGSENSOR_DCG_RATIO_MODE`。倍率基数 1000，表内 min=max，step=0。固定 4× 档的 LE 增益下限为 4×BASEGAIN、ME 上限为 16×BASEGAIN；固定 16× 档相应为 16×、4×。`custom5/17` 的头注仍含 RATIO4，C 的倍率表和 `3172=10` 一致指向 16× 配置。合成输出校准声明是黑／白 64／3900 和 64／15408，分路两张 RAW10 沿用 64／1023。 [倍率与饱和值](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L141) · [合成参数](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1435) · [分路参数](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2501) · [成对寄存器](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L6647)

分路让接收端拿到两张主图，后级合成需另验 ISP 或离线融合器。`frame_desc` 只标 NE/ME；哪路是 HCG/LCG，要用固定快门与光源测两路响应、饱和点和读噪。片上合成只交付一张宽位深主图。固定倍率的分路和合成在无缝 AE 处理中都可走单快门、单主增益，只有代码中的 direct-mode 分支显式提交多路模拟增益。`3170` 启用、`3087` 与 PD DT 的相关性以及寄存器表提交成功，均不足以单独判断融合质量。X90 的逐地址 DCG 调试沿用专题记录。 [回调选择](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L3055) · [双路描述](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L823) · [DCG/ISZ 专册](IMX989_DCG_ISZ_移植手册.md)

`custom26` 还有一项开流时序需要单验。相对于 `custom25`，帧长从 3200 降为 1600 行，但全量表的 `0202/03` 仍为 `0C50`（3152 行）。验收 1080p60 分路时，要同时记录首次和稳态的快门、帧长与 SOF 间隔，才能确认 AE 实际如何处理初值。 [custom25 全表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L9047) · [custom26 全表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L9347)

## 4　全像素、中心裁剪、8K 与慢动作

- **全幅的两种 CFA 输出。** `custom12/13` 均为 8192×6144，50,331,648 个像素，24 fps，`0900/01/02=00/11/0A`。全量表从前者到后者只有 `3205/3206=01/01→00/00` 两项变化，输出声明从 HW 变为 4C。相同差分也见于中心 4096×3072 的 `custom10/11`。`3206` 同时由 QSC 回调写入，现有材料能证实共变关系及 QSC 使能写法，未给出两个位的完整芯片定义。用平场、彩色斜边、CFA 周期、首个有效像素及 DNG 标签一起核对交付图像。 [全幅 HW](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1805) · [全幅 4C](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1855) · [中心成对表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L4547) · [QSC](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2935)
- **中心读出与 8K。** `custom9` 为 4096×2304 60 fps，`custom10/11` 为 4096×3072 30 fps；两种尺寸的中心裁剪起点分别是物理坐标 (2048,1920)、(2048,1536)。`custom28` 经 (1792,1536) 的 4608×3072 再裁 x=256，也得到 (2048,1536)。`custom20` 的全量表首注沿用“4096_3072”，实际 `034C–034F=1E00/10E0`、TG、帧描述均为 7680×4320 30 fps；在 (0,896) 的 8192×4352 上二级裁 (256,16)，有效原点 (256,912)。PD 对应 3840×1080。验收 8K 要保存连续满尺寸原始缓冲、stride 和视场，另验编码器录制能力。 [中心 RAW](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L4247) · [8K 表及注释](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L7547) · [8K 模式](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2241) · [8K 帧描述](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L739)
- **高帧率。** `hs_video` 的 4096×2304 为 120 fps 且无 PD；`custom27` 表头也写 120，但 `max_framerate=600`，FL=6552，其主图与 PD 均启用。`slim_video/custom2` 给 1080p240/480，`custom3/custom1` 给 720p480/960。V2H2 组用 `0900/01/02=01/44/08`。`custom1/2` 表尾各自包含 `0100=01→00` 的 workaround，通用 `streaming_control` 后续才正式开流。合并同地址末值会抹去这个脉冲。验收从传感器 SOF、独立画面内容和连续缓冲时间戳分别统计真实 fps、重复与丢帧。 [两次开流注释](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L2140) · [custom27 寄存器](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L9647) · [custom27 时序及 PD](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2624)
- **非无缝替代时序。** `custom21/22/23` 与 preview、normal_video、custom8 分别具有相同的输出几何及声明帧率，行长从 11168 增至 22336，同时改变 PLL、积分和读出伴随值，三个目标均未分配无缝组。`custom27` 也没有短表。源码支持这几套时序，电耗、噪声及热稳定性需要各自量测。 [三个替代时序](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2292) · [成组的 60 fps 基线](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L1604)
- **DVT 的 720p960。** `custom29` 为 RAW8、DT 2A、单图无 PD，LL/FL=3584/1272，PCLK 4390.4 MHz，MIPI 3850971428 像素/秒。普通 `custom1` 则为 RAW10、DT 2B、3584/864。DVT 全量表另含 `0860–0863=80/6E/00/28`、VSB `3901=2A` 及 `0E00/01/02=03/01/08`；其模式声明仍为一图一分量。DVT 未提供专用饱和值指针，公共继承可给它 10-bit 的 1023。采集时以 RAW8 解包和实测饱和码核对元数据。 [DVT 表](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L10247) · [EPD/VSB](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L10396) · [条件模式](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2730) · [默认饱和度继承](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2794)

## 5　上电、校准、测试与运行时控制

| 功能 | 参考实现与验收观测 |
|---|---|
| 探测、上电与总线 | ID 从 `0016/17` 读，写地址表 `34/FF`（34 为 8-bit 写地址，对应 7-bit 1A），16 位地址、8 位数据，支持 burst。`pw_seq` 的顺序为 MCLK=19 → RST低 → 驱动电流 4 mA → AVDD 2.9 V → AVDD2 1.8 V → AFVDD 3.1 V → AFVDD1 1.8 V → DOVDD 1.8 V → DVDD 1.1 V → OISVDD 3.1 V → RST高。参考 init 有 295 笔，`0136/37=13/33`，`0111=03`、`33F0/1=01/08`。目标板各电源、时钟和延时按自身模组核对，记录 ID、init、首次 SOF。 [探测与接口](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2783) · [板级序列](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2911) · [初始化](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L33) |
| 开流、停流与镜像 | `common_open` 探测后执行 init、温度使能、镜像和校准；场景 control 更新时序、提交全量表并再次设置镜像。`0100` 控制流，`0101` 控制镜像/翻转，默认 IMAGE_NORMAL。开流前 set_dummy；`0005` 是帧计数，`chk_s_off_sta=1/end=0`，切场景前轮询 FF。核对第一帧、停流计数、恢复后的 CFA 原点。 [open](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2856) · [场景 control](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L3183) · [流控制](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L1998) · [镜像](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L184) |
| EEPROM 与 QSC | 写地址 A0（7-bit 50），偏移 000B 的 4 字节头匹配 `010B00FF`。从 EEPROM `1A3A–2639` 预载 `0C00`=3072 字节，写传感器 `1000–1BFF`；有效缓存写完置 `3206=01`，匹配且支持但无有效缓存则写 00，探测失败直接返回。换档全量表也可重写 `3206`。分别留存本模组头、长度、校准数据摘要、开流后状态与平场残差。该 EEPROM 项只声明 QSC，通用 PDC/LRC/XTALK 及 `GET_4CELL_DATA` 分支另有支持标志。 [EEPROM 描述](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L45) · [QSC 实装](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2935) · [预载](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L248) · [4CELL 校准查询](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2433) |
| DPC 与 PDAF | `common_get_info` 将 `dpc_enabled` 发布为 SensorDpcEnabled。33/34 个源项显式 true，`custom26` 缺省为零；源码没有给出单一 DPC 控制位。PD 类型为 CAMSV_DUALPD，普通 PD 几何 4096×3072、bin 因子 2×4，fullsize 为 8192×6144、4×4，两套 pattern=1、modeIndex=3，i4PairNum 等静态字段为零。`custom9–13/20/28` 选 fullsize。应按目录核对 PD 的 DT、VC、remap、尺寸和裁剪，量测 PD 缓冲变化及近远焦响应。`SET_PDAF` 只存 ctx 模式，PD 寄存器读写另有通用入口。 [PD 几何](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L59) · [custom26](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2563) · [发布 DPC/PDC](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2953) · [PD 模式](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2513) |
| 模拟／数字增益 | `get_gain2reg=16384−16384×BASEGAIN/gain`。静态模拟范围 1–64×、默认 4×、步长 1、min_gain_iso=100；单路 set_gain 按场景 LE 边界钳位。`0204/05、3164/65、0216/17` 三组模拟；`020E/0F、3166/67、0218/19` 三组数字，数字范围 1–256×BASE_DGAIN、步长 4。LUT 路径见上节。gain 表在头文件以 include 引入，留存目录没有该数表内容。记录请求、总线稳态、平场斜率和饱和点。 [静态范围](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2801) · [换算](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2998) · [单路钳位](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L1629) · [数字增益](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L1830) · [gain 表依赖](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.h#L39) |
| 曝光、长曝与帧率 | 静态默认快门 `03D0`，最小 8、步进 4、margin 48、最大 `128×(FFFC−48)` 行，FL 上限 `FFF8`。普通积分 `0202/03`，自动扩帧 `0350`；超过可用帧长时 `3150` 左移扩展，短曝路径恢复 0。公共帧率 API 按场景 PCLK/LL/FL、步长和防频闪更新；30 fps 附近有 29.6 或 29.9 的不同防频闪分支。AE 生效帧字段 2、frame_time_delay_frame 为 3、start_exposure_offset=5500000。按模式检查实际积分、长曝进出及帧期，保留 AE 生效的帧号。 [静态曝光](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2809) · [长曝](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L1103) · [防频闪](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L1034) · [按场景限帧](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L742) |
| Group hold 与热切换 | `0104` 批量锁存。G1 的 15 个目标短表各 102 笔，G2 的 8 个目标短表各 87 笔，目录的“切”可直达。需要有效目标、非零同组和非空短表。缺少预扩帧时回调记录日志后继续，公共预扩帧对 LBMF 直接返回。切换中先 hold、`3010=02`，若任一端为 LBMF 还写 `3248=04`，提交目标表、按 HDR 类型重设 AE、解除 hold，保存 SOF。`vsync_notify` 在较新 SOF 清 `3010`，此回调内未见同样清 `3248`。验收 A→B→A 两向首帧曝光、VC 和残留状态；多个失败分支也返回 ERROR_NONE，需核实实际模式与帧。 [切换实现](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L3003) · [SOF 回调](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L3167) · [预扩帧](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2341) |
| C-PHY 与 LRTE | 参考为三 trio C-PHY，常规全表的 `0114=02`。常规全表 global timing 注释分 3567/4500 Msps/trio，参考帧率表的 `mipi_pixel_rate` 为另一量。所有 34 个场景的 `cphy_lrte_support=1`。私有命令据目标场景字段写 `0860–0863=80/6E/00/28`，对应注释的短包 110、长包 40 个 spacer；字段为零分支清四字节。DVT 表内另有同值。查实际调用、接收端配置、ECC/CRC 及持续帧数。 [PHY 声明](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2794) · [LRTE 回调](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L3092) · [高速时序](../../analysis-20261117/reference/mtk/imx989_Sensor_setting.h#L1528) |
| 温度 | `0138=01` 使能，`013A` 读值。原码 00–54 原数，55–7F 报 85°C，80–EC 报 −20°C，ED–FF 执行 `(char)temperature`（有符号 char 时为 −19…−1°C）。传感器回调读值为度，`ops.get_temp` 乘 1000。跨平台先核对 char 符号和接口单位，再比较冷机、热机记录。 [分段换算](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2967) · [温度使能](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2847) · [毫度接口](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L3722) |
| 测试图、颜色与校验 | 私有 `SET_TEST_PATTERN` 写 `0601`，注释列 1 纯色、2 彩条、5 黑，关闭写 0。颜色命令取每个 32-bit 通道高 10 位；R 写 0602/03、Gr 写 0604/05，源码把 B 的高低字节都写到 0606，Gb 的高低都写到 0608，未写 0607/0609。校验查询返回静态 `D086E5A5`。验收用四个不等且含非零高位的纯色值、彩条与黑图逐通道解包，留存原始请求与写序列。 [测试回调](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L3120) · [颜色逐笔](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L3136) · [静态 checksum](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2892) · [查询实现](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2282) |
| 公共 feature 与边界 | 4 个私有入口为测试图、测试色、无缝切换、CPHY_LRTE。`ops` 还接 common 的 ID、open/close、分辨率、control、frame_desc、温度、CSI 配置、SOF。通用分派含格式、时钟/period、crop、PD、gain 范围/表、积分步长、读出、HDR 类型/曝光数、DCG 倍率表/组、帧计数及寄存器查询，另含双／三曝、帧长/LUT、视频帧率、防频闪及流暂停/恢复。`SET_HDR` 存 ihdr_mode，`SET_IHDR_SHUTTER_GAIN/SET_AWB_GAIN` 在此公共实现为空分支。该子驱动没有登记 AOV 感知模式或专用 EBD 解析回调。判定可用以子驱动字段、挂接回调、所选模式及实帧为准。 [私有命令](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L38) · [ops](../../analysis-20261117/reference/mtk/imx989mipiraw_Sensor.c#L2895) · [公共分派](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L3293) · [HDR 状态](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L2293) · [空分支](../../analysis-20261117/reference/mtk/adaptor-subdrv-ctrl.c#L3562) |

## 6　迁到 X90 时已经有什么

下表“原厂”只指 PD2242 离线 `imgsensor.ko` 和对应解析；“实录”指项目既有采集文件。原厂 21 个场景共 47 条帧描述，其中 24 条主图全是 DT 2B，余 23 条为辅助流。原厂全量表 21 张、初始化 1 张、无缝短表 6 张。参考驱动与原厂的场景步长、HDR 枚举、增益约束和曝光控制字段需分别解释。 [原厂契约](../../analysis-20261117/pd2242-imx989-driver-contract.json) · [原厂帧描述与接收关系](../../analysis-20261117/imx989-onchip-compose-contract.md) · [原厂逐表审计](../05_实验数据与备份/analysis/imx989-register-audit.json)

| 功能 | X90 原厂或本项目已核实 | 仍待该机验证 |
|---|---|---|
| 预览、中心与全幅 | 原厂 0/1 为 4096×3072；12/custom8 已有 1∶1 中心 4096×3072。9/custom5 为 8192×6144、15 fps、有效格式枚举 40（HW_BAYER_R）、单主图；13/custom9 同尺寸 30 fps、枚举 32（4CELL_R），另有 PD。13 的几何还有留存 V4L2 查询。参考全幅 custom12/13 则均为 24 fps。 | Camera2 ID 0 留存服务流表只发布 4096×3072 标准 RAW16；要拿到两种原厂全幅格式，各自核对会话选模、P1/P2、交付尺寸与 CFA。 [原厂模式清单](../../analysis-20261117/all-lens-sensor-inventory.md#L41) · [查询转储](../05_实验数据与备份/analysis/live_sensor_static_info.txt#L1) · [服务与 50MP 路由](../05_实验数据与备份/analysis/camera2-50mp-aux-20261128.md) |
| 8K 与高帧率 | 原厂 17/custom13 有 7680×4320 30 fps，格式枚举 40；参考 24/custom20 为显式 4C。原厂 3/4 各是 1920×1080、120.1/240.2 fps，8/custom4 是 1280×720、480.9 fps，三者均列 PD。原厂 6/custom2 为 3840×2160 60 fps，7/custom3 为 4096×2304 60 fps。 | 本次证据只到这些原厂项，参考 4096×2304@120、1080p480、720p960 的接收带宽、热稳态和应用连续成片需分别举证。 [原厂时序与描述](../../analysis-20261117/pd2242-imx989-driver-contract.json) · [原厂几何寄存器](../../analysis-20261117/pd2242-imx989-mode-summary.csv) |
| 多曝光与分路 | 原厂 15/custom11、16/custom12、19/custom15 的 HDR 字段为 11，均给 VC0/1 双 RAW10 和两路 PD，分别为 4096×2304、3840×2160、4096×3072。19 可用作与参考 custom25 对照的双主图接收基线。 | 原厂这三档是双曝光 stagger。三曝光 DOL、手动 LBMF、真正 HCG/LCG 分路及后级合成，尚缺目标机逐路匹配的帧与曝光响应。 [原厂 HDR 路由](../../analysis-20261117/imx989-dualraw-transport.json) · [本机 BTF](../../analysis-20261117/pd2242-camera-btf-types.json) |
| 单路 DCG14 与 PD | 本项目 v2.4 复用原厂 preview/capture，全量表和描述已改。主摄 preview 历史留有 VC 主图 DT 2D、ISP RG14 和 4096×3072 成片。v2.4 的 ISO 50 样本 39 帧，首帧解包最大 15408，四通道码值步长均为 1。X90 PD 使用 DT 30，参考 custom17 用 DT 32。 | capture 尚缺单独的同类到帧实录。两个片内增益斜率、PD 对焦及低 ISO 增益响应仍需独立验收。参考 RAW12 单路、定比双 RAW10 未获本项目同等级到帧证据。 [v2.4 记录](README_项目进度.md#L209) · [解码结果](../05_实验数据与备份/analysis/v24-iso50-on.codes.json) · [PD 对照](../05_实验数据与备份/analysis/live_dcg14_pdaf_ab_20261128.txt) · [遗留问题](问题日志_ISSUES.md) |
| 校准与机内测试 | 追到原厂 `.rodata+0xD5E8` 的静态上下文与 `.data+0x8B0` 的 EEPROM 项。X90 同样声明 A0、QSC 偏移 1A3A、长度 0C00、目标地址 1000，PDC/LRC/XTALK 支持字段均为零。X90 的头 ID 和头偏移字段均为零，与参考的 010B00FF/000B 不同。`.data+0x2F60` 的三个私有 feature 回调分别落到测试图、无缝切换、vivo WB 增益存储。 | 本机已存在 QSC 配置与测试图入口；实际使用的 EEPROM 内容、是否应用成功及逐色纯色测试需独立记录。该私有表中未见参考的测试色数据与 LRTE 回调。 [原厂 ELF](../../analysis-20261117/firmware-snapshot/vendor_dlkm/lib/modules/imgsensor.ko) · [静态上下文定位](../../analysis-20261117/all-lens-sensor-inventory.json#L1155) · [BTF 解码方法](../../analysis-20261117/all-lens-sensor-inventory.py#L143) |
| 温度、长曝与无缝 | 同一原厂结构的 temperature_support、long_exposure_support、seamless_switch_support 均为 1；温度 0138/013A、长曝移位 3150、快速模式 3010、流控 0100、镜像 0101。温度、group hold、校准指针都有回调重定位；auto_extend 与 frame_count 的地址字段均为零。6 张原厂短表的目标为 preview、normal_video、custom1、custom9、custom11、custom12。 | 这些是目标驱动的配置和已注册入口。沿用参考 0350、0005 的通用行为，或声称参考两组共 23 个目标均可在本机无缝切换，都需要目标实现和实录支持。 [本机字段偏移](../../analysis-20261117/pd2242-camera-btf-types.json#L680) · [原厂无缝表数及名称](../05_实验数据与备份/analysis/imx989-register-audit.json#L3) · [原厂无缝入口](../../analysis-20261117/camera-seamless-output-followup/imx989pd2242_seamless_switch.asm#L304) |

## 7　13 Ultra 的旁证范围

同传感器的高通 CAMX 包可提供另一套独立**配置对照**。以下编号取压缩包 v3.0 内对应 QuickTile 的目标 mode，以及相应 `streamConfiguration/regSetting`；位宽、尺寸和差异按包内真实字节读取。无采集到的 13U 实帧可供本册验收。 [原始 ZIP](../../analysis-20261117/reference/13u/13U-FullRes+989DCG16+LN2+LN4-Switcher.zip) · [本地 V3.5.1 解码器](../../analysis-20261117/parse_camx_v35_diff.py)

| 包内切换项 | 可核实的配置变化 | 能得出的结论 |
|---|---|---|
| Fullres | QuickTile 将 mode 置 0，选择 enable 的 `camera.qcom.so`。包内基线 IMX989 的 mode 0 流节点 `0026` 给 8192×6144、DT 2B、10 bit，表 `0030` 的 `034C–034F` 和 `0112/13` 一致。 | 可确认脚本选档、HAL 文件切换及驱动表中的全幅尺寸。13U 应用实际 50MP RAW 与 X90 的标准流发布各需自己的输出记录。 |
| DCG | QuickTile 选择 mode 14。流节点 `1D15` 从 4096×3072 DT 2B/10 bit 变为同尺寸 DT 2D/14 bit。表 `1D23` 的 173 行中有 23 行变化，`0112/13=0E/0E`，`3170=01`、`321C=01`、`32F0/1=03/00`，`3172` 开关两版均 04。另一个表 `0693` 有 9 行变化。 | 13U 包内存在 RAW14 配置，其参数组合与参考 custom17 有差别。16× 实际模拟比和片内混合曲线没有测量。 [逐行差异](../../analysis-20261117/13u-dcg-ab-register-diff.tsv) · [对照记录](README_项目进度.md#L127) |
| LN2、LN4 | 两个 QuickTile 都选择 mode 1，各自用对应的 IMX989 blob。相对于各自 disable，流节点 `0227` 的 4096×3072 从 DT 2B/10 bit 到 DT 2C/12 bit。`0235` 表中，LN2 的 `0112/13`、`0342/43`、`31A4` 共 5 行改变，行长 `2BA0→4B40`、`31A4=01`；LN4 共 4 行改变，行长 `2BA0→8AA0`、`31A4=02`（低字节 A0 相同）。 | 能确认不同读出配置、位宽和行长。包名无法量化噪声、内部采样次数或帧率，X90 没有据此获得相同功能。 [包内 ln2、ln4 的 enable/disable 与 QuickTile](../../analysis-20261117/reference/13u/13U-FullRes+989DCG16+LN2+LN4-Switcher.zip) |

## 8　移植验收记录怎么填

每次记录都写明设备、固件/模块版本、物理 sensor、目标场景、冷启动或无缝进入方式、光源、快门及各路增益。依次保存协商到的尺寸/格式、运行中 VC/DT、按时间戳配对的主图与 PD 缓冲、实际 stride、丢帧数与解包统计。下面是验收方法，本次离线编册没有产生新的实机测量。

| 验收对象 | 对照与通过条件 |
|---|---|
| 普通合并、全幅、中心裁剪、8K | 用同一固定机位的带刻度或斜边目标，核对全视场、中心偏移和首有效像素。图像宽高、行跨度、可读样本数须与该请求一致；区分 8192×6144 全幅、7680×4320 裁切与 4096×3072 合并/中心两种画面。对 HW、4C 各保留 CFA 周期、色卡、黑白电平及处理路径。 [原厂 CFA 分流证据](../../analysis-20261117/all-lens-cfa-remosaic.md#L9) |
| 2/3-DOL 与 LBMF | 在固定光源下分别单改每个曝光槽。主图数及 PD 数须与目录一致，逐 VC 验证响应和 SOF 配对。DOL 核对 2/3 倍帧长与普通曝光槽；LBMF 核对短先、A/B LUT 的积分/帧长和总帧周期。只有实际融合输出才能验收后级 HDR 合成。 |
| DCG 分路与合成 | 分路先取得同周期的两张 RAW10，固定积分扫光强，分路拟合响应斜率、扣黑读噪与饱和曝光。合成同步检查输入配置、单路 DT 2C/2D、位平面分布、单调性、亮部过渡及黑／白点。以匹配暗帧与平场测增益比，高位深标签和一张亮帧只能验证部分链路。 |
| HFR、LRTE 与 DVT | 同几何逐档记录连续 SOF 间隔、独立帧数、重复帧、CSI 错包计数和温度。960 fps 的标称间隔约 1.042 ms。分开记录 sensor/CSI、ISP 缓冲及编码输出的帧率。DVT 另记宏状态、RAW8 的 DT 2A、spacer 与 8-bit 解包。 |
| QSC、DPC、PDAF、AE 与测试图 | 保留本模组校准摘要；均匀照明比较平场残差，暗／亮平场统计坏点。对焦在近、远目标间重复，并保存 PD 缓冲与马达/AF 结果。用暗场和彩条验证行对齐及通道，用四通道不同值检查纯色写序。阶梯曝光分开记录模拟、数字增益与自动防频闪；长曝退出后核对移位与帧期。 |
| 冷切、热切、恢复 | 各组分别做普通→HDR→普通及普通→裁剪/全幅→普通，区分按全量表重启和按短表无缝。用切换前后 SOF、输出维数、VC/DT、首帧曝光和稳定帧对齐情况判定。重开会话核对已回到基线的寄存器和图像，保留失败的起点、目标和方向。 |

## 附录　逐模式完整基线差分

<details>
<summary>展开 34 组有序全量表的数值差异</summary>

每行写“目标 ← 基线”，随后以十六进制记 `地址:旧>新`。`+` 是目标新增，`−` 是基线独有；重复地址带 `#序号`。各类内部沿对应原表顺序排列。此处仅列变化；重放时需要全量表中的同值项、前后位置以及重复写序。

- **preview ← preview**　无差异。
- **capture ← preview**　无差异。
- **normal_video ← preview**　`0340:2F>25` `0341:70>98` `0346:00>03` `034A:17>14` `040E:0C>09` `034E:0C>09` `0306:01>00` `0307:3E>FC` `0202:2F>25` `0203:40>68`
- **hs_video ← normal_video**　`0340:25>0C` `0341:98>C8` `0306:00>01` `0307:FC>57` `030D:04>08` `030E:02>07` `030F:E7>53` `0202:25>0C` `0203:68>98` `3104:01>00` `084F:1F>29` `0851:19>21` `0853:33>41`
- **slim_video ← hs_video**　`0342:2B>1C` `0343:A0>00` `0340:0C>09` `0341:C8>E0` `0345:00>C0` `0347:00>80` `0349:FF>3F` `034B:FF>7F` `0901:22>44` `31A8:04>00` `31D0:41>43` `31D1:41>43` `0409:00>10` `040B:00>04` `040C:10>07` `040D:00>80` `040E:09>04` `040F:00>38` `034C:10>07` `034D:00>80` `034E:09>04` `034F:00>38` `0307:57>54` `030D:08>04` `030E:07>02` `030F:53>E7` `3805:01>00` `3891:F8>4C` `3895:F4>36` `3897:A0>7A` `389B:A8>7A` `38A1:00>16` `38A3:00>16` `38B9:F0>3C` `38BC:27>0E` `38BD:27>0E` `38BE:27>0E` `38BF:27>0E` `38C1:00>16` `0202:0C>09` `0203:98>B0` `084F:29>1F` `0851:21>19` `0853:41>33`
- **custom1 ← slim_video**　`0342:1C>0E` `0340:09>03` `0341:E0>60` `0346:03>06` `0347:80>60` `034A:14>11` `034B:7F>9F` `0408:00>01` `0409:10>50` `040B:04>00` `040C:07>05` `040D:80>00` `040E:04>02` `040F:38>D0` `034C:07>05` `034D:80>00` `034E:04>02` `034F:38>D0` `0306:01>00` `0307:54>E9` `030D:04>08` `030E:02>07` `030F:E7>53` `0202:09>03` `0203:B0>30` `084F:1F>29` `0851:19>21` `0853:33>41` `+0100#1:01` `+0100#2:00`
- **custom2 ← slim_video**　`0342:1C>0E` `0340:09>06` `0341:E0>F0` `0306:01>00` `0307:54>EF` `030D:04>08` `030E:02>07` `030F:E7>53` `0202:09>06` `0203:B0>C0` `084F:1F>29` `0851:19>21` `0853:33>41` `+0100#1:01` `+0100#2:00`
- **custom3 ← custom1**　`0342:0E>1C` `0307:E9>EA` `030D:08>04` `030E:07>02` `030F:53>E7` `084F:29>1F` `0851:21>19` `0853:41>33` `−0100#1:01` `−0100#2:00`
- **custom4 ← normal_video**　`0112:0A>0C` `0113:0A>0C` `0342:2B>A5` `0340:25>09` `0341:98>E0` `321C:00>01` `3805:01>00` `3891:F8>3C` `3895:F4>38` `3897:A0>6C` `389B:A8>70` `38B8:00>01` `38B9:F0>18` `38C1:00>0A` `0202:25>09` `0203:68>B0` `0204:00>30` `3170:00>01` `B805:8C>AE` `B83D:96>B8` `B875:A0>C2` `3087:30>31`
- **custom5 ← custom4**　`0112:0C>0E` `0113:0C>0E` `321C:01>02` `3172:04>10` `3087:31>32`
- **custom6 ← normal_video**　`0340:25>12` `0341:98>C8` `0202:25>12` `0203:68>98` `0E00:00>02` `0E01:00>03` `0E02:00>08` `0E04:FF>CC` `0E07:01>00` `0E10:00>12` `0E11:00>98` `0E14:00>01` `0E18:00>12` `0E19:00>C8` `0E1B:00>2B` `0E1F:00>12` `0E23:00>30` `0E27:00>30` `0E29:00>30` `0E2A:00>12` `0E2B:00>98` `0E2E:00>01` `0E30:00>2B` `0E31:00>A0` `0E32:00>01` `0E33:00>04` `0E40:00>12` `0E41:00>98` `0E44:00>01` `0E48:00>12` `0E49:00>C8` `0E4A:00>01` `0E4B:00>2B` `0E4E:00>01` `0E4F:00>12` `0E52:00>01` `0E53:00>30` `0E56:00>01` `0E57:00>30` `0E58:00>01` `0E59:00>30` `0E5A:00>12` `0E5B:00>98` `0E5E:00>01` `0E60:00>2B` `0E61:00>A0` `0E62:00>01` `0E63:00>04` `3241:00>01`
- **custom7 ← normal_video**　`0340:25>12` `0341:98>C8` `381F:00>01` `3890:00>01` `3891:F8>0C` `3894:00>01` `3895:F4>1A` `3897:A0>88` `389B:A8>8C` `38B8:00>01` `38B9:F0>50` `0202:25>10` `0203:68>40` `0224:01>02` `0225:F4>08` `320B:01>00` `3104:01>03` `3180:00>01`
- **custom8 ← normal_video**　`0340:25>12` `0341:98>C8` `0202:25>12` `0203:68>98`
- **custom9 ← custom8**　`0342:2B>54` `0343:A0>20` `0340:12>09` `0341:C8>C0` `0346:03>07` `0347:00>80` `034A:14>10` `034B:FF>7F` `0900:01>00` `0901:22>11` `0902:08>0A` `0408:00>08` `3805:01>00` `3890:00>01` `3891:F8>AE` `3894:00>01` `3895:F4>D4` `3897:A0>00` `389B:A8>00` `38A1:00>06` `38A3:00>06` `38B8:00>02` `38B9:F0>1C` `38C1:00>06` `0202:12>09` `0203:98>90`
- **custom10 ← preview**　`0342:2B>54` `0343:A0>20` `0340:2F>18` `0341:70>98` `0346:00>06` `034A:17>11` `0900:01>00` `0901:22>11` `0902:08>0A` `0408:00>08` `3205:00>01` `3206:00>01` `3805:01>00` `3890:00>01` `3891:F8>AE` `3894:00>01` `3895:F4>D4` `3897:A0>00` `389B:A8>00` `38A1:00>06` `38A3:00>06` `38B8:00>02` `38B9:F0>1C` `38C1:00>06` `0202:2F>18` `0203:40>68`
- **custom11 ← custom10**　`3205:01>00` `3206:01>00`
- **custom12 ← preview**　`0342:2B>54` `0343:A0>20` `0340:2F>1E` `0341:70>C0` `0900:01>00` `0901:22>11` `0902:08>0A` `040C:10>20` `040E:0C>18` `034C:10>20` `034E:0C>18` `3205:00>01` `3206:00>01` `3805:01>00` `3890:00>01` `3891:F8>AE` `3894:00>01` `3895:F4>D4` `3897:A0>00` `389B:A8>00` `38A1:00>06` `38A3:00>06` `38B8:00>02` `38B9:F0>1C` `38C1:00>06` `0202:2F>1E` `0203:40>90`
- **custom13 ← custom12**　`3205:01>00` `3206:01>00`
- **custom14 ← preview**　`0340:2F>17` `0341:70>B8` `381F:00>01` `3890:00>01` `3891:F8>0C` `3894:00>01` `3895:F4>1A` `3897:A0>88` `389B:A8>8C` `38B8:00>01` `38B9:F0>50` `0202:2F>14` `0203:40>C0` `0224:01>02` `0225:F4>98` `320B:01>00` `3104:01>03` `3180:00>01`
- **custom15 ← custom14**　`0340:17>0F` `0341:B8>D0` `312D:00>01` `312E:00>0A` `312F:00>10` `3891:0C>02` `3894:01>00` `3895:1A>CE` `3897:88>BE` `389B:8C>C8` `38B8:01>00` `38B9:50>FC` `0202:14>0C` `0203:C0>00` `0224:02>00` `0225:98>30` `3163:F4>80` `3104:03>07` `3181:00>01`
- **custom16 ← preview**　`0112:0A>0C` `0113:0A>0C` `0342:2B>A5` `0340:2F>0C` `0341:70>80` `321C:00>01` `3805:01>00` `3891:F8>3C` `3895:F4>38` `3897:A0>6C` `389B:A8>70` `38B8:00>01` `38B9:F0>18` `38C1:00>0A` `0202:2F>0C` `0203:40>50` `0204:00>30` `3170:00>01` `B805:8C>93` `B83D:96>9D` `B875:A0>A7` `3087:30>31`
- **custom17 ← custom16**　`0112:0C>0E` `0113:0C>0E` `321C:01>02` `3172:04>10` `3087:31>32`
- **custom18 ← preview**　`0340:2F>17` `0341:70>B8` `0202:2F>17` `0203:40>88` `0E00:00>02` `0E01:00>03` `0E02:00>08` `0E04:FF>CC` `0E07:01>00` `0E10:00>17` `0E11:00>88` `0E14:00>01` `0E18:00>17` `0E19:00>B8` `0E1B:00>2B` `0E1F:00>12` `0E23:00>30` `0E27:00>30` `0E29:00>30` `0E2A:00>17` `0E2B:00>88` `0E2E:00>01` `0E30:00>2B` `0E31:00>A0` `0E32:00>01` `0E33:00>04` `0E40:00>17` `0E41:00>88` `0E44:00>01` `0E48:00>17` `0E49:00>B8` `0E4A:00>01` `0E4B:00>2B` `0E4E:00>01` `0E4F:00>12` `0E52:00>01` `0E53:00>30` `0E56:00>01` `0E57:00>30` `0E58:00>01` `0E59:00>30` `0E5A:00>17` `0E5B:00>88` `0E5E:00>01` `0E60:00>2B` `0E61:00>A0` `0E62:00>01` `0E63:00>04` `3241:00>01`
- **custom19 ← preview**　`0340:2F>17` `0341:70>B8` `0202:2F>17` `0203:40>88`
- **custom20 ← custom11**　`0340:18>1A` `0341:98>38` `0346:06>03` `0347:00>80` `034A:11>14` `034B:FF>7F` `0408:08>01` `040B:00>10` `040C:10>1E` `040E:0C>10` `040F:00>E0` `034C:10>1E` `034E:0C>10` `034F:00>E0` `0307:3E>53` `0202:18>1A` `0203:68>08`
- **custom21 ← preview**　`0342:2B>57` `0343:A0>40` `0340:2F>13` `0341:70>18` `0307:3E>00` `3891:F8>58` `3894:00>01` `3895:F4>1C` `3897:A0>8C` `389B:A8>68` `38A1:00>2C` `38A3:00>2C` `38B9:F0>30` `38C1:00>2C` `0202:2F>12` `0203:40>E8`
- **custom22 ← normal_video**　`0342:2B>57` `0343:A0>40` `0340:25>13` `0341:98>18` `0306:00>01` `0307:FC>00` `3891:F8>58` `3894:00>01` `3895:F4>1C` `3897:A0>8C` `389B:A8>68` `38A1:00>2C` `38A3:00>2C` `38B9:F0>30` `38C1:00>2C` `0202:25>12` `0203:68>E8`
- **custom23 ← custom8**　`0342:2B>57` `0343:A0>40` `0340:12>09` `0341:C8>B0` `0306:00>01` `0307:FC>04` `3891:F8>58` `3894:00>01` `3895:F4>1C` `3897:A0>8C` `389B:A8>68` `38A1:00>2C` `38A3:00>2C` `38B9:F0>30` `38C1:00>2C` `0202:12>09` `0203:98>80`
- **custom24 ← custom4**　`0112:0C>0A` `0113:0C>0A` `321C:01>00` `320B:01>00` `3087:31>30`
- **custom25 ← custom16**　`0112:0C>0A` `0113:0C>0A` `321C:01>00` `320B:01>00` `3087:31>30`
- **custom26 ← custom25**　`0340:0C>06` `0341:80>40` `0346:00>07` `0347:00>C0` `034A:17>10` `034B:FF>3F` `0408:00>04` `0409:00>40` `040B:00>04` `040C:10>07` `040D:00>80` `040E:0C>04` `040F:00>38` `034C:10>07` `034D:00>80` `034E:0C>04` `034F:00>38`
- **custom27 ← hs_video**　`0340:0C>19` `0341:C8>98` `0202:0C>19` `0203:98>68` `3104:00>01`
- **custom28 ← custom11**　`0340:18>0C` `0341:98>C0` `0344:00>07` `0348:1F>18` `0408:08>01` `3205:00>01` `3206:00>01` `3890:01>02` `3891:AE>64` `3894:01>02` `3895:D4>DA` `3897:00>A0` `389B:00>9C` `38A1:06>25` `38A3:06>25` `38B8:02>03` `38B9:1C>14` `38C1:06>25` `0202:18>0C` `0203:68>90` `0E00:00>02` `0E01:00>03` `0E02:00>08` `0E04:FF>CC` `0E07:01>00` `0E10:00>0C` `0E11:00>90` `0E14:00>01` `0E18:00>0C` `0E19:00>C0` `0E1B:00>2B` `0E1F:00>12` `0E23:00>30` `0E27:00>30` `0E29:00>30` `0E2A:00>0C` `0E2B:00>90` `0E2E:00>01` `0E30:00>54` `0E31:00>20` `0E32:00>01` `0E33:00>04` `0E40:00>0C` `0E41:00>90` `0E44:00>01` `0E48:00>0C` `0E49:00>C0` `0E4A:00>01` `0E4B:00>2B` `0E4E:00>01` `0E4F:00>12` `0E52:00>01` `0E53:00>30` `0E56:00>01` `0E57:00>30` `0E58:00>01` `0E59:00>30` `0E5A:00>0C` `0E5B:00>90` `0E5E:00>01` `0E60:00>54` `0E61:00>20` `0E62:00>01` `0E63:00>04` `3241:00>01`
- **custom29 ← custom1**　`0112:0A>08` `0113:0A>08` `0340:03>04` `0341:60>F8` `0306:00>01` `0307:E9>57` `030D:08>02` `030E:07>01` `030F:53>D4` `0202:03>04` `0203:30>C8` `0E00:00>03` `0E01:00>01` `0E02:00>08` `0E03:00>4F` `0E04:FF>CC` `0E10:00>04` `0E11:00>C8` `0E14:00>01` `0E18:00>04` `0E19:00>F8` `0E1B:00>2A` `0E2A:00>04` `0E2B:00>C8` `0E2E:00>01` `0E30:00>0E` `0E40:00>04` `0E41:00>C8` `0E44:00>01` `0E48:00>04` `0E49:00>F8` `0E4A:00>01` `0E4B:00>2A` `0E5A:00>04` `0E5B:00>C8` `0E5E:00>01` `0E60:00>0E` `0E70:00>04` `0E71:00>C8` `0E74:00>01` `0E78:00>04` `0E79:00>F8` `0E7A:00>02` `0E7B:00>2A` `0E8A:00>04` `0E8B:00>C8` `0E8E:00>01` `0E90:00>0E` `3241:00>01` `+0860:80` `+0861:6E` `+0862:00` `+0863:28` `+3901:2A` `+3905:2B` `+3909:2B` `+390D:2B` `+0EA0:00` `+0EA1:00` `+0EA2:00` `+0EA3:00` `+0EA4:00` `+0EA5:00` `+0EA7:00` `+0EA8:00` `+0EA9:00` `+0EAA:00` `+0EAB:00` `+0EAC:00` `+0EAD:00` `+0EAE:00` `+0EAF:00` `+0EB2:00` `+0EB3:00` `+0EB6:00` `+0EB7:00` `+0EB8:00` `+0EB9:00` `+0EBA:00` `+0EBB:00` `+0EBC:00` `+0EBD:00` `+0EBE:00` `+0EBF:00` `+0EC0:00` `+0EC1:00` `+0EC2:00` `+0EC3:00` `+0ED0:00` `+0ED1:00` `+0ED2:00` `+0ED3:00` `+0ED4:00` `+0ED5:00` `+0ED7:00` `+0ED8:00` `+0ED9:00` `+0EDA:00` `+0EDB:00` `+0EDC:00` `+0EDD:00` `+0EDE:00` `+0EDF:00` `+0EE2:00` `+0EE3:00` `+0EE6:00` `+0EE7:00` `+0EE8:00` `+0EE9:00` `+0EEA:00` `+0EEB:00` `+0EEC:00` `+0EED:00` `+0EEE:00` `+0EEF:00` `+0EF0:00` `+0EF1:00` `+0EF2:00` `+0EF3:00` `+0F00:00` `+0F01:00` `+0F02:00` `+0F03:00` `+0F04:00` `+0F05:00` `+0F07:00` `+0F08:00` `+0F09:00` `+0F0A:00` `+0F0B:00` `+0F0C:00` `+0F0D:00` `+0F0E:00` `+0F0F:00` `+0F12:00` `+0F13:00` `+0F16:00` `+0F17:00` `+0F18:00` `+0F19:00` `+0F1A:00` `+0F1B:00` `+0F1C:00` `+0F1D:00` `+0F1E:00` `+0F1F:00` `+0F20:00` `+0F21:00` `+0F22:00` `+0F23:00` `+0F30:00` `+0F31:00` `+0F32:00` `+0F33:00` `+0F34:00` `+0F35:00` `+0F37:00` `+0F38:00` `+0F39:00` `+0F3A:00` `+0F3B:00` `+0F3C:00` `+0F3D:00` `+0F3E:00` `+0F3F:00` `+0F42:00` `+0F43:00` `+0F46:00` `+0F47:00` `+0F48:00` `+0F49:00` `+0F4A:00` `+0F4B:00` `+0F4C:00` `+0F4D:00` `+0F4E:00` `+0F4F:00` `+0F50:00` `+0F51:00` `+0F52:00` `+0F53:00` `+0F60:00` `+0F61:00` `+0F62:00` `+0F63:00` `+0F64:00` `+0F65:00` `+0F67:00` `+0F68:00` `+0F69:00` `+0F6A:00` `+0F6B:00` `+0F6C:00` `+0F6D:00` `+0F6E:00` `+0F6F:00` `+0F72:00` `+0F73:00` `+0F76:00` `+0F77:00` `+0F78:00` `+0F79:00` `+0F7A:00` `+0F7B:00` `+0F7C:00` `+0F7D:00` `+0F7E:00` `+0F7F:00` `+0F80:00` `+0F81:00` `+0F82:00` `+0F83:00` `+3012:01` `+3013:00` `−0220:00` `−0221:11` `−0222:01` `−3161:00` `−320B:01` `−3170:00` `−3171:00` `−3172:04` `−7533#3:01` `−B804:00` `−B805:8C` `−B83C:00` `−B83D:96` `−B874:00` `−B875:A0` `−7533#4:00` `−3180:00` `−3181:00` `−3188:0A` `−3189:0A` `−318A:0A` `−318B:0A` `−318C:0A` `−318D:0A` `−39D0:00` `−3087:30` `−0808:02` `−084E:00` `−084F:29` `−0850:00` `−0851:21` `−0852:00` `−0853:41` `−0854:00` `−0855:29` `−0858:00` `−0859:1F` `−0100#1:01` `−0100#2:00`

</details>

**复核口径。** 逐个回连模式指针、帧描述、完整表及 23 个短表指针。含 DVT 共 58 张寄存器数组，为 1 张 init、34 张场景全量、23 张短表。全量场景合计 **9,618** 笔（默认 9,211 笔）；init 295 笔，短表合计 2,226 笔。独立校核使用另一种按源码行和花括号层级取项的方法，并与留存的逐笔 TSV 对照。34 组对照共复算 837 个变化项，含目标新增及缺项。完整差分只比较同一参考驱动；目标机与 13U 的证据另外标明来源。 [逐笔审计表](../05_实验数据与备份/analysis/imx989-register-audit.tsv) · [源码指纹](../../analysis-20261117/reference/mtk/source-provenance.json)
