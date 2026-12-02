const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');

function setup(replies){
 const calls=[],window={};
 const fetch=async(url,options)=>{
  calls.push({url,body:options?.body?JSON.parse(options.body):null});
  assert.ok(replies.length,'unexpected request '+url);
  const next=replies.shift();assert.equal(url,next.url);
  return {ok:next.ok!==false,json:async()=>next.data};
 };
 vm.runInNewContext(fs.readFileSync('usb_connect.js','utf8'),{window,fetch,setTimeout:fn=>setImmediate(fn),Date,encodeURIComponent,Error});
 return {connect:window.connectRobotUsb,calls};
}
test('Windows detects the COM port without opening a motor connection',async()=>{
 const s=setup([{url:'/api/attach-robot',data:{state:'native',port:'COM9',message:'Đã nhận cổng Windows; chưa xác nhận kết nối motor.'}}]);
 const commands=[],result=await s.connect('follower',{onAdmin:cmd=>commands.push(cmd)});
 assert.equal(result.state,'connected');assert.equal(result.port,'COM9');assert.equal(commands.length,0);assert.equal(s.calls.length,1);
 assert.doesNotMatch(result.message,/WSL|usbipd/i);
});
test('missing COM port is reported instead of success',async()=>{
 const s=setup([{url:'/api/attach-robot',data:{state:'native',port:''}}]);
 await assert.rejects(s.connect('leader'),/cổng robot/);
});
test('cancelled detection does not send a request',async()=>{
 const s=setup([]);const result=await s.connect('leader',{isActive:()=>false});
 assert.equal(result.state,'cancelled');assert.equal(s.calls.length,0);
});
