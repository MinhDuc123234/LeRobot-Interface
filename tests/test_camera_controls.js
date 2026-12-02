const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');

function setup(){
 class Element{
  constructor(){this.listeners={};this.dataset={};this.style={};this.classList={toggle(){},add(){},remove(){}};this.value='';this.textContent='';this.disabled=false;this.attributes={}}
  addEventListener(name,fn){(this.listeners[name]??=[]).push(fn)}
  async fire(name){for(const fn of this.listeners[name]||[])await fn({target:this})}
  setAttribute(name,value){this.attributes[name]=value}
  replaceChildren(...values){this.options=[...values]}
  add(value){(this.options??=[]).push(value)}
 }
 const cards=['head','wrist','side'].map(role=>{
  const card=new Element();card.dataset.camera=role;card.elements={};
  for(const name of ['.camera-select','.camera-video','.camera-placeholder','.camera-badge','.camera-angle','.camera-flip','.rotate-left','.rotate-right','.camera-message','.camera-name','.camera-view','.camera-separator'])card.elements[name]=new Element();
  const video=card.elements['.camera-video'];video.play=async()=>{};video.readyState=4;video.videoWidth=640;video.videoHeight=480;video.currentTime=1;video.paused=false;
  card.querySelector=selector=>{assert.ok(card.elements[selector],selector);return card.elements[selector]};return card;
 });
 const toggle=new Element(),summary=new Element(),active=[],storage={},canvases=[];let failDevice=null;
 const mediaDevices={
  async enumerateDevices(){return ['one','two','three','four'].map(deviceId=>({kind:'videoinput',deviceId,label:deviceId}))},
  async getUserMedia(options){
   const id=options.video?.deviceId?.exact||'default';if(id===failDevice)throw Error('unavailable');
   const track={id,readyState:'live',muted:false,constraints:{},stop(){this.readyState='ended'},addEventListener(){},getSettings(){return {deviceId:id,width:640,height:480,frameRate:30}},getConstraints(){return this.constraints},async applyConstraints(value){this.constraints=value}};
   const stream={id,track,getTracks(){return [track]},getVideoTracks(){return [track]}};active.push(stream);return stream;
  }
 };
 for(const [i,role] of ['head','wrist','side'].entries())storage['robot-studio-camera-'+role+'-device']=['one','two','three'][i];
 const document={querySelectorAll:s=>s==='[data-camera]'?cards:[],querySelector:s=>s==='#camera-toggle'?toggle:summary,addEventListener(){},createElement(tag){
  assert.equal(tag,'canvas');const canvas={width:0,height:0,draw:null,getContext(){return {translate(){},rotate(){},scale(){},drawImage:(...args)=>{canvas.draw=args}}},toDataURL(){return 'data:image/jpeg;base64,YQ=='}};canvases.push(canvas);return canvas;
 }};
 const context={document,window:{addEventListener(){}},navigator:{mediaDevices},localStorage:{getItem:k=>storage[k]??null,setItem:(k,v)=>storage[k]=v},Option:function(text,value){this.text=text;this.value=value},performance:{now:()=>1000},console};
 vm.runInNewContext(fs.readFileSync('camera_controls.js','utf8'),context);
 return {cards,toggle,active,storage,canvases,window:context.window,setFail:value=>{failDevice=value}};
}

test('one button opens all cameras; a live camera can be replaced',async()=>{
 const s=setup();await new Promise(resolve=>setImmediate(resolve));await s.toggle.fire('click');
 assert.equal(s.active.length,3);assert.equal(s.toggle.textContent,'Tắt cả camera');
 const select=s.cards[0].querySelector('.camera-select');assert.equal(select.disabled,false);select.value='four';await select.fire('change');
 assert.equal(s.active[0].track.readyState,'ended');assert.equal(s.active[1].track.readyState,'live');assert.equal(s.active[3].id,'four');
 assert.equal(s.storage['robot-studio-camera-head-device'],'four');
 await s.toggle.fire('click');assert.equal(s.active[1].track.readyState,'ended');assert.equal(s.active[3].track.readyState,'ended');
});

test('failed live replacement restores the previous camera',async()=>{
 const s=setup();await new Promise(resolve=>setImmediate(resolve));await s.toggle.fire('click');s.setFail('four');
 const select=s.cards[0].querySelector('.camera-select');select.value='four';await select.fire('change');
 assert.equal(s.storage['robot-studio-camera-head-device'],'one');assert.equal(select.value,'one');assert.equal(s.active.at(-1).id,'one');assert.equal(s.active.at(-1).track.readyState,'live');
});
test('camera starts unmirrored and flip remains selectable',async()=>{
 const s=setup(),flip=s.cards[0].querySelector('.camera-flip');
 assert.equal(flip.attributes['aria-pressed'],'false');
 await flip.fire('click');assert.equal(flip.attributes['aria-pressed'],'true');
 assert.equal(s.storage['robot-studio-camera-head-flip'],'true');
});
test('camera targets apply to live tracks and report actual settings',async()=>{
 const s=setup();await new Promise(resolve=>setImmediate(resolve));await s.toggle.fire('click');
 const actual=await s.window.robotStudioConfigureCameras({width:1280,height:720,fps:25});
 assert.equal(actual.length,3);assert.equal(actual[0].width,640);assert.equal(actual[0].fps,30);
 assert.equal(s.active[0].track.constraints.width.ideal,1280);assert.equal(s.active[2].track.constraints.frameRate.ideal,25);
});
test('rotating a frame preserves the complete input and swaps its dimensions',async()=>{
 const s=setup();await new Promise(resolve=>setImmediate(resolve));await s.toggle.fire('click');
 await s.cards[0].querySelector('.rotate-right').fire('click');
 s.window.robotStudioCameraFrames();
 assert.equal(s.canvases[0].width,480);assert.equal(s.canvases[0].height,640);
 assert.deepEqual(s.canvases[0].draw.slice(1),[-320,-240,640,480]);
 assert.equal(s.canvases[1].width,640);assert.equal(s.canvases[1].height,480);
});
test('model camera cards use checkpoint names and isolate selections per checkpoint',async()=>{
 const s=setup(),inputs=[{source:'observation.images.front',policy:'observation.images.camera1'},{source:'observation.images.top',policy:'observation.images.camera2'},{source:'observation.images.wrist',policy:'observation.images.camera3'}];
 const roles=s.window.robotStudioSetModelCameras(inputs,'model-a');await new Promise(resolve=>setImmediate(resolve));
 assert.equal(roles['observation.images.front'],'head');assert.equal(roles['observation.images.top'],'wrist');assert.equal(roles['observation.images.wrist'],'side');
 assert.deepEqual(s.cards.map(c=>c.querySelector('.camera-name').textContent),['front','top','wrist']);
 assert.equal(s.cards[1].querySelector('.camera-view').textContent,'camera2');
 for(const [i,device] of ['one','two','three'].entries()){const select=s.cards[i].querySelector('.camera-select');select.value=device;await select.fire('change')}
 await s.toggle.fire('click');assert.deepEqual(s.active.map(x=>x.id),['one','two','three']);
 s.window.robotStudioSetModelCameras(inputs,'model-b');await new Promise(resolve=>setImmediate(resolve));
 assert.ok(s.active.every(x=>x.track.readyState==='ended'));
 assert.equal(s.cards[0].querySelector('.camera-select').value,'');
 s.window.robotStudioSetModelCameras(inputs,'model-a');await new Promise(resolve=>setImmediate(resolve));
 assert.equal(s.cards[0].querySelector('.camera-select').value,'one');
});
test('model with fewer cameras opens only its declared inputs',async()=>{
 const s=setup();s.window.robotStudioSetModelCameras([{source:'observation.images.top',policy:'observation.images.camera1'}],'single');
 await new Promise(resolve=>setImmediate(resolve));assert.equal(s.cards[1].hidden,true);assert.equal(s.cards[2].style.display,'none');
 await s.toggle.fire('click');assert.equal(s.active.length,1);
});
