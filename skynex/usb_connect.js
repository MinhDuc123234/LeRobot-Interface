(()=>{
 async function api(url,data){const response=await fetch(url,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});const result=await response.json();if(!response.ok)throw Error(result.error||'Không thể kết nối USB.');return result}
 window.connectRobotUsb=async(role,{onState=()=>{},isActive=()=>true}={})=>{
  if(!isActive())return {state:'cancelled'};
  onState('Đang kiểm tra thiết bị USB…');
  const result=await api('/api/attach-robot',{role});
  if(!isActive())return {state:'cancelled'};
  if(result.state!=='native'||!result.port)throw Error('Không tìm thấy cổng robot trên Windows.');
  return {state:'connected',port:result.port,message:result.message};
 };
})();
