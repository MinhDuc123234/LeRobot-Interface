(function(root,factory){
 const status=factory();
 if(typeof module!=='undefined'&&module.exports)module.exports=status;
 if(root)root.CalibrationStatus=status;
})(typeof window==='undefined'?null:window,()=>{
 const joints=['shoulder_pan','shoulder_lift','elbow_flex','wrist_flex','wrist_roll','gripper'];
 function canSave(state,serverReady,readings){
  return state==='range'&&serverReady===true&&joints.every(name=>{
   const joint=readings?.[name];
   return !!joint&&joint.save_ready===true&&joint.error!==true&&Number.isFinite(joint.position);
  });
 }
 return {joints,canSave};
});
