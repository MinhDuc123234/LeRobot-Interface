"""Offline loading and inference for compatible LeRobot policies.

This module does not connect to motors or send robot commands.
"""
import importlib
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path,PureWindowsPath

CAMERA_ROLES = {
    'cam_head': 'head', 'head': 'head', 'camera1': 'head',
    'cam_wrist': 'wrist', 'wrist': 'wrist', 'camera2': 'wrist',
    'cam_side': 'side', 'side': 'side', 'camera3': 'side',
}

def local_hf_snapshot(repo,checkpoint):
    """Find an existing Hugging Face snapshot on the local machine."""
    if not isinstance(repo,str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*',repo) or '..' in repo:
        return None
    roots=[p for p in Path(checkpoint).resolve().parents if p.name=='hub']
    roots.append(Path.home()/'.cache/huggingface/hub')
    for p in Path(__file__).resolve().parents:
        if p.parent.name.lower()=='users':roots.append(p/'.cache/huggingface/hub');break
    for root in dict.fromkeys(roots):
        base=root/('models--'+repo.replace('/','--'))
        try:
            ref=(base/'refs/main').read_text(encoding='utf-8').strip()
            if not re.fullmatch(r'[0-9a-f]{40,64}',ref):continue
            snapshot=base/'snapshots'/ref
            if (snapshot/'config.json').is_file() and any((snapshot/name).is_file() for name in ('model.safetensors','pytorch_model.bin')):
                return snapshot
        except OSError:continue
    return None

def read_camera_renames(checkpoint):
    file=Path(checkpoint)/'policy_preprocessor.json'
    if not file.is_file():return {}
    data=json.loads(file.read_text(encoding='utf-8'))
    steps=[s for s in data.get('steps',[]) if s.get('registry_name')=='rename_observations_processor']
    if len(steps)>1:raise ValueError('Checkpoint có nhiều bước đổi tên đầu vào; chưa hỗ trợ.')
    rename=steps[0].get('config',{}).get('rename_map',{}) if steps else {}
    if not isinstance(rename,dict):raise ValueError('Ánh xạ đầu vào trong checkpoint không hợp lệ.')
    return rename

def processor_overrides(checkpoint,device,tokenizer_repo=None,local_snapshot=None):
    overrides={'device_processor':{'device':device}}
    if tokenizer_repo and local_snapshot:
        data=json.loads((Path(checkpoint)/'policy_preprocessor.json').read_text(encoding='utf-8'))
        steps=[step for step in data.get('steps',[]) if step.get('registry_name')=='tokenizer_processor']
        if len(steps)==1 and steps[0].get('config',{}).get('tokenizer_name')==tokenizer_repo:
            overrides['tokenizer_processor']={'tokenizer_name':str(local_snapshot)}
    return overrides

def same_artifact(left,right):
    """Compare file contents before replacing a reference to a different tokenizer."""
    left,right=Path(left),Path(right)
    try:
        if left.samefile(right):return True
        if not left.is_dir() or not right.is_dir():return False
        a=sorted(p.relative_to(left) for p in left.rglob('*') if p.is_file())
        b=sorted(p.relative_to(right) for p in right.rglob('*') if p.is_file())
        if not a or a!=b:return False
        def digest(path):
            h=hashlib.sha256()
            with path.open('rb') as file:
                for chunk in iter(lambda:file.read(1024*1024),b''):h.update(chunk)
            return h.digest()
        return all((left/p).stat().st_size==(right/p).stat().st_size and digest(left/p)==digest(right/p) for p in a)
    except OSError:return False

@contextmanager
def portable_preprocessor_config(checkpoint):
    """Make a temporary manifest for bundled Windows tokenizer paths; never edit the checkpoint."""
    checkpoint=Path(checkpoint).resolve()
    source=checkpoint/'policy_preprocessor.json'
    if not source.is_file():
        yield None;return
    data=json.loads(source.read_text(encoding='utf-8'));changed=False
    for step in data.get('steps',[]):
        for key,value in step.get('artifacts',{}).items():
            if not isinstance(value,str):raise ValueError('Đường dẫn artifact trong checkpoint không hợp lệ.')
            win=PureWindowsPath(value)
            if not win.is_absolute() or not win.drive:
                rel=Path(value)
                if rel.is_absolute() or '..' in rel.parts or '..' in win.parts:
                    raise ValueError('Đường dẫn artifact không hợp lệ: '+value)
                if not (checkpoint/rel).exists():
                    raise ValueError('Checkpoint thiếu artifact '+value+'. Hãy import đầy đủ checkpoint.')
                continue
            if step.get('registry_name')!='tokenizer_processor' or key!='tokenizer_name' or win.name.lower()!='tokenizer':
                raise ValueError('Checkpoint chứa đường dẫn artifact Windows chưa được hỗ trợ: '+value)
            local=checkpoint/'tokenizer'
            if not local.is_dir() or not (local/'tokenizer.json').is_file():
                raise ValueError('Checkpoint thiếu thư mục tokenizer đi kèm. Hãy import đầy đủ checkpoint.')
            referenced=Path(value)
            if referenced is not None and referenced.exists():
                if not same_artifact(local,referenced):
                    raise ValueError('Tokenizer đi kèm khác file được checkpoint tham chiếu; không thể tự thay thế an toàn.')
            else:
                # A moved Hub snapshot is identifiable by the exact revision and checkpoint suffix.
                old=[x.lower() for x in win.parts]
                new=[x.lower() for x in (checkpoint/'tokenizer').parts]
                oi=old.index('snapshots') if 'snapshots' in old else -1
                ni=new.index('snapshots') if 'snapshots' in new else -1
                if oi<1 or ni<1 or old[oi-1]!=new[ni-1] or old[oi:]!=new[ni:]:
                    raise ValueError('Không tìm thấy tokenizer gốc để xác nhận file đi kèm. Hãy import đầy đủ checkpoint.')
            step['artifacts'][key]='tokenizer';step.setdefault('config',{})[key]='tokenizer';changed=True
    if not changed:
        yield None;return
    with tempfile.TemporaryDirectory(prefix='robot-studio-processor-') as folder:
        temporary=Path(folder)/'policy_preprocessor.json'
        temporary.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
        yield str(temporary)

def inspect_features(config,rename_map=None,camera_roles=None):
    """Reject layouts this SO-101 adapter cannot interpret safely."""
    # MultiTaskDiT's own select_action maintains the observation queues.
    # Other policies need separate verification before allowing history here.
    if getattr(config,'n_obs_steps',1)!=1 and getattr(config,'type',None)!='multi_task_dit':
        raise ValueError('Model yêu cầu lịch sử nhiều quan sát; chưa hỗ trợ kiểu đầu vào này.')
    if getattr(config,'use_delta_joint_actions_aloha',False) or getattr(config,'use_relative_actions',False):
        raise ValueError('Model dùng action tương đối cần bộ chạy RTC của LeRobot; UI chưa hỗ trợ kiểu này.')
    features=config.input_features
    if 'observation.state' not in features or tuple(features['observation.state'].shape)!=(6,):
        raise ValueError('Model phải dùng observation.state gồm 6 giá trị khớp SO-101.')
    outputs=config.output_features
    if 'action' not in outputs or tuple(outputs['action'].shape)!=(6,):
        raise ValueError('Model phải xuất action gồm 6 giá trị khớp SO-101.')
    result={};shapes={};rename_map=rename_map or {};camera_roles=camera_roles or {}
    for key,feature in config.image_features.items():
        sources=[src for src,dst in rename_map.items() if dst==key and isinstance(src,str) and src.startswith('observation.images.')]
        if len(sources)>1:raise ValueError('Checkpoint ánh xạ nhiều camera vào '+key+'.')
        raw=sources[0] if sources else key
        if raw in result:raise ValueError('Ánh xạ camera bị trùng: '+raw+'.')
        name=raw.rsplit('.',1)[-1].lower()
        role=camera_roles.get(raw,CAMERA_ROLES.get(name))
        shape=tuple(feature.shape)
        if role not in ('head','wrist','side'):
            raise ValueError('Chưa gán camera cho '+raw+'. Hãy chọn camera tương ứng trong Cài đặt khác.')
        if len(shape)!=3 or shape[0]!=3 or min(shape[1:])<1:
            raise ValueError('Kích thước ảnh không được hỗ trợ của '+key+'.')
        if role in result.values(): raise ValueError('Nhiều đầu vào model đang dùng cùng một camera '+role+'.')
        result[raw]=role;shapes[raw]=shape
    if set(camera_roles)-set(result): raise ValueError('Ánh xạ camera chứa đầu vào không có trong checkpoint.')
    if not result: raise ValueError('Model không khai báo camera đầu vào được hỗ trợ.')
    other=set(features)-set(config.image_features)-{'observation.state'}
    if other: raise ValueError('Model yêu cầu đầu vào chưa được hỗ trợ: '+', '.join(sorted(other)))
    config._studio_image_shapes=shapes
    return result

def load_policy(checkpoint,settings=None):
    """Load local weights and saved processors without downloading files."""
    import torch
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1'
    path=Path(checkpoint)
    data=json.loads((path/'config.json').read_text(encoding='utf-8'))
    from inference_settings import validate_settings
    options=validate_settings(settings,data)
    device=options['device']
    if device.startswith('cuda:') and (not torch.cuda.is_available() or int(device.split(':')[1])>=torch.cuda.device_count()):
        raise RuntimeError('Không tìm thấy GPU CUDA đã chọn trong môi trường chạy.')
    policy_type=data.get('type','')
    if not isinstance(policy_type,str) or not re.fullmatch(r'[a-z][a-z0-9_]*',policy_type):
        raise ValueError('Loại policy không hợp lệ.')
    importlib.import_module('lerobot.policies.'+policy_type+'.configuration_'+policy_type)
    from lerobot.configs.policies import PreTrainedConfig
    from lerobot.policies.factory import get_policy_class,make_pre_post_processors
    config=PreTrainedConfig.from_pretrained(path,local_files_only=True)
    config.device=device
    if options['action_steps'] is not None:
        config.n_action_steps=options['action_steps'];config.temporal_ensemble_coeff=options['ensemble']
    cameras=inspect_features(config,read_camera_renames(path),options.get('camera_roles'))
    if not (path/'model.safetensors').is_file(): raise ValueError('Không tìm thấy model.safetensors.')
    if not (path/'policy_preprocessor.json').is_file() or not (path/'policy_postprocessor.json').is_file():
        raise ValueError('Thiếu pipeline tiền xử lý hoặc hậu xử lý của model.')
    # ACT checkpoints contain the trained backbone; do not download separate weights.
    if policy_type=='act': config.pretrained_backbone_weights=None
    if policy_type=='multi_task_dit':
        for attr in ('vision_encoder_name','text_encoder_name'):
            local=local_hf_snapshot(getattr(config,attr,None),path)
            if local is not None:setattr(config,attr,str(local))
    tokenizer_repo=None;tokenizer_snapshot=None
    if policy_type=='smolvla':
        local=local_hf_snapshot(getattr(config,'vlm_model_name',None),path)
        if local is not None:
            tokenizer_repo=config.vlm_model_name;tokenizer_snapshot=local;config.vlm_model_name=str(local)
    overrides=processor_overrides(path,device,tokenizer_repo,tokenizer_snapshot)
    try:
        # Resolve portable manifests before loading weights; the temporary JSON
        # is read with the original checkpoint as its artifact/state directory.
        with portable_preprocessor_config(path) as pre_config:
            model=get_policy_class(policy_type).from_pretrained(path,config=config,local_files_only=True,strict=True)
            extra={'preprocessor_config_filename':pre_config} if pre_config else {}
            pre,post=make_pre_post_processors(config,pretrained_path=path,preprocessor_overrides=overrides,**extra)
    except torch.cuda.OutOfMemoryError as exc:
        raise RuntimeError('GPU không đủ bộ nhớ để nạp model này.') from exc
    return config,cameras,model,pre,post

def infer(model,pre,post,observation):
    import torch
    try:
        with torch.inference_mode():
            action=post(model.select_action(pre(observation)))
    except torch.cuda.OutOfMemoryError as exc:
        raise RuntimeError('GPU không đủ bộ nhớ để chạy model này.') from exc
    if tuple(action.shape) not in ((1,6),(6,)) or not torch.isfinite(action).all():
        raise ValueError('Model trả về action không hợp lệ.')
    return action.reshape(6).detach().cpu().tolist()
