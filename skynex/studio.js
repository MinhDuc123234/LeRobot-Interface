(()=>{
const $=s=>document.querySelector(s),el=(t,c,v)=>{let x=document.createElement(t);x.className=c;if(v!=null)x.textContent=v;return x};
function notice(t,e=false){let n=$('#notice');n.textContent=t;n.className='p-space-md rounded-lg '+(e?'bg-error-container text-on-error-container':'bg-surface-container text-on-surface')}
async function api(u,p){let r=await fetch(u,p?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)}:{}),d=await r.json();if(!r.ok){const e=Error(d.error);e.status=r.status;throw e}return d}
let models=[],lelabSource=null,lelabSourceLoaded=false;
function render(){
 let studioBox=$('#models'),lelabBox=$('#lelab-models');studioBox.replaceChildren();lelabBox.replaceChildren();let q=$('#modelSearchInput').value.toLowerCase().trim();
 let found=models.filter(m=>(m.name+' '+m.path+' '+m.source+' '+m.checkpoints.map(c=>c.policy).join(' ')).toLowerCase().includes(q));
 let studioCount=found.filter(m=>m.origin!=='lelab').length,lelabCount=found.length-studioCount;
 $('#empty').hidden=!!studioCount;$('#lelab-empty').hidden=!!lelabCount;
 $('#studio-model-count').textContent=studioCount+' model';$('#lelab-model-count').textContent=lelabCount+' model';

 for(let m of found){
  let card=el('article','model-card flex flex-col justify-between p-space-md rounded-xl bg-surface-container-low hover:bg-surface-container/70 transition-all duration-200 group');
  card.innerHTML='<div class="flex flex-col gap-space-md"><div class="flex items-start justify-between gap-space-sm"><div class="flex flex-col gap-1 min-w-0"><h3 class="name font-headline-sm text-body-lg font-medium text-on-surface tracking-tight break-all mt-1"></h3><span class="source font-label-sm text-label-sm text-outline font-mono break-all"></span></div></div><p class="path font-body-sm text-body-sm text-on-surface-variant break-all"></p><div class="state p-space-sm rounded-lg bg-surface-container-lowest font-body-sm text-body-sm leading-relaxed text-on-surface-variant"></div></div><div class="model-actions pt-space-sm mt-space-sm bg-surface-container-low"><select aria-label="Chọn checkpoint" class="w-full max-w-[200px] bg-surface-container-highest/60 text-on-surface font-label-sm text-label-sm px-2.5 py-1.5 rounded-lg font-mono"></select><button type="button" class="prepare-button ml-auto inline-flex items-center gap-1.5 px-space-md py-1.5 rounded-lg bg-primary text-on-primary font-label-md text-label-md shrink-0">Chuẩn bị chạy</button></div>';
  if(m.origin!=='lelab'){const remove=el('button','model-remove','');remove.type='button';remove.setAttribute('aria-label','Xóa '+m.name+' khỏi thư viện');remove.innerHTML='<span class="material-symbols-outlined text-[18px]">delete</span>';remove.addEventListener('click',()=>openRemoveDialog(m));card.querySelector('.name').parentElement.parentElement.append(remove)}
  card.querySelector('.name').textContent=m.name;card.querySelector('.source').textContent=m.source;card.querySelector('.path').textContent=m.path||'Chưa tìm thấy checkpoint trên máy';
  const state=card.querySelector('.state');
  const checkedPaths=new Set();
  function showAudit(){
   state.replaceChildren();
   if(!checkedPaths.has(select.value)){state.dataset.result='';state.textContent='—';return}
   state.dataset.result='missing';
   if(!m.exists){state.textContent=m.origin==='lelab'?'Chưa tìm thấy model trong cache hoặc thư mục LeLab.':'Thư mục không còn tồn tại';return}
   if(!m.checkpoints.length){state.textContent='Không tìm thấy checkpoint hợp lệ';return}
   const cp=m.checkpoints.find(c=>c.path===select.value);
   if(!Array.isArray(cp?.issues)){state.dataset.result='checking';state.textContent='Chưa kiểm tra file model.';return}
   const issues=cp.issues.filter(i=>!['missing_dependency','unsupported_policy'].includes(i.code));
   state.dataset.result=issues.length?'missing':'complete';
   state.append(el('div','file-result-title',issues.length?'Thiếu file hoặc file không hợp lệ:':'Đã đủ các file được kiểm tra để nạp model.'));
   const labels={missing_file:'Thiếu file:',missing_dependency:'Thiếu thư viện:',unsupported_policy:'Policy chưa có trong môi trường:',invalid_config:'Cấu hình không hợp lệ:',invalid_processor:'Bộ xử lý không hợp lệ:',artifact_error:'Lỗi artifact:',missing_tokenizer_cache:'Chưa tìm thấy tokenizer trong cache:',missing_base_cache:'Chưa tìm thấy model nền trong cache:',missing_base_weights:'Chưa tìm thấy weights model nền trong cache:'};
   issues.forEach(issue=>{const line=el('div','');line.append(el('span','',labels[issue.code]||'Cần kiểm tra:'),document.createTextNode(' '+issue.detail));state.append(line)});
   const compatibility=cp?.robot_compatibility;
   if(compatibility&&compatibility.status!=='unverified'){
    const shapes=[compatibility.state_shape?.join(' × '),compatibility.action_shape?.join(' × ')];
    const robot=el('div','robot-file-compatibility');
    if(compatibility.status==='incompatible'){
     robot.dataset.state='incompatible';robot.append(el('strong','','Không tương thích định dạng SO-101'),el('span','',' · Checkpoint khai báo trạng thái '+(shapes[0]||'?')+' và action '+(shapes[1]||'?')+'. SkyNex cần 6 trạng thái và 6 action.'));
    }else{
     robot.dataset.state='unknown';robot.append(el('strong','','Chưa xác định được khả năng tương thích robot'),el('span','',' · Checkpoint chưa khai báo đầy đủ kích thước trạng thái và action.'));
    }
    state.append(robot);
    if(!issues.length)state.dataset.result='incompatible';
   }
  }
  let select=card.querySelector('select');if(!m.checkpoints.length)select.append(el('option','','Không có checkpoint'));
  m.checkpoints.forEach(c=>{let o=el('option','',c.name+' · '+c.policy);o.value=c.path;select.append(o)});select.disabled=!m.checkpoints.length;
  card.querySelector('.prepare-button').disabled=!m.checkpoints.length;card.querySelector('.prepare-button').addEventListener('click',()=>window.openPrepare(m.id,select.value));
  let check=el('button','px-3 py-2 rounded-lg bg-surface-container-high text-secondary text-label-sm hover:bg-surface-container-highest','Kiểm tra file model');
  check.type='button';check.disabled=!m.checkpoints.length;
  select.addEventListener('change',showAudit);
  check.addEventListener('click',async()=>{check.disabled=true;select.disabled=true;state.dataset.result='checking';state.textContent='Đang kiểm tra file model…';try{let result=await api('/api/check-checkpoint-files',{id:m.id,path:select.value});const cp=m.checkpoints.find(c=>c.path===select.value);if(cp){cp.issues=result.issues;cp.robot_compatibility=result.robot_compatibility}checkedPaths.add(select.value);showAudit()}catch(e){checkedPaths.delete(select.value);state.dataset.result='missing';state.textContent=e.status===404?'Máy chủ SkyNex chưa cập nhật. Hãy tắt và mở lại SkyNex.':'Không kiểm tra được: '+e.message}finally{check.disabled=false;select.disabled=false}});
  card.insertBefore(check,card.lastElementChild);(m.origin==='lelab'?lelabBox:studioBox).append(card);showAudit();
 }

}
async function refresh(){try{
 const [next,source]=await Promise.all([api('/api/models'),api('/api/lelab-source')]);models=next;lelabSource=source.path||'';
 const connected=!!lelabSource;$('#lelab-model-count').hidden=!connected;$('#lelab-chevron').hidden=!connected;
 if(!lelabSourceLoaded){$('#lelab-group').open=connected;lelabSourceLoaded=true}
 render();return true;
}catch(e){notice(e.message,true);return false}}

const lelabDialog=$('#lelab-dialog'),lelabInput=$('#lelab-path-input'),lelabError=$('#lelab-error');
$('#lelab-path-button').addEventListener('click',e=>{e.preventDefault();e.stopPropagation();lelabInput.value=lelabSource||'';$('#lelab-disconnect').hidden=!lelabSource;lelabError.hidden=true;lelabDialog.showModal()});
$('#lelab-group').querySelector('summary').addEventListener('click',e=>{if(!lelabSource)e.preventDefault()});
$('#lelab-cancel').addEventListener('click',()=>lelabDialog.close());
$('#lelab-disconnect').addEventListener('click',async()=>{
 try{await api('/api/lelab-disconnect',{});await refresh();$('#lelab-group').open=false;lelabDialog.close()}
 catch(e){lelabError.textContent=e.message;lelabError.hidden=false}
});
$('#lelab-browse').addEventListener('click',async()=>{
 const button=$('#lelab-browse');button.disabled=true;lelabError.hidden=true;
 try{const result=await api('/api/pick-lelab-folder',{});if(result.path)lelabInput.value=result.path}
 catch(e){lelabError.textContent=e.message;lelabError.hidden=false}finally{button.disabled=false}
});
let lelabToastTimer;
$('#lelab-form').addEventListener('submit',async e=>{
 e.preventDefault();const button=$('#lelab-import');button.disabled=true;lelabError.hidden=true;
 try{
  await api('/api/lelab-source',{path:lelabInput.value.trim()});if(!await refresh())throw Error('Đã lưu đường dẫn nhưng không đọc được thư viện.');$('#lelab-group').open=true;lelabDialog.close();
  const toast=$('#lelab-toast');toast.hidden=false;clearTimeout(lelabToastTimer);lelabToastTimer=setTimeout(()=>{toast.hidden=true},5000);
 }catch(error){lelabError.textContent=error.message;lelabError.hidden=false}finally{button.disabled=false}
});

const dialog=$('#model-dialog'), form=$('#model-form'), input=$('#model-input'), error=$('#model-error'), submit=$('#model-submit');
let dialogMode='huggingface', submitting=false;
const modes={
 huggingface:{title:'Tải từ Hugging Face',description:'Thêm model từ Hugging Face vào thư viện.',label:'Link hoặc ID model',placeholder:'namespace/model',hint:'Ví dụ: lerobot/act_aloha_sim_transfer_cube',action:'Tải model',icon:'cloud_download'},
 local:{title:'Import model',description:'Thêm model đã có trên máy vào thư viện.',label:'Đường dẫn thư mục trong Windows',placeholder:'C:\\models\\my-model',hint:'Chọn thư mục chứa cấu hình policy hoặc các checkpoint.',action:'Import model',icon:'folder_open'}
};
function openModelDialog(mode){
 dialogMode=mode; const config=modes[mode];
 $('#model-dialog-title').textContent=config.title;$('#model-dialog-description').textContent=config.description;
 $('#model-input-label').textContent=config.label;input.placeholder=config.placeholder;input.value='';$('#model-name').value='';
 $('#model-input-hint').textContent=config.hint;$('#model-dialog-icon').textContent=config.icon;
 $('#model-submit-icon').textContent=config.icon;$('#model-submit-text').textContent=config.action;
 error.textContent='';error.classList.add('hidden'); dialog.showModal();input.focus();
}
const buttons=[...document.querySelectorAll('button')];
buttons.find(b=>b.textContent.includes('Tải từ Hugging Face')).addEventListener('click',()=>openModelDialog('huggingface'));
buttons.find(b=>b.textContent.includes('Import model')).addEventListener('click',()=>openModelDialog('local'));
function closeDialog(){if(!submitting)dialog.close()}
$('#model-dialog-close').addEventListener('click',closeDialog);
$('#model-cancel').addEventListener('click',closeDialog);
dialog.addEventListener('cancel',e=>{if(submitting)e.preventDefault()});
form.addEventListener('submit',async e=>{
 e.preventDefault();const value=input.value.trim();
 if(!value){input.setCustomValidity('Vui lòng nhập thông tin.');input.reportValidity();return}
 input.setCustomValidity('');submitting=true;submit.disabled=true;error.classList.add('hidden');
 try{
  if(dialogMode==='huggingface'){await api('/api/download',{repo:value,name:$('#model-name').value.trim()});dialog.close();setDownloadsOpen(true);$('#notice').classList.add('hidden');poll()}
  else{await api('/api/import',{path:value,name:$('#model-name').value.trim()});dialog.close();notice('Đã thêm model; đang kiểm tra tài nguyên.');await refresh();setDownloadsOpen(true);poll()}
 }catch(e){error.textContent=e.message;error.classList.remove('hidden')}
 finally{submitting=false;submit.disabled=false}
});
input.addEventListener('input',()=>input.setCustomValidity(''));

const removeDialog=$('#remove-dialog'), removeError=$('#remove-error'),removeSubmit=$('#remove-submit');
let removingId=null,removing=false;
function openRemoveDialog(model){removingId=model.id;$('#remove-description').innerHTML='Xóa <strong id="remove-name" class="text-on-surface"></strong> khỏi thư viện Windows? Các file model vẫn được giữ trên máy.';removeSubmit.textContent='Xóa khỏi thư viện';$('#remove-name').textContent=model.name;$('#remove-path').textContent=model.path;removeError.textContent='';removeError.classList.add('hidden');removeDialog.showModal()}
$('#remove-cancel').addEventListener('click',()=>{if(!removing)removeDialog.close()});
removeDialog.addEventListener('cancel',e=>{if(removing)e.preventDefault()});
$('#remove-form').addEventListener('submit',async e=>{
 e.preventDefault();if(!removingId||removing)return;removing=true;removeSubmit.disabled=true;removeError.classList.add('hidden');
 try{await api('/api/remove-model',{id:removingId});removeDialog.close();removingId=null;notice('Đã xóa model khỏi thư viện; file model vẫn được giữ.');await refresh()}
 catch(e){removeError.textContent=e.message;removeError.classList.remove('hidden')}
 finally{removing=false;removeSubmit.disabled=false}
});

const downloadsPanel=$('#downloads-panel'), downloadsToggle=$('#downloads-toggle');
function setDownloadsOpen(open){downloadsPanel.hidden=!open;downloadsToggle.setAttribute('aria-expanded',String(open))}
downloadsToggle.addEventListener('click',()=>setDownloadsOpen(downloadsPanel.hidden));
$('#downloads-close').addEventListener('click',()=>setDownloadsOpen(false));
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!dialog.open)setDownloadsOpen(false)});
document.addEventListener('click',e=>{if(!$('#downloads-anchor').contains(e.target))setDownloadsOpen(false)});
function renderDownloads(jobs){
 const list=$('#downloads-list');list.replaceChildren();
 const active=jobs.filter(j=>j.state==='downloading'||j.state==='cancelling').length,badge=$('#downloads-badge');
 badge.textContent=String(active);badge.style.display=active?'inline':'none';
 if(!jobs.length){list.append(el('div','downloads-empty','Chưa có lượt tải xuống'));return}
 [...jobs].reverse().forEach(job=>{
  const item=el('div','download-item'),name=el('div','download-name',job.repo);
  const details=el('div','download-details'),state=el('span','',job.state==='done'?'Đã tải thành công':job.state==='error'?'Tải thất bại':job.state==='interrupted'?'Đã gián đoạn':job.state==='cancelled'?'Đã dừng':job.state==='cancelling'?'Đang dừng':'Đang tải');
  if(job.state==='done')state.className='done';if(job.state==='error'||job.state==='interrupted'||job.state==='cancelled')state.className='failed';
  const total=Number(job.files_total)||0,done=Math.min(Number(job.files_done)||0,total),percent=total?Math.round(done/total*100):0;
  const count=el('span','',total?done+' / '+total+' tệp · '+percent+'%':'');
  const title=el('div','download-item-heading'), action=el('button','download-action');
  title.append(name,action);
  if(job.state==='downloading'){
   action.textContent='Dừng';action.setAttribute('aria-label','Dừng tải '+job.repo);
   action.addEventListener('click',async()=>{action.disabled=true;try{await api('/api/cancel-download',{id:job.id});poll()}catch(e){notice(e.message,true);action.disabled=false}});
  }else if(job.state==='cancelling'){action.textContent='Đang dừng';action.disabled=true}
  else{
   action.textContent='✕';action.setAttribute('aria-label','Xóa thông báo '+job.repo);
   action.addEventListener('click',async()=>{action.disabled=true;try{await api('/api/dismiss-download',{id:job.id});poll()}catch(e){notice(e.message,true);action.disabled=false}});
  }
  details.append(state,count);item.append(title,details);
  if(job.state==='downloading'||total){
   const track=el('div','download-progress'+(!total&&job.state==='downloading'?' indeterminate':'')),fill=el('div','download-progress-fill');
   if(total)fill.style.width=percent+'%';track.append(fill);item.append(track);
  }
  if(job.state==='error'||job.state==='interrupted'||job.state==='cancelled'||job.state==='cancelling'||job.state==='downloading')item.append(el('div','download-message',job.message));
  list.append(item);
 });
}
let polling=false, previousStates=null, pollTimer=null;
async function poll(){
 if(polling)return;polling=true;
 try{
  const jobs=await api('/api/jobs');renderDownloads(jobs);
  const states=jobs.map(j=>j.id+':'+j.state).join('|');
  if(previousStates!==null&&previousStates!==states&&jobs.some(j=>['done','error','cancelled'].includes(j.state))) await refresh();
  previousStates=states;
  if(jobs.some(j=>j.state==='downloading'||j.state==='cancelling')){clearTimeout(pollTimer);pollTimer=setTimeout(poll,1500)}
 }catch(e){notice('Không thể cập nhật tải xuống: '+e.message,true)}
 finally{polling=false}
}
document.querySelectorAll('dialog').forEach(modal=>{
 modal.addEventListener('click',event=>{
  if(event.target!==modal)return;
  const bounds=modal.getBoundingClientRect();
  if(event.clientX>=bounds.left&&event.clientX<=bounds.right&&event.clientY>=bounds.top&&event.clientY<=bounds.bottom)return;
  const cancelEvent=new Event('cancel',{cancelable:true});
  if(modal.dispatchEvent(cancelEvent))modal.close();
 });
});
$('#modelSearchInput').addEventListener('input',render);
api('/api/system').then(s=>$('#system').textContent='LeRobot '+s.lerobot+' · Python '+s.python).catch(()=>$('#system').textContent='Không đọc được môi trường');
if(location.pathname==='/device'){document.querySelector('main').innerHTML='<div class="flex flex-col gap-space-lg"><h1 class="text-headline-lg">Kiểm tra thiết bị</h1><p class="text-on-surface-variant">Chưa tích hợp phát hiện hoặc cấu hình thiết bị.</p><div class="grid grid-cols-1 md:grid-cols-2 gap-space-lg" id="devices"></div></div>';['Leader','Follower','Camera head','Camera wrist','Camera side'].forEach(n=>{let c=el('div','p-space-lg rounded-xl bg-surface-container-low');c.append(el('h2','text-body-lg',n),el('p','text-on-surface-variant mt-2','Chưa kiểm tra · Chưa tích hợp'));$('#devices').append(c)})}else{refresh();poll()}
})();
