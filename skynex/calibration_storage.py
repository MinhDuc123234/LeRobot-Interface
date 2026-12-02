"""Safely write a LeRobot calibration file; keep existing data on failure."""
import hashlib
import os
import tempfile
from pathlib import Path

def capture(path, allow_replace):
 path=Path(path)
 if path.is_symlink(): raise ValueError("Không ghi đè file calibration là liên kết.")
 if not path.exists(): return None
 if not path.is_file(): raise ValueError("Đường dẫn calibration không phải file.")
 if not allow_replace: raise ValueError("File calibration đã tồn tại; cần xác nhận hiệu chuẩn lại.")
 return hashlib.sha256(path.read_bytes()).digest()

def save(path, original_hash, writer):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 fd,tmpname=tempfile.mkstemp(prefix=".calibration-",suffix=".tmp",dir=path.parent)
 os.close(fd);tmp=Path(tmpname)
 try:
  writer(tmp)
  if path.is_symlink(): raise ValueError("File calibration đã đổi thành liên kết; không ghi đè.")
  if original_hash is None:
   try:os.link(tmp,path)
   except FileExistsError as exc:raise ValueError("File calibration mới xuất hiện; không ghi đè.") from exc
  else:
   if not path.is_file() or hashlib.sha256(path.read_bytes()).digest()!=original_hash: raise ValueError("File calibration đã thay đổi; không ghi đè.")
   os.replace(tmp,path)
 finally:
  tmp.unlink(missing_ok=True)
