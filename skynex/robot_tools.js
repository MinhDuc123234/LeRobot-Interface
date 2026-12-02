(()=>{

 const cal=document.querySelector('#calibration-dialog'),tele=document.querySelector('#teleoperation-dialog'),remote=document.querySelector('#remote-control-dialog'),role=document.querySelector('#cal-role');

 const find=document.querySelector('#cal-find-port'),cancel=document.querySelector('#cal-cancel-find'),guide=document.querySelector('#cal-detect-guide'),message=document.querySelector('#cal-detect-message'),status=document.querySelector('#cal-port-status');
 let calibrations={leader:[],follower:[]},serverPorts={},verification={},verifying=false,version=0,busy=false,attaching=false,viewer=null,viewerPromise=null;
 const feedback=document.querySelector('#cal-detect-feedback'),feedbackIcon=document.querySelector('#cal-detect-icon');
 function setPortFeedback(state,text){feedback.dataset.state=state;feedback.hidden=!text;message.textContent=text;feedbackIcon.textContent=state==='searching'?'progress_activity':state==='success'?'check_circle':state==='error'?'error':'info'}
 const usbBox=document.querySelector('#usb-port-box'),usbAttach=document.querySelector('#usb-port-attach'),usbMessage=document.querySelector('#usb-port-message'),usbAdmin=document.querySelector('#usb-port-admin'),usbCommand=document.querySelector('#usb-port-command');
 const key=()=> 'robot-studio-windows-port-'+role.value;
 function stored(){try{return serverPorts[role.value]?.port||localStorage.getItem(key())||''}catch{return serverPorts[role.value]?.port||''}}
 function setBusy(value){busy=value;find.disabled=value;cancel.hidden=!value;role.disabled=value}
 function reset(){
  version++;setBusy(false);calReady=false;verification={};
  const saved=stored();status.textContent=saved?'Windows: '+saved:'Chưa xác định';status.dataset.state='idle';setPortFeedback('idle',saved?'Cổng đã lưu chưa được xác minh.':'');
  guide.textContent='Cắm USB của '+(role.value==='leader'?'Leader':'Follower')+', sau đó nhấn “Tìm cổng”.';usbBox.hidden=true;usbAdmin.hidden=true;usbMessage.textContent='';
 }
 async function ports(){const r=await fetch('/api/windows-port-devices');if(!r.ok)throw Error('Không thể đọc cổng Windows.');return r.json()}
 const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 async function search(){
  if(busy)return;calReady=false;renderProfiles();const current=++version;setBusy(true);status.dataset.state='idle';setPortFeedback('searching','Đang đọc thiết bị serial trên Windows…');
  try{
   const before=await ports();if(current!==version)return;
   if(!before.length)throw Error('Windows chưa thấy cổng USB serial. Cắm USB robot vào Windows rồi nhấn Tìm cổng.');
   guide.textContent='Bây giờ hãy rút USB của '+(role.value==='leader'?'Leader':'Follower')+'.';
   setPortFeedback('searching','Đang chờ rút USB…');
   let removed=null, deadline=Date.now()+30000;
   while(Date.now()<deadline&&current===version){
    await delay(500);if(current!==version)return;const now=await ports();if(current!==version)return;
    const present=new Set(now.map(p=>p.identity)),gone=before.filter(p=>!present.has(p.identity));
    if(gone.length>1)throw Error('Có nhiều cổng biến mất cùng lúc. Chỉ rút một robot rồi tìm lại.');
    if(gone.length===1){removed=gone[0];break}
   }
   if(current!==version)return;
   if(!removed)throw Error('Không phát hiện rút USB. Hãy tìm lại và rút đúng tay robot khi được nhắc.');
   guide.textContent='Đã nhận diện cổng. Hãy cắm lại USB của tay robot.';
   setPortFeedback('searching','Đang chờ cắm lại USB…');
   deadline=Date.now()+30000;let reconnected=null;
   while(Date.now()<deadline&&current===version){
    await delay(500);if(current!==version)return;const now=await ports();if(current!==version)return;
    reconnected=now.find(p=>p.identity===removed.identity);
    if(reconnected)break;
   }
   if(current!==version)return;
   if(!reconnected)throw Error('Không xác nhận được cổng sau khi cắm lại. Nếu tên cổng đã đổi, hãy thử tìm lại.');
   const savedResponse=await fetch('/api/robot-ports',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({role:role.value,port:reconnected.path,identity:reconnected.identity})});
   const saved=await savedResponse.json();if(!savedResponse.ok)throw Error(saved.error||'Không lưu được cổng robot.');
   if(current!==version)return;serverPorts=saved;usbBox.hidden=true;usbAdmin.hidden=true;usbMessage.textContent='';
   try{localStorage.setItem(key(),reconnected.path);localStorage.setItem(key()+'-identity',reconnected.identity)}catch{}
   status.textContent='Windows: '+reconnected.path;status.dataset.state='success';guide.textContent='Đã tìm thấy thiết bị trên Windows.';
   setPortFeedback('success','Đã tìm thấy cổng '+reconnected.path+' trên Windows.');await connectSelected(current);
  }catch(e){if(current===version){status.dataset.state='idle';setPortFeedback('error',e.message)}}
  finally{if(current===version)setBusy(false)}
 }
 async function connectSelected(current){
  if(attaching)return;attaching=true;usbAttach.disabled=true;role.disabled=true;find.disabled=true;usbAdmin.hidden=true;usbMessage.textContent='Đang kiểm tra thiết bị USB…';
  try{
   const selectedRole=role.value;
   const result=await window.connectRobotUsb(selectedRole,{
    isActive:()=>cal.open&&current===version&&role.value===selectedRole,
    onState:text=>{usbMessage.textContent=text},
    onAdmin:command=>{usbCommand.textContent=command;usbAdmin.hidden=false}
   });
   if(current!==version||!cal.open)return;
   if(result.state==='connected')usbAdmin.hidden=true;
   if(result.message)usbMessage.textContent=result.message;
  }catch(e){if(current===version)usbMessage.textContent=e.message}
  finally{attaching=false;usbAttach.disabled=active();role.disabled=active()||busy;find.disabled=active()||busy;if(cal.open)checkReadiness()}
 }
 usbAttach.addEventListener('click',()=>connectSelected(version));
 document.querySelector('#usb-port-copy').addEventListener('click',async()=>{try{await navigator.clipboard.writeText(usbCommand.textContent);usbMessage.textContent='Đã sao chép lệnh. Chạy lệnh trong CMD Administrator.'}catch{usbMessage.textContent='Không sao chép được; hãy chọn và sao chép lệnh bên dưới.'}});
 find.addEventListener('click',search);cancel.addEventListener('click',reset);role.addEventListener('change',()=>{reset();renderProfiles();checkReadiness()});
 async function refresh(){
  verification={};
  try{
   const c=await fetch('/api/calibrations');if(!c.ok)throw Error();calibrations=await c.json();profileData.files=calibrations;renderProfiles();updateStatus();
  }catch{document.querySelector('#cal-leader-status').textContent='Không đọc được trạng thái';document.querySelector('#cal-follower-status').textContent='Không đọc được trạng thái'}
 }
 function updateStatus(){
  for(const r of ['leader','follower']){
   let elem=document.querySelector('#cal-'+r+'-status'),items=calibrations[r]||[],selected=profileData.selected;
   let found=!!selected&&items.includes(selected);
   const result=verification[r],checked=found&&result?.profile===selected;
   elem.textContent=!selected?'Chưa chọn cấu hình':!found?'Chưa có file: '+selected+'.json':!checked?'File đã chọn: '+selected+'.json · Chưa kiểm tra motor':result.matched?'File đã chọn: '+selected+'.json · Khớp motor lúc kiểm tra':'File đã chọn: '+selected+'.json · Không khớp motor lúc kiểm tra';
   elem.classList.toggle('found',!!checked&&result.matched);
   document.querySelector('#cal-verify-'+r).disabled=!found||verifying||active();
  }
 }
 for(const r of ['leader','follower'])document.querySelector('#cal-verify-'+r).addEventListener('click',async()=>{
  const expected=profileData.selected;if(!expected||verifying)return;
  verifying=true;delete verification[r];updateStatus();const notice=document.querySelector('#cal-verify-message');notice.textContent='Đang đọc dữ liệu motor để đối chiếu file…';
  try{
   const response=await fetch('/api/calibration-verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({role:r,expected_profile:expected})});
   const result=await response.json();if(!response.ok)throw Error(result.error||'Không kiểm tra được motor.');
   if(profileData.selected===expected){verification[r]=result;notice.textContent=''}
  }catch(e){if(profileData.selected===expected)notice.textContent=e.message}
  finally{verifying=false;updateStatus()}
 });


 const profileTrigger=document.querySelector('#profile-trigger'),profileMenu=document.querySelector('#profile-menu'),profileSearch=document.querySelector('#profile-search'),profileList=document.querySelector('#profile-list'),profileCreate=document.querySelector('#profile-create'),profileMessage=document.querySelector('#profile-message');
 let profileData={profiles:[],selected:'',files:{leader:[],follower:[]}},profileBusy=false,calReady=false,calExisting=false,calId='',calState='idle',calTimer=null;
 function setProfileOpen(open){profileMenu.hidden=!open;profileTrigger.setAttribute('aria-expanded',String(open));if(open){profileSearch.value='';renderProfiles();profileSearch.focus()}}
 function renderProfiles(){
  document.querySelector('#profile-selected').textContent=profileData.selected||'Chọn hoặc tạo hồ sơ';
  const reason=document.querySelector('#cal-start-reason'),start=document.querySelector('#cal-start');
  reason.textContent=profileData.selected?(calReady?'Đã nhận thiết bị và sẵn sàng calibration.':'Đang kiểm tra điều kiện kết nối…'):'Chọn hoặc tạo cấu hình trước khi hiệu chuẩn.';
  start.disabled=!profileData.selected||!calReady;start.className=start.disabled?'robot-disabled':'cal-detect-button primary';start.textContent=calState==='error'?'Làm lại calibration':calExisting?'Hiệu chuẩn lại':'Bắt đầu calibration';

  const value=profileData.selected,files=profileData.files,hasLeader=files.leader.includes(value),hasFollower=files.follower.includes(value);
  document.querySelector('#profile-state').textContent=!value?'Chưa chọn':hasLeader&&hasFollower?'Có đủ file · Chưa kiểm tra':'Chưa đủ file';
  const query=profileSearch.value.trim();profileList.replaceChildren();
  const list=profileData.profiles.filter(n=>n.toLowerCase().includes(query.toLowerCase()));
  if(!list.length){const item=document.createElement('div');item.className='profile-label';item.textContent='Chưa có hồ sơ phù hợp';profileList.append(item)}
  list.forEach(n=>{const row=document.createElement('div'),button=document.createElement('button'),remove=document.createElement('button');row.className='profile-row';button.type='button';button.className='profile-option';button.textContent=(n===value?'✓  ':'　 ')+n;button.addEventListener('click',()=>saveProfile(n,'select'));remove.type='button';remove.className='profile-delete';remove.textContent='×';remove.title='Xóa hồ sơ';remove.setAttribute('aria-label','Xóa hồ sơ '+n);remove.disabled=profileBusy;remove.addEventListener('click',()=>{const t=window.robotStudioI18n?.t||((s)=>s);if(confirm(t('Xóa hồ sơ robot này? File hiệu chuẩn Leader và Follower sẽ được chuyển vào thư mục lưu trữ dự phòng. Bạn cần hiệu chuẩn lại nếu tạo lại hồ sơ.')+'\n\n'+n))saveProfile(n,'delete')});row.append(button,remove);profileList.append(row)});
  profileCreate.disabled=profileBusy||!query||profileData.profiles.includes(query);
  profileCreate.textContent=query?'Tạo hồ sơ “'+query+'”':'Nhập tên để tạo hồ sơ';
 }
 async function saveProfile(value,action){
  if(profileBusy)return;profileBusy=true;renderProfiles();
  try{
   const r=await fetch('/api/calibration-profiles',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:value,action})}),data=await r.json();
   if(!r.ok)throw Error(data.error||'Không thể lưu cấu hình.');
   verification={};profileData=data;calibrations=data.files;calReady=false;setProfileOpen(false);renderProfiles();checkReadiness();profileMessage.textContent=action==='delete'?'Đã xóa hồ sơ; file hiệu chuẩn đã được lưu dự phòng.':action==='create'?'Đã tạo hồ sơ. File calibration chỉ được tạo khi hiệu chuẩn thật.':'Đã chọn hồ sơ cho Leader và Follower.';updateStatus();
  }catch(e){profileMessage.textContent=e.message}
  finally{profileBusy=false;renderProfiles()}
 }
 profileTrigger.addEventListener('click',()=>setProfileOpen(profileMenu.hidden));
 profileSearch.addEventListener('input',renderProfiles);
 profileSearch.addEventListener('keydown',e=>{if(e.key==='Escape'){setProfileOpen(false);profileTrigger.focus()}else if(e.key==='Enter'&&!profileCreate.disabled){e.preventDefault();saveProfile(profileSearch.value.trim(),'create')}});
 profileCreate.addEventListener('click',()=>saveProfile(profileSearch.value.trim(),'create'));
 document.addEventListener('click',e=>{if(!document.querySelector('#profile-wrap').contains(e.target))setProfileOpen(false)});
 async function loadProfiles(){try{const r=await fetch('/api/calibration-profiles');if(!r.ok)throw Error();profileData=await r.json();calibrations=profileData.files;renderProfiles();updateStatus();if(cal.open)checkReadiness()}catch{profileMessage.textContent='Không đọc được danh sách cấu hình.'}}
 loadProfiles();

 const start=document.querySelector('#cal-start'),finish=document.querySelector('#cal-finish'),stopButton=document.querySelector('#cal-stop'),backButton=document.querySelector('#cal-back'),sessionText=document.querySelector('#cal-session-message');
 const jointList=document.querySelector('#cal-joint-list'),saveHint=document.querySelector('#cal-save-hint');
 for(const [id,label] of [['shoulder_pan','Shoulder pan'],['shoulder_lift','Shoulder lift'],['elbow_flex','Elbow flex'],['wrist_flex','Wrist flex'],['wrist_roll','Wrist roll'],['gripper','Gripper']]){
  const row=document.createElement('div');row.className='joint-row';row.dataset.joint=id;row.dataset.ready='false';row.dataset.error='false';
  row.innerHTML='<div class="joint-title"><span></span><span class="joint-status">Chờ</span></div><div class="joint-track" role="img"><span class="joint-range"></span><span class="joint-center"></span><span class="joint-marker"></span></div><div class="joint-meta"><span>Min: <span class="joint-min">—</span></span><span>Max: <span class="joint-max">—</span></span><span>Vị trí: <span class="joint-value">—</span></span><span>Đã ghi: <span class="joint-value">—</span></span></div>';
  row.querySelector('.joint-title span').textContent=label;jointList.append(row);
 }
 function identity(){try{return serverPorts[role.value]?.identity||localStorage.getItem(key()+'-identity')||''}catch{return serverPorts[role.value]?.identity||''}}
 function active(){return ['connecting','middle','range','finishing','cancelling'].includes(calState)}
 async function calApi(url,data){
  const r=await fetch(url,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});const result=await r.json();if(!r.ok)throw Error(result.error||'Không thể thực hiện.');return result;
 }

 let readinessTimer=null,readinessVersion=0;
 async function checkReadiness(){
  const current=++readinessVersion;clearTimeout(readinessTimer);
  if(!cal.open||active())return;
  if(busy||attaching){readinessTimer=setTimeout(checkReadiness,1000);return}
  if(!profileData.selected){calReady=false;renderProfiles()}
  try{
   const saved=await calApi('/api/robot-ports');
   if(current!==readinessVersion||!cal.open||active())return;
   serverPorts=saved;usbBox.hidden=true;
   const query=new URLSearchParams({role:role.value,identity:identity()});
   const result=await calApi('/api/calibration-preflight?'+query);
   if(current!==readinessVersion||!cal.open||active())return;
   calReady=result.ready;calExisting=result.existing===true;renderProfiles();
   const savedPort=serverPorts[role.value]?.port;
   status.textContent=result.port?'Windows: '+result.port:(savedPort?'Cổng đã lưu: '+savedPort+' · Chưa kết nối':'Chưa xác định');
   if(result.port){
    const permission=result.issues.find(issue=>issue.includes('quyền đọc/ghi'));
    status.dataset.state=permission?'idle':'success';guide.textContent=permission||'Đã nhận cổng Windows; tiếp tục chọn hồ sơ và hiệu chuẩn nếu cần.';
    if(!permission)setPortFeedback('success','Đã nhận cổng Windows: '+result.port+'.');
   }
   document.querySelector('#cal-start-reason').textContent=result.ready?(calExisting?'Đã có file calibration; cần xác nhận để hiệu chuẩn lại.':'Đã nhận thiết bị: '+result.port+'.'):result.issues.join(' ');
   if(usbAdmin.hidden&&usbMessage.textContent){
    const permission=result.issues.find(issue=>issue.includes('quyền đọc/ghi'));
    if(result.port)usbMessage.textContent=permission?'Đã nhận cổng '+result.port+', nhưng '+permission:'Đã nhận cổng Windows: '+result.port+'.';
    else if(!result.ready)usbMessage.textContent='Chưa thấy cổng robot trên Windows. Kiểm tra dây và tìm cổng lại.';
   }
  }catch(e){if(current===readinessVersion&&cal.open&&!active()){calReady=false;renderProfiles();document.querySelector('#cal-start-reason').textContent=e.message}}
  finally{if(current===readinessVersion&&cal.open&&!active())readinessTimer=setTimeout(checkReadiness,4000)}
 }
 function resetJointView(){
  document.querySelectorAll('#cal-joints-panel [data-phase]').forEach(step=>step.classList.remove('active'));
  finish.disabled=true;saveHint.textContent='Di chuyển cả 6 khớp để ghi chuyển động tối thiểu trước khi lưu.';
  document.querySelectorAll('#cal-joints-panel [data-joint]').forEach(row=>{row.dataset.ready='false';row.dataset.error='false';row.querySelector('.joint-status').textContent='Chờ';row.querySelectorAll('.joint-value, .joint-min, .joint-max').forEach(value=>value.textContent='—');row.querySelector('.joint-range').style.left='50%';row.querySelector('.joint-range').style.width='0%';row.querySelector('.joint-marker').style.left='50%'});
 }
 function enterCalibrationFocus(selectedRole,profile){
  document.querySelector('#cal-session-role').textContent=(selectedRole==='leader'?'Leader':'Follower')+' · '+profile;
  backButton.hidden=true;cal.classList.add('cal-focus');cal.scrollTop=0;
  document.querySelector('#cal-joints-panel').hidden=false;
 }

 const replaceDialog=document.querySelector('#cal-replace-dialog');let requestedProfile='',requestedRole='';
 async function beginCalibration(replace,expectedProfile,expectedRole){
  if(!calReady||!expectedProfile)return;start.disabled=true;
  try{
   const result=await calApi('/api/calibration-start',{role:expectedRole,identity:identity(),replace,expected_profile:expectedProfile});
   calId=result.id;calState='connecting';calReady=false;resetJointView();role.disabled=true;profileTrigger.disabled=true;find.disabled=true;usbAttach.disabled=true;clearTimeout(readinessTimer);readinessVersion++;enterCalibrationFocus(expectedRole,expectedProfile);
   sessionText.textContent='Đang kết nối LeRobot…';pollCalibration();
  }catch(e){document.querySelector('#cal-start-reason').textContent=e.message;calReady=false;renderProfiles();checkReadiness()}
 }
 start.addEventListener('click',()=>{
  if(!calReady||!profileData.selected)return;
  requestedProfile=profileData.selected;requestedRole=role.value;
  if(calExisting){document.querySelector('#cal-replace-name').textContent=requestedProfile+' · '+(requestedRole==='leader'?'Leader':'Follower');replaceDialog.showModal()}
  else beginCalibration(false,requestedProfile,requestedRole);
 });
 document.querySelector('#cal-replace-cancel').addEventListener('click',()=>replaceDialog.close());
 document.querySelector('#cal-replace-confirm').addEventListener('click',()=>{replaceDialog.close();beginCalibration(true,requestedProfile,requestedRole)});
 async function sendCalibration(command){
  finish.disabled=true;stopButton.disabled=true;
  try{await calApi('/api/calibration-command',{id:calId,command});await pollCalibration()}
  catch(e){sessionText.textContent=e.message}
 }
 finish.addEventListener('click',()=>sendCalibration('finish'));
 stopButton.addEventListener('click',()=>sendCalibration('cancel'));
 backButton.addEventListener('click',()=>{if(active())return;calId='';calState='idle';cal.classList.remove('cal-focus');document.querySelector('#cal-joints-panel').hidden=true;resetJointView();cal.scrollTop=0;refresh();checkReadiness()});
 async function pollCalibration(){
  clearTimeout(calTimer);
  try{
   const result=await calApi('/api/calibration-session');
   if(!calId||result.id!==calId)return;
   calState=result.state;
   document.querySelector('#cal-session-state').textContent=({connecting:'Đang kết nối',middle:'Vị trí giữa',range:'Đang ghi',finishing:'Đang lưu',cancelling:'Đang dừng',complete:'Đã lưu',error:'Lỗi',cancelled:'Đã dừng'})[calState]||calState;
   if(result.message)sessionText.textContent=result.message;
   document.dispatchEvent(new CustomEvent('robot-calibration-progress',{detail:{started:true,state:calState,joints:result.joints||{}}}));
   document.querySelectorAll('#cal-joints-panel [data-phase]').forEach(step=>step.classList.toggle('active',step.dataset.phase===calState));
   const ready=window.CalibrationStatus.canSave(calState,result.save_ready,result.joints);
   finish.disabled=!ready;saveHint.textContent=ready?'Đã ghi chuyển động tối thiểu cho cả 6 khớp. Kiểm tra phạm vi trước khi lưu.':'Di chuyển cả 6 khớp để ghi chuyển động tối thiểu trước khi lưu.';
   stopButton.disabled=!['connecting','middle','range'].includes(calState);
   backButton.hidden=active();
   role.disabled=active();profileTrigger.disabled=active();find.disabled=active();usbAttach.disabled=active();
   if(active())calTimer=setTimeout(pollCalibration,100);
   else{calReady=false;renderProfiles();await refresh();checkReadiness()}
  }catch(e){finish.disabled=true;sessionText.textContent='Không cập nhật được trạng thái: '+e.message;calTimer=setTimeout(pollCalibration,1500)}
 }
 cal.addEventListener('cancel',e=>{if(active()){e.preventDefault();sessionText.textContent='Hãy dừng calibration và chờ ngắt kết nối trước khi đóng.'}});
 window.addEventListener('pagehide',()=>{if(active()&&calId)navigator.sendBeacon('/api/calibration-command',JSON.stringify({id:calId,command:'cancel'}))});
 async function recoverCalibration(){
  try{
   const result=await calApi('/api/calibration-session');
   if(['connecting','middle','range','finishing','cancelling'].includes(result.state)){
    calId=result.id;calState=result.state;role.value=result.role;enterCalibrationFocus(result.role,result.profile||profileData.selected||'');await pollCalibration();
   }
  }catch(e){sessionText.textContent='Không đọc được phiên calibration: '+e.message}
 }
 async function loadRobotPorts(){try{const r=await fetch('/api/robot-ports');if(r.ok){serverPorts=await r.json();if(cal.open&&!active()&&!busy){reset();checkReadiness()}}}catch{}}
 document.querySelector('#open-calibration').addEventListener('click',()=>{reset();cal.showModal();refresh();recoverCalibration();loadRobotPorts()});
 // A future LeRobot calibration session may publish measured joint progress here.
 document.addEventListener('robot-calibration-progress',event=>{
  const progress=event.detail;
  if(!cal.open||!progress||progress.started!==true)return;
  document.querySelector('#cal-joints-panel').hidden=false;
  const joints=progress.joints||{};
  document.querySelectorAll('#cal-joints-panel [data-joint]').forEach(row=>{
   const joint=joints[row.dataset.joint];if(!joint)return;
   const bad=joint.error===true,ready=joint.save_ready===true&&!bad;row.dataset.ready=String(ready);row.dataset.error=String(bad);
   row.querySelector('.joint-status').textContent=bad?'Lỗi · làm lại':ready&&joint.complete?'Đạt mốc tham khảo':ready?'Đã ghi tối thiểu':'Chưa đủ chuyển động';
   const values=row.querySelectorAll('.joint-value');
   values[0].textContent=Number.isFinite(joint.position)?String(joint.position):'—';
   values[1].textContent=Number.isFinite(joint.range)?String(joint.range)+(Number.isFinite(joint.target)?' / '+joint.target:''):'—';
   if([joint.center,joint.position,joint.min,joint.max].every(Number.isFinite)){
    const radius=Math.max((Number(joint.target)||0)/2,Math.abs(joint.min-joint.center),Math.abs(joint.max-joint.center),100);
    const pct=value=>Math.max(0,Math.min(100,50+50*(value-joint.center)/radius));
    const low=pct(joint.min),high=pct(joint.max),track=row.querySelector('.joint-track');
    row.querySelector('.joint-min').textContent=String(joint.min);row.querySelector('.joint-max').textContent=String(joint.max);
    row.querySelector('.joint-range').style.left=low+'%';row.querySelector('.joint-range').style.width=(high-low)+'%';row.querySelector('.joint-marker').style.left=pct(joint.position)+'%';
    track.setAttribute('aria-label','Mốc giữa '+joint.center+', vị trí '+joint.position+', phạm vi đã ghi '+joint.min+' đến '+joint.max);
   }
  });
 });
 cal.addEventListener('close',()=>{
  version++;setBusy(false);readinessVersion++;clearTimeout(readinessTimer);
  cal.classList.remove('cal-focus');document.querySelector('#cal-joints-panel').hidden=true;resetJointView();
 });

 const teleStatus=document.querySelector('#tele-status'),teleStart=document.querySelector('#tele-start'),teleStop=document.querySelector('#tele-stop'),teleRefresh=document.querySelector('#tele-refresh');
 let teleId=null,teleProfile=null,telePolling=false,teleChecking=false;
 async function teleRequest(path,body){const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});const data=await r.json();if(!r.ok)throw Error(data.error||'Không thể kết nối máy chủ.');return data}
 async function teleCheck(){
  if(teleChecking||teleId)return;teleChecking=true;teleStart.disabled=true;teleRefresh.disabled=true;
  try{
   const check=await teleRequest('/api/teleoperation-preflight');
   teleProfile=check.profile;teleStatus.textContent=check.ready?'Đã sẵn sàng. Dùng file calibration đã lưu; kiểm tra không gian trước khi bắt đầu.':check.issues.join(' ');teleStart.disabled=!check.ready;
  }catch(e){teleStatus.textContent=e.message}finally{teleChecking=false;teleRefresh.disabled=false}
 }
 async function teleCommand(command){if(!teleId)return;return teleRequest('/api/teleoperation-command',{id:teleId,command})}
 async function telePoll(){
  if(telePolling)return;telePolling=true;let lastHeartbeat=0;
  try{while(teleId){
   try{
    const pollStarted=performance.now();
    const session=await teleRequest('/api/teleoperation-session');
    if(session.id!==teleId)throw Error('Phiên teleoperation đã thay đổi.');
    if(session.message)teleStatus.textContent=session.message;
    if(session.state==='running'&&viewer){viewer.setPositions(session.joints||{});document.querySelector('#robot-3d-message').textContent='Follower · vị trí đọc từ robot (mô phỏng gần đúng)'}
    if(session.state==='stopped'||session.state==='error'){teleId=null;teleStop.disabled=true;teleRefresh.disabled=false;document.querySelector('#robot-3d-message').textContent='Teleoperation đã dừng · hình giữ tư thế cuối';break}
    if(performance.now()-lastHeartbeat>=400){await teleCommand('heartbeat');lastHeartbeat=performance.now()}
    await delay(Math.max(0,50-(performance.now()-pollStarted)));
   }catch(e){teleStatus.textContent=e.message+' Robot sẽ dừng khi mất kết nối.';teleId=null;teleStop.disabled=true;teleRefresh.disabled=false;break}
  }}finally{telePolling=false}
 }
 teleStart.addEventListener('click',async()=>{teleStart.disabled=true;teleRefresh.disabled=true;try{const session=await teleRequest('/api/teleoperation-start',{expected_profile:teleProfile});teleId=session.id;teleStop.disabled=false;teleStatus.textContent='Đang kết nối…';telePoll()}catch(e){teleStatus.textContent=e.message;teleRefresh.disabled=false}});
 teleStop.addEventListener('click',async()=>{teleStop.disabled=true;try{await teleCommand('stop')}catch(e){teleStatus.textContent=e.message}});
 teleRefresh.addEventListener('click',teleCheck);
 document.querySelector('#open-teleoperation').addEventListener('click',async()=>{tele.showModal();teleCheck();try{if(!viewer){if(!viewerPromise)viewerPromise=import('/so101_viewer.js').then(mod=>mod.createViewer(document.querySelector('#robot-viewport'),document.querySelector('#robot-3d-message')));viewer=await viewerPromise}if(tele.open)viewer.start()}catch(e){viewerPromise=null;document.querySelector('#robot-3d-message').textContent='Không tải được mô hình 3D: '+(e.message||'Lỗi trình duyệt')}});
 const remoteRoles=[...document.querySelectorAll('[data-remote-role]')],remoteStatus=document.querySelector('#remote-role-status');
 const remoteDeviceStatus=document.querySelector('#remote-device-status'),remoteDeviceCheck=document.querySelector('#remote-device-check');
 let remoteRole='',remoteCheckVersion=0;
 let remoteAdvertising=false,remoteVerified=false;
 const remoteAdvertise=document.querySelector('#remote-advertise'),remoteHostStatus=document.querySelector('#remote-host-status'),remoteScan=document.querySelector('#remote-scan'),remoteScanStatus=document.querySelector('#remote-scan-status');
 remoteAdvertise.addEventListener('click',async()=>{
  remoteAdvertise.disabled=true;
  try{const result=await calApi('/api/remote-discovery',{action:remoteAdvertising?'stop':'start'});remoteAdvertising=result.active;remoteAdvertise.textContent=remoteAdvertising?'Tắt tín hiệu':'Bật tín hiệu';remoteHostStatus.textContent=remoteAdvertising?'Đang phát tín hiệu tìm máy. Chưa thể điều khiển robot.':'Tín hiệu đang tắt.'}
  catch(e){remoteHostStatus.textContent='Không thể cập nhật tín hiệu: '+e.message}
  finally{remoteAdvertise.disabled=false}
 });
 remoteScan.addEventListener('click',async()=>{
  const list=document.querySelector('#remote-scan-results'),selection=document.querySelector('#remote-selection-status');list.replaceChildren();list.hidden=true;selection.hidden=true;
  remoteScan.disabled=true;remoteScanStatus.textContent='Đang tìm Máy A…';
  try{const result=await calApi('/api/remote-discovery',{action:'scan'});if(!result.hosts.length)remoteScanStatus.textContent='Chưa tìm thấy Máy A. Kiểm tra cùng mạng và tín hiệu trên Máy A.';else {remoteScanStatus.textContent='Chọn một Máy A tìm thấy. Chưa xác thực hoặc ghép nối.';list.hidden=false;result.hosts.forEach(host=>{const row=document.createElement('button');row.type='button';row.className='remote-found-device';row.setAttribute('aria-pressed','false');const name=document.createElement('strong');name.textContent=host.name;const hint=document.createElement('span');hint.textContent='Tín hiệu tìm thấy · Chưa xác thực';row.append(name,hint);row.addEventListener('click',()=>{list.querySelectorAll('button').forEach(button=>button.setAttribute('aria-pressed',String(button===row)));selection.textContent='Đã chọn máy. Chức năng ghép nối và lưu máy chưa được tích hợp.';selection.hidden=false});list.append(row)})}}
  catch(e){remoteScanStatus.textContent='Không thể tìm máy: '+e.message}
  finally{remoteScan.disabled=false}
 });
 function setRemoteRole(value){
  remoteRole=value;remoteCheckVersion++;remoteDeviceCheck.disabled=false;remoteVerified=false;remoteScan.disabled=false;remoteAdvertise.disabled=false;
  remoteDeviceStatus.textContent=value==='controller'?'Kiểm tra Leader và file calibration của máy này.':'Kiểm tra Follower và file calibration của máy này.';
  try{localStorage.setItem('skynex-remote-role',value)}catch{}
  document.querySelector('#remote-next-steps').hidden=false;
  document.querySelector('#remote-controller-preview').hidden=value!=='controller';
  document.querySelector('#remote-host-preview').hidden=value!=='host';
  remoteRoles.forEach(button=>button.dataset.selected=String(button.dataset.remoteRole===value));
  remoteStatus.textContent=value==='controller'?'Đã chọn Máy A · Controller. Hãy cắm Leader vào máy này.':'Đã chọn Máy B · Robot host. Hãy cắm Follower và camera vào máy này.';
 }
 remoteRoles.forEach(button=>button.addEventListener('click',()=>setRemoteRole(button.dataset.remoteRole)));
 remoteDeviceCheck.addEventListener('click',async()=>{
  const current=++remoteCheckVersion,robotRole=remoteRole==='controller'?'leader':'follower';
  remoteVerified=false;remoteDeviceCheck.disabled=true;remoteDeviceStatus.textContent='Đang kiểm tra tay robot…';
  try{
   const check=await calApi('/api/calibration-preflight?'+new URLSearchParams({role:robotRole,identity:''}));
   if(current!==remoteCheckVersion)return;
   if(!check.ready)throw Error(check.issues.join(' '));
   if(!check.existing)throw Error('Chưa có file calibration cho tay robot này. Hãy hiệu chuẩn trong Calibration.');
   const verified=await calApi('/api/calibration-verify',{role:robotRole,expected_profile:check.profile});
   if(current!==remoteCheckVersion)return;
   if(!verified.matched)throw Error('Calibration không khớp motor. Hãy kiểm tra tay robot và hồ sơ trong Calibration.');
   remoteVerified=true;if(robotRole==='follower')remoteScan.disabled=false;else remoteAdvertise.disabled=false;
   remoteDeviceStatus.textContent='Đã xác nhận motor và calibration. Kết nối mạng vẫn đang phát triển.';
  }catch(e){if(current===remoteCheckVersion)remoteDeviceStatus.textContent=e.message}
  finally{if(current===remoteCheckVersion)remoteDeviceCheck.disabled=false}
 });
 document.querySelector('#open-remote-control').addEventListener('click',()=>{let saved='';try{saved=localStorage.getItem('skynex-remote-role')||''}catch{};if(saved==='controller'||saved==='host')setRemoteRole(saved);else {remoteRoles.forEach(button=>button.dataset.selected='false');remoteStatus.textContent='Chưa chọn máy cho phiên từ xa.'}remote.showModal();calApi('/api/remote-discovery',{action:'status'}).then(result=>{remoteAdvertising=result.active;remoteAdvertise.disabled=false;remoteAdvertise.textContent=remoteAdvertising?'Tắt tín hiệu':'Bật tín hiệu';remoteHostStatus.textContent=remoteAdvertising?'Đang phát tín hiệu tìm máy. Chưa thể điều khiển robot.':'Tín hiệu đang tắt.'}).catch(()=>{})});
 document.querySelectorAll('[data-close]').forEach(b=>b.addEventListener('click',()=>{if(b.dataset.close==='calibration-dialog'&&active()){sessionText.textContent='Hãy dừng calibration và chờ ngắt kết nối trước khi đóng.';return}document.getElementById(b.dataset.close).close()}));
 tele.addEventListener('close',()=>{if(viewer)viewer.stop();if(teleId)teleCommand('stop').catch(()=>{})});
})();
