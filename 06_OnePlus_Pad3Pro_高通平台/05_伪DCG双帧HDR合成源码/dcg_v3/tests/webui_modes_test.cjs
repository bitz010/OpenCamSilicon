const assert=require('assert/strict'),fs=require('fs'),vm=require('vm');
const ctx={};vm.createContext(ctx);vm.runInContext(fs.readFileSync(__dirname+'/../module/webroot/status.js','utf8'),ctx);
const c={enabled:1,ratio:4,iso_low:0,iso_high:1600,exposure_mode:'manual',exposure_high_ns:8333333};
const n={schema:1,state:'fused',fused_frames:4,requested_enabled:1,requested_ratio:4,requested_iso_low:0,requested_iso_high:1600,requested_exposure_mode:'manual',requested_exposure_high_ns:8333333,actual_ratio:.8333333,actual_iso_low:500,actual_iso_high:1600,actual_exposure_low_ns:10000000,actual_exposure_high_ns:8333333,safe_exposure_high_max_ns:16566667,planned_exposure_low_ns:10000000,planned_exposure_high_ns:8333333,fusion_ms:2,updated_boottime_ms:100};
assert(ctx.DCGRecordMatches(n,c));assert(!ctx.DCGRecordMatches({...n,requested_exposure_mode:'ratio'},c));assert(!ctx.DCGRecordMatches({...n,requested_exposure_high_ns:999},c));assert(ctx.DCGSuccessRecord(n,c));assert(!ctx.DCGSuccessRecord({...n,actual_exposure_high_ns:2000000},c));
assert(!ctx.DCGSuccessRecord({...n,actual_exposure_low_ns:15000000,actual_exposure_high_ns:12499999},c));assert(!ctx.DCGSuccessRecord({...n,planned_exposure_high_ns:16566667,actual_exposure_high_ns:16566668},c));
const data={config:c,boottime_ms:10000,native:null,last_success:n};assert(ctx.DCGReadback(data,{label:'状态已过期'}));assert.equal(ctx.DCGReadback({...data,config:{...c,exposure_mode:'max'}},{label:'状态已过期'}),null);
console.log('mode current/history matching and planned T2 checks passed');
