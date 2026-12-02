"""Validation and hardware discovery for per-run inference settings."""
import math
import platform
import re
from pathlib import Path

def validate_settings(settings,config):
    if settings is None: settings={}
    if not isinstance(settings,dict): raise ValueError('Cài đặt chạy model không hợp lệ.')
    allowed={'device','action_steps','ensemble','max_relative_target','return_speed','camera_roles'}
    if set(settings)-allowed: raise ValueError('Cài đặt chạy model không được hỗ trợ.')
    device=settings.get('device','cuda:0')
    if not isinstance(device,str) or not re.fullmatch(r'cpu|cuda:\d+',device): raise ValueError('Thiết bị xử lý không hợp lệ.')
    def numeric(value,name,low,high):
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not low<=value<=high:
            raise ValueError(name+' không hợp lệ.')
        return value
    limit=settings.get('max_relative_target')
    if limit is not None: limit=float(numeric(limit,'Giới hạn chuyển động',.1,180))
    speed=numeric(settings.get('return_speed',50),'Tốc độ thu về',1,60)
    steps=settings.get('action_steps');ensemble=settings.get('ensemble')
    if steps is not None or ensemble is not None:
        if config.get('type')!='act': raise ValueError('Policy này chưa hỗ trợ tùy chỉnh action trong UI.')
        chunk=config.get('chunk_size')
        if isinstance(chunk,bool) or not isinstance(chunk,int) or chunk<1: raise ValueError('Checkpoint không khai báo chunk size hợp lệ.')
        if isinstance(steps,bool) or not isinstance(steps,int) or not 1<=steps<=chunk: raise ValueError('Số bước action phải từ 1 đến '+str(chunk)+'.')
        if ensemble is not None:
            ensemble=numeric(ensemble,'Hệ số làm mượt',-1,1)
            if steps!=1: raise ValueError('Làm mượt ACT yêu cầu số bước action bằng 1.')
    roles=settings.get('camera_roles',{})
    if not isinstance(roles,dict) or len(roles)>3 or any(not isinstance(k,str) or not re.fullmatch(r'observation\.images\.[^\x00-\x1f]{1,160}',k) or v not in ('head','wrist','side') for k,v in roles.items()):
        raise ValueError('Ánh xạ camera không hợp lệ.')
    if len(set(roles.values()))!=len(roles): raise ValueError('Mỗi đầu vào phải dùng một camera khác nhau.')
    return {'device':device,'action_steps':steps,'ensemble':ensemble,'max_relative_target':limit,'return_speed':speed,'camera_roles':roles}

def hardware_devices():
    import torch
    cpu=platform.processor().strip()
    try:
        for line in Path('/proc/cpuinfo').read_text(encoding='utf-8').splitlines():
            if line.lower().startswith('model name'):
                cpu=line.split(':',1)[1].strip();break
    except OSError: pass
    devices=[{'id':'cpu','name':cpu or 'CPU','kind':'cpu'}]
    if torch.cuda.is_available():
        for i in range(torch.cuda.device_count()):
            p=torch.cuda.get_device_properties(i)
            devices.append({'id':f'cuda:{i}','name':p.name,'kind':'gpu','memory_gb':round(p.total_memory/1024**3,1)})
    return devices

def checkpoint_options(config):
    if config.get('type')!='act': return {'policy':config.get('type'),'action_supported':False}
    chunk=config.get('chunk_size');steps=config.get('n_action_steps')
    if not isinstance(chunk,int) or isinstance(chunk,bool) or not isinstance(steps,int) or isinstance(steps,bool) or not 1<=steps<=chunk:
        return {'policy':'act','action_supported':False}
    return {'policy':'act','action_supported':True,'chunk_size':chunk,'action_steps':steps,'ensemble':config.get('temporal_ensemble_coeff')}

def robot_compatibility(config):
    """Check declared vector shapes, not whether the training robot is SO-101."""
    def shape(group,key):
        value=config.get(group,{})
        feature=value.get(key) if isinstance(value,dict) else None
        result=feature.get('shape') if isinstance(feature,dict) else None
        return result if isinstance(result,list) and result and all(type(x) is int and x>0 for x in result) else None
    state=shape('input_features','observation.state')
    action=shape('output_features','action')
    if state is None or action is None: status='unknown'
    elif state!=[6] or action!=[6]: status='incompatible'
    else: status='unverified'
    return {'status':status,'state_shape':state,'action_shape':action}
