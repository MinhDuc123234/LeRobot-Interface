import csv, json, os, threading, uuid, re, platform, importlib.metadata, mimetypes, subprocess, sys, shutil, base64, importlib.util, math, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get("SKYNEX_DATA_DIR",str(ROOT/"studio_data"))).resolve()
LIB=DATA/"library.json"
lock=threading.RLock()
JOBS_FILE=DATA/"downloads.json"
jobs={}
processes={}
def load_jobs():
    if not JOBS_FILE.exists(): return
    try:
        saved=json.loads(JOBS_FILE.read_text(encoding="utf-8"))
        if not isinstance(saved,list): return
        for item in saved:
            if isinstance(item,dict) and isinstance(item.get("id"),str):
                if item.get("state") in ("downloading","cancelling"):
                    item["state"]="interrupted"
                    item["message"]="Đã gián đoạn do ứng dụng dừng."
                jobs[item["id"]]=item
    except (OSError,ValueError): pass

def save_jobs():
    DATA.mkdir(exist_ok=True)
    temp=JOBS_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(list(jobs.values()),ensure_ascii=False,indent=2),encoding="utf-8")
    os.replace(temp,JOBS_FILE)

load_jobs()

def read():
    if not LIB.exists(): return []
    result=json.loads(LIB.read_text(encoding="utf-8"))
    if not isinstance(result,list): raise ValueError("Thư viện không hợp lệ")
    return result
def checkpoints(root):
    root=Path(root)
    paths=[root/"config.json",*sorted(root.glob("checkpoints/*/pretrained_model/config.json")),*sorted(root.glob("*/pretrained_model/config.json"))]
    result=[]; seen=set()
    for p in paths:
        try:
            if not p.is_file() or p.parent.resolve() in seen: continue
            config=json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(config,dict) or not isinstance(config.get("type"),str): continue
            seen.add(p.parent.resolve()); result.append({"name":str(p.parent.relative_to(root)),"policy":config["type"],"path":str(p.parent.resolve())})
        except (OSError,ValueError): pass
    return result

def lelab_models(hf_roots=None,folder=None):
    """Read local LeLab job records and reference existing files, never copy them."""
    if hf_roots is None:
        hf_roots=[Path.home()/'.cache/huggingface']
        if os.environ.get('HF_HOME'): hf_roots.append(Path(os.environ['HF_HOME']).expanduser())
        for parent in ROOT.parents:
            if parent.parent.name.lower()=='users':
                hf_roots.append(parent/'.cache/huggingface');break
    result=[];seen=set()
    sources=[]
    if folder is None:
        sources=[(Path(hf_root)/'lerobot/outputs/train',Path(hf_root)) for hf_root in hf_roots]
    else:
        root=Path(folder)
        if (root/'lerobot/outputs/train').is_dir(): jobs_root=root/'lerobot/outputs/train';hf_root=root
        elif (root/'outputs/train').is_dir(): jobs_root=root/'outputs/train';hf_root=root.parent
        else:
            jobs_root=root
            hf_root=next((p for p in [root,*root.parents] if p.name.lower()=='huggingface'),Path.home()/'.cache/huggingface')
        sources=[(jobs_root,hf_root)]
    for jobs_root,hf_root in sources:
        try: job_files=sorted(jobs_root.glob('*/job.json'))
        except OSError: continue
        if (jobs_root/'job.json').is_file():job_files.insert(0,jobs_root/'job.json')
        for job_file in job_files:
            try:
                job=json.loads(job_file.read_text(encoding='utf-8'))
                if not isinstance(job,dict): continue
                repo=job.get('hf_repo_id') or ''
                raw=job.get('output_dir') or ''
                candidates=[]
                if isinstance(raw,str) and raw:
                    path=Path(raw).expanduser()
                    if path.is_absolute(): candidates.append(path)
                candidates.extend([job_file.parent/'run',job_file.parent])
                if isinstance(repo,str) and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*',repo) and '..' not in repo:
                    cache=hf_root/'hub'/('models--'+repo.replace('/','--'))
                    ref=cache/'refs/main'
                    if ref.is_file():
                        rev=ref.read_text(encoding='utf-8').strip()
                        if re.fullmatch(r'[0-9a-f]{40,64}',rev): candidates.append(cache/'snapshots'/rev)
                    candidates.extend(sorted((cache/'snapshots').glob('*'),reverse=True))
                found=next(((p,checkpoints(p)) for p in candidates if p.is_dir() and checkpoints(p)),None)
                path,cps=found if found else (None,[])
                key=str(job_file.resolve())
                if key in seen: continue
                seen.add(key)
                result.append({'id':'lelab-'+uuid.uuid5(uuid.NAMESPACE_URL,key).hex,'name':str(job.get('name') or job_file.parent.name),'path':str(path.resolve()) if path else '', 'source':'LeLab'+(' · '+repo if repo else ''),'origin':'lelab','exists':bool(path),'checkpoints':cps})
            except (OSError,ValueError,TypeError): continue
        if folder is not None:
            for path in [jobs_root,*sorted(p for p in jobs_root.iterdir() if p.is_dir())]:
                if (path/'job.json').is_file():continue
                cps=checkpoints(path)
                if not cps:continue
                key=str(path.resolve())
                if key in seen:continue
                seen.add(key)
                result.append({'id':'lelab-'+uuid.uuid5(uuid.NAMESPACE_URL,key).hex,'name':path.name,'path':key,'source':'LeLab','origin':'lelab','exists':True,'checkpoints':cps})
    return result

def read_lelab_source():
    file=DATA/'lelab_source.json'
    if not file.is_file():return {'path':''}
    try:
        value=json.loads(file.read_text(encoding='utf-8')).get('path','')
        return {'path':value if isinstance(value,str) else ''}
    except (OSError,ValueError,AttributeError):return {'path':''}

def set_lelab_source(path):
    if not isinstance(path,str) or not path.strip():raise ValueError('Nhập đường dẫn thư mục model LeLab.')
    folder=Path(path.strip()).expanduser().resolve()
    if not folder.is_dir():raise ValueError('Không tìm thấy thư mục. Kiểm tra lại đường dẫn.')
    models=lelab_models(folder=folder)
    if not any(model['exists'] for model in models):raise ValueError('Không tìm thấy checkpoint model LeLab trong thư mục này.')
    with lock:
        DATA.mkdir(exist_ok=True);file=DATA/'lelab_source.json';tmp=file.with_suffix('.tmp')
        tmp.write_text(json.dumps({'path':str(folder)},ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,file)
    return {'path':str(folder),'count':len(models)}

def clear_lelab_source():
    with lock:(DATA/'lelab_source.json').unlink(missing_ok=True)
    return {'path':''}

def available_models():
    folder=read_lelab_source()['path']
    models=[{**x,'origin':'studio','exists':Path(x['path']).is_dir(),'checkpoints':checkpoints(x['path'])} for x in read()]+(lelab_models(folder=folder) if folder and Path(folder).is_dir() else [])
    from model_audit import audit_checkpoint
    for model in models:
        for checkpoint in model['checkpoints']:
            checkpoint['issues']=audit_checkpoint(checkpoint['path'])
    return models
def model_name(value):
    if value is None: return ""
    if not isinstance(value,str) or len(value.strip())>120: raise ValueError("Tên model phải có tối đa 120 ký tự.")
    return value.strip()
def add(path,source,name=""):
    if not isinstance(path,str) or not path.strip(): raise ValueError("Nhập đường dẫn thư mục.")
    p=Path(path).expanduser().resolve()
    if not p.is_dir() or not checkpoints(p): raise ValueError("Không tìm thấy thư mục hoặc config.json policy hợp lệ.")
    with lock:
        items=read()
        if any(x["path"]==str(p) for x in items): raise ValueError("Model đã có trong thư viện.")
        items.append({"id":uuid.uuid4().hex,"name":model_name(name) or (source.removeprefix("Hugging Face: ").rsplit("/",1)[-1] if source.startswith("Hugging Face: ") else p.name),"path":str(p),"source":source})
        DATA.mkdir(exist_ok=True); tmp=LIB.with_suffix(".tmp"); tmp.write_text(json.dumps(items,ensure_ascii=False,indent=2),encoding="utf-8"); os.replace(tmp,LIB)


def remove_model(model_id):
    with lock:
        items=read()
        item=next((entry for entry in items if entry.get("id")==model_id),None)
        if item is None: raise ValueError("Không tìm thấy model trong thư viện.")
        # Model paths can be shared with other software; remove only the library entry.
        remaining=[entry for entry in items if entry.get('id')!=model_id]
        DATA.mkdir(exist_ok=True);tmp=LIB.with_suffix('.tmp')
        tmp.write_text(json.dumps(remaining,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,LIB)

def stop_download_process(process):
    if process.poll() is not None: return
    if os.name=='nt':
        try:
            result=subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
            if result.returncode==0: return
        except OSError: pass
    process.terminate()

def download(job,repo,local_path=None):
    process=None
    try:
        target=Path(local_path) if local_path else DATA/"models"/job
        if not local_path: target.mkdir(parents=True)
        process=subprocess.Popen([sys.executable,str(ROOT/"studio_downloader.py"),'--local' if local_path else repo,str(target)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding="utf-8")
        with lock:
            processes[job]=process
            if jobs[job]["state"]=="cancelling": stop_download_process(process)
        failure=None;model_ready=False
        for line in process.stdout:
            try: event=json.loads(line)
            except ValueError: continue
            with lock:
                if event.get("type")=="progress" and jobs[job]["state"]=="downloading":
                    jobs[job].update(files_done=event.get("files_done",0),files_total=event.get("files_total",0))
                elif event.get("type")=="stage" and jobs[job]["state"]=="downloading":
                    jobs[job].update(message=event.get('message',''),files_done=0,files_total=0)
                elif event.get("type")=="model_ready": model_ready=True
                elif event.get("type")=="error": failure=event.get("message")
        code=process.wait()
        with lock:
            processes.pop(job,None)
            added=bool(local_path)
            if model_ready and jobs[job]['state']!='interrupted':
                try: add(str(target),"Hugging Face: "+repo,jobs[job].get("name",""));added=True
                except Exception as exc: failure=str(exc) or type(exc).__name__;code=1
            if jobs[job]["state"]=="cancelling":
                jobs[job].update(state="cancelled",message="Đã dừng tải. File tải dở được giữ lại.")
            elif jobs[job]["state"]=="interrupted":
                pass
            elif code!=0:
                jobs[job].update(state="error",message=(failure or "Tác vụ tải đã dừng vì lỗi.")+(" Model đã được thêm vào thư viện." if added else ""))
            else:
                jobs[job].update(state="done",message="Đã thêm model và kiểm tra tài nguyên.")
            save_jobs()
    except Exception as exc:
        with lock:
            processes.pop(job,None)
            cancelled=jobs[job]["state"]=="cancelling"
            jobs[job].update(state="cancelled" if cancelled else "error",message="Đã dừng tải." if cancelled else (str(exc) or type(exc).__name__))
            save_jobs()

def cancel_job(job):
    with lock:
        item=jobs.get(job)
        if item is None: raise ValueError("Không tìm thấy lượt tải.")
        if item["state"]!="downloading": raise ValueError("Lượt tải này không còn đang tải.")
        item.update(state="cancelling",message="Đang dừng tải…")
        process=processes.get(job)
        if process is not None and process.poll() is None: stop_download_process(process)
        save_jobs()

def dismiss_job(job):
    with lock:
        item=jobs.get(job)
        if item is None: raise ValueError("Không tìm thấy lượt tải.")
        if item["state"] in ("downloading","cancelling"): raise ValueError("Hãy dừng tải trước khi xóa thông báo.")
        del jobs[job]
        save_jobs()

def add_language_switch(html):
    html=html.replace('</head>','<title>SkyNex</title></head>',1)
    marker='>v0.7</span>'
    button='>v0.7</span><button id="language-switch" type="button" aria-label="Tiếng Việt · Switch to English" title="Tiếng Việt · Switch to English"><svg data-flag="vn" viewBox="0 0 30 20" aria-hidden="true"><path fill="#da251d" d="M0 0h30v20H0z"/><path fill="#ffeb00" d="m15 3 1.65 5.05h5.31l-4.3 3.12 1.64 5.05L15 13.1l-4.3 3.12 1.64-5.05-4.3-3.12h5.31z"/></svg></button>'
    html=html.replace(marker,button,1)
    style='<style>#language-switch{display:inline-grid;place-items:center;width:36px;height:27px;padding:3px;border:1px solid #46546c;border-radius:7px;background:#202c41;cursor:pointer;transition:border-color .18s,background .18s,transform .18s}#language-switch svg{display:block;width:26px;height:18px;border-radius:3px;box-shadow:0 1px 4px #0006}#language-switch:hover{border-color:#ffc174;background:#303e56;transform:translateY(-1px)}#language-switch:focus-visible{outline:2px solid #ffc174;outline-offset:2px}</style>'
    return html.replace('</head>',style+'</head>',1).replace('</body>','<script src="/i18n.js"></script></body>',1)

def page():
    h=(ROOT/"stitch/main.html").read_text(encoding="utf-8")
    h=re.sub(r'<link[^>]*href="https://fonts\.googleapis\.com[^>]*>', "", h)
    h=re.sub(r'<link[^>]*href="https://fonts\.gstatic\.com[^>]*>', "", h)
    h=h.replace('<script src="https://cdn.tailwindcss.com"></script>', '<link rel="stylesheet" href="/assets/fonts.css"><script src="/assets/tailwind.js"></script>')
    # Put import actions in their own panel and remove the policy filter chips.
    start=h.index('<div class="flex items-center gap-space-sm shrink-0">',h.index("<!-- Header / Action Strip -->"))
    end=h.index('</div>\n</section>',start)+len('</div>')
    actions=h[start:end]
    h=h[:start]+h[end:]
    panel=(ROOT/"library_controls.html").read_text(encoding="utf-8").replace("<!--ACTIONS-->",actions)
    marker=h.index("<!-- Filter & Controls Toolbar -->")
    h=h[:marker]+(ROOT/"robot_tools.html").read_text(encoding="utf-8")+panel+"""
<div id="notice" role="status" class="hidden"></div><div class="library-sections"><details class="library-group" open><summary class="library-group-heading"><div><span class="library-eyebrow">THƯ VIỆN CỦA BẠN</span><h2>Model đã thêm vào SkyNex</h2><p>Model tải từ Hugging Face hoặc import từ máy.</p></div><span class="library-heading-actions"><span id="studio-model-count" class="library-count"></span><span class="library-chevron" aria-hidden="true">⌄</span></span></summary><div id="models" class="model-grid"></div><p id="empty" class="library-empty" hidden>Chưa có model phù hợp trong SkyNex.</p></details><details class="library-group" id="lelab-group"><summary class="library-group-heading"><div><span class="library-eyebrow">KẾT NỐI LELAB</span><h2>Model có sẵn từ LeLab</h2><p>Đọc từ các job và model đã lưu trên máy, không sao chép thêm dữ liệu.</p></div><span class="library-heading-actions"><button type="button" id="lelab-path-button" class="lelab-path-button">Đường dẫn</button><span id="lelab-model-count" class="library-count" hidden></span><span id="lelab-chevron" class="library-chevron" aria-hidden="true" hidden>⌄</span></span></summary><div id="lelab-models" class="model-grid"></div><p id="lelab-empty" class="library-empty" hidden>Không tìm thấy model LeLab phù hợp trên máy.</p></details></div></div></main></div><script src="/studio.js"></script></body></html>"""
    device=(ROOT/"device_body.html").read_text(encoding="utf-8")
    camera_start=device.index('<section id="camera-section"')
    camera_end=device.rindex("</section>")+len("</section>")
    camera_section=device[camera_start:camera_end]
    prepare=(ROOT/"prepare_dialog.html").read_text(encoding="utf-8").replace("<!--CAMERAS-->",camera_section)
    h=h.replace('</head>', '<script type="importmap">{"imports":{"three":"/assets/so101/three.module.js"}}</script></head>')
    h=h.replace('<script src="/studio.js"></script>', (ROOT/"model_dialog.html").read_text(encoding="utf-8")+(ROOT/"downloads_panel.html").read_text(encoding="utf-8")+prepare+(ROOT/"robot_dialogs.html").read_text(encoding="utf-8")+'<script src="/studio.js"></script><script src="/camera_controls.js"></script><script src="/inference_client.js"></script><script src="/inference_charts.js"></script><script src="/inference_settings_ui.js"></script><script src="/prepare_modal.js"></script><script src="/usb_connect.js"></script><script src="/calibration_status.js"></script><script src="/robot_tools.js"></script>')
    h=h.replace('data-path="main" href="#"','data-path="main" href="/"').replace('data-path="check-device" href="#"','data-path="check-device" href="/device"')
    a=h.index('<div class="flex flex-col gap-space-xs px-space-sm py-space-sm rounded-lg bg-surface-container-lowest'); b=h.index('</aside>',a)
    h=h[:a]+'<div id="system" class="p-space-sm text-on-surface-variant">Đang kiểm tra môi trường…</div>'+h[b:]
    a=h.index('<header class='); b=h.index('</header>',a)+len('</header>')
    return add_language_switch(h[:a]+'<header class="fixed top-0 left-64 right-0 h-14 bg-surface-dim z-40 px-space-xl flex items-center border-b border-surface-container-high text-on-surface-variant">Workspace / SkyNex</header>'+h[b:])

def device_page():
    # Keep the actual Stitch device shell and its theme; replace demo content.
    h=(ROOT/"stitch/device.html").read_text(encoding="utf-8")
    h=re.sub(r'<link[^>]*href="https://fonts\.googleapis\.com[^>]*>', "", h)
    h=re.sub(r'<link[^>]*href="https://fonts\.gstatic\.com[^>]*>', "", h)
    h=h.replace('<script src="https://cdn.tailwindcss.com"></script>', '<link rel="stylesheet" href="/assets/fonts.css"><script src="/assets/tailwind.js"></script>')
    h=h.replace('data-path="main" href="#"','data-path="main" href="/"').replace('data-path="check-device" href="#"','data-path="check-device" href="/device"')
    a=h.index('<div class="flex flex-col gap-space-xs px-space-sm py-space-sm rounded-lg bg-surface-container-lowest'); b=h.index('</aside>',a)
    h=h[:a]+'<div id="system" class="p-space-sm text-on-surface-variant">Đang kiểm tra môi trường…</div>'+h[b:]
    a=h.index('<header class='); b=h.index('</header>',a)+len('</header>')
    h=h[:a]+'<header class="fixed top-0 left-64 right-0 h-14 bg-surface-dim z-40 px-space-xl flex items-center border-b border-surface-container-high text-on-surface-variant">Workspace / Check device</header>'+h[b:]
    main=h.index('<main class=')
    end=h.index('>',main)+1
    return add_language_switch(h[:end]+(ROOT/"device_body.html").read_text(encoding="utf-8")+'</main></div><script src="/usb_connect.js"></script><script src="/device.js"></script><script src="/camera_controls.js"></script></body></html>')


def prepare_page():
    h=device_page()
    a=h.index("<main class=")
    content_start=h.index(">",a)+1
    end=h.index("</main>",content_start)
    device=(ROOT/"device_body.html").read_text(encoding="utf-8")
    camera_start=device.index('<section id="camera-section"')
    camera_end=device.rindex("</section>")+len("</section>")
    cameras=device[camera_start:camera_end]
    body=(ROOT/"prepare_body.html").read_text(encoding="utf-8").replace("<!--CAMERAS-->",cameras)
    h=h[:content_start]+body+h[end:]
    h=h.replace("Workspace / Check device","Workspace / Chuẩn bị chạy")
    return h.replace('<script src="/device.js"></script>','<script src="/inference_client.js"></script><script src="/inference_charts.js"></script><script src="/inference_settings_ui.js"></script><script src="/prepare.js"></script>')

def serial_ports():
    return [item['path'] for item in windows_serial_devices()]




def read_calibration_names():
    file=DATA/"calibration_names.json"
    if not file.exists(): return {"leader":"","follower":""}
    data=json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(data,dict): raise ValueError("File tên calibration không hợp lệ.")
    return {role:data.get(role,"") for role in ("leader","follower")}

def save_calibration_names(data):
    names={}
    for role in ("leader","follower"):
        value=data.get(role,"")
        if not isinstance(value,str): raise ValueError("Tên calibration không hợp lệ.")
        value=value.strip()
        if value and not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",value):
            raise ValueError("Tên chỉ được chứa chữ không dấu, số, dấu gạch ngang hoặc gạch dưới (tối đa 80 ký tự).")
        names[role]=value
    with lock:
        DATA.mkdir(exist_ok=True)
        file=DATA/"calibration_names.json"
        tmp=file.with_suffix(".tmp")
        tmp.write_text(json.dumps(names,ensure_ascii=False,indent=2),encoding="utf-8")
        os.replace(tmp,file)
    return names


def calibration_files():
    return {role:sorted(p.stem for p in (DATA/'calibration'/role).glob('*.json') if p.is_file()) for role in ('leader','follower')}

def read_calibration_profiles():
    file=DATA/"calibration_profiles.json"
    if file.exists():
        state=json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(state,dict) or not isinstance(state.get("profiles"),list): raise ValueError("Danh sách cấu hình không hợp lệ.")
    else: state={"profiles":[],"selected":""}
    files=calibration_files()
    profiles=sorted({x for x in state["profiles"] if isinstance(x,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}",x)} | {x for names in files.values() for x in names if re.fullmatch(r"[A-Za-z0-9_-]{1,80}",x)})
    selected=state.get("selected","")
    return {"profiles":profiles,"selected":selected if selected in profiles else "","files":files}

def select_calibration_profile(data):
    name=data.get("name","")
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",name):
        raise ValueError("Tên chỉ gồm chữ không dấu, số, dấu gạch ngang hoặc gạch dưới (tối đa 80 ký tự).")
    action=data.get("action")
    if action not in ("create","select","delete"): raise ValueError("Thao tác không hợp lệ.")
    with lock:
        state=read_calibration_profiles()
        exists=name in state["profiles"]
        if action=="delete":
            if not exists: raise ValueError("Không tìm thấy cấu hình.")
            if calibration_process is not None or teleoperation_process is not None or inference_process is not None:
                raise ValueError("Dừng calibration, teleoperation và model trước khi xóa hồ sơ.")
            paths=[DATA/'calibration'/role/(name+'.json') for role in ('leader','follower')]
            if any(p.is_symlink() for p in paths): raise ValueError("Không thể xóa file calibration là liên kết.")
            archive=DATA/'calibration_archive'/uuid.uuid4().hex
            moved=[]
            try:
                for path in paths:
                    if path.exists():
                        if not path.is_file(): raise ValueError("Đường dẫn calibration không phải file.")
                        target=archive/path.parent.name/path.name;target.parent.mkdir(parents=True,exist_ok=True)
                        os.replace(path,target);moved.append((path,target))
                file=DATA/"calibration_profiles.json";tmp=file.with_suffix(".tmp")
                tmp.write_text(json.dumps({"profiles":[p for p in state["profiles"] if p!=name],"selected":"" if state["selected"]==name else state["selected"]},ensure_ascii=False,indent=2),encoding="utf-8")
                os.replace(tmp,file)
            except Exception:
                for original,backup in reversed(moved): os.replace(backup,original)
                raise
            return read_calibration_profiles()
        if action=="create" and exists: raise ValueError("Tên này đã tồn tại; hãy chọn trong danh sách.")
        if action=="select" and not exists: raise ValueError("Không tìm thấy cấu hình.")
        if not exists: state["profiles"].append(name)
        DATA.mkdir(exist_ok=True)
        file=DATA/"calibration_profiles.json";tmp=file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"profiles":state["profiles"],"selected":name},ensure_ascii=False,indent=2),encoding="utf-8")
        os.replace(tmp,file)
        return read_calibration_profiles()


def windows_serial_devices():
    # Only enumerate already-present Windows serial devices; never open a port.
    script = r"""$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new()
Get-Command Get-PnpDevice -ErrorAction Stop | Out-Null
$devices=@(Get-PnpDevice -PresentOnly -Class Ports -ErrorAction SilentlyContinue |
  Where-Object { $_.FriendlyName -match '\(COM[0-9]+\)' } |
  Select-Object FriendlyName,InstanceId)
ConvertTo-Json -InputObject $devices -Compress
"""
    encoded=base64.b64encode(script.encode("utf-16le")).decode("ascii")
    try:
        result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-EncodedCommand",encoded],capture_output=True,timeout=15,check=False)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise RuntimeError("Không thể đọc cổng Windows: "+str(exc)) from exc
    if result.returncode:
        raise RuntimeError("Không đọc được danh sách cổng Windows.")
    try:
        records=json.loads(result.stdout.decode("utf-8-sig"))
    except (UnicodeError,ValueError) as exc:
        raise RuntimeError("Windows trả về danh sách cổng không hợp lệ.") from exc
    if isinstance(records,dict): records=[records]
    if not isinstance(records,list): raise RuntimeError("Windows trả về danh sách cổng không hợp lệ.")
    devices=[]
    for item in records:
        if not isinstance(item,dict): continue
        friendly=item.get("FriendlyName") or ""
        identity=item.get("InstanceId") or ""
        match=re.search(r"\((COM[0-9]+)\)",friendly,re.IGNORECASE)
        if match and identity:
            devices.append({"identity":identity,"path":match.group(1).upper(),"label":friendly})
    return sorted(devices,key=lambda x:x["path"])

def serial_port_devices():
    return windows_serial_devices()


calibration_session={"state":"idle"}
calibration_process=None
CALIBRATION_START_TIMEOUT_SECONDS=45
teleoperation_process=None
teleoperation_session={"state":"idle"}
inference_process=None
inference_session={"state":"idle"}

def inference_start(model_id,checkpoint,duration,prompt,fps=30,settings=None):
    global inference_process,inference_session
    if not isinstance(duration,int) or isinstance(duration,bool) or not 1<=duration<=3600: raise ValueError('Thời gian chạy phải từ 1 đến 3600 giây.')
    if not isinstance(prompt,str) or len(prompt)>2000: raise ValueError('Prompt không hợp lệ.')
    if not isinstance(fps,int) or isinstance(fps,bool) or not 1<=fps<=60: raise ValueError('FPS phải là số nguyên từ 1 đến 60.')
    with lock:
        if inference_process is not None: raise ValueError('Một phiên model đang chạy.')
        check=calibration_preflight('follower','')
        if not check['ready']: raise ValueError(' '.join(check['issues']))
        if not check['existing']: raise ValueError('Follower chưa có file calibration cho hồ sơ hiện tại.')
        model=next((item for item in available_models() if item.get('id')==model_id),None)
        if not model: raise ValueError('Không tìm thấy model trong thư viện.')
        cp=next((item for item in checkpoints(model['path']) if item['path']==checkpoint),None)
        if not cp: raise ValueError('Checkpoint không thuộc model đã chọn.')
        from inference_settings import validate_settings
        config_data=json.loads((Path(checkpoint)/'config.json').read_text(encoding='utf-8'))
        options=validate_settings(settings,config_data)
        session_id=uuid.uuid4().hex
        process=subprocess.Popen([sys.executable,'-u',str(ROOT/'inference_worker.py'),checkpoint,check['port'],check['profile'],str(duration),prompt,str(fps),json.dumps(options)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',bufsize=1)
        inference_process=process
        inference_session={'id':session_id,'state':'loading','message':'Đang nạp model…'}
    def listen():
        global inference_process
        try:
            for line in process.stdout:
                try: event=json.loads(line)
                except ValueError: continue
                if not isinstance(event,dict): continue
                with lock:
                    if inference_session.get('id')!=session_id: continue
                    update={k:v for k,v in event.items() if k in ('state','message','cameras','elapsed','telemetry','command_fps','camera_fps')}
                    if inference_session.get('state')=='stopping' and update.get('state') in ('loading','connecting','waiting','running'):
                        update.pop('state',None);update.pop('message',None)
                    inference_session.update(update)
            process.wait()
            with lock:
                if inference_session.get('id')==session_id:
                    if inference_session.get('state') not in ('stopped','error'):
                        inference_session.update(state='error',message='Tiến trình model đã dừng bất thường.')
                    inference_process=None
        finally:
            if process.stdin: process.stdin.close()
            if process.stdout: process.stdout.close()
            if process.stderr: process.stderr.close()
    threading.Thread(target=listen,daemon=True).start()
    return {'id':session_id}

def inference_command(session_id,command,images=None):
    with lock:
        if not inference_process or inference_session.get('id')!=session_id: raise ValueError('Phiên model không còn hoạt động.')
        if command not in ('frame','stop','abort'): raise ValueError('Lệnh không hợp lệ.')
        if command=='stop' and inference_session.get('state') in ('stopping','returning'):
            command='abort'
        if command=='frame':
            if inference_session.get('state')=='returning': return
            if inference_session.get('state') not in ('waiting','running'): raise ValueError('Model chưa sẵn sàng nhận ảnh.')
            if not isinstance(images,dict) or any(k not in ('head','wrist','side') or not isinstance(v,str) or len(v)>1600000 for k,v in images.items()): raise ValueError('Ảnh camera không hợp lệ.')
        inference_process.stdin.write(json.dumps({'command':command,'images':images})+'\n');inference_process.stdin.flush()
        if command=='stop': inference_session.update(state='stopping',message='Đang dừng model và chuẩn bị thu Follower…')
        elif command=='abort': inference_session.update(state='stopping',message='Đang dừng Follower ngay…')

def save_inference_csv(session_id,samples):
    with lock:
        if not isinstance(session_id,str) or inference_session.get('id')!=session_id or inference_session.get('state') not in ('stopped','error'):
            raise ValueError('Chỉ có thể lưu dữ liệu của phiên đã kết thúc.')
        if not isinstance(samples,list) or not 1<=len(samples)<=22000: raise ValueError('Không có dữ liệu hợp lệ để lưu.')
        rows=[]
        def number(value,optional=False):
            if optional and value is None: return ''
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value): raise ValueError('Dữ liệu biểu đồ không hợp lệ.')
            return value
        for sample in samples:
            if not isinstance(sample,dict): raise ValueError('Dữ liệu biểu đồ không hợp lệ.')
            actual=sample.get('measured');target=sample.get('target')
            if not isinstance(actual,list) or len(actual)!=6 or not isinstance(target,list) or len(target)!=6: raise ValueError('Dữ liệu khớp không hợp lệ.')
            rows.append([number(sample.get('time')),*[number(x) for x in actual],*[number(x) for x in target],number(sample.get('command_fps'),True),number(sample.get('camera_fps'),True)])
        folder=DATA/'inference_exports';folder.mkdir(parents=True,exist_ok=True)
        dest=folder/('inference-'+session_id+'-'+uuid.uuid4().hex[:8]+'.csv')
        with dest.open('x',encoding='utf-8-sig',newline='') as file:
            writer=csv.writer(file);joints=('shoulder_pan','shoulder_lift','elbow_flex','wrist_flex','wrist_roll','gripper')
            writer.writerow(['time_s',*[x+'_measured' for x in joints],*[x+'_target' for x in joints],'command_fps','camera_fps']);writer.writerows(rows)
        return {'path':str(dest.resolve()),'samples':len(rows)}

def teleoperation_preflight():
    issues=[]
    profile=read_calibration_profiles()["selected"]
    files=calibration_files()
    records=read_robot_ports()
    ports={};attach_roles=[]
    if not profile: issues.append("Chọn hồ sơ trong Calibration.")
    for role in ("leader","follower"):
        label=role.capitalize()
        if not profile or profile not in files[role]: issues.append(label+": chưa có file calibration cho hồ sơ này.")
        identity=records.get(role,{}).get("identity","")
        found=match_windows_device(identity)
        if len(found)!=1:
            issues.append(label+": Không tìm thấy cổng USB trên Windows." if identity else label+": chưa có nhận dạng USB; hãy tìm cổng một lần.")
            if identity: attach_roles.append(role)
        else: ports[role]=found[0]
    if len(ports)==2 and ports['leader']==ports['follower']: issues.append("Leader và Follower phải là hai thiết bị khác nhau.")
    if calibration_process is not None: issues.append("Calibration đang chạy.")
    if teleoperation_process is not None: issues.append("Teleoperation đang chạy.")
    if inference_process is not None: issues.append("Model đang điều khiển robot.")
    can_attach=bool(attach_roles) and len(issues)==len(attach_roles)
    return {"ready":not issues,"issues":issues,"profile":profile,"ports":ports,"attach_roles":attach_roles,"can_attach":can_attach}

def teleoperation_start(expected_profile):
    global teleoperation_process,teleoperation_session
    with lock:
        check=teleoperation_preflight()
        if not check['ready']: raise ValueError(' '.join(check['issues']))
        if check['profile']!=expected_profile: raise ValueError('Hồ sơ đã thay đổi; hãy kiểm tra lại.')
        session_id=uuid.uuid4().hex
        process=subprocess.Popen([sys.executable,'-u',str(ROOT/'teleoperation_worker.py'),check['ports']['leader'],check['ports']['follower'],check['profile']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',bufsize=1)
        teleoperation_process=process
        teleoperation_session={'id':session_id,'state':'connecting','message':'Đang kết nối hai tay robot…','joints':{}}
    def listen():
        global teleoperation_process
        try:
            for line in process.stdout:
                try: event=json.loads(line)
                except ValueError: continue
                if not isinstance(event,dict): continue
                with lock:
                    if teleoperation_session.get('id')!=session_id: continue
                    update={k:v for k,v in event.items() if k in ('state','message','joints')}
                    if teleoperation_session.get('state')=='stopping' and update.get('state')=='running':
                        update.pop('state',None);update.pop('message',None)
                    teleoperation_session.update(update)
            process.wait()
            with lock:
                if teleoperation_session.get('id')==session_id:
                    if teleoperation_session.get('state') not in ('stopped','error'):
                        teleoperation_session.update(state='error',message='Tiến trình teleoperation đã dừng bất thường.')
                    teleoperation_process=None
        finally:
            if process.stdin: process.stdin.close()
            if process.stdout: process.stdout.close()
    threading.Thread(target=listen,daemon=True).start()
    return {'id':session_id}

def teleoperation_command(session_id,command):
    with lock:
        if not teleoperation_process or teleoperation_session.get('id')!=session_id: raise ValueError('Phiên teleoperation không còn hoạt động.')
        if command not in ('heartbeat','stop'): raise ValueError('Lệnh không hợp lệ.')
        if command=='heartbeat' and teleoperation_session.get('state')=='stopping': return
        teleoperation_process.stdin.write(json.dumps({'command':command})+'\n')
        teleoperation_process.stdin.flush()
        if command=='stop': teleoperation_session.update(state='stopping',message='Đang dừng và ngắt kết nối…')

def match_windows_device(identity):
    if not isinstance(identity,str) or not identity:return []
    return sorted({item['path'] for item in windows_serial_devices() if item['identity'].casefold()==identity.casefold()})


def read_robot_ports():
    file=DATA/"robot_ports.json"
    if not file.exists(): return {}
    value=json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(value,dict): raise ValueError("Không đọc được cấu hình cổng robot.")
    return value

def save_windows_robot_port(role,port,identity):
    if role not in ("leader","follower"): raise ValueError("Loại robot không hợp lệ.")
    matches=[d for d in windows_serial_devices() if d["path"]==port and d["identity"]==identity]
    if len(matches)!=1: raise ValueError("Windows không còn thấy đúng thiết bị. Hãy dò cổng lại.")
    with lock:
        records=read_robot_ports()
        other="follower" if role=="leader" else "leader"
        if (records.get(other,{}).get("identity") or "").casefold()==identity.casefold():
            raise ValueError("Thiết bị này đã được gán cho "+other.capitalize()+".")
        records[role]={"port":port,"identity":identity}
        DATA.mkdir(exist_ok=True)
        file=DATA/"robot_ports.json";tmp=file.with_suffix(".tmp")
        tmp.write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding="utf-8")
        os.replace(tmp,file)
        return records


def connect_windows_robot(role):
    if role not in ('leader','follower'): raise ValueError('Chọn Leader hoặc Follower.')
    identity=read_robot_ports().get(role,{}).get('identity','')
    ports=match_windows_device(identity)
    if len(ports)!=1: raise ValueError('Không tìm thấy cổng Windows duy nhất. Cắm robot và tìm cổng lại.')
    return {'state':'native','port':ports[0],'message':'Đã nhận cổng Windows; chưa xác nhận kết nối motor.'}

def calibration_preflight(role,identity):
    issues=[]
    if role not in ("leader","follower"): issues.append("Chọn Leader hoặc Follower.")
    with lock:
        profile=read_calibration_profiles()["selected"]
        if role in ("leader","follower"):
            identity=read_robot_ports().get(role,{}).get("identity") or identity
    if not profile: issues.append("Chọn hoặc tạo hồ sơ robot.")
    if importlib.util.find_spec("rustypot") is None: issues.append("Thiếu driver rustypot của LeRobot.")
    if not identity: issues.append("Hãy dùng Tìm cổng để nhận diện USB trên Windows trước.")
    ports=match_windows_device(identity)
    if len(ports)!=1: issues.append("Không tìm thấy cổng robot trên Windows.")
    exists=bool(role in ("leader","follower") and profile and profile in calibration_files()[role])
    with lock:
        if calibration_process is not None or calibration_session.get("state") in ("connecting","middle","range","cancelling"):
            issues.append("Một phiên calibration khác đang chạy.")
        if teleoperation_process is not None: issues.append("Teleoperation đang chạy.")
        if inference_process is not None: issues.append("Model đang điều khiển robot.")
    return {"ready":not issues,"issues":issues,"port":ports[0] if len(ports)==1 else None,"profile":profile,"existing":exists}

def verify_calibration(role,expected_profile):
    with lock:
        check=calibration_preflight(role,'')
        if check['profile']!=expected_profile: raise ValueError('Hồ sơ đã thay đổi; hãy kiểm tra lại.')
        if not check['ready']: raise ValueError(' '.join(check['issues']))
        if not check['existing']: raise ValueError('Không tìm thấy file calibration của hồ sơ này.')
        process=subprocess.Popen([sys.executable,'-u',str(ROOT/'calibration_verify_worker.py'),role,check['port'],check['profile'],str(DATA/'calibration'/role)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8')
        try:
            output,_=process.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            if os.name=='nt': subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
            else: process.kill()
            process.communicate()
            raise ValueError('Kiểm tra motor quá thời gian; hãy kiểm tra cổng và kết nối.')
        try: result=json.loads(output)
        except ValueError: raise ValueError('Không đọc được kết quả kiểm tra motor.')
        if result.get('error'): raise ValueError('Không kiểm tra được motor: '+result['error'])
        if not isinstance(result.get('matched'),bool): raise ValueError('Không đọc được kết quả kiểm tra motor.')
        return {'role':role,'profile':check['profile'],'port':check['port'],'matched':result['matched']}

def calibration_start(role,identity,replace=False,expected_profile=None):
    global calibration_process,calibration_session
    with lock:
        check=calibration_preflight(role,identity)
        if not check["ready"]: raise ValueError(" ".join(check["issues"]))
        if expected_profile!=check["profile"]: raise ValueError("Hồ sơ đã thay đổi. Hãy kiểm tra và bắt đầu lại.")
        if not isinstance(replace,bool): raise ValueError("Xác nhận không hợp lệ.")
        if check["existing"] and not replace: raise ValueError("File đã tồn tại. Hãy xác nhận hiệu chuẩn lại.")
        if replace and not check["existing"]: raise ValueError("File cũ không còn tồn tại. Hãy kiểm tra và bắt đầu lại.")
        session_id=uuid.uuid4().hex
        process=subprocess.Popen([sys.executable,"-u",str(ROOT/"calibration_worker.py"),role,check["port"],check["profile"],"replace" if replace else "new"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding="utf-8",errors="replace",bufsize=1)
        calibration_process=process
        calibration_session={"id":session_id,"state":"connecting","message":"Đang khởi tạo LeRobot…","joints":{},"role":role,"profile":check["profile"]}
    stderr_lines=[]
    def listen_stderr():
        try:
            for line in process.stderr:
                if line.strip(): stderr_lines.append(line.strip()[-800:])
                if len(stderr_lines)>4: del stderr_lines[:-4]
        except (OSError,ValueError): pass
    threading.Thread(target=listen_stderr,daemon=True).start()
    def startup_watchdog():
        time.sleep(CALIBRATION_START_TIMEOUT_SECONDS)
        with lock:
            expired=(calibration_session.get("id")==session_id and calibration_session.get("state")=="connecting" and process.poll() is None)
            if expired:
                calibration_session.update(state="error",message="Khởi tạo LeRobot quá 45 giây. Kiểm tra dây USB, nguồn robot, cổng Windows và cài đặt SkyNex.")
        if expired:
            try:
                if os.name=="nt": subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False,timeout=10)
                else: process.kill()
            except (OSError,subprocess.SubprocessError): pass
    threading.Thread(target=startup_watchdog,daemon=True).start()
    def listen():
        global calibration_process
        try:
            for line in process.stdout:
                try:event=json.loads(line)
                except ValueError: continue
                with lock:
                    if calibration_session.get("id")!=session_id: continue
                    if isinstance(event,dict):
                        update={k:v for k,v in event.items() if k in ("state","message","joints","save_ready")}
                        current=calibration_session.get("state")
                        # Buffered readings must not undo a pending cancel/save command.
                        if current in ("cancelling","finishing") and update.get("state")=="range":
                            retry=current=="finishing" and str(update.get("message","")).startswith("Chưa ghi được")
                            if not retry:
                                update.pop("state",None);update.pop("message",None)
                        calibration_session.update(update)
            code=process.wait()
            with lock:
                if calibration_session.get("id")==session_id and calibration_session.get("state") not in ("complete","cancelled","error") and stderr_lines:
                    calibration_session.update(state="error",message="Calibration worker stopped. Details: "+" ".join(stderr_lines)[-1200:])
            with lock:
                if calibration_session.get("id")==session_id:
                    if calibration_session.get("state") not in ("complete","cancelled","error"):
                        calibration_session.update(state="error",message="Tiến trình calibration đã dừng bất thường.")
                    calibration_process=None
        finally:
            if process.stdin: process.stdin.close()
            if process.stdout: process.stdout.close()
            if process.stderr: process.stderr.close()
    threading.Thread(target=listen,daemon=True).start()
    return {"id":session_id}

def calibration_command(session_id,command):
    with lock:
        if not calibration_process or calibration_session.get("id")!=session_id: raise ValueError("Phiên calibration không còn hoạt động.")
        allowed={"range":"finish"}
        state=calibration_session.get("state")
        if command!="cancel" and allowed.get(state)!=command: raise ValueError("Thao tác không phù hợp với bước hiện tại.")
        if command=="finish":
            from calibration_range import REQUIRED_JOINTS
            joints=calibration_session.get("joints")
            def valid_joint(name):
                item=joints.get(name) if isinstance(joints,dict) else None
                value=item.get("position") if isinstance(item,dict) else None
                return isinstance(item,dict) and item.get("save_ready") is True and item.get("error") is not True and isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)
            if calibration_session.get("save_ready") is not True or not all(valid_joint(name) for name in REQUIRED_JOINTS):
                raise ValueError("Cần ghi đủ chuyển động tối thiểu cho cả 6 khớp trước khi lưu.")
        if command=="cancel" and state not in ("connecting","middle","range"): raise ValueError("Phiên không thể dừng.")
        calibration_process.stdin.write(json.dumps({"command":command})+"\n");calibration_process.stdin.flush()
        if command=="cancel": calibration_session.update(state="cancelling",message="Đang dừng và ngắt kết nối…")
        elif command=="finish": calibration_session.update(state="finishing",message="Đang xác nhận phạm vi khớp…")


def check_checkpoint_files(model_id,checkpoint_path):
    with lock:
        model=next((item for item in available_models() if item.get('id')==model_id),None)
        if not model: raise ValueError('Không tìm thấy model trong thư viện.')
        if not any(cp['path']==checkpoint_path for cp in checkpoints(model['path'])):
            raise ValueError('Checkpoint không thuộc model đã chọn.')
        from model_audit import audit_checkpoint,checkpoint_robot_compatibility
        return {'issues':audit_checkpoint(checkpoint_path,files_only=True),'robot_compatibility':checkpoint_robot_compatibility(checkpoint_path)}

def validate_checkpoint(model_id, checkpoint_path, camera_roles=None):
    with lock:
        model=next((item for item in available_models() if item.get("id")==model_id),None)
    if model is None:
        raise ValueError("Không tìm thấy model trong thư viện.")
    matched=next((cp for cp in checkpoints(model["path"]) if cp["path"]==checkpoint_path),None)
    if matched is None:
        raise ValueError("Checkpoint không thuộc model đã chọn.")
    policy=matched["policy"]
    if not re.fullmatch(r"[a-z][a-z0-9_]*",policy):
        raise ValueError("Loại policy trong checkpoint không hợp lệ.")
    import importlib
    try:
        importlib.import_module("lerobot.policies."+policy+".configuration_"+policy)
    except ModuleNotFoundError as exc:
        raise ValueError("Không thể nạp cấu hình policy "+policy+"; loại model hoặc thư viện cần thiết chưa có: "+str(exc)) from exc
    from lerobot.configs.policies import PreTrainedConfig
    config=PreTrainedConfig.from_pretrained(checkpoint_path,local_files_only=True)
    weights=Path(checkpoint_path)/"model.safetensors"
    from policy_runtime import inspect_features,read_camera_renames,portable_preprocessor_config
    from inference_settings import validate_settings
    roles=validate_settings({'camera_roles':camera_roles or {}},{'type':policy})['camera_roles']
    cameras=inspect_features(config,read_camera_renames(checkpoint_path),roles)
    with portable_preprocessor_config(checkpoint_path):pass
    return {"policy":config.type,"weights_present":weights.is_file(),"images":list(cameras),"camera_roles":cameras,"message":"LeRobot đã đọc được cấu hình; chưa nạp weights hoặc chạy inference."}

def inference_checkpoint_options(model_id,checkpoint_path):
    from inference_settings import checkpoint_options,robot_compatibility
    with lock: model=next((m for m in available_models() if m.get('id')==model_id),None)
    if not model or not any(cp['path']==checkpoint_path for cp in model['checkpoints']): raise ValueError('Checkpoint không thuộc model đã chọn.')
    config=json.loads((Path(checkpoint_path)/'config.json').read_text(encoding='utf-8'))
    from policy_runtime import read_camera_renames,CAMERA_ROLES
    rename=read_camera_renames(checkpoint_path)
    inputs=[]
    for key,feature in config.get('input_features',{}).items():
        if not key.startswith('observation.images.'): continue
        matches=[src for src,dst in rename.items() if dst==key and isinstance(src,str) and src.startswith('observation.images.')]
        if len(matches)>1: raise ValueError('Checkpoint ánh xạ nhiều camera vào '+key+'.')
        raw=matches[0] if matches else key
        inputs.append({'source':raw,'policy':key,'default':CAMERA_ROLES.get(raw.rsplit('.',1)[-1].lower(),'')})
    return {**checkpoint_options(config),'camera_inputs':inputs,'robot_compatibility':robot_compatibility(config)}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,format,*args):
        if urlparse(self.path).path in ('/api/teleoperation-session','/api/inference-session','/api/inference-frame'): return
        super().log_message(format,*args)
    def reply(self,code,data,kind="application/json; charset=utf-8"):
        raw=data if isinstance(data,bytes) else data.encode("utf-8")
        self.send_response(code); self.send_header("Content-Type",kind); self.send_header("Content-Length",str(len(raw))); self.send_header("Cache-Control","no-store"); self.end_headers(); self.wfile.write(raw)
    def js(self,code,data): self.reply(code,json.dumps(data,ensure_ascii=False))
    def do_GET(self):
        try:
            path=urlparse(self.path).path
            if path=="/": self.reply(200,page(),"text/html; charset=utf-8")
            elif path=="/device": self.reply(200,device_page(),"text/html; charset=utf-8")
            elif path=="/prepare": self.reply(200,prepare_page(),"text/html; charset=utf-8")
            elif path in ("/studio.js","/device.js","/prepare.js","/camera_controls.js","/prepare_modal.js","/robot_tools.js","/so101_viewer.js","/inference_client.js","/inference_charts.js","/inference_settings_ui.js","/usb_connect.js","/calibration_status.js","/i18n.js"): self.reply(200,(ROOT/path.lstrip("/")).read_bytes(),"text/javascript; charset=utf-8")
            elif path=="/api/ports": self.js(200,serial_ports())
            elif path=="/api/port-devices": self.js(200,serial_port_devices())
            elif path=="/api/windows-port-devices": self.js(200,windows_serial_devices())
            elif path=="/api/robot-ports":
                with lock:self.js(200,read_robot_ports())
            elif path=="/api/calibration-preflight":
                query=parse_qs(urlparse(self.path).query)
                self.js(200,calibration_preflight(query.get("role",[""])[0],query.get("identity",[""])[0]))
            elif path=="/api/calibration-session":
                with lock:self.js(200,dict(calibration_session))
            elif path=="/api/teleoperation-preflight":
                with lock:self.js(200,teleoperation_preflight())
            elif path=="/api/teleoperation-session":
                with lock:self.js(200,dict(teleoperation_session))
            elif path=="/api/inference-session":
                with lock:self.js(200,dict(inference_session))
            elif path=="/api/inference-devices":
                from inference_settings import hardware_devices
                self.js(200,hardware_devices())
            elif path=="/api/calibration-profiles":
                with lock: self.js(200,read_calibration_profiles())
            elif path=="/api/calibration-names":
                with lock: self.js(200,read_calibration_names())
            elif path=="/api/calibrations":
                self.js(200,calibration_files())
            elif path.startswith("/assets/"):
                name=path.removeprefix("/assets/")
                if not re.fullmatch(r"(?:[a-zA-Z0-9_.-]+|so101/(?:assets/)?[a-zA-Z0-9_.-]+)", name): return self.js(404,{"error":"Không tìm thấy"})
                asset=ROOT/"studio_assets"/name
                if not asset.is_file(): return self.js(404,{"error":"Không tìm thấy"})
                content_type="model/gltf-binary" if name.endswith(".glb") else mimetypes.guess_type(name)[0] or "application/octet-stream"
                self.reply(200,asset.read_bytes(),content_type)
            elif path=="/api/models":
                with lock: self.js(200,available_models())
            elif path=="/api/lelab-source": self.js(200,read_lelab_source())
            elif path=="/api/jobs":
                with lock: self.js(200,list(jobs.values()))
            elif path=="/api/system":
                try: version=importlib.metadata.version("lerobot")
                except importlib.metadata.PackageNotFoundError: version="chưa cài"
                self.js(200,{"lerobot":version,"python":platform.python_version()})
            else: self.js(404,{"error":"Không tìm thấy"})
        except Exception as e: self.js(500,{"error":str(e)})
    def do_POST(self):
        try:
            origin=self.headers.get("Origin","")
            if origin and origin!="http://"+self.headers.get("Host",""): return self.js(403,{"error":"Origin không hợp lệ"})
            length=int(self.headers.get("Content-Length","0"))
            limit=12000000 if self.path=='/api/inference-export' else 5000000 if self.path=='/api/inference-frame' else 8192
            if not 0<length<=limit: raise ValueError("Dữ liệu không hợp lệ")
            data=json.loads(self.rfile.read(length))
            if self.path=="/api/attach-robot":
                with lock:
                    if calibration_process is not None or teleoperation_process is not None or inference_process is not None: raise ValueError("Không thể chuyển USB khi robot đang hoạt động.")
                self.js(200,connect_windows_robot(data.get("role")))
            elif self.path=="/api/inference-start": self.js(200,inference_start(data.get('id'),data.get('path'),data.get('duration'),data.get('prompt',''),data.get('fps',30),data.get('settings')))
            elif self.path=="/api/inference-frame": inference_command(data.get('id'),'frame',data.get('images'));self.js(200,{'ok':True})
            elif self.path=="/api/inference-stop": inference_command(data.get('id'),'abort' if data.get('abort') is True else 'stop');self.js(200,{'ok':True})
            elif self.path=="/api/inference-export": self.js(200,save_inference_csv(data.get('id'),data.get('samples')))
            elif self.path=="/api/teleoperation-start": self.js(200,teleoperation_start(data.get("expected_profile")))
            elif self.path=="/api/teleoperation-command": teleoperation_command(data.get('id'),data.get('command')); self.js(200,{'ok':True})
            elif self.path=="/api/robot-ports": self.js(200,save_windows_robot_port(data.get("role"),data.get("port"),data.get("identity")))
            elif self.path=="/api/calibration-start": self.js(200,calibration_start(data.get("role"),data.get("identity"),data.get("replace",False),data.get("expected_profile")))
            elif self.path=="/api/calibration-command": calibration_command(data.get("id"),data.get("command")); self.js(200,{"ok":True})
            elif self.path=="/api/calibration-profiles": self.js(200,select_calibration_profile(data))
            elif self.path=="/api/calibration-verify": self.js(200,verify_calibration(data.get('role'),data.get('expected_profile')))
            elif self.path=="/api/remote-discovery":
                from remote_discovery import start, stop, scan, status
                action=data.get('action')
                if action not in ('start','stop','scan','status'): raise ValueError('Invalid discovery action')
                self.js(200,{'start':start,'stop':stop,'scan':scan,'status':status}[action]())
            elif self.path=="/api/calibration-names": self.js(200,save_calibration_names(data))
            elif self.path=="/api/lelab-source": self.js(200,set_lelab_source(data.get('path','')))
            elif self.path=="/api/lelab-disconnect": self.js(200,clear_lelab_source())
            elif self.path=="/api/pick-lelab-folder":
                if os.name!='nt':raise ValueError('Chọn thư mục chỉ hỗ trợ trên Windows.')
                chosen=subprocess.run([sys.executable,str(ROOT/'folder_picker.py')],capture_output=True,text=True,encoding='utf-8',timeout=180,check=True)
                self.js(200,{'path':chosen.stdout.strip()})
            elif self.path=="/api/validate-checkpoint": self.js(200,validate_checkpoint(data.get("id"),data.get("path"),data.get("camera_roles")))
            elif self.path=="/api/check-checkpoint-files": self.js(200,check_checkpoint_files(data.get("id"),data.get("path")))
            elif self.path=="/api/inference-options": self.js(200,inference_checkpoint_options(data.get('id'),data.get('path')))
            elif self.path=="/api/cancel-download": cancel_job(data.get("id")); self.js(200,{"ok":True})
            elif self.path=="/api/dismiss-download": dismiss_job(data.get("id")); self.js(200,{"ok":True})
            elif self.path=="/api/remove-model": remove_model(data.get("id")); self.js(200,{"ok":True})
            elif self.path=="/api/import":
                path=data.get('path','');name=model_name(data.get('name',''))
                add(path,'Thư mục Windows',name)
                local_path=str(Path(path).expanduser().resolve());job=uuid.uuid4().hex
                with lock: jobs[job]={'id':job,'repo':name or Path(local_path).name,'name':name,'state':'downloading','message':'Đang kiểm tra tài nguyên model…','files_done':0,'files_total':0};save_jobs()
                threading.Thread(target=download,args=(job,'--local',local_path),daemon=True).start();self.js(202,{'ok':True,'id':job})
            elif self.path=="/api/download":
                repo=data.get("repo","").strip().rstrip("/")
                if repo.startswith("https://huggingface.co/"): repo=repo[len("https://huggingface.co/"):]
                if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*",repo) or ".." in repo: raise ValueError("Nhập ID namespace/model hoặc URL repo Hugging Face.")
                name=model_name(data.get("name",""))
                job=uuid.uuid4().hex
                with lock: jobs[job]={"id":job,"repo":repo,"name":name,"state":"downloading","message":"Đang kết nối Hugging Face…","files_done":0,"files_total":0}; save_jobs()
                threading.Thread(target=download,args=(job,repo),daemon=True).start(); self.js(202,{"id":job})
            else: self.js(404,{"error":"Không tìm thấy"})
        except (ValueError,TypeError) as e: self.js(400,{"error":str(e)})
        except Exception as e: self.js(500,{"error":str(e)})
if __name__=="__main__":
    port=int(os.environ.get('SKYNEX_PORT','8765'))
    print(f"SkyNex: http://127.0.0.1:{port}",flush=True)
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        with lock:
            if inference_process and inference_process.poll() is None:
                try:
                    inference_process.stdin.write(json.dumps({'command':'abort'})+'\n')
                    inference_process.stdin.flush()
                except (OSError,ValueError): pass
            if teleoperation_process and teleoperation_process.poll() is None:
                try:
                    teleoperation_process.stdin.write(json.dumps({'command':'stop'})+'\n')
                    teleoperation_process.stdin.flush()
                except (OSError,ValueError): pass
            if calibration_process and calibration_process.poll() is None:
                try:
                    calibration_process.stdin.write(json.dumps({"command":"cancel"})+"\n")
                    calibration_process.stdin.flush()
                except (OSError,ValueError): pass
            for job,process in processes.items():
                if process.poll() is None:
                    jobs[job].update(state="interrupted",message="Đã gián đoạn do ứng dụng dừng.")
                    process.terminate()
            save_jobs()
        server.server_close()
