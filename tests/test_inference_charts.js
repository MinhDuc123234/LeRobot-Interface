const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');

test('live charts draw lines and only save when explicitly requested',async()=>{
 let lines=0,sent=null,section;
 const ctx={setTransform(){},clearRect(){},fillText(){},beginPath(){},moveTo(){},lineTo(){lines++},stroke(){}};
 const canvases=Array.from({length:3},()=>({clientWidth:300,getContext:()=>ctx}));
 const select={value:'0',add(){},addEventListener(){}};
 const message={textContent:'',classList:{add(){},remove(){}}},title={textContent:''};
 const document={head:{append(){}},addEventListener(){},createElement(type){
  if(type==='style')return {};
  return {hidden:false,className:'',innerHTML:'',querySelector(s){return s==='select'?select:s==='.inference-save-message'?message:title},querySelectorAll(){return canvases}};
 }};
 const context={document,window:{devicePixelRatio:1},Option:function(){},requestAnimationFrame:fn=>fn(),fetch:async(url,opts)=>{sent={url,body:JSON.parse(opts.body)};return {ok:true,json:async()=>({path:'C:\\models\\session.csv'})}}};
 vm.runInNewContext(fs.readFileSync('inference_charts.js','utf8'),context);
 const charts=context.window.createInferenceCharts({after(value){section=value}});
 charts.begin();assert.equal(section.hidden,false);assert.equal(sent,null);
 charts.add({id:'session',telemetry:{time:0,measured:[0,0,0,0,0,0],target:[1,1,1,1,1,1]}});
 charts.add({id:'session',telemetry:{time:.2,measured:[1,0,0,0,0,0],target:[2,1,1,1,1,1]},command_fps:25,camera_fps:20});
 assert.ok(lines>0);assert.equal(sent,null);assert.equal(charts.hasData(),true);
 await charts.save();assert.equal(sent.url,'/api/inference-export');assert.equal(sent.body.samples.length,2);
 assert.match(message.textContent,/C:\\models/);
});
