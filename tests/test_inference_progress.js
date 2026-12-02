const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');

test('inference timer counts up only while running and stops at duration',()=>{
 class Element{
  constructor(){this.children=[];this.style={};this.dataset={};this.hidden=false;this.textContent=''}
  append(...children){this.children.push(...children)}
  setAttribute(){}
 }
 let now=0,tick,panel;
 const document={head:new Element(),createElement:()=>new Element()};
 const anchor={before(value){panel=value}};
 const context={document,window:{},performance:{now:()=>now},setInterval:fn=>{tick=fn}};
 vm.runInNewContext(fs.readFileSync('inference_client.js','utf8'),context);
 const progress=context.window.createInferenceProgress(anchor);
 const timer=()=>panel.children[0].children[1].children[1].textContent;
 progress.begin(10);now=2500;tick();assert.equal(timer(),'00:00 / 00:10');
 progress.update({state:'running',elapsed:0});now=4700;tick();assert.equal(timer(),'00:02 / 00:10');
 progress.update({state:'running',elapsed:0});now=5700;tick();assert.equal(timer(),'00:03 / 00:10');
 progress.update({state:'stopping',elapsed:0});now=7500;tick();assert.equal(timer(),'00:03 / 00:10');
 progress.update({state:'returning',elapsed:10});assert.equal(timer(),'00:10 / 00:10');
 progress.update({state:'stopped',elapsed:10});assert.equal(timer(),'00:10 / 00:10');
});
