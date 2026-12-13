#!/usr/bin/env python3
"""Generate parameter narrative, literal index and source preparation archive."""
import argparse, datetime as dt, hashlib, io, json, pathlib, re, zipfile
ROOT=pathlib.Path(__file__).resolve().parents[1];DOC=ROOT/'docs/learning';GEN=DOC/'generated'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,s):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s,encoding='utf-8')
def parameters():
 rows=json.loads((GEN/'parameters.json').read_text(encoding='utf-8'));text='# 参数逐项说明\n\n此表由 generated/parameters.json 生成。来源类别是参数含义的一部分；启发式/工程初值不能当硬件标定。字面量完整位置另见 generated/literal-index.jsonl。\n\n'
 for r in rows:
  value=json.dumps(r['value'],ensure_ascii=False);text+=f"## {r['id']} · {r['group']} · {r['name']}\n\n- 值：{value}；单位：{r['unit']}。\n- 来源：{r['origin']}。\n- 为什么采用：{r['why']}\n- 实现/定义：{r['source']}。\n- 验证线索：{'；'.join(r['evidence']) if r['evidence'] else '当前源码/协议事实，若非另有实测不得称性能或硬件已验证'}。\n- 限制：{r['limits']}。\n\n"
 write(DOC/'parameters.md',text);return len(rows)
def decision_markdown():
 rows=json.loads((GEN/'decisions.json').read_text(encoding='utf-8'));text='# 02 已登记全过程里程碑与决策记录\n\n精确时间只来自可核对消息；其余阶段可能交错，不用mtime当执行时间。参数ID是相关概念导航，不意味着最初已采用最终值。只有人工核对的ACT作为该阶段命令定位；未绑定处明确留缺口，按完整时序台账追索。证据SHA为本次整理读取的字节身份，旧会话/实验输入身份另按原manifest与日志判断。\n\n'
 for row in rows:
  row['evidence_sha256_current']={ref:sha(ROOT/ref) for ref in row['evidence'] if (ROOT/ref).is_file()}
  links='、'.join(row.get('related_operations',[])) or row.get('operation_link_status','未人工绑定；按原始时序台账定位')
  text+=f"## {row['id']} {row['trigger']}\n\n时间：{row['when']}。\n\n- 做了什么：{row['action']}。\n- 为什么：{row['why']}。\n- 实际结果/边界：{row['result']}。\n- 证据：{'；'.join(row['evidence'])}。\n- 参数台账：{'、'.join(row['parameters']) if row['parameters'] else '记录动作，不新增运行参数'}。\n- 操作定位：{links}。\n\n"
 write(GEN/'decisions.json',json.dumps(rows,ensure_ascii=False,indent=2)+'\n');write(DOC/'02-timeline-and-decisions.md',text);return len(rows)
def source_files():
 dirs=['dcg_v3/native','dcg_v3/overlay','dcg_v3/module/webroot','dcg_v3/tests']
 allowed={'.cpp','.h','.inc','.java','.sh','.ps1','.py','.js','.cjs','.html','.css','.xml','.comp','.prop'}
 result=[]
 for d in dirs:
  for p in (ROOT/d).rglob('*'):
   if p.is_file() and p.suffix.lower() in allowed and '__pycache__' not in p.parts:result.append(p)
 for name in ['dcg_v3/build.ps1','dcg_v3/package.py','dcg_v3/module/control.sh','dcg_v3/module/customize.sh','dcg_v3/module/overlay.sh','dcg_v3/module/service.sh','dcg_v3/module/post-fs-data.sh','dcg_v3/module/uninstall.sh','dcg_v3/module/config.default','dcg_v3/module/system.prop','dcg_v3/module/module.prop']:
  p=ROOT/name
  if p.is_file():result.append(p)
 return sorted(set(result))
def literals():
 # Includes comments/strings intentionally: byte-for-byte location reference,
 # not a parser that pretends every number is a tuning control.
 pat=re.compile(r'(?<![\w])(?:0[xX][0-9a-fA-F]+(?:[uUlL]*)|(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?[uUlLfF]*)(?![\w])')
 items=[]
 for p in source_files():
  if p.name in ('gpu_spv.h','handle_pipeline_test.cpp','overlay_security_test.py'):continue # generated instructions or excluded reproduction source
  for line_no,line in enumerate(p.read_text(encoding='utf-8-sig',errors='replace').splitlines(),1):
   for m in pat.finditer(line):items.append({'path':p.relative_to(ROOT).as_posix(),'line':line_no,'column':m.start()+1,'literal':m.group(),'context':line,'classification':'源码字面量；可能为枚举、索引、边界、测试向量、UI或注释，不能自动当硬件参数'})
 write(GEN/'literal-index.jsonl',''.join(json.dumps(i,ensure_ascii=False)+'\n' for i in items));write(GEN/'literal-coverage.json',json.dumps({'literals':len(items),'files':len({i['path'] for i in items}),'excluded':['gpu_spv.h：由gpu.comp生成的SPIR-V指令词，文件SHA保留于artifact索引','handle_pipeline_test.cpp / overlay_security_test.py：未执行/审批阻断的复现来源，只保留文件身份与未执行状态，不导出内容'],'note':'保存数值的完整源码上下文，不宣称仅靠数字模式能理解全部语义。'},ensure_ascii=False,indent=2)+'\n');return len(items)
def bundle():
 excluded_tests={'handle_pipeline_test.cpp','overlay_security_test.py'}
 selected=[p for p in source_files() if p.name not in excluded_tests]
 # No vendor binary/APK, raw device material, keystore, private credential, local records.
 selected+=list(DOC.rglob('*.md'))+list(GEN.rglob('*.json'))+list(GEN.rglob('*.jsonl'))
 selected+=[ROOT/'tools/documentation_snapshot.py',ROOT/'tools/build_learning_record.py',ROOT/'tools/validate_learning_docs.py',ROOT/'README.md',ROOT/'AGENTS.md',ROOT/'.gitignore',ROOT/'docs/superpowers/plans/2026-10-20-second-shutter-modes.md']
 for name in ['audit/2026-10-19/mode2-timing/patch_mode2_timing.py','audit/2026-10-19/mode2-timing/test_patch_mode2_timing.py','audit/2026-10-19/core-raw-enumeration120/patch_raw_enumeration_limit.py','audit/2026-10-19/core-raw-enumeration120/test_patch_raw_enumeration_limit.py']:
  if (ROOT/name).is_file():selected.append(ROOT/name)
 selected=sorted({p for p in selected if p.is_file() and p.name!='source-bundle-summary.json'})
 out=ROOT/'dist/Simulated_DCG_Source_Learning_PREPARATION_2026-10-20.zip';out.parent.mkdir(exist_ok=True)
 manifest=[]
 notice='''# Source and learning preparation snapshot — NOT an installable module\n\nPrepared2026-10-20. Source license selection is pending the owner; this archive does not grant rights over third-party vendor material.\n\nRead docs/learning/README.md. Continuous fused RAW is implemented and tested on the pinned device; standard fused YUV/PRIVATE/encoded video1080p24/30 is a NEW UNIMPLEMENTED target. Image-quality/DR benefit is unaccepted.\n\nExcluded: original or patched vendor ELF/bin, MotionCam APK/decompilation, root credentials, signing keys, private visible-operation archives, unredacted device logs, screenshots and RAW samples. File paths/hashes in generated indices reference local evidence that is not bundled. Some negative tests were interrupted by automatic approval review and are not included as runnable acceptance tests.\n\nExisting build scripts contain machine-specific source/SDK/Python/signing paths. Configure your own tools and local vendor originals. package.py expects local donor data and creates a historical DEV_UNVERIFIED module; it is NOT a public release pipeline and must not redistribute vendor payload by assumption.\n\nNo remote repository or public release was created. No claim of complete hidden or unavailable historical records is made.\n'''
 with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
  for p in selected:
   rel=p.relative_to(ROOT).as_posix();data=p.read_bytes();manifest.append({'path':rel,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()});z.writestr(rel,data)
  z.writestr('PREPARATION_NOTICE.md',notice)
  z.writestr('SOURCE_MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
 write(GEN/'source-bundle-summary.json',json.dumps({'archive':out.relative_to(ROOT).as_posix(),'sha256':sha(out),'bytes':out.stat().st_size,'files':len(manifest),'status':'source/learning preparation; not installation or public-release acceptance','excluded_tests':sorted(excluded_tests)},ensure_ascii=False,indent=2)+'\n')
 return {'archive':str(out),'sha256':sha(out),'files':len(manifest)}
def combined():
 chapters=['README.md','01-scope-and-evidence.md','02-timeline-and-decisions.md','03-legacy-audit-and-recovery.md','04-hal-and-buffer-lifetime.md','05-timing-and-parameters.md','06-fusion-and-gpu.md','07-sensor-and-driver.md','08-controls-and-status.md','09-experiments-and-performance.md','10-reproduction-and-operations.md','11-video-scope-and-next-design.md','12-open-source-and-gaps.md','13-acceptance-and-next-steps.md','14-second-shutter-modes.md','15-x90-pro-imx989-offline.md','16-x500pm-dcg-lofic-investigation.md','parameters.md']
 text='# Simulated DCG 全程教学记录\n\n自动汇编阅读本；原始分章、机器参数台账与证据索引为维护源。内容包含真实失败、记录缺口和未实现目标，不代表全部项目验收完成。\n\n'
 for name in chapters:text+='\n\n---\n\n<!-- source: '+name+' -->\n\n'+(DOC/name).read_text(encoding='utf-8')
 write(DOC/'全程教学记录.md',text)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--bundle',action='store_true');args=ap.parse_args();result={'parameters':parameters(),'decisions':decision_markdown(),'literals':literals()};combined()
 if args.bundle:result.update(bundle())
 print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
