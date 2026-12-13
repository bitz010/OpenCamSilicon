'use strict';
// Same asynchronous native API as tiann/KernelSU js/index.js; no remote assets.
let sequence=0, busy=false, dirty=false, editGeneration=0, ratioActual=4, ratioSignedChoice=4;
const el=id=>document.getElementById(id);
const command='sh /data/adb/modules/simulated_dcg_hal/control.sh';
function execNative(cmd){return new Promise((resolve,reject)=>{
 if(!window.ksu || typeof window.ksu.exec!=='function'){reject(new Error('请在 KernelSU 管理器中打开此页面。'));return;}
 const name='dcg_callback_'+(++sequence); const timer=setTimeout(()=>{delete window[name];reject(new Error('控制器响应超时，请刷新回读。'));},10000);
 window[name]=(errno,stdout,stderr)=>{clearTimeout(timer);delete window[name];Number(errno)===0?resolve(stdout):reject(new Error(stderr||'控制器执行失败'));};
 try{window.ksu.exec(cmd,'{}',name);}catch(e){clearTimeout(timer);delete window[name];reject(e);}
});}
const finite=v=>typeof v==='number' && Number.isFinite(v);
const format=(v,suffix='')=>finite(v)?String(Math.round(v*1000)/1000)+suffix:'—';
// Signed control is presentation only. Persist the actual positive T2/T1.
const ratioText=value=>String(Number(Number(value).toFixed(6)));
function ratioFromSigned(value){return Number(ratioText(value<0?1/Math.abs(value):value));}
function renderRatio(){
 el('ratio-op').textContent=ratioSignedChoice<0?'÷':'×';
 el('ratio-out').value=ratioText(Math.abs(ratioSignedChoice));
 el('ratio-actual').textContent=ratioText(ratioActual);
}
function loadRatio(value){
 ratioActual=Number(value);
 if(ratioFromSigned(ratioSignedChoice)!==ratioActual){
  const signed=ratioActual<1?-1/ratioActual:ratioActual;
  const stepped=Math.round(signed*10)/10;
  ratioSignedChoice=ratioFromSigned(stepped)===ratioActual?stepped:signed;
 }
 el('ratio').value=ratioText(ratioSignedChoice);renderRatio();
}
function changeRatio(){
 let value=Number(el('ratio').value);
 if(!Number.isFinite(value))value=ratioSignedChoice;
 value=Math.max(-10,Math.min(10,Math.round(value*10)/10));
 if(Math.abs(value)<1)value=value===0?(ratioSignedChoice<0?-1:1):(value<0?-1:1);
 ratioSignedChoice=value;ratioActual=ratioFromSigned(value);
 el('ratio').value=ratioText(value);renderRatio();
}
function validRatioText(value){return value.length<=10&&/^(0|[1-9][0-9]*)(\.[0-9]{1,6})?$/.test(value)&&Number(value)>=0.1&&Number(value)<=10;}
function shutterNs(text){
 const v=String(text).trim();let ns;
 if(/^1\/[1-9][0-9]*(\.[0-9]+)?$/.test(v))ns=Math.round(1e9/Number(v.slice(2)));
 else if(/^[0-9]+(\.[0-9]+)?\s*(ms)?$/.test(v))ns=Math.round(Number(v.replace(/\s*ms$/,''))*1e6);
 else return null;return Number.isSafeInteger(ns)&&ns>=1&&ns<=1e9?ns:null;
}
let manualExposureNs=20833333;
function syncExposureMode(){const mode=el('exposure_mode').value||'ratio';el('manual-controls').hidden=mode!=='manual';el('ratio-controls').hidden=mode!=='ratio';el('max-note').hidden=mode!=='max';el('ratio-formula').hidden=mode!=='ratio';}
function syncIsoLowMode(){const follow=el('iso_low_follow').checked;el('iso_low').disabled=follow;el('iso_low').required=!follow;}
function render(data,loadConfig){
 if(data.schema!==1 || !data.config)throw new Error('控制协议不受支持。');
 if(loadConfig){manualExposureNs=data.config.exposure_high_ns||20833333;el('exposure_mode').value=data.config.exposure_mode||'ratio';el('exposure_high').value=String(manualExposureNs/1e6)+' ms';syncExposureMode();el('enabled').checked=data.config.enabled===1;el('iso_high').value=data.config.iso_high;loadRatio(data.config.ratio);el('iso_low_follow').checked=data.config.iso_low===0;el('iso_low').value=data.config.iso_low===0?100:data.config.iso_low;syncIsoLowMode();dirty=false;}
 const state=DCGStatus(data), readback=DCGReadback(data,state), n=readback?readback.record:data.native;
 el('state').textContent=state.label;el('lamp').className='lamp '+state.kind;
 el('state-note').textContent=data.hal_mount_enabled===false?'开发版：控制页已安装；HAL 挂载暂停，等待系统相机恢复和真实取帧验收。':state.label==='底层已融合'?'最近一次底层融合已报告；不代表画质或动态范围已验收。':state.label==='状态已过期'?'最近报告超过 5 秒或来自其他启动周期，请拍摄后刷新。':state.label==='配置待验证'?'底层报告与当前配置不匹配，请使用当前配置重新拍摄。':state.label==='未验证'?'没有有效底层结果，不能确认增强成功。':'底层状态来自最近一次请求。';
 const valid=readback!==null;
 el('readback-note').textContent=valid?(readback.historical?'上次成功结果（非实时，距今 '+format((data.boottime_ms-n.updated_boottime_ms)/1000,' 秒')+'）：':'最近请求：')+(n.requested_exposure_mode==='manual'?'手动 T₂ '+format(n.requested_exposure_high_ns/1e6,' ms'):n.requested_exposure_mode==='max'?'最大曝光（随每帧时槽）':'比率 '+format(n.requested_ratio,' ×'))+'；以下为底层实际结果。':'暂无新鲜有效结果；旧结果不作成功依据。';
 el('actual-ratio').textContent=valid?format(n.actual_ratio,' ×'):'—';
 el('actual-iso').textContent=valid?format(n.actual_iso_low)+' / '+format(n.actual_iso_high):'—';
 el('actual-exposure').textContent=valid?(finite(n.actual_exposure_low_ns)?format(n.actual_exposure_low_ns/1e6,' ms'):'—')+' / '+(finite(n.actual_exposure_high_ns)?format(n.actual_exposure_high_ns/1e6,' ms'):'—'):'—';
 el('output-fps').textContent=valid&&finite(n.output_fps)&&n.output_fps>0?format(n.output_fps,' fps'):'—';
 el('frames').textContent=valid?format(n.fused_frames):'—';el('latency').textContent=valid?format(n.fusion_ms,' ms'):'—';
 if(el('safe-exposure-max'))el('safe-exposure-max').textContent=valid&&finite(n.safe_exposure_low_max_ns)&&n.safe_exposure_low_max_ns>0?format(n.safe_exposure_low_max_ns/1e6,' ms'):'—';
 if(el('safe-high-max'))el('safe-high-max').textContent=valid&&finite(n.safe_exposure_high_max_ns)?format(n.safe_exposure_high_max_ns/1e6,' ms'):'—';
 if(el('input-limit-note'))el('input-limit-note').textContent=valid&&n.input_limited===true&&typeof n.limit_reason==='string'?(readback.historical?'上次限幅（非实时）：':'已限制超范围请求：')+n.limit_reason:'第一路 ISO 安全范围 100–1600；快门随模式和倍率限制，500 等范围内请求保持原值。';
 const recentError=DCGRecentError(data);
 el('native-error').textContent=data.native&&typeof data.native.error==='string'&&data.native.error?data.native.error:recentError?'上次失败（非实时）：'+recentError.error:'';
}
async function refresh(loadConfig=false){if(busy)return;busy=true;const requestedGeneration=editGeneration;try{const data=JSON.parse(await execNative(command+' status'));render(data,loadConfig&&!dirty&&editGeneration===requestedGeneration);el('save').disabled=false;}catch(e){render({schema:1,config:{},native:null,boottime_ms:0},false);el('state-note').textContent=e.message;el('save').disabled=true;}finally{busy=false;}}
el('controls').addEventListener('input',event=>{dirty=true;++editGeneration;syncIsoLowMode();syncExposureMode();if(event.target===el('ratio'))changeRatio();});
el('controls').addEventListener('submit',async event=>{event.preventDefault();if(busy)return;const args=[el('enabled').checked?'1':'0',ratioText(ratioActual),el('iso_low_follow').checked?'0':el('iso_low').value,el('iso_high').value];const limits=[[0,1],null,[100,1600],[100,1600]];if(!args.every((v,i)=>i===1?validRatioText(v):/^(0|[1-9][0-9]*)$/.test(v)&&((i===2&&el('iso_low_follow').checked&&v==='0')||(Number(v)>=limits[i][0]&&Number(v)<=limits[i][1])))){el('message').textContent='请输入范围内的整数。';return;}
 const mode=el('exposure_mode').value||'ratio';const ns=mode==='manual'?shutterNs(el('exposure_high').value):manualExposureNs;if(!['ratio','manual','max'].includes(mode)||ns===null){el('message').textContent='请输入第二路快门，如 1/48 或 8.333 ms（1ns–1s）。';return;}args.push(mode,String(ns));
 const submittedGeneration=editGeneration;busy=true;el('save').disabled=true;try{const data=JSON.parse(await execNative(command+' set '+args.join(' ')));const c=data.config;if(!c || [c.enabled,c.ratio,c.iso_low,c.iso_high].some((v,i)=>v!==Number(args[i])))throw new Error('配置回读与请求不一致。');if(c.exposure_mode!==mode||c.exposure_high_ns!==ns)throw new Error('快门模式回读与请求不一致。');manualExposureNs=ns;render(data,editGeneration===submittedGeneration);el('message').textContent='配置已保存并回读；请拍摄后查看实际融合结果。';}catch(e){el('message').textContent='保存失败：'+e.message;}finally{busy=false;el('save').disabled=false;}});
el('refresh').addEventListener('click',()=>refresh(!dirty));refresh(true);setInterval(()=>{if(!document.hidden)refresh(!dirty);},2000);

if(el("overlay-open"))el("overlay-open").addEventListener("click",async()=>{el("overlay-open").disabled=true;try{await execNative("sh /data/adb/modules/simulated_dcg_hal/overlay.sh");el("overlay-message").textContent="悬浮窗启动请求已提交；请以悬浮窗中的连接回读为准。";}catch(error){el("overlay-message").textContent="悬浮窗启动失败："+error.message;}finally{el("overlay-open").disabled=false;}});
