"""Launch the native Windows edition using a separate data directory."""
import os
import runpy
import socket
import sys
import threading
import webbrowser
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def main():
    if os.name!='nt':raise SystemExit('Bản này chỉ chạy trực tiếp trên Windows.')
    os.environ['SKYNEX_DATA_DIR']=str(ROOT/'studio_data_windows')
    os.environ['SKYNEX_PORT']='8766'
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1',8766))==0:
            raise SystemExit('Cổng 8766 đang được sử dụng. Hãy đóng ứng dụng đang dùng cổng này và mở lại.')
    print('SkyNex Windows: http://127.0.0.1:8766',flush=True)
    threading.Timer(2,lambda:webbrowser.open('http://127.0.0.1:8766')).start()
    runpy.run_path(str(ROOT/'studio_server.py'),run_name='__main__')

if __name__=='__main__':main()
