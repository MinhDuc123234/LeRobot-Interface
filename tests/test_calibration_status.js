const test=require('node:test');
const assert=require('node:assert/strict');
const status=require('../calibration_status.js');

function sample(){return Object.fromEntries(status.joints.map(name=>[name,{position:1000,save_ready:true}]))}
test('only enables save with six ready joints and a ready server',()=>{
 const data=sample();
 assert.equal(status.canSave('range',true,data),true);
 delete data.gripper;
 assert.equal(status.canSave('range',true,data),false);
 assert.equal(status.canSave('range',true,undefined),false);
});
test('blocks save if one joint is not ready, has an error, or has no position',()=>{
 for(const field of ['not_ready','error','no_position']){
  const data=sample();
  if(field==='not_ready')data.wrist_roll.save_ready=false;
  if(field==='error')data.wrist_roll.error=true;
  if(field==='no_position')delete data.wrist_roll.position;
  assert.equal(status.canSave('range',true,data),false,field);
 }
 assert.equal(status.canSave('finishing',true,sample()),false);
 assert.equal(status.canSave('range',false,sample()),false);
});
