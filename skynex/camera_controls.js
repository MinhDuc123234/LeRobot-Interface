(() => {
 const cards=[...document.querySelectorAll('[data-camera]')],toggle=document.querySelector('#camera-toggle'),summary=document.querySelector('#cameras-message');
 if(!toggle||!cards.length)return;
 const streams=new Map(),lastFrames=new Map();let busy=false, generation=0, modelContext=null;
 const activeCards=()=>cards.filter(card=>!card.hidden);
 const label=card=>card.dataset.cameraSource?.slice('observation.images.'.length)||card.dataset.camera;
 const key=(card,field)=>(modelContext?'robot-studio-model-camera-'+encodeURIComponent(modelContext)+'-'+encodeURIComponent(card.dataset.cameraSource):'robot-studio-camera-'+card.dataset.camera)+(field?'-'+field:'');
 const get=(k,fallback='')=>{try{return localStorage.getItem(k)??fallback}catch{return fallback}};
 const put=(k,v)=>{try{localStorage.setItem(k,v)}catch{}};
 function refreshToggle(){toggle.textContent=streams.size?'Tắt cả camera':'Bật cả camera';toggle.disabled=busy}
 function setStatus(card,on){let b=card.querySelector('.camera-badge');b.textContent=on?'Đang xem':'Chưa kiểm tra';b.classList.toggle('bg-emerald-500/10',on);b.classList.toggle('text-emerald-400',on);b.classList.toggle('bg-rose-500/10',!on);b.classList.toggle('text-rose-400',!on);card.classList.toggle('border-emerald-500/60',on);card.classList.toggle('border-rose-500/60',!on)}
 function stop(card){let s=streams.get(card);streams.delete(card);lastFrames.delete(card);if(s)s.getTracks().forEach(t=>t.stop());let v=card.querySelector('.camera-video');v.srcObject=null;v.classList.add('hidden');card.querySelector('.camera-placeholder').classList.remove('hidden');setStatus(card,false)}
 function sync(card){card.querySelector('.camera-select').disabled=busy}
 function transform(card){let a=Number(get(key(card,'angle'),'0'));if(![0,90,180,270].includes(a))a=0;let flip=get(key(card,'flip'),'false')==='true';card.querySelector('.camera-video').style.transform='rotate('+a+'deg) scaleX('+(flip?-1:1)+')';card.querySelector('.camera-angle').textContent=a+'°';card.querySelector('.camera-flip').setAttribute('aria-pressed',String(flip));card.querySelector('.camera-flip').style.color=flip?'#ffc174':''}
 async function list(){if(!navigator.mediaDevices?.enumerateDevices)return;let ds=(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==='videoinput');cards.forEach(c=>{let select=c.querySelector('.camera-select'),saved=get(key(c,'device'));select.replaceChildren(new Option('Mặc định của trình duyệt',''));ds.forEach((d,i)=>select.add(new Option(d.label||'Camera '+(i+1),d.deviceId)));if(ds.some(d=>d.deviceId===saved))select.value=saved;else if(saved){select.add(new Option('Thiết bị đã lưu không khả dụng',saved));select.value=saved}})}
 cards.forEach(card=>{
  let select=card.querySelector('.camera-select');
  sync(card);transform(card);
  select.addEventListener('change',async()=>{
   const chosen=select.value,previous=get(key(card,'device')),wasActive=streams.has(card);
   if(!streams.size){put(key(card,'device'),chosen);return}
   busy=true;refreshToggle();cards.forEach(sync);const current=generation;
   const message=card.querySelector('.camera-message');message.textContent='Đang đổi camera…';
   stop(card);
   try{await startOne(card,chosen,current);if(current===generation){put(key(card,'device'),chosen);message.textContent='Đã đổi camera.'}}
   catch(e){
    if(current===generation){
     select.value=previous;message.textContent='Không đổi được camera: '+(e.message||e.name)+'.';
     if(wasActive){try{await startOne(card,previous,current);message.textContent='Không đổi được camera; đã mở lại camera trước.'}
     catch{message.textContent='Không đổi được camera và không mở lại được camera trước.'}}
    }
   }finally{busy=false;cards.forEach(sync);refreshToggle();updateSummary()}
  });
  card.querySelector('.rotate-left').addEventListener('click',()=>{put(key(card,'angle'),String((Number(get(key(card,'angle'),'0'))+270)%360));transform(card)});
  card.querySelector('.rotate-right').addEventListener('click',()=>{put(key(card,'angle'),String((Number(get(key(card,'angle'),'0'))+90)%360));transform(card)});
  card.querySelector('.camera-flip').addEventListener('click',()=>{put(key(card,'flip'),String(get(key(card,'flip'),'false')!=='true'));transform(card)});
 });
 async function startOne(card,deviceId,current){
  const stream=await navigator.mediaDevices.getUserMedia({video:deviceId?{deviceId:{exact:deviceId}}:true,audio:false});
  if(current!==generation){stream.getTracks().forEach(t=>t.stop());throw Error('Đã hủy mở camera.')}
  streams.set(card,stream);const video=card.querySelector('.camera-video');video.srcObject=stream;
  try{await video.play()}catch(e){if(streams.get(card)===stream)stop(card);throw e}
  if(current!==generation||streams.get(card)!==stream){if(streams.get(card)===stream)stop(card);throw Error('Đã hủy mở camera.')}
  video.classList.remove('hidden');card.querySelector('.camera-placeholder').classList.add('hidden');setStatus(card,true);
  stream.getVideoTracks().forEach(track=>track.addEventListener('ended',()=>{if(streams.get(card)===stream){stop(card);sync(card);refreshToggle();updateSummary();card.querySelector('.camera-message').textContent='Camera đã ngắt.'}}));
 }
 function updateSummary(){summary.textContent=streams.size?'Đang hiển thị '+streams.size+'/'+activeCards().length+' camera.':'Đã tắt camera.'}
 toggle.addEventListener('click',async()=>{
  if(busy)return;
  if(streams.size){generation++;cards.forEach(stop);cards.forEach(sync);summary.textContent='Đã tắt camera.';refreshToggle();return}
  if(!navigator.mediaDevices?.getUserMedia){summary.textContent='Trình duyệt không hỗ trợ camera hoặc trang không phải localhost.';return}
  busy=true;let run=++generation;refreshToggle();cards.forEach(sync);summary.textContent='Đang mở camera…';
  for(const card of activeCards()){
   if(run!==generation)break;
   let message=card.querySelector('.camera-message'),select=card.querySelector('.camera-select');message.textContent='';
   try{
    await startOne(card,select.value,run);
    message.textContent='Hình camera dùng để xem và gửi vào model khi chạy.';
   }catch(e){if(run===generation)message.textContent='Không mở được camera: '+(e.message||e.name)}
  }
  if(run===generation){try{await list()}catch{}updateSummary()}
  busy=false;cards.forEach(sync);refreshToggle();
 });
 function stopAll(){generation++;cards.forEach(stop);cards.forEach(sync);summary.textContent='Đã tắt camera.';refreshToggle()}
 window.robotStudioStopModelCameras=stopAll;
 window.robotStudioSetModelCameras=(inputs,checkpoint)=>{
  stopAll();
  if(!Array.isArray(inputs)||inputs.length<1||inputs.length>cards.length)throw Error('Model phải có từ 1 đến 3 camera được hỗ trợ.');
  if(inputs.some(input=>!input||typeof input.source!=='string'||!input.source.startsWith('observation.images.')||typeof input.policy!=='string')||new Set(inputs.map(input=>input.source)).size!==inputs.length)throw Error('Tên camera trong checkpoint không hợp lệ hoặc bị trùng.');
  modelContext=checkpoint;const roles={};
  cards.forEach((card,index)=>{
   const input=inputs[index];card.hidden=!input;card.style.display=input?'':'none';
   if(!input){delete card.dataset.cameraSource;return}
   card.dataset.cameraSource=input.source;roles[input.source]=card.dataset.camera;
   const name=input.source.slice('observation.images.'.length),policy=input.policy.slice('observation.images.'.length);
   card.querySelector('.camera-name').textContent=name;
   card.querySelector('.camera-view').textContent=policy!==name?policy:'';
   card.querySelector('.camera-separator').style.display=policy!==name?'':'none';
   card.querySelector('.camera-select').setAttribute('aria-label','Chọn camera '+name);
   card.querySelector('.camera-select').value=get(key(card,'device'));
   card.querySelector('.camera-message').textContent='Chọn đúng thiết bị cho góc camera này.';
   transform(card);
  });
  const names=document.querySelector('.camera-role-list');if(names)names.textContent=inputs.map(input=>input.source.slice('observation.images.'.length)).join(' / ');
  list().catch(()=>{});return roles;
 };
 window.robotStudioCameraLabel=role=>cards.find(card=>card.dataset.camera===role)?.dataset.cameraSource?.slice('observation.images.'.length)||role;
 window.robotStudioConfigureCameras=async({width,height,fps})=>{
  if(!Number.isInteger(width)||width<160||width>1920||!Number.isInteger(height)||height<120||height>1080||!Number.isInteger(fps)||fps<1||fps>60)throw Error('Cấu hình độ phân giải hoặc FPS camera không hợp lệ.');
  const applied=[];
  try{
   for(const card of cards){
    const track=streams.get(card)?.getVideoTracks()[0];if(!track)continue;
    if(typeof track.applyConstraints!=='function')throw Error('Trình duyệt không hỗ trợ điều chỉnh camera '+label(card)+'.');
    const previous=track.getConstraints?.()||{};await track.applyConstraints({width:{ideal:width},height:{ideal:height},frameRate:{ideal:fps}});applied.push({track,previous,role:card.dataset.camera});
   }
  }catch(e){for(const item of applied)try{await item.track.applyConstraints(item.previous)}catch{}throw Error('Không áp dụng được cài đặt camera: '+(e.message||e.name));}
  const actual=applied.map(({track,role})=>{const s=track.getSettings();return {role,width:s.width??null,height:s.height??null,fps:s.frameRate??null}});
  summary.textContent='Camera thực tế: '+actual.map(c=>(window.robotStudioCameraLabel(c.role))+' '+(c.width??'?')+'×'+(c.height??'?')+' · '+(c.fps==null?'?':Math.round(c.fps))+' FPS').join(' | ');
  return actual;
 };
 window.robotStudioCameraFrames=()=>{
  const images={},deviceIds=new Set();
  for(const card of cards){
   if(!streams.has(card))continue;
   const video=card.querySelector('.camera-video'),stream=streams.get(card),track=stream.getVideoTracks()[0];
   if(!track||track.readyState!=='live'||track.muted||video.paused||video.readyState<2||!video.videoWidth||!video.videoHeight)throw Error('Camera '+label(card)+' chưa sẵn sàng.');
   const previous=lastFrames.get(card),now=performance.now();
   if(!previous||video.currentTime!==previous.time)lastFrames.set(card,{time:video.currentTime,changed:now});
   else if(now-previous.changed>1000)throw Error('Hình camera '+label(card)+' không còn cập nhật.');
   const device=track.getSettings().deviceId;if(device&&deviceIds.has(device))throw Error('Các vai trò camera phải dùng thiết bị khác nhau.');if(device)deviceIds.add(device);
   const canvas=document.createElement('canvas'),angle=Number(get(key(card,'angle'),'0')),flip=get(key(card,'flip'),'false')==='true';
   const rotated=angle===90||angle===270;canvas.width=rotated?video.videoHeight:video.videoWidth;canvas.height=rotated?video.videoWidth:video.videoHeight;
   const ctx=canvas.getContext('2d');ctx.translate(canvas.width/2,canvas.height/2);ctx.rotate(angle*Math.PI/180);ctx.scale(flip?-1:1,1);
   ctx.drawImage(video,-video.videoWidth/2,-video.videoHeight/2,video.videoWidth,video.videoHeight);images[card.dataset.camera]=canvas.toDataURL('image/jpeg',.95).split(',')[1];
  }
  return images;
 };
 document.addEventListener('robot-studio-stop-cameras',stopAll);
 window.addEventListener('pagehide',stopAll);
 list().catch(()=>{});
})();
