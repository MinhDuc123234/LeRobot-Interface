(()=>{
 const css=document.createElement('style');css.textContent=`
 .advanced-settings{margin-top:16px;border:1px solid #334058;border-radius:10px;background:#0c1629}.advanced-settings summary{display:flex;align-items:center;justify-content:space-between;cursor:pointer;list-style:none;padding:12px 14px;color:#e1e7fa;font-size:13px;font-weight:600}.advanced-settings summary::-webkit-details-marker{display:none}.advanced-settings summary::after{content:'+';color:#ffc174;font-size:20px;line-height:1}.advanced-settings[open] summary::after{content:'−'}.advanced-content{padding:0 14px 14px}.advanced-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.advanced-field{display:flex;flex-direction:column;gap:5px;color:#c4cce0;font-size:11px}.advanced-field input,.advanced-field select{width:100%;border:1px solid #34425c;border-radius:7px;padding:8px;background:#101b30;color:#e1e7fa;font-size:13px}.advanced-field small,.advanced-note{font-size:10px;color:#a4b1c5;line-height:1.4}.advanced-wide{grid-column:1/-1}.advanced-subtitle{margin:14px 0 8px;font-size:11px;color:#ffc174;letter-spacing:.06em}.advanced-reset{margin-top:13px;border:1px solid #465771;border-radius:7px;padding:7px 11px;background:#202d43;color:#e4eafa;font-size:11px;cursor:pointer}@media(max-width:650px){.advanced-grid{grid-template-columns:1fr 1fr}}
 .advanced-settings,.advanced-settings input,.advanced-settings select,.advanced-settings option,.advanced-settings button{font-family:Arial,"Segoe UI",sans-serif}
 `;document.head.append(css);
 window.createInferenceSettings=anchor=>{
  const panel=document.createElement('details');panel.className='advanced-settings';
  panel.innerHTML=`<summary>Cài đặt khác</summary><div class="advanced-content"><p class="advanced-note">Cấu hình dùng cho phiên này, không sửa file model. Camera có thể không đạt đúng thông số yêu cầu.</p><div class="advanced-subtitle">THIẾT BỊ VÀ NHỊP CHẠY</div><div class="advanced-grid"><label class="advanced-field advanced-wide">Thiết bị xử lý<select data-field="device"><option value="">Đang nhận diện…</option></select><small data-hint="devices">CPU hoặc GPU khả dụng trong môi trường chạy.</small></label><label class="advanced-field">Nhịp điều khiển (FPS)<input data-field="fps" type="number" min="1" max="60" step="1" value="30"></label><label class="advanced-field">Giới hạn mỗi lệnh<input data-field="limit" type="number" min="0.1" max="180" step="0.1" placeholder="Không giới hạn"><small>Độ với khớp; đơn vị 0–100 với tay gắp.</small></label><label class="advanced-field">Tốc độ thu về<input data-field="return_speed" type="number" min="1" max="60" step="1" value="50"><small>Độ/giây; tay gắp: đơn vị/giây.</small></label></div><div class="advanced-subtitle">CAMERA · MỤC TIÊU CHUNG</div><div class="advanced-grid"><label class="advanced-field">Rộng (px)<input data-field="width" type="number" min="160" max="1920" step="1" value="640"></label><label class="advanced-field">Cao (px)<input data-field="height" type="number" min="120" max="1080" step="1" value="480"></label><label class="advanced-field">FPS camera<input data-field="camera_fps" type="number" min="1" max="60" step="1" value="30"></label></div><p class="advanced-note">Chọn thiết bị và xoay/lật tại thẻ camera bên dưới.</p><div data-area="act" hidden><div class="advanced-subtitle">ACTION · ACT</div><div class="advanced-grid"><label class="advanced-field">Số bước action<input data-field="steps" type="number" min="1" step="1"><small data-hint="steps"></small></label><label class="advanced-field">Hệ số làm mượt<input data-field="ensemble" type="number" min="-1" max="1" step="0.001" placeholder="Tắt"><small>Để trống để tắt; khi bật cần 1 bước action.</small></label></div></div><p class="advanced-note" data-hint="policy">Đang đọc checkpoint…</p><button class="advanced-reset" type="button">Khôi phục mặc định</button></div>`;
  anchor.append(panel);
  const field=name=>panel.querySelector('[data-field="'+name+'"]'),hint=name=>panel.querySelector('[data-hint="'+name+'"]');
  for(const name of ['fps','return_speed','width','height','camera_fps','steps'])field(name).required=true;
  let options=null,devices=null,version=0,loadError='',cameraRoles=null;
  async function read(url,body){const response=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});const data=await response.json();if(!response.ok)throw Error(data.error||'Không đọc được cài đặt.');return data}
  function setDefaults(){
   field('fps').value='30';field('limit').value='';field('return_speed').value='50';field('width').value='640';field('height').value='480';field('camera_fps').value='30';
   if(devices?.length)field('device').value=(devices.find(d=>d.kind==='gpu')||devices[0]).id;
   if(options?.action_supported){field('steps').value=options.action_steps;field('steps').max=options.chunk_size;field('ensemble').value=options.ensemble??'';hint('steps').textContent='Checkpoint: '+options.action_steps+' bước · tối đa '+options.chunk_size+'.'}
  }
  panel.querySelector('.advanced-reset').addEventListener('click',setDefaults);
  read('/api/inference-devices').then(list=>{
   if(!Array.isArray(list)||!list.length)throw Error('Không tìm thấy thiết bị xử lý.');devices=list;field('device').replaceChildren();
   list.forEach(d=>field('device').add(new Option((d.kind==='gpu'?'GPU — ':'CPU — ')+d.name+(d.kind==='gpu'?' · '+d.memory_gb+' GB · '+d.id:''),d.id)));
   field('device').value=(list.find(d=>d.kind==='gpu')||list[0]).id;hint('devices').textContent='Thiết bị được nhận diện trong môi trường chạy model.';
  }).catch(e=>{hint('devices').textContent=e.message;field('device').replaceChildren(new Option('Không nhận diện được thiết bị',''))});
  return {
   async checkpoint(model,path){
    const current=++version;options=null;cameraRoles=null;loadError='';window.robotStudioStopModelCameras?.();panel.querySelector('[data-area="act"]').hidden=true;hint('policy').textContent='Đang đọc checkpoint…';
    if(!model||!path){hint('policy').textContent='Chưa chọn checkpoint.';return}
    try{const data=await read('/api/inference-options',{id:model.id,path});if(current!==version)return;
     cameraRoles=window.robotStudioSetModelCameras(data.camera_inputs,path);options=data;panel.querySelector('[data-area="act"]').hidden=!data.action_supported;hint('policy').textContent=data.action_supported?'Thông số action mặc định lấy từ checkpoint.':'Policy này dùng cài đặt action của checkpoint.';setDefaults()}
    catch(e){if(current===version){loadError=e.message;hint('policy').textContent='Không đọc được checkpoint: '+e.message}}
   },
   values(){
    if(!devices||!field('device').value)throw Error('Chưa nhận diện được thiết bị xử lý.');
    if(loadError)throw Error('Không đọc được cài đặt checkpoint: '+loadError);
    if(!options)throw Error('Đang đọc cài đặt checkpoint.');
    if(options.robot_compatibility?.status==='incompatible')throw Error('Checkpoint không tương thích định dạng SO-101.');
    for(const input of panel.querySelectorAll('input'))if((input!==field('steps')||options.action_supported)&&!input.checkValidity())throw Error('Kiểm tra lại giá trị trong Cài đặt khác.');
    const steps=options.action_supported?field('steps').valueAsNumber:null,ensemble=options.action_supported&&field('ensemble').value!==''?field('ensemble').valueAsNumber:null;
    if(ensemble!==null&&steps!==1)throw Error('Làm mượt ACT yêu cầu số bước action bằng 1.');
    if(!cameraRoles)throw Error('Chưa đọc được camera của checkpoint.');
    return {device:field('device').value,fps:field('fps').valueAsNumber,max_relative_target:field('limit').value===''?null:field('limit').valueAsNumber,return_speed:field('return_speed').valueAsNumber,action_steps:steps,ensemble,camera_roles:cameraRoles,camera:{width:field('width').valueAsNumber,height:field('height').valueAsNumber,fps:field('camera_fps').valueAsNumber}};
   }
  };
 };
})();
