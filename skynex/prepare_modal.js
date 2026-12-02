(()=>{
 const dialog=document.querySelector('#prepare-dialog'),select=document.querySelector('#modal-checkpoint');
 const warnings=document.querySelector('#modal-warnings'),errorBox=document.querySelector('#modal-run-error'),run=document.querySelector('#modal-run'),stop=document.querySelector('#modal-stop'),back=document.querySelector('#modal-back'),exportButton=document.querySelector('#modal-export'),status=document.querySelector('#modal-run-status');
 let model=null,loadVersion=0;
 function clearError(){warnings.replaceChildren();errorBox.hidden=true}
 function warning(text){let li=document.createElement('li');li.textContent=text;warnings.append(li)}
 const progress=window.createInferenceProgress(dialog.querySelector('.prepare-policy'));
 const settings=window.createInferenceSettings(dialog.querySelector('.prepare-policy'));
 const charts=window.createInferenceCharts(dialog.querySelector('#camera-section'));
 const controller=window.createInferenceController({status:text=>status.textContent=text,onProgress:session=>{progress.update(session);charts.add(session);stop.textContent=['stopping','returning'].includes(session.state)?'Dừng ngay':'Dừng model'},onFinish:error=>{if(error&&dialog.open){clearError();warning(error);errorBox.hidden=false;progress.update({state:'error',message:error})}stop.hidden=true;run.disabled=false;select.disabled=false}});
 function update(){
  const cp=model?.checkpoints.find(c=>c.path===select.value),type=cp?.policy?.toLowerCase();
  document.querySelector('#modal-prompt-hint').textContent=type==='multi_task_dit'?'Nhập mô tả tác vụ giống dữ liệu dùng để huấn luyện model.':type==='act'||type==='smolvla'?'':'Chưa xác định cách policy sử dụng prompt.';
  settings.checkpoint(model,select.value);
  clearError();
 }
 select.addEventListener('change',update);
 window.openPrepare=async(id,checkpoint)=>{
  model=null;const version=++loadVersion;progress.reset();charts.reset();exportButton.hidden=true;dialog.classList.remove('inference-active');back.hidden=true;document.querySelector('#prepare-dialog-title').textContent='Chuẩn bị chạy';document.querySelector('#modal-model-name').textContent='Đang tải model…';document.querySelector('#modal-prompt').value='';document.querySelector('#modal-duration').value='60';select.replaceChildren(new Option('Đang tải…',''));clearError();status.textContent='';dialog.showModal();
  try{
   const response=await fetch('/api/models');if(!response.ok)throw Error('Không đọc được thư viện model.');
   const models=await response.json();if(version!==loadVersion||!dialog.open)return;
   model=models.find(m=>m.id===id);
   if(!model)throw Error('Không tìm thấy model trong thư viện.');
   document.querySelector('#modal-model-name').textContent=model.name;select.replaceChildren();
   if(!model.checkpoints.length)select.add(new Option('Không tìm thấy checkpoint',''));
   model.checkpoints.forEach(c=>select.add(new Option(c.name+' · '+c.policy,c.path)));
   if(model.checkpoints.some(c=>c.path===checkpoint))select.value=checkpoint;
   update();
  }catch(e){if(version!==loadVersion||!dialog.open)return;document.querySelector('#modal-model-name').textContent=e.message;select.replaceChildren(new Option('Không có checkpoint',''))}
 };
 run.addEventListener('click',async()=>{
  let selectedSettings;
  try{selectedSettings=settings.values()}catch(e){clearError();warning(e.message);errorBox.hidden=false;return}
  const version=loadVersion;run.disabled=true;stop.hidden=false;back.hidden=true;exportButton.hidden=true;select.disabled=true;clearError();dialog.classList.add('inference-active');document.querySelector('#prepare-dialog-title').textContent='Theo dõi chạy model';progress.begin(document.querySelector('#modal-duration').valueAsNumber);charts.begin();
  try{await controller.start(model,select.value,document.querySelector('#modal-duration').valueAsNumber,document.querySelector('#modal-prompt').value,selectedSettings)}
  catch(e){if(version===loadVersion&&dialog.open){progress.update({state:'error',message:e.message});warning(e.message);errorBox.hidden=false;errorBox.scrollIntoView({block:'nearest'})}}
  finally{run.disabled=false;stop.hidden=true;select.disabled=false;if(version===loadVersion&&dialog.open){back.hidden=false;exportButton.hidden=!charts.hasData()}}
 });
 back.addEventListener('click',()=>{dialog.classList.remove('inference-active');document.querySelector('#prepare-dialog-title').textContent='Chuẩn bị chạy';back.hidden=true;exportButton.hidden=true;progress.reset();charts.reset();clearError();status.textContent=''});
 exportButton.addEventListener('click',async()=>{exportButton.disabled=true;try{await charts.save()}catch(e){charts.error(e.message)}finally{exportButton.disabled=false}});
 stop.addEventListener('click',()=>{status.textContent='Đang dừng model…';progress.update({state:'stopping',message:'Đang dừng model…'});stop.textContent='Dừng ngay';controller.stop()});
 const close=()=>dialog.close();
 document.querySelector('#prepare-close').addEventListener('click',close);document.querySelector('#prepare-cancel').addEventListener('click',close);
 dialog.addEventListener('close',()=>{loadVersion++;controller.stop(true);document.dispatchEvent(new Event('robot-studio-stop-cameras'))});
})();
