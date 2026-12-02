(()=>{
 const $=s=>document.querySelector(s),params=new URLSearchParams(location.search),id=params.get('model'),checkpoint=params.get('checkpoint'),select=$('#prepare-checkpoint'),warnings=$('#prepare-warnings'),errorBox=$('#prepare-run-error'),run=$('#prepare-run'),stop=$('#prepare-stop'),back=$('#prepare-back'),exportButton=$('#prepare-export'),page=$('.prepare-page'),status=$('#prepare-run-status');
 let model=null;
 function clearError(){warnings.replaceChildren();errorBox.hidden=true}
 function warn(text){const li=document.createElement('li');li.textContent='• '+text;warnings.append(li)}
 const progress=window.createInferenceProgress($('#prepare-checkpoint').closest('section'));
 const settings=window.createInferenceSettings($('#prepare-checkpoint').closest('section'));
 const charts=window.createInferenceCharts($('#camera-section'));
 const controller=window.createInferenceController({status:text=>status.textContent=text,onProgress:session=>{progress.update(session);charts.add(session);stop.textContent=['stopping','returning'].includes(session.state)?'Dừng ngay':'Dừng model'},onFinish:error=>{if(error){clearError();warn(error);errorBox.hidden=false;progress.update({state:'error',message:error})}stop.hidden=true;run.disabled=false;select.disabled=false}});
 async function load(){
  try{
   const response=await fetch('/api/models');if(!response.ok)throw Error('Không đọc được thư viện model.');
   const models=await response.json();model=models.find(m=>m.id===id);
   if(!model)throw Error('Không tìm thấy model trong thư viện.');
   $('#prepare-model-name').textContent=model.name;select.replaceChildren();
   if(!model.checkpoints.length)select.add(new Option('Không tìm thấy checkpoint',''));
   model.checkpoints.forEach(c=>select.add(new Option(c.name+' · '+c.policy,c.path)));
   if(model.checkpoints.some(c=>c.path===checkpoint))select.value=checkpoint;
   function update(){const cp=model.checkpoints.find(c=>c.path===select.value),type=cp?.policy?.toLowerCase();$('#prompt-hint').textContent=type==='multi_task_dit'?'Nhập mô tả tác vụ giống dữ liệu dùng để huấn luyện model.':type==='act'||type==='smolvla'?'':'Chưa xác định cách policy sử dụng prompt.';settings.checkpoint(model,select.value);clearError()}
   select.addEventListener('change',update);update();
  }catch(e){$('#prepare-model-name').textContent=e.message;select.replaceChildren(new Option('Không có checkpoint',''))}
 }
 run.addEventListener('click',async()=>{
  let selectedSettings;
  try{selectedSettings=settings.values()}catch(e){clearError();warn(e.message);errorBox.hidden=false;return}
  run.disabled=true;stop.hidden=false;back.hidden=true;exportButton.hidden=true;select.disabled=true;clearError();page.classList.add('inference-active');progress.begin($('#prepare-duration').valueAsNumber);charts.begin();
  try{await controller.start(model,select.value,$('#prepare-duration').valueAsNumber,$('#prepare-prompt').value,selectedSettings)}
  catch(e){progress.update({state:'error',message:e.message});warn(e.message);errorBox.hidden=false;errorBox.scrollIntoView({block:'nearest'})}
  finally{run.disabled=false;stop.hidden=true;select.disabled=false;back.hidden=false;exportButton.hidden=!charts.hasData()}
 });
 back.addEventListener('click',()=>{page.classList.remove('inference-active');back.hidden=true;exportButton.hidden=true;progress.reset();charts.reset();clearError();status.textContent=''});
 exportButton.addEventListener('click',async()=>{exportButton.disabled=true;try{await charts.save()}catch(e){charts.error(e.message)}finally{exportButton.disabled=false}});
 stop.addEventListener('click',()=>{status.textContent='Đang dừng model…';progress.update({state:'stopping',message:'Đang dừng model…'});stop.textContent='Dừng ngay';controller.stop()});
 fetch('/api/system').then(r=>r.json()).then(s=>$('#system').textContent='LeRobot '+s.lerobot+' · Python '+s.python).catch(()=>$('#system').textContent='Không đọc được môi trường');
 load();
})();
