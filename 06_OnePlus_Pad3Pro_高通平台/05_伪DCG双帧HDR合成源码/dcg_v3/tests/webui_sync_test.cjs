const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
async function setup(){
 const elements=new Map(),get=id=>{if(!elements.has(id))elements.set(id,{textContent:'',value:'',checked:false,disabled:false,listeners:{},addEventListener(t,f){this.listeners[t]=f;}});return elements.get(id)};
 let config={enabled:1,ratio:4,iso_low:0,iso_high:1600,exposure_mode:'ratio',exposure_high_ns:20833333},poll,defer=false,waiting;
 const commands=[],context={document:{getElementById:get,hidden:false},window:{},setInterval(fn){poll=fn},setTimeout,clearTimeout};
 const payload=()=>({schema:1,config:{...config},native:null,boottime_ms:1000});
 context.window.ksu={exec(command,options,callback){commands.push(command);const m=command.match(/ set (\d+) ([0-9.]+) (\d+) (\d+) (ratio|manual|max) (\d+)$/);if(m)config={...Object.fromEntries(['enabled','ratio','iso_low','iso_high'].map((k,i)=>[k,Number(m[i+1])])),exposure_mode:m[5],exposure_high_ns:Number(m[6])};const snapshot=JSON.stringify(payload());const complete=()=>context.window[callback](0,snapshot,'');if(defer){waiting=complete}else complete();}};
 vm.createContext(context);for(const name of ['status.js','app.js'])vm.runInContext(fs.readFileSync(__dirname+'/../module/webroot/'+name,'utf8'),context);await tick();
 return {get,commands,context,poll(){poll()},edit(id,value){get(id).value=value;get('controls').listeners.input({target:get(id)})},save(){return get('controls').listeners.submit({preventDefault(){}})},external(fields){config={...config,...fields}},config:()=>config,defer(){defer=true},complete(){defer=false;waiting()}};
}
const cases=[
 ['clean poll loads external mode before save',async()=>{const h=await setup();h.external({exposure_mode:'manual',exposure_high_ns:8333333,ratio:2});h.poll();await tick();assert.equal(h.get('exposure_mode').value,'manual');assert.equal(h.get('ratio-actual').textContent,'2');await h.save();assert.equal(h.config().exposure_mode,'manual');assert.equal(h.config().exposure_high_ns,8333333)}],
 ['poll response preserves an edit started while waiting',async()=>{const h=await setup();h.defer();h.poll();h.edit('exposure_mode','max');h.complete();await tick();assert.equal(h.get('exposure_mode').value,'max');await h.save();assert.equal(h.config().exposure_mode,'max')}],
 ['save response preserves a newer edit',async()=>{const h=await setup();h.edit('exposure_mode','manual');h.defer();const saved=h.save();h.edit('exposure_mode','max');h.complete();await saved;assert.equal(h.get('exposure_mode').value,'max');await h.save();assert.equal(h.config().exposure_mode,'max')}],
 ['hidden invalid manual input does not block ratio/max',async()=>{for(const mode of ['ratio','max']){const h=await setup();h.edit('exposure_high','invalid draft');h.edit('exposure_mode',mode);await h.save();assert.match(h.commands.at(-1),new RegExp(' set 1 4 0 1600 '+mode+' 20833333$'));assert.equal(h.config().exposure_high_ns,20833333)}}]
];
(async()=>{for(const [name,run] of cases){try{await run();console.log('PASS '+name)}catch(error){console.error('FAIL '+name+'\n'+error.stack);process.exitCode=1}}})();
