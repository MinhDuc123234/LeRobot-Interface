@echo off
setlocal
cd /d "%~dp0"
where uv >nul 2>&1
if errorlevel 1 (
  echo Khong tim thay uv. Cai uv theo README.md, mo CMD moi va chay lai.
  pause
  exit /b 1
)
echo Chon phien ban de cai hoac cap nhat SkyNex:
echo 1. GPU NVIDIA - can driver ho tro CUDA 13.0
echo 2. CPU
choice /c 12 /n /m "Nhap 1 hoac 2: "
if errorlevel 2 goto cpu
set "BACKEND=cu130"
set "LOCK=requirements-cu130.lock"
goto install
:cpu
set "BACKEND=cpu"
set "LOCK=requirements-cpu.lock"
:install
uv tool install --force --python 3.12 --torch-backend %BACKEND% --constraints "%LOCK%" .
if errorlevel 1 (
  echo Cai dat that bai. Kiem tra loi o tren, ket noi mang va dung luong.
  pause
  exit /b 1
)
uv tool update-shell
if errorlevel 1 (
  echo Da cai SkyNex, nhung khong the tu cap nhat PATH. Kiem tra thong bao uv o tren.
  pause
  exit /b 1
)
echo Da cai xong. Mo CMD moi va nhap: skynex
pause
