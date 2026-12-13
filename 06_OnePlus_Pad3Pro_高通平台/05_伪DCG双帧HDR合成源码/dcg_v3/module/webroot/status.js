/* Native boottime is comparable to /proc/uptime, never Date.now(). */
function DCGStatus(data) {
 const n=data.native, now=data.boottime_ms;
 if (!n || n.schema!==1 || !Number.isFinite(now) || !Number.isFinite(n.updated_boottime_ms)) return {label:'未验证',kind:'neutral'};
 const age=now-n.updated_boottime_ms;
 if(age<0 || age>5000) return {label:'状态已过期',kind:'neutral'};
 const states={idle:['等待拍摄','neutral'],capturing:['正在双采集','pending'],bypass:['已旁路','warn'],error:['底层错误','error']};
 if(n.state==='fused'){
  const c=data.config;
  if(!DCGRecordMatches(n,c)) return {label:'配置待验证',kind:'neutral'};
  if(DCGSuccessRecord(n,c)) return {label:'底层已融合',kind:'good',readback:true};
  return {label:'未验证',kind:'neutral'};
 }
 const v=states[n.state]; return v?{label:v[0],kind:v[1]}:{label:'未验证',kind:'neutral'};
}

// History never changes the current state lamp or validates a new configuration.
function DCGRecordMatches(n,c){
 return c&&n&&["ratio","manual","max"].includes(c.exposure_mode)&&Number.isInteger(c.exposure_high_ns)&&c.exposure_high_ns>=1&&c.exposure_high_ns<=1e9&&n.requested_exposure_mode===c.exposure_mode&&n.requested_exposure_high_ns===c.exposure_high_ns&&c.enabled===1&&typeof c.ratio==='number'&&Number.isFinite(c.ratio)&&c.ratio>=0.1&&c.ratio<=10&&[['iso_high',100,1600]].every(([key,min,max])=>Number.isInteger(c[key])&&c[key]>=min&&c[key]<=max)&&Number.isInteger(c.iso_low)&&(c.iso_low===0||(c.iso_low>=100&&c.iso_low<=1600))&&n.requested_enabled===c.enabled&&n.requested_ratio===c.ratio&&n.requested_iso_low===c.iso_low&&n.requested_iso_high===c.iso_high;
}
// New records verify absolute shutters; legacy ratio records without plans retain their existing readback contract.
function DCGActualShuttersMatch(n,c){
 const low=n.planned_exposure_low_ns,high=n.planned_exposure_high_ns,ceiling=n.safe_exposure_high_max_ns;
 if(low===undefined&&high===undefined&&c.exposure_mode==='ratio')return n.actual_exposure_verified!==false;
 if(![low,high,ceiling].every(v=>Number.isSafeInteger(v)&&v>0)||n.actual_exposure_verified===false)return false;
 return [[n.actual_exposure_low_ns,low],[n.actual_exposure_high_ns,high]].every(([actual,planned])=>actual>0&&actual<=ceiling&&Math.abs(actual-planned)<=Math.max(1000,Math.ceil(planned/1000)));
}
function DCGSuccessRecord(n,c){
 return n&&n.schema===1&&n.state==='fused'&&DCGRecordMatches(n,c)&&Number.isSafeInteger(n.fused_frames)&&n.fused_frames>0&&['actual_ratio','actual_iso_low','actual_iso_high','actual_exposure_low_ns','actual_exposure_high_ns','fusion_ms'].every(key=>typeof n[key]==='number'&&Number.isFinite(n[key])&&n[key]>0)&&Number.isInteger(n.actual_iso_low)&&n.actual_iso_low>=100&&n.actual_iso_low<=1600&&(c.iso_low===0||n.actual_iso_low===c.iso_low)&&n.actual_iso_high===c.iso_high&&DCGActualShuttersMatch(n,c);
}
function DCGHistoryTime(n,data){return n&&Number.isFinite(data.boottime_ms)&&Number.isFinite(n.updated_boottime_ms)&&n.updated_boottime_ms>0&&n.updated_boottime_ms<=data.boottime_ms;}
function DCGRecentError(data){
 const e=data.last_error,s=data.last_success;
 if(!e||e.schema!==1||e.state!=='error'||!DCGRecordMatches(e,data.config)||!DCGHistoryTime(e,data)||typeof e.error!=='string'||!e.error)return null;
 if(DCGSuccessRecord(s,data.config)&&DCGHistoryTime(s,data)&&s.updated_boottime_ms>e.updated_boottime_ms)return null;
 return e;
}
function DCGReadback(data,state) {
 if(state.readback===true)return {record:data.native,historical:false};
 if(!['等待拍摄','状态已过期'].includes(state.label))return null;
 const last=data.last_success;
 if(!DCGHistoryTime(last,data)||!DCGSuccessRecord(last,data.config)||DCGRecentError(data))return null;
 return {record:last,historical:true};
}
