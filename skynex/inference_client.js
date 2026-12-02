(()=>{
 const style=document.createElement('style');style.textContent=`
 .inference-progress{padding:20px 22px;border:1px solid #735b31;border-radius:14px;background:linear-gradient(120deg,#2b251b,#171e2e);color:#ffd49b}
 .inference-progress[hidden]{display:none}.inference-progress-heading{display:flex;align-items:center;justify-content:space-between;gap:20px}.inference-eyebrow,.inference-caption{font-size:10px;letter-spacing:.13em;font-weight:700;color:#c5ac86}.inference-title{display:block;font-size:20px;color:#ffcf82;margin-top:5px}.inference-detail{font-size:12px;color:#c9c3b7;margin-top:6px}.inference-clock{text-align:right;white-space:nowrap}.inference-timer{display:block;color:#fff1d8;font-size:32px;line-height:1.25;font-variant-numeric:tabular-nums;letter-spacing:.02em}.inference-track{height:4px;border-radius:99px;background:#5d503c;overflow:hidden;margin-top:16px}.inference-bar{height:100%;background:#ffc174;border-radius:99px;transition:width .1s linear}
 .inference-progress[data-state=running]{border-color:#286b59;background:linear-gradient(120deg,#132b2d,#121d30)}.inference-progress[data-state=running] .inference-title{color:#82dfb9}.inference-progress[data-state=running] .inference-bar{background:#74d8ab}.inference-progress[data-state=error]{border-color:#9a5057;background:#301c28}.inference-progress[data-state=error] .inference-title{color:#ffb4ab}
 .inference-active .inference-config,.inference-active .inference-help,.inference-active #camera-section>div:nth-child(2),.inference-active #camera-section article>div:last-child,.inference-active .inference-run-button{display:none!important}
 .inference-active #camera-section article{border-color:#344560}.inference-active #camera-section .aspect-video{max-height:none!important}.inference-active #camera-section .grid{gap:12px}.inference-active .inference-stop-button{background:#bf434c;color:#fff;font-weight:600;padding:10px 20px}.inference-back-button{border:1px solid #42516b;border-radius:8px;padding:9px 16px;color:#dae2fd;background:#202d43;font-size:13px}
 @media(max-width:600px){.inference-progress-heading{align-items:flex-start;flex-direction:column}.inference-clock{text-align:left}.inference-timer{font-size:26px}}
 `;document.head.append(style);
 const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 async function api(path,body){
  const response=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
  const data=await response.json();if(!response.ok)throw Error(data.error||'Không kết nối được máy chủ.');return data;
 }
 const roles={cam_head:'head',head:'head',camera1:'head',cam_wrist:'wrist',wrist:'wrist',camera2:'wrist',cam_side:'side',side:'side',camera3:'side'};
 window.createInferenceProgress=(anchor)=>{
  const panel=document.createElement('section');panel.hidden=true;
  panel.className='inference-progress';panel.setAttribute('aria-label','Tiến trình chạy model');
  const heading=document.createElement('div'),label=document.createElement('div'),eyebrow=document.createElement('div'),title=document.createElement('strong'),detail=document.createElement('div'),clock=document.createElement('div'),caption=document.createElement('div'),timer=document.createElement('strong'),track=document.createElement('div'),bar=document.createElement('div');
  heading.className='inference-progress-heading';eyebrow.className='inference-eyebrow';eyebrow.textContent='PHIÊN INFERENCE';title.className='inference-title';detail.className='inference-detail';clock.className='inference-clock';caption.className='inference-caption';caption.textContent='THỜI GIAN ĐÃ CHẠY';timer.className='inference-timer';track.className='inference-track';bar.className='inference-bar';
  label.append(eyebrow,title,detail);clock.append(caption,timer);heading.append(label,clock);track.append(bar);panel.append(heading,track);anchor.before(panel);
  let duration=0,elapsed=0,updated=0,state='idle',lastReported=null;
  const format=n=>{n=Math.max(0,Math.floor(n));return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')};
  function draw(){
   if(panel.hidden)return;
   const value=state==='running'?Math.min(duration,elapsed+(performance.now()-updated)/1000):elapsed;
   timer.textContent=format(value)+' / '+format(duration);
   bar.style.width=(duration?Math.min(100,value/duration*100):0)+'%';
  }
  setInterval(draw,100);
  return {
   reset(){panel.hidden=true;state='idle'},
   begin(seconds){duration=Number.isFinite(seconds)&&seconds>0?seconds:0;elapsed=0;lastReported=null;updated=performance.now();state='loading';panel.hidden=false;panel.dataset.state=state;title.textContent='Đang chuẩn bị';detail.textContent='Đang kiểm tra model và camera…';draw()},
   update(session){
    if(state==='running'&&session.state!=='running')elapsed=Math.min(duration,elapsed+(performance.now()-updated)/1000);
    const nextElapsed=Number.isFinite(session.elapsed)?Math.min(duration,session.elapsed):null;
    if(nextElapsed!==null&&(session.state!=='running'||state!=='running'||nextElapsed!==lastReported)){elapsed=session.state==='running'?nextElapsed:Math.max(elapsed,nextElapsed);updated=performance.now();lastReported=nextElapsed}
    state=session.state;
    panel.dataset.state=state;
    title.textContent=({loading:'Đang nạp model',connecting:'Đang kết nối robot',waiting:'Đang chờ camera',running:'Robot đang thực hiện',returning:'Đang thu robot',stopping:'Đang dừng',stopped:'Phiên đã kết thúc',error:'Phiên model gặp lỗi'})[state]||'Đang chuẩn bị';
    detail.textContent=session.message||'';draw();
   }
  };
 };
 window.createInferenceController=({status,onFinish,onProgress=()=>{}})=>{
  let id=null,stopRequested=false,abortRequested=false;
  async function stop(abort=false){
   stopRequested=true;abortRequested ||= abort;
   if(id)try{await api('/api/inference-stop',{id,abort})}catch{}
  }
  async function start(model,checkpoint,duration,prompt,settings={}){
   if(id)throw Error('Model đang chạy.');
   stopRequested=false;abortRequested=false;
   const fps=settings.fps??30;
   if(!Number.isInteger(duration)||duration<1||duration>3600)throw Error('Thời gian chạy phải từ 1 đến 3600 giây.');
   if(!Number.isInteger(fps)||fps<1||fps>60)throw Error('FPS phải là số nguyên từ 1 đến 60.');
   if(!model||!model.checkpoints.some(c=>c.path===checkpoint))throw Error('Chưa có checkpoint hợp lệ.');
   const selected=model.checkpoints.find(c=>c.path===checkpoint);
   if(selected.policy?.toLowerCase()==='smolvla'&&!prompt.trim())throw Error('Nhập prompt cho model SmolVLA.');
   status('Đang kiểm tra checkpoint và camera…');
   const check=await api('/api/validate-checkpoint',{id:model.id,path:checkpoint,camera_roles:settings.camera_roles});
   if(stopRequested){onProgress({state:'stopped',message:'Đã hủy trước khi chạy model.'});onFinish(null);return}
   if(!check.weights_present)throw Error('Không tìm thấy file model.safetensors.');
   if(settings.camera){const actual=await window.robotStudioConfigureCameras(settings.camera);if(stopRequested){onProgress({state:'stopped',message:'Đã hủy trước khi chạy model.'});onFinish(null);return}status('Camera: '+actual.map(c=>(window.robotStudioCameraLabel?.(c.role)||c.role)+' '+(c.width??'?')+'×'+(c.height??'?')+' · '+(c.fps==null?'?':Math.round(c.fps))+' FPS').join(' | '));}
   const images=window.robotStudioCameraFrames();
   for(const name of check.images){const role=check.camera_roles?.[name]||roles[name.split('.').pop().toLowerCase()];if(!role)throw Error('Chưa biết cách gán camera cho '+name+'.');if(!images[role])throw Error('Hãy bật camera '+(window.robotStudioCameraLabel?.(role)||role)+' trước khi chạy.')}
   if(!check.images.length)throw Error('Model chưa khai báo camera được hỗ trợ.');
   const {camera,fps:unusedFps,...serverSettings}=settings;
   const result=await api('/api/inference-start',{id:model.id,path:checkpoint,duration,prompt,fps,settings:serverSettings});id=result.id;
   if(stopRequested)await stop(abortRequested);
   try{
    let session=null,nextPoll=0;
    while(id){
     const tick=performance.now();
     if(!session||tick>=nextPoll){
      session=await api('/api/inference-session');nextPoll=performance.now()+200;
      if(session.id!==id)throw Error('Phiên model đã thay đổi.');
      onProgress(session);
      status(session.message||'Đang chạy model…');
      if(['stopped','error'].includes(session.state)){
       const error=session.state==='error'?session.message:null;id=null;onFinish(error);return;
      }
     }
     if(['waiting','running'].includes(session.state)&&!stopRequested){
      const frame=window.robotStudioCameraFrames();
      for(const role of session.cameras||[])if(!frame[role])throw Error('Camera '+(window.robotStudioCameraLabel?.(role)||role)+' đã ngắt.');
      try{await api('/api/inference-frame',{id,images:frame})}
      catch(e){
       const latest=await api('/api/inference-session');
       if(latest.id!==id||!['returning','stopping','stopped','error'].includes(latest.state))throw e;
       session=latest;nextPoll=0;
      }
     }
     await sleep(Math.max(0,(session.state==='running'||session.state==='waiting'?1000/fps:200)-(performance.now()-tick)));
    }
   }catch(e){await stop(true);id=null;onFinish(e.message)}
  }
  window.addEventListener('pagehide',()=>{if(id)navigator.sendBeacon('/api/inference-stop',new Blob([JSON.stringify({id,abort:true})],{type:'application/json'}))});
  return {start,stop};
 };
})();
