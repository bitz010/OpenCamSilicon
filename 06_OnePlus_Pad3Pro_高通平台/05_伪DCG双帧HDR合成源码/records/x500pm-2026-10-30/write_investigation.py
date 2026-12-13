import pathlib,json,hashlib,datetime
root=pathlib.Path(__file__).resolve().parents[2]; rec=root/'records/x500pm-2026-10-30'; ext=pathlib.Path('<INVESTIGATION_ROOT>'); doc=root/'docs/learning'; gen=doc/'generated'
now=datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
inputs=[pathlib.Path('<OTA_TRACKER_ROOT>')/'VivoOtaTracker.py',pathlib.Path('<OTA_WATCHER_ROOT>')/'vivo_ota_tracker.py',ext/'query_followup.py',ext/'query_last_diagnostics.py']
files=[p for p in ext.rglob('*') if p.is_file()]+inputs[:2]
manifest={'hashed_at_utc':now,'meaning':'Read-time content identity; not execution time. Earlier CLI execution timestamps must be read from observable session checkpoint, not filesystem mtime.','files':[{'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(set(files))]}
(rec/'evidence-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
text='''# X500 Pro Max 国行普通版：OTA获取与DCG/LOFIC调查

用户于2026-10-30要求用已有开源工具下载系统包到 <INVESTIGATION_ROOT>，核查DCG+LOFIC及相关声明；随后明确普通版。本轮结果：**未取得国行普通版系统包，未完成固件静态启用核查。官方支持声明已整理，但不能据此宣称某固件某模式同时启用DCG+LOFIC。**

## 输入、来源与动作

- 先阅读 docs/learning/README.md、dcg_v3/STATUS.md；保留历史与当前项目证据边界。本次不修改现有HAL、设备或相机参数，活动payload未读取，哈希不适用，不能用STATUS旧值冒充本次观测。
- 使用已有开源 [VIVO-OTA-Tracker](https://github.com/JerryTse-OSS/VIVO-OTA-Tracker)，本地<OTA_TRACKER_ROOT>，commit `0fe7526058a7afe53a287ebfd179acf68f4e9148`；另用本地 long36708/vivo-ota-watcher 版本交叉查询。脚本读取时SHA见本地evidence-manifest.json；未改上游源码，未推送或上传材料。
- 目标映射：用户普通版；开源MobileModels给PD2602/V2602A，官网规格合列V2602A/V2602DA。PD2602仍须下载后由OTA metadata和build.prop确认，不能仅凭查询参数认定包型号。
- <INVESTIGATION_ROOT>为下载/调查目录，目前只有查询脚本与日志，**没有ZIP、payload.bin或解包镜像**。下载目录所在卷初始可见约59.81GB空闲，仅为空间观测，不是固件大小。

## 命令、参数来源与实际结果

普通版CLI命令模板：

~~~powershell
$env:PYTHONPATH='<PYTHON_DEPS>'
& python '<OTA_TRACKER_ROOT>/VivoOtaTracker.py' -t phone -m PD2602 -d V2602A -v <VERSION> -a 17 --isfull true --verbose
~~~

参数-t phone、全量isfull=true来自任务目的。PD2602/V2602A来自型号线索；查询版本不等于手机实际版本。CLI不会因为210必然非零退出，因此以原始response为准。

| 尝试/版本 | 来源与理由 | 实际 |
|---|---|---|
|17.0.13.20.W10|海外列表版本数字启发；并非国行实测|210无更新|
|17.0.1.0.W10|工程低基线诊断|210|
|17.0.13.13.W10|卫星评测有完整版本；普通版仅作相邻线索|210；另一开源脚本重复交叉查询也210|
|17.0.13.1.W10、17.0.13.5.W10|工程早期版本诊断|均210|
|16.0.1.0.W10|工程前一大版本诊断，未声称该机存在此版本|210|
|17.0.12.11.W10|开源watcher标准版X500配置；Pro Max仅作同系列启发|210|
|PD2602B_A_17.0.13.13.W10.V000L1 fullVer覆盖|参照已有X90 B分支；model仍PD2602；非真实版本观测|210|

合计普通版9次请求、8组不同参数；另一次卫星分支试查在用户明确普通版前，亦210，不作为普通版证据。以已保留本地文件为统计范围，不宣称覆盖所有工具后台网络重试。

已知X90 Pro基线PD2242/V2242A/16.3.10.1.W10作服务对照，返回retcode0与16.3.14.0全量包信息。这只证明工具/服务此时可返回其他型号结果，不证明PD2602参数正确或服务器放包。phone请求未使用android_ver构造参数，换-a不能解释成功与否。

早期CLI执行时间以本次会话可观察工具记录/检查点为准，不用mtime补写。query_followup.py和query_last_diagnostics.py的原始JSON含真实started/ended UTC。原始日志见<INVESTIGATION_ROOT>/logs；本地证据读取时SHA见records/x500pm-2026-10-30/evidence-manifest.json。

## 获取失败与工具局限

固件目录PD2602实际为空；官网旧升级入口404或跳首页；开源watcher无PD2602结果；海外PD2602F_EX包不能替代。详见本地firmware-link-search.md及其9项证据manifest。没有有效URL，故未开始大包下载，也没有源ROM、分区、相机APK/HAL/驱动的哈希可提供。

REA MCP工具本会话不可用。最初npx不在PATH，改用已有nodejs目录后doctor运行成功，报告Codex注册缺失、引擎未配置。这是诊断结果，不表示本机所有引擎都不存在。未安装Hopper、未改MCP配置；固件缺失才是当前主要阻断，无需先为此改全局配置。原始doctor输出本地保全。

## 已核实声明与可以下的结论

| 问题 | 结论与限定 |
|---|---|
|DCG视频支持|[vivo国行产品页](https://www.vivo.com.cn/vivo/x500promax/)明确宣传4K120 DCG HDR|
|LOFIC/传感器|vivo海外官方将主摄对应Sony L910；[Sony官方](https://www.sony-semicon.com/en/info/2026/2026061701.html)说明TCG-HDR with LOFIC，不能直接当成国行已运行证据|
|17EV|vivo脚注仅主摄vivo Log至高值、实验室口径，未在本项目实测|
|照片/视频|高动态方案自适应宣传，不能推出所有场景、全部镜头永久启用|
|专业RAW、Camera2/MotionCam|本轮未找到明确一手开放保证；也未读实际capability/vendor tag|
|DCG与LOFIC同模式同时启用|**尚不能确认**；Sony通用DCG和TCG+LOFIC模式分列，不能把两个宣传关键词相加|
|帧率差异|Sony通用L910表4K DCG/TCG+LOFIC列60，vivo定制宣传4K120 DCG；公开资料不能解释差异，待固件模式表核实|

完整声明、编码/Log/慢动作支持、来源限制、失败与搜索边界见本地official-claims.md；official-sources.json含9个HTTP响应的时间/SHA，其中403明确保留为失败响应，不能当正文。该报告不是固件反编译报告。没有证明所有声明或支持已穷尽。

## 预期、实际与后续验证

预期：官方包下载、SHA校验、metadata型号确认、提取vendor/odm/vendor_dlkm及原厂相机，再核对LOFIC/TCG/DCG声明、mode表、寄存器、HAL能力、App默认配置与请求链。

实际：查询与公开声明核查完成；下载失败。固件解包、全量字符串/符号扫描、驱动模式/寄存器/CSI位深、HAL支持表、相机APK条件分支均**未运行**。无实机，没有运行请求/结果/RAW与寄存器读回，不能认定实际启用或动态范围收益。没有刷写，因此无设备回退动作。

恢复调查所需输入：普通版真实完整系统版本或可验证官方全量包URL/本地包。得到后先核对来源和哈希，再逐层分析；即使静态发现开启配置，也仍须分开标记实机执行未知。本轮没有改动融合参数、构建或部署模块；现有RAW与YUV边界仍以STATUS为准。
'''
(rec/'investigation.md').write_text(text,encoding='utf-8')
# Public chapter: summary only; raw pages/logs remain in records and on G:.
public=text.replace('本地official-claims.md','records/x500pm-2026-10-30/official-claims.md').replace('本地firmware-link-search.md','records/x500pm-2026-10-30/firmware-link-search.md')
(doc/'16-x500pm-dcg-lofic-investigation.md').write_text(public,encoding='utf-8')
p=doc/'README.md'; s=p.read_text(encoding='utf-8'); link='16. [X500 Pro Max DCG/LOFIC调查](16-x500pm-dcg-lofic-investigation.md)：国行普通版OTA获取失败、官方声明及尚未完成的固件启用核查。'
if link not in s:p.write_text(s+'\n'+link+'\n',encoding='utf-8')
p=gen/'parameters.json'; rows=json.loads(p.read_text(encoding='utf-8')); rows=[r for r in rows if r['id']!='X500PM_OTA_QUERY']
rows.append({'id':'X500PM_OTA_QUERY','group':'离线调查/OTA请求','name':'X500 Pro Max普通版查询目标与诊断基线','value':{'model':'PD2602','device':'V2602A','isFull':True,'versions':['17.0.13.20.W10','17.0.1.0.W10','17.0.13.13.W10','17.0.13.1.W10','17.0.13.5.W10','16.0.1.0.W10','17.0.12.11.W10'],'diagnosticFullVer':'PD2602B_A_17.0.13.13.W10.V000L1'},'unit':'OTA查询输入，非相机运行参数','origin':'普通版/全量来自用户；型号来自开源列表与官网线索；版本来源逐项见正文，包含工程启发式，均非本机版本观测','why':'尝试获得普通版可验证全量包，保留失败与参数边界','source':'docs/learning/16-x500pm-dcg-lofic-investigation.md','evidence':['records/x500pm-2026-10-30/evidence-manifest.json','records/x500pm-2026-10-30/firmware-link-search.md'],'limits':'均retcode210；没有系统包或活动payload；不证明版本存在或设备能力。未改运行参数。'})
p.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
p=gen/'decisions.json'; rows=json.loads(p.read_text(encoding='utf-8')); rows=[r for r in rows if r['id']!='D_X500PM_DCG_LOFIC']
rows.append({'id':'D_X500PM_DCG_LOFIC','when':'2026-10-30 Asia/Shanghai；真实HTTP/查询时间见本地原始JSON与操作检查点，不用mtime','trigger':'用户要求用开源下载X500PM系统包到G盘并分析DCG+LOFIC，随后明确国行普通版','action':'现有开源tracker发普通版9次请求、1次卫星先行诊断、1次X90服务对照；搜索可验证固件入口；整理官方与Sony声明矩阵并保存SHA','why':'将支持宣传、固件静态配置和实机启用分开，避免无包时虚构分析','result':'普通版请求均210，X90对照成功；未拿到包。声明报告完成，固件/实机启用核查未完成，失败无需设备回退','evidence':['docs/learning/16-x500pm-dcg-lofic-investigation.md','records/x500pm-2026-10-30/investigation.md','records/x500pm-2026-10-30/evidence-manifest.json','records/x500pm-2026-10-30/official-claims.md','records/x500pm-2026-10-30/official-sources.json','records/x500pm-2026-10-30/firmware-link-search.md'],'parameters':['X500PM_OTA_QUERY'],'related_operations':[],'operation_link_status':'本次检查点中可观察操作，未人工绑定ACT，不补造'})
p.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'written_at_utc':now,'evidence_files':len(manifest['files']),'parameter_rows':len(json.loads((gen/'parameters.json').read_text(encoding='utf-8')))},ensure_ascii=False))
