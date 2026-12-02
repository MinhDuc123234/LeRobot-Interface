const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {translate}=require('../i18n.js');

test('translates static and live status messages without changing unknown paths',()=>{
 assert.equal(translate('Chuẩn bị chạy','en'),'Prepare to run');
 assert.equal(translate('Kiểm tra thiết bị','en'),'Device check');
 assert.equal(translate('Xóa hồ sơ','en'),'Delete profile');
 assert.equal(translate('Tạo hồ sơ “robot_1”','en'),'Create profile “robot_1”');
 assert.equal(translate('Dừng ngay','en'),'Stop immediately');
 assert.equal(translate('Đã nhận cổng Windows: COM5.','en'),'Windows port detected: COM5.');
 assert.equal(translate('Lệnh: 29.6/30 FPS · Ảnh: 27 FPS.','en'),'Commands: 29.6/30 FPS · Frames: 27 FPS.');
 assert.equal(translate('File calibration Leader không khớp dữ liệu trên motor. Chưa thay đổi file hoặc hiệu chuẩn lại; kiểm tra đúng robot và hồ sơ.','en'),'Leader calibration does not match the motors. No file or calibration was changed; check the robot and profile.');
 assert.equal(translate('Calibration đang chạy. Model đang điều khiển robot.','en'),'Calibration is running. A model is controlling the robot.');
 assert.equal(translate('Main','vi'),'Trang chính');
 assert.equal(translate('/mnt/c/Users/test/model.safetensors','en'),'/mnt/c/Users/test/model.safetensors');
});

test('switches existing and changing text without reloading or changing commands',()=>{
 class Element{
  constructor(tag,id=''){this.nodeType=1;this.tag=tag;this.id=id;this.children=[];this.attributes={};this.listeners={};this.textContent=''}
  closest(){return ['code','style','script'].includes(this.tag)||this.id==='language-switch'?this:null}
  hasAttribute(k){return k in this.attributes}getAttribute(k){return this.attributes[k]}
  setAttribute(k,v){this.attributes[k]=v}addEventListener(k,fn){this.listeners[k]=fn}
  querySelectorAll(){return this.children.filter(c=>c.nodeType===1)}
 }
 const body=new Element('body'),button=new Element('button','language-switch'),label=new Element('p'),code=new Element('code');
 const text=(parent,value)=>({nodeType:3,parentElement:parent,nodeValue:value});
 const line=text(label,'Đang kết nối'),command=text(code,'Đang kết nối');label.children=[line];code.children=[command];body.children=[button,label,code];
 let observer,events=[],store={};
 const document={body,documentElement:{lang:''},readyState:'complete',querySelector:s=>s==='#language-switch'?button:null,dispatchEvent:e=>events.push(e.type),createTreeWalker(root){let nodes=[];function visit(n){for(const c of n.children||[]){if(c.nodeType===3)nodes.push(c);else visit(c)}}visit(root);let i=0;return {currentNode:null,nextNode(){if(i>=nodes.length)return false;this.currentNode=nodes[i++];return true}}}};
 class MutationObserver{constructor(fn){observer=fn}observe(){}}
 const context={window:{},document,MutationObserver,NodeFilter:{SHOW_TEXT:4},Event:class{constructor(type){this.type=type}},localStorage:{getItem:k=>store[k]||null,setItem:(k,v)=>store[k]=v}};
 vm.runInNewContext(fs.readFileSync('i18n.js','utf8'),context);
 assert.match(button.innerHTML,/data-flag="vn"/);
 button.listeners.click();assert.equal(document.documentElement.lang,'en');assert.match(button.innerHTML,/data-flag="us"/);assert.equal(line.nodeValue,'Connecting');assert.equal(command.nodeValue,'Đang kết nối');
 line.nodeValue='Đang ghi';observer([{type:'characterData',target:line}]);assert.equal(line.nodeValue,'Recording');
 button.listeners.click();assert.match(button.innerHTML,/data-flag="vn"/);assert.equal(line.nodeValue,'Đang ghi');assert.equal(store['robot-studio-language'],'vi');assert.equal(events.length,2);
});
