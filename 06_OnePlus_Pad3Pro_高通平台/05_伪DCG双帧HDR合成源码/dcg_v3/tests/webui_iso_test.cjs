const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const elements=new Map();
const get=id=>{if(!elements.has(id))elements.set(id,{textContent:'',value:'',checked:false,disabled:false,required:false,className:'',listeners:{},addEventListener(type,listener){this.listeners[type]=listener;}});return elements.get(id);};
let config={enabled:1,exposure_mode:"ratio",exposure_high_ns:20833333,ratio:4,iso_low:0,iso_high:1600};const commands=[];
const native=()=>({schema:1,state:'fused',requested_enabled:1,requested_exposure_mode:"ratio",requested_exposure_high_ns:20833333,requested_ratio:4,requested_iso_low:config.iso_low,requested_iso_high:1600,actual_iso_low:config.iso_low||500,actual_iso_high:1600,actual_ratio:4,actual_exposure_low_ns:1000000,actual_exposure_high_ns:4000000,fusion_ms:2,fused_frames:1,updated_boottime_ms:9900});
const payload=()=>({schema:1,config:{...config},native:native(),boottime_ms:10000});
const context={document:{getElementById:get,hidden:true},window:{},setInterval(){},setTimeout,clearTimeout};
context.window.ksu={exec(command,options,callback){commands.push(command);const match=command.match(/ set (\d+) (\d+) (\d+) (\d+) (ratio|manual|max) (\d+)$/);if(match)config={...Object.fromEntries(['enabled','ratio','iso_low','iso_high'].map((key,i)=>[key,Number(match[i+1])])),exposure_mode:match[5],exposure_high_ns:Number(match[6])};context.window[callback](0,JSON.stringify(payload()),'');}};
vm.createContext(context);for(const file of ['status.js','app.js'])vm.runInContext(fs.readFileSync(path.join(__dirname,'../module/webroot',file),'utf8'),context);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 await tick();
 assert.equal(get('iso_low_follow').checked,true,'default configuration selects follow App');
 assert.equal(get('iso_low').disabled,true,'locked ISO input disabled while following App');
 assert.equal(get('iso_low').required,false);
 assert.equal(get('actual-iso').textContent,'500 / 1600','show actual App ISO, never sentinel zero');
 commands.length=0;await get('controls').listeners.submit({preventDefault(){}});
 assert.match(commands.at(-1),/ set 1 4 0 1600 ratio 20833333$/,'follow serializes zero sentinel');
 get('iso_low_follow').checked=false;get('controls').listeners.input({});
 assert.equal(get('iso_low').disabled,false);assert.equal(get('iso_low').required,true);
 get('iso_low').value='640';await get('controls').listeners.submit({preventDefault(){}});
 assert.match(commands.at(-1),/ set 1 4 640 1600 ratio 20833333$/,'unchecked mode explicitly locks first ISO');
 assert.equal(get('iso_low_follow').checked,false);assert.equal(get('iso_low').value,640);
 for(const value of ['99','0','1601','00']){get('iso_low').value=value;const before=commands.length;await get('controls').listeners.submit({preventDefault(){}});assert.equal(commands.length,before,'invalid low lock never reaches shell: '+value);}
 get('iso_low_follow').checked=true;get('controls').listeners.input({});await get('controls').listeners.submit({preventDefault(){}});assert.match(commands.at(-1),/ set 1 4 0 1600 ratio 20833333$/);
 const snapshot=payload();context.render({...snapshot,native:{schema:1,state:'idle',updated_boottime_ms:9900},last_success:snapshot.native},false);assert.equal(get('actual-iso').textContent,'500 / 1600');assert.equal(get('lamp').className,'lamp neutral');assert.match(get('readback-note').textContent,/上次成功结果/);
 const html=fs.readFileSync(path.join(__dirname,'../module/webroot/index.html'),'utf8');assert.match(html,/id="iso_low_follow"[^>]*checked/);assert.match(html,/第一路 ISO 跟随相机 App/);
 console.log('ISO ownership UI PASS: default follow, actual 500 ISO readback, zero/locked shell arguments, mode toggles and invalid lock rejection');
})().catch(error=>{console.error(error);process.exitCode=1;});
