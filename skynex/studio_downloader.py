"""Download one Hub snapshot in a separate process so it can be stopped."""
import io
import json
import re
import sys
from pathlib import Path
from huggingface_hub import snapshot_download
from tqdm.auto import tqdm

def emit(data):
    print(json.dumps(data,ensure_ascii=True),flush=True)

class DownloadProgress(tqdm):
    def __init__(self,*args,**kwargs):
        self.is_file_counter=str(kwargs.get("desc","")).startswith("Fetching ")
        kwargs.pop("name",None)
        kwargs.update(disable=False,file=io.StringIO(),mininterval=0)
        super().__init__(*args,**kwargs)
        if self.is_file_counter: self.report()
    def report(self):
        emit({"type":"progress","files_done":int(self.n),"files_total":int(self.total or 0)})
    def update(self,n=1):
        result=super().update(n)
        if self.is_file_counter: self.report()
        return result

def checkpoint_paths(root):
    root=Path(root)
    candidates=[root/'config.json',*sorted(root.glob('checkpoints/*/pretrained_model/config.json')),*sorted(root.glob('*/pretrained_model/config.json'))]
    return [p.parent for p in candidates if p.is_file()]

def missing_resources(root):
    from model_audit import audit_checkpoint
    needed={}
    for checkpoint in checkpoint_paths(root):
        for issue in audit_checkpoint(checkpoint,files_only=True):
            code,repo=issue['code'],issue['detail']
            if code in ('missing_base_cache','missing_base_weights','missing_tokenizer_cache'):
                if not isinstance(repo,str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*',repo) or '..' in repo:
                    raise ValueError('Không tìm thấy tài nguyên cục bộ: '+str(repo))
                needed[repo]=needed.get(repo,False) or code!='missing_tokenizer_cache'
    return needed

def ensure_resources(root):
    needed=missing_resources(root)
    for repo,base in needed.items():
        emit({'type':'stage','message':'Đang tải tài nguyên model: '+repo,'files_done':0,'files_total':0})
        patterns=['*.json','*.txt','*.model','*.tiktoken','*.vocab','*.merges','*.jinja']
        if base: patterns.extend(['*.safetensors','*.bin'])
        try: snapshot_download(repo_id=repo,allow_patterns=patterns,tqdm_class=DownloadProgress)
        except Exception as exc: raise RuntimeError('Không tải được tài nguyên '+repo+': '+str(exc)) from exc
    remaining=missing_resources(root)
    if remaining: raise RuntimeError('Chưa tải đủ tài nguyên model: '+', '.join(remaining))
    from model_audit import audit_checkpoint
    paths=checkpoint_paths(root)
    if not paths: raise RuntimeError('Không tìm thấy cấu hình checkpoint trong model.')
    problems=[]
    for checkpoint in paths:
        for issue in audit_checkpoint(checkpoint,files_only=True):
            if issue['code'] in ('missing_file','invalid_config','invalid_processor','artifact_error'):
                problems.append(str(checkpoint.relative_to(root))+': '+str(issue['detail']))
    if problems: raise RuntimeError('Checkpoint thiếu hoặc có file không hợp lệ: '+'; '.join(problems))

def main():
    repo,target=sys.argv[1:3]
    if repo!='--local':
        snapshot_download(repo_id=repo,local_dir=target,tqdm_class=DownloadProgress)
        emit({'type':'model_ready'})
    emit({'type':'stage','message':'Đang kiểm tra tài nguyên model…','files_done':0,'files_total':0})
    ensure_resources(target)

if __name__=='__main__':
    try: main()
    except Exception as exc:
        emit({'type':'error','message':str(exc) or type(exc).__name__})
        sys.exit(1)
