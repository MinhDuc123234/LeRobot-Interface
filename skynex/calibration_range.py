"""SO-101 raw-reading checks and LeLab-inspired progress estimates.

Progress targets are reference values, not verified mechanical limits.
See https://github.com/huggingface/leLab/blob/main/frontend/src/lib/calibrationTargets.ts
"""
import math

BASE_TARGETS={"shoulder_pan":2400,"shoulder_lift":2300,"elbow_flex":2150,"wrist_flex":2250,"wrist_roll":3700}
GRIPPER_TARGET={"leader":1150,"follower":1400}
MAX_JUMP=2000
MAX_INVALID_READS=5
MIN_SAVED_RANGE=100
REQUIRED_JOINTS=('shoulder_pan','shoulder_lift','elbow_flex','wrist_flex','wrist_roll','gripper')
class ReadingError(ValueError):
 def __init__(self,joint,message):
  super().__init__(message);self.joint=joint

class RangeTracker:
 def __init__(self,role,names):
  if role not in GRIPPER_TARGET: raise ValueError("Loại robot không hợp lệ.")
  self.targets={**BASE_TARGETS,"gripper":GRIPPER_TARGET[role]}
  self.names=list(names);self.previous={};self.mins={};self.maxes={};self.centers={}
  self.invalid={name:0 for name in self.names}
 def update(self,positions):
  for name in self.names:
   raw=positions.get(name)
   valid=isinstance(raw,(int,float)) and not isinstance(raw,bool) and math.isfinite(raw) and 0<raw<5000
   if not valid:
    self.invalid[name]+=1
    if self.invalid[name]>=MAX_INVALID_READS:
     raise ReadingError(name,"Không đọc được giá trị hợp lệ của "+name+". Dừng và hiệu chuẩn lại.")
    continue
   self.invalid[name]=0
   pos=int(raw)
   self.centers.setdefault(name,pos)
   if name in self.previous and abs(pos-self.previous[name])>MAX_JUMP:
    raise ReadingError(name,"Giá trị encoder của "+name+" nhảy bất thường. Dừng và hiệu chuẩn lại từ tư thế giữa.")
   self.previous[name]=pos
   self.mins[name]=min(self.mins.get(name,pos),pos)
   self.maxes[name]=max(self.maxes.get(name,pos),pos)
 def initialized(self):
  return all(name in self.previous for name in self.names)
 def snapshot(self):
  data={}
  for name in self.names:
   if name not in self.previous:continue
   span=self.maxes[name]-self.mins[name];target=self.targets.get(name)
   data[name]={"position":self.previous[name],"center":self.centers[name],"range":span,"min":self.mins[name],"max":self.maxes[name],
               "target":target,"complete":bool(target and span>=target*.98),"save_ready":span>=MIN_SAVED_RANGE and self.invalid[name]==0}
  return data
 def insufficient(self,recorded):
  return [name for name in recorded if name not in self.mins or self.maxes[name]-self.mins[name]<MIN_SAVED_RANGE or self.invalid[name]>0]
