(() => {
  const cards = Object.fromEntries([...document.querySelectorAll('[data-robot]')].map(card => [card.dataset.robot, {
    card, find: card.querySelector('.robot-find'), cancel: card.querySelector('.robot-cancel'),
    badge: card.querySelector('.robot-port-badge'), value: card.querySelector('.robot-port-value'),
    message: card.querySelector('.robot-port-message'),area:card.querySelector('.robot-connect-area'),
    attach:card.querySelector('.robot-attach'),admin:card.querySelector('.robot-admin'),
    adminCommand:card.querySelector('.robot-admin-command'),copy:card.querySelector('.robot-admin-copy')
  }]));
  let records = {}, version = 0, busyRole = null;
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
  async function api(url, options) {
    const response = await fetch(url, options);
    const data = await response.json();
    if (!response.ok) throw Error(data.error || 'Không thể đọc thiết bị.');
    return data;
  }
  function display(role, state, message, port) {
    const c = cards[role];
    const ok = state === 'success';
    c.card.classList.toggle('border-rose-500/60', !ok);
    c.card.classList.toggle('border-emerald-500/60', ok);
    c.badge.className = 'robot-port-badge px-2 py-0.5 rounded-full text-label-sm ' + (ok ? 'bg-emerald-500/10 text-emerald-400' : 'bg-rose-500/10 text-rose-400');
    c.badge.textContent = ok ? 'Đã tìm thấy' : state === 'searching' ? 'Đang tìm…' : 'Chưa xác minh';
    c.value.textContent = port ? 'Windows: ' + port : 'Chưa xác định';
    c.message.textContent = message;
    c.message.className = 'robot-port-message text-label-sm ' + (ok ? 'text-emerald-400' : state === 'error' ? 'text-rose-400' : 'text-on-surface-variant');
  }
  function setBusy(role) {
    busyRole = role;
    for (const [name,c] of Object.entries(cards)) {
      c.find.disabled = !!role;
      c.attach.disabled = !!role;
      c.find.classList.toggle('opacity-50', !!role);
      c.cancel.hidden = role !== name;
    }
  }
  async function connectSaved(role,current){
    const c=cards[role];c.admin.hidden=true;
    const result=await window.connectRobotUsb(role,{
      isActive:()=>current===version,
      onState:text=>display(role,'searching',text,records[role]?.port),
      onAdmin:command=>{c.adminCommand.textContent=command;c.admin.hidden=false}
    });
    if(current!==version)return;
    if(result.state==='connected'){
      c.admin.hidden=true;display(role,'success','Đã nhận cổng Windows.',result.port);
    }else if(result.state==='error')display(role,'error',result.message,records[role]?.port,result.port);
  }
  async function search(role) {
    if (busyRole) return;
    const current = ++version, name = role === 'leader' ? 'Leader' : 'Follower';
    setBusy(role);
    display(role,'searching','Đang đọc thiết bị serial trên Windows…', records[role]?.port);
    try {
      const before = await api('/api/windows-port-devices');
      if (current !== version) return;
      if (!before.length) throw Error('Cắm USB robot vào Windows rồi nhấn Tìm cổng.');
      display(role,'searching','Đang tìm… Hãy rút USB của ' + name + '.', records[role]?.port);
      let removed = null, deadline = Date.now() + 30000;
      while (Date.now() < deadline && current === version) {
        await delay(500);
        if (current !== version) return;
        const now = await api('/api/windows-port-devices');
        if (current !== version) return;
        const present = new Set(now.map(p => p.identity));
        const gone = before.filter(p => !present.has(p.identity));
        if (gone.length > 1) throw Error('Có nhiều cổng biến mất. Chỉ rút một robot rồi thử lại.');
        if (gone.length === 1) { removed = gone[0]; break; }
      }
      if (current !== version) return;
      if (!removed) throw Error('Không phát hiện rút USB. Hãy thử lại.');
      display(role,'searching','Đã thấy thiết bị rút ra. Hãy cắm lại USB của ' + name + '.', removed.path);
      let found = null; deadline = Date.now() + 30000;
      while (Date.now() < deadline && current === version) {
        await delay(500);
        if (current !== version) return;
        const now = await api('/api/windows-port-devices');
        if (current !== version) return;
        found = now.find(p => p.identity === removed.identity);
        if (found) break;
      }
      if (current !== version) return;
      if (!found) throw Error('Không phát hiện thiết bị cắm lại. Hãy thử lại.');
      const other = role === 'leader' ? 'follower' : 'leader';
      if (records[other]?.identity === found.identity) throw Error('Thiết bị này đã được gán cho ' + (other === 'leader' ? 'Leader' : 'Follower') + '.');
      records = await api('/api/robot-ports', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({role,port:found.path,identity:found.identity})});
      if (current !== version) return;
      cards[role].area.hidden=true;
      await connectSaved(role,current);
    } catch (e) {
      if (current === version) display(role,'error',e.message,records[role]?.port);
    } finally {
      if (current === version) {setBusy(null); refreshStatus()}
    }
  }
  for (const [role,c] of Object.entries(cards)) {
    c.find.addEventListener('click', () => search(role));
    c.attach.addEventListener('click',async()=>{
      if(busyRole)return;const current=++version;setBusy(role);
      try{await connectSaved(role,current)}catch(e){if(current===version)display(role,'error',e.message,records[role]?.port)}
      finally{if(current===version){setBusy(null);refreshStatus()}}
    });
    c.copy.addEventListener('click',async()=>{
      try{await navigator.clipboard.writeText(c.adminCommand.textContent);c.message.textContent='Đã sao chép lệnh. Chạy lệnh trong PowerShell Administrator.'}
      catch{c.message.textContent='Hãy chọn và sao chép lệnh bên dưới.'}
    });
    c.cancel.addEventListener('click', () => {
      version++;
      setBusy(null);c.admin.hidden=true;
      display(role,'idle','Đã hủy tìm cổng.',records[role]?.port);
    });
  }
  let refreshing=false;
  async function refreshStatus() {
    if (busyRole || refreshing) return;
    refreshing=true;const current=version;
    try {
      const saved=await api('/api/robot-ports');
      const [leader,follower] = await Promise.all([
        api('/api/calibration-preflight?role=leader'),api('/api/calibration-preflight?role=follower')
      ]);
      const windows=(!leader.port||!follower.port)?await api('/api/windows-port-devices').catch(()=>null):null;
      if (busyRole || current!==version) return;
      records=saved;
      for (const [role,result] of Object.entries({leader,follower})) {
        const savedPort=records[role]?.port;
        cards[role].area.hidden=true;
        if (!savedPort) {display(role,'idle','Chưa có cổng đã lưu; tìm cổng trong Calibration hoặc tại đây.');continue}
        if (result.port) {
          const permission=result.issues.find(issue=>issue.includes('quyền đọc/ghi'));
          display(role,permission?'error':'success',permission||'Đã nhận cổng Windows.',result.port);
        } else {
          const found=windows?.find(p=>p.identity===records[role]?.identity);
          display(role,found?'success':'idle',found?'Đã tìm thấy cổng trên Windows.':'Chưa tìm thấy thiết bị trên Windows.',found?.path||savedPort);
        }
      }
    } catch {
      if (!busyRole && current===version) for (const role of Object.keys(cards)) display(role,'error','Không thể kiểm tra trạng thái thiết bị.',records[role]?.port);
    } finally {refreshing=false}
  }
  async function monitor(){await refreshStatus();setTimeout(monitor,5000)}
  monitor();
  window.addEventListener('pagehide',()=>{version++});
  fetch('/api/system').then(r => {if (!r.ok) throw Error(); return r.json()})
    .then(s => document.querySelector('#system').textContent = 'LeRobot ' + s.lerobot + ' · Python ' + s.python)
    .catch(() => document.querySelector('#system').textContent = 'Không đọc được môi trường');
})();
