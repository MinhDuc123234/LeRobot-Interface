(()=>{
 const css=document.createElement('style');css.textContent=`
 .inference-charts[hidden]{display:none}.inference-charts{display:flex;flex-direction:column;gap:7px}.inference-charts-heading{display:flex;align-items:center;justify-content:space-between;gap:10px;color:#dae2fd;font-size:13px;font-weight:600}.inference-chart-hint{font-size:10px;font-weight:400;color:#95a5bd}.inference-chart-select{background:#202d43;color:#e3e9fa;border:1px solid #3a4b65;border-radius:7px;padding:4px 7px;font-size:11px}.inference-chart-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.inference-chart-card{min-width:0;border:1px solid #2d3c54;border-radius:10px;background:#111d31;padding:8px 10px}.inference-chart-title{font-size:11px;color:#d5dff1;font-weight:600}.inference-chart-legend{font-size:10px;color:#a9b6ca;margin-top:2px}.inference-chart-canvas{display:block;width:100%;height:80px;margin-top:3px}.inference-save-message{font-size:11px;color:#a8d8bd;overflow-wrap:anywhere}.inference-save-message.error{color:#ffaaa5}
 #prepare-dialog.inference-active{width:min(1240px,calc(100% - 32px));max-height:94vh}#prepare-dialog.inference-active .prepare-layout{max-height:94vh}#prepare-dialog.inference-active .prepare-scroll{gap:10px;padding:12px 20px}#prepare-dialog.inference-active .inference-progress{padding:12px 16px}#prepare-dialog.inference-active .inference-track{margin-top:8px}#prepare-dialog.inference-active #camera-section{gap:6px}#prepare-dialog.inference-active #camera-section .aspect-video{max-height:140px!important}#prepare-dialog.inference-active .prepare-header,#prepare-dialog.inference-active .prepare-footer{padding:10px 20px}
 @media(max-width:650px){.inference-chart-grid{grid-template-columns:1fr}.inference-chart-canvas{height:90px}}
 `;document.head.append(css);
 const labels=['Vai xoay','Vai nâng','Khuỷu tay','Cổ tay gập','Cổ tay xoay','Tay gắp'];
 window.createInferenceCharts=anchor=>{
  const section=document.createElement('section');section.className='inference-charts';section.hidden=true;
  section.innerHTML='<div class="inference-charts-heading"><div>Biểu đồ theo thời gian <span class="inference-chart-hint">· 30 giây gần nhất</span></div><select class="inference-chart-select" aria-label="Chọn khớp hiển thị"></select></div><div class="inference-chart-grid"><div class="inference-chart-card"><div class="inference-chart-title">Vị trí khớp</div><div class="inference-chart-legend">🟢 Thực tế &nbsp; · &nbsp; 🟠 Model yêu cầu</div><canvas class="inference-chart-canvas" aria-label="Biểu đồ đường vị trí khớp"></canvas></div><div class="inference-chart-card"><div class="inference-chart-title">Độ lệch mục tiêu − thực tế</div><div class="inference-chart-legend">Đo tại thời điểm gửi lệnh</div><canvas class="inference-chart-canvas" aria-label="Biểu đồ đường độ lệch khớp"></canvas></div><div class="inference-chart-card"><div class="inference-chart-title">Nhịp xử lý</div><div class="inference-chart-legend">🔵 Lệnh / giây &nbsp; · &nbsp; 🟠 Ảnh / giây</div><canvas class="inference-chart-canvas" aria-label="Biểu đồ đường nhịp xử lý"></canvas></div></div><div class="inference-save-message" role="status"></div>';
  anchor.after(section);
  const select=section.querySelector('select'),canvases=[...section.querySelectorAll('canvas')],message=section.querySelector('.inference-save-message');
  labels.forEach((name,i)=>select.add(new Option(name,String(i))));
  let samples=[],lastTime=-1,sessionId=null;
  function plot(canvas,points,series,unit){
   const width=Math.max(150,canvas.clientWidth||300),height=80,scale=window.devicePixelRatio||1;canvas.width=width*scale;canvas.height=height*scale;
   const ctx=canvas.getContext('2d');if(!ctx)return;ctx.setTransform(scale,0,0,scale,0,0);ctx.clearRect(0,0,width,height);
   const left=31,right=width-5,top=8,bottom=height-17;
   const vals=points.flatMap(p=>series.map(s=>s.value(p)).filter(Number.isFinite));
   ctx.font='9px sans-serif';ctx.fillStyle='#93a3bb';
   if(!vals.length){ctx.fillText(window.robotStudioI18n?.t('Đang chờ dữ liệu…')||'Đang chờ dữ liệu…',left,36);return}
   let min=Math.min(...vals),max=Math.max(...vals);if(unit==='fps')min=0;if(max-min<1){min-=.5;max+=.5}
   const pad=(max-min)*.12;min-=pad;max+=pad;
   const end=points.at(-1).time,start=Math.max(0,end-30),span=Math.max(1,end-start);
   ctx.strokeStyle='#304059';ctx.lineWidth=1;
   for(let i=0;i<3;i++){const y=top+(bottom-top)*i/2;ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(right,y);ctx.stroke();ctx.fillText((max-(max-min)*i/2).toFixed(0),0,y+3)}
   ctx.fillText(start.toFixed(0)+'s',left,height-2);ctx.textAlign='right';ctx.fillText(end.toFixed(0)+'s',right,height-2);ctx.textAlign='left';
   for(const line of series){ctx.strokeStyle=line.color;ctx.lineWidth=1.6;ctx.beginPath();let started=false;
    for(const p of points){const v=line.value(p);if(!Number.isFinite(v)){started=false;continue}const x=left+(p.time-start)/span*(right-left),y=bottom-(v-min)/(max-min)*(bottom-top);if(started)ctx.lineTo(x,y);else{ctx.moveTo(x,y);started=true}}
    ctx.stroke();
   }
  }
  function draw(){
   if(section.hidden)return;const joint=Number(select.value)||0,end=samples.length?samples[samples.length-1].time:0,points=samples.slice(-170).filter(p=>p.time>=end-30);const u=joint===5?'%':'°';
   section.querySelector('.inference-chart-card .inference-chart-title').textContent='Vị trí khớp · '+u;
   plot(canvases[0],points,[{color:'#6ddbb1',value:p=>p.measured[joint]},{color:'#ffc174',value:p=>p.target[joint]}],u);
   plot(canvases[1],points,[{color:'#b5a1ff',value:p=>p.target[joint]-p.measured[joint]}],u);
   plot(canvases[2],points,[{color:'#75c5ff',value:p=>p.command_fps},{color:'#ffc174',value:p=>p.camera_fps}],'fps');
  }
  select.addEventListener('change',draw);
  document.addEventListener('robot-studio-language-change',draw);
  return {
   begin(){samples=[];lastTime=-1;sessionId=null;section.hidden=false;message.textContent='';message.classList.remove('error');requestAnimationFrame(draw)},
   reset(){section.hidden=true;samples=[];sessionId=null;message.textContent=''},
   add(session){
    if(session.id)sessionId=session.id;const t=session.telemetry;
    if(!t||!Number.isFinite(t.time)||t.time<=lastTime||!Array.isArray(t.measured)||t.measured.length!==6||!Array.isArray(t.target)||t.target.length!==6)return;
    lastTime=t.time;samples.push({time:t.time,measured:t.measured,target:t.target,command_fps:Number.isFinite(session.command_fps)?session.command_fps:null,camera_fps:Number.isFinite(session.camera_fps)?session.camera_fps:null});draw();
   },
   hasData(){return !!sessionId&&samples.length>0},
   async save(){
    if(!sessionId||!samples.length)throw Error('Phiên này chưa có dữ liệu để lưu.');
    const response=await fetch('/api/inference-export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:sessionId,samples})});
    const result=await response.json();if(!response.ok)throw Error(result.error||'Không lưu được CSV.');
    message.classList.remove('error');message.textContent='Đã lưu CSV tại: '+result.path;return result;
   },
   error(text){message.classList.add('error');message.textContent=text}
  };
 };
})();
