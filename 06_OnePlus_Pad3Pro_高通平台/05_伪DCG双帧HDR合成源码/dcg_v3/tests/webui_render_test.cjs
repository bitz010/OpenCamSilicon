const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');const path=require('node:path');
const elements=new Map();const get=id=>{if(!elements.has(id))elements.set(id,{textContent:'',value:'',checked:false,disabled:false,className:'',addEventListener(){}});return elements.get(id);};
const context={document:{getElementById:get,hidden:true},window:{},setInterval(){},setTimeout,clearTimeout};vm.createContext(context);
for(const file of ['status.js','app.js'])vm.runInContext(fs.readFileSync(path.join(__dirname,'../module/webroot',file),'utf8'),context);
const data={schema:1,config:{enabled:1,exposure_mode:"ratio",exposure_high_ns:20833333,ratio:4,iso_low:100,iso_high:1600},boottime_ms:10000,native:{schema:1,state:'fused',requested_enabled:1,requested_exposure_mode:"ratio",requested_exposure_high_ns:20833333,requested_ratio:4,requested_iso_low:100,requested_iso_high:1600,updated_boottime_ms:9900,fused_frames:3,actual_ratio:3.5,actual_iso_low:100,actual_iso_high:1600,actual_exposure_low_ns:1000000,actual_exposure_high_ns:3500000,fusion_ms:2.4,error:''}};
context.render(data,true);assert.equal(get('state').textContent,'底层已融合');assert.equal(get('actual-ratio').textContent,'3.5 ×');assert.equal(get('actual-exposure').textContent,'1 ms / 3.5 ms');assert.equal(get('iso_high').value,1600);
for(const [key,value] of Object.entries({enabled:0,exposure_mode:"max",exposure_high_ns:8333333,ratio:5,iso_low:200,iso_high:800})){
 const changed={...data,config:{...data.config,[key]:value}};context.render(changed,false);
 assert.equal(get('state').textContent,'配置待验证');assert.equal(get('actual-ratio').textContent,'—');assert.equal(get('frames').textContent,'—');
}
context.render({...data,native:{...data.native,actual_iso_high:0}},false);assert.equal(get('state').textContent,'未验证');assert.equal(get('actual-iso').textContent,'—');
context.render({...data,native:{...data.native,requested_ratio:undefined}},false);assert.equal(get('state').textContent,'配置待验证');assert.equal(get('actual-exposure').textContent,'—');
data.boottime_ms=20000;context.render(data,false);assert.equal(get('state').textContent,'状态已过期');assert.equal(get('frames').textContent,'—');
data.native=null;context.render(data,false);assert.equal(get('state').textContent,'未验证');assert.equal(get('actual-iso').textContent,'—');
data.native={schema:1,state:'error',updated_boottime_ms:19900,error:'<img src=x onerror=alert(1)>'};context.render(data,false);assert.equal(get('native-error').textContent,data.native.error);assert.equal(get('state').textContent,'底层错误');
console.log('26 actual UI render checks passed');
// Historical results are explicitly labeled and never turn the live lamp green.
data.native={schema:1,state:'idle',updated_boottime_ms:19900,error:''};
data.last_success={schema:1,state:'fused',requested_enabled:1,requested_exposure_mode:"ratio",requested_exposure_high_ns:20833333,requested_ratio:4,requested_iso_low:100,requested_iso_high:1600,updated_boottime_ms:9900,fused_frames:3,actual_ratio:4,actual_iso_low:100,actual_iso_high:1600,actual_exposure_low_ns:1000000,actual_exposure_high_ns:4000000,fusion_ms:2.4,error:''};
context.render(data,false);assert.equal(get('state').textContent,'等待拍摄');assert.equal(get('lamp').className,'lamp neutral');assert.equal(get('actual-ratio').textContent,'4 ×');assert.match(get('readback-note').textContent,/上次成功结果（非实时/);
context.render({...data,config:{...data.config,ratio:7}},false);assert.equal(get('actual-ratio').textContent,'—');
context.render({...data,last_success:{...data.last_success,updated_boottime_ms:30000}},false);assert.equal(get('actual-ratio').textContent,'—');
context.render({...data,last_success:{...data.last_success,actual_iso_high:0}},false);assert.equal(get('actual-iso').textContent,'—');
context.render({...data,native:{...data.native,state:'error',error:'real failure'}},false);assert.equal(get('actual-ratio').textContent,'—');assert.equal(get('native-error').textContent,'real failure');
console.log('Historical readback checks PASS: neutral live state, explicit label, config mismatch, future time, invalid values, real error');

context.render({...data,last_success:{...data.last_success,output_fps:15}},false);assert.equal(get('output-fps').textContent,'15 fps');assert.equal(get('lamp').className,'lamp neutral');
context.render({...data,last_success:{...data.last_success,output_fps:NaN}},false);assert.equal(get('output-fps').textContent,'—');
console.log('Actual cadence rendering PASS: recorded fps only; invalid/missing values hidden');

data.last_error={...data.last_success,state:'error',updated_boottime_ms:18000,error:'actual exposure rejected'};
context.render(data,false);assert.equal(get('actual-ratio').textContent,'—');assert.match(get('native-error').textContent,/actual exposure rejected/);
context.render({...data,last_success:{...data.last_success,updated_boottime_ms:19000}},false);assert.equal(get('actual-ratio').textContent,'4 ×');assert.equal(get('native-error').textContent,'');
console.log('Recent error history PASS: normal stop cannot hide a later failed capture behind an older success');
