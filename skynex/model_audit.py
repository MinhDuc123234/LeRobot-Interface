"""Lightweight offline checkpoint checks; never load weights or touch robots."""
import importlib.util
import json
import re
from pathlib import Path, PureWindowsPath

from policy_runtime import local_hf_snapshot, portable_preprocessor_config


def checkpoint_robot_compatibility(checkpoint):
    """Read declared SO-101 vector compatibility without loading policy weights."""
    try:
        config=json.loads((Path(checkpoint)/'config.json').read_text(encoding='utf-8'))
        if not isinstance(config,dict): raise ValueError('config.json')
    except (OSError,ValueError,TypeError):
        return {'status':'unknown','state_shape':None,'action_shape':None}
    from inference_settings import robot_compatibility
    return robot_compatibility(config)


def _module_available(name):
    try: return importlib.util.find_spec(name) is not None
    except (ImportError, ModuleNotFoundError, ValueError): return False


def _policy_available(name):
    try:
        spec=importlib.util.find_spec('lerobot')
        return bool(spec and spec.submodule_search_locations and any(
            (Path(root)/'policies'/name/('configuration_'+name+'.py')).is_file()
            for root in spec.submodule_search_locations))
    except (ImportError, OSError, ValueError): return False


def _cached_file(repo, name, checkpoint):
    if not isinstance(repo, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*',repo) or '..' in repo:
        return False
    snapshot=local_hf_snapshot(repo,checkpoint)
    if snapshot and (snapshot/name).is_file(): return True
    try:
        from huggingface_hub import try_to_load_from_cache
        found=try_to_load_from_cache(repo,name)
        return isinstance(found,str) and Path(found).is_file()
    except (ImportError, OSError, ValueError): return False


def audit_checkpoint(checkpoint, files_only=False):
    root=Path(checkpoint)
    issues=[]
    def add(code,detail=''): issues.append({'code':code,'detail':detail})
    try:
        config=json.loads((root/'config.json').read_text(encoding='utf-8'))
        if not isinstance(config,dict): raise ValueError('config.json')
    except (OSError,ValueError):
        add('invalid_config','config.json');return issues
    for filename in ('model.safetensors','policy_preprocessor.json','policy_postprocessor.json'):
        if not (root/filename).is_file(): add('missing_file',filename)
    policy=config.get('type')
    if not files_only:
        for dependency in ('lerobot','torch','safetensors'):
            if not _module_available(dependency): add('missing_dependency',dependency)
        if isinstance(policy,str) and re.fullmatch(r'[a-z][a-z0-9_]*',policy) and _module_available('lerobot'):
            if not _policy_available(policy): add('unsupported_policy',policy)
        if policy=='smolvla':
            for dependency in ('transformers','num2words'):
                if not _module_available(dependency): add('missing_dependency',dependency)
    manifests={}
    for filename in ('policy_preprocessor.json','policy_postprocessor.json'):
        file=root/filename
        if not file.is_file(): continue
        try:
            data=json.loads(file.read_text(encoding='utf-8'))
            if not isinstance(data,dict) or not isinstance(data.get('steps'),list): raise ValueError(filename)
            for step in data['steps']:
                if not isinstance(step,dict): raise ValueError(filename)
                artifacts=step.get('artifacts',{})
                if not isinstance(artifacts,dict): raise ValueError(filename)
                if filename=='policy_postprocessor.json':
                    for value in artifacts.values():
                        if not isinstance(value,str) or Path(value).is_absolute() or PureWindowsPath(value).is_absolute() or '..' in PureWindowsPath(value).parts:
                            add('invalid_processor',filename)
                        elif not (root/value).exists(): add('missing_file',value)
                state=step.get('state_file')
                if state is not None:
                    if not isinstance(state,str) or Path(state).is_absolute() or PureWindowsPath(state).is_absolute() or '..' in PureWindowsPath(state).parts:
                        add('invalid_processor',filename)
                    elif not (root/state).is_file(): add('missing_file',state)
            manifests[filename]=data
        except (OSError,ValueError,TypeError): add('invalid_processor',filename)
    if 'policy_preprocessor.json' in manifests:
        try:
            with portable_preprocessor_config(root): pass
        except (OSError,ValueError,TypeError,AttributeError) as exc: add('artifact_error',str(exc))
        for step in manifests['policy_preprocessor.json']['steps']:
            if step.get('registry_name')!='tokenizer_processor' or step.get('artifacts',{}).get('tokenizer_name'): continue
            step_config=step.get('config',{})
            if not isinstance(step_config,dict):
                add('invalid_processor','policy_preprocessor.json');continue
            tokenizer=step_config.get('tokenizer_name')
            if isinstance(tokenizer,str) and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*',tokenizer):
                if not _cached_file(tokenizer,'tokenizer_config.json',root): add('missing_tokenizer_cache',tokenizer)
            elif isinstance(tokenizer,str) and not (root/tokenizer).exists() and not Path(tokenizer).exists():
                add('missing_tokenizer_cache',tokenizer)
    if policy=='smolvla':
        base=config.get('vlm_model_name')
        if isinstance(base,str) and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*',base):
            if not _cached_file(base,'config.json',root): add('missing_base_cache',base)
            elif config.get('load_vlm_weights',True) and not any(_cached_file(base,name,root) for name in ('model.safetensors','model.safetensors.index.json','pytorch_model.bin','pytorch_model.bin.index.json')):
                add('missing_base_weights',base)
    return issues
