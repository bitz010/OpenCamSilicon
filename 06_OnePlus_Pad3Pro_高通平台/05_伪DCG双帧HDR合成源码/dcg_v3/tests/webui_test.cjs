const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');
const context={};vm.createContext(context);vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'../module/webroot/status.js'),'utf8'),context);
const model=context.DCGStatus;
const config={enabled:1,exposure_mode:"ratio",exposure_high_ns:20833333,ratio:4,iso_low:100,iso_high:1600};
const native={schema:1,state:'fused',updated_boottime_ms:8500,requested_enabled:1,requested_exposure_mode:"ratio",requested_exposure_high_ns:20833333,requested_ratio:4,requested_iso_low:100,requested_iso_high:1600,fused_frames:1,actual_ratio:4,actual_iso_low:100,actual_iso_high:1600,actual_exposure_low_ns:1000000,actual_exposure_high_ns:4000000,fusion_ms:2};
const data=(changes={},cfg=config)=>({native:{...native,...changes},config:cfg,boottime_ms:9000});
assert.equal(model({native:null,boottime_ms:9000}).label,'未验证');
assert.equal(model(data({updated_boottime_ms:1})).label,'状态已过期');
assert.equal(model(data({updated_boottime_ms:10000})).label,'状态已过期');
assert.equal(model(data({state:'bypass'})).label,'已旁路');
assert.equal(model(data()).label,'底层已融合');assert.equal(model(data()).readback,true);
assert.equal(model(data({fused_frames:0})).label,'未验证');
assert.equal(model(data({schema:2})).label,'未验证');
for(const [key,value] of Object.entries({enabled:0,exposure_mode:"max",exposure_high_ns:8333333,ratio:5,iso_low:200,iso_high:800})){
 const result=model(data({}, {...config,[key]:value}));assert.equal(result.label,'配置待验证');assert.notEqual(result.readback,true);
}
for(const key of ['requested_enabled','requested_ratio','requested_iso_low','requested_iso_high','requested_exposure_mode','requested_exposure_high_ns'])assert.equal(model(data({[key]:undefined})).label,'配置待验证');
for(const key of ['actual_ratio','actual_iso_low','actual_iso_high','actual_exposure_low_ns','actual_exposure_high_ns','fusion_ms']){
 for(const value of [0,-1,null,undefined,NaN,Infinity]){const result=model(data({[key]:value}));assert.equal(result.label,'未验证',key+' '+value);assert.notEqual(result.readback,true);}
}
assert.equal(model(data({requested_enabled:0},{...config,enabled:0})).label,'配置待验证');
assert.equal(model(data({requested_ratio:undefined},{...config,ratio:undefined})).label,'配置待验证');
console.log('status model: freshness, full-config match, and 36 invalid actual-value checks passed');

const follow={...config,iso_low:0};
assert.equal(model(data({requested_iso_low:0,actual_iso_low:500},follow)).label,'底层已融合','follow App ISO 500 is a valid actual value');
assert.equal(model(data({requested_iso_low:0,actual_iso_low:500},follow)).readback,true);
for(const actual of [100,1600])assert.equal(model(data({requested_iso_low:0,actual_iso_low:actual},follow)).label,'底层已融合');
for(const actual of [0,99,1601,500.5])assert.equal(model(data({requested_iso_low:0,actual_iso_low:actual},follow)).label,'未验证','invalid followed ISO '+actual);
assert.equal(model(data({actual_iso_low:500})).label,'未验证','locked first ISO must match exactly');
assert.equal(model(data({actual_iso_high:800})).label,'未验证','second ISO must match exactly');
assert.equal(context.DCGSuccessRecord({...native,requested_iso_low:0,actual_iso_low:500},follow),true);
assert.equal(context.DCGSuccessRecord({...native,actual_iso_low:500},config),false);
console.log('ISO ownership status PASS: App-follow actual ISO, valid range, exact locks, and historical parity');

for(const ratio of [0.1,0.333333,1,10]){const c={...follow,ratio};assert.equal(model(data({requested_iso_low:0,actual_iso_low:500,requested_ratio:ratio},c)).label,'底层已融合','actual positive decimal config '+ratio);}
for(const ratio of [0,0.099999,10.000001,30,-1,NaN])assert.equal(model(data({requested_iso_low:0,actual_iso_low:500,requested_ratio:ratio},{...follow,ratio})).label,'配置待验证');
console.log('Decimal ratio status PASS: actual positive 0.1–10, no signed or zero config');
