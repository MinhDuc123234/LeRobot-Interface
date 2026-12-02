"""Launch the packaged SkyNex server and open its local interface."""
import argparse
import os
import runpy
import socket
import sys
import threading
import webbrowser
from pathlib import Path

from . import __version__


def main(argv=None):
    parser=argparse.ArgumentParser(prog='skynex',description='Start the local SkyNex robot interface.')
    parser.add_argument('--version',action='version',version=f'SkyNex {__version__}')
    parser.add_argument('--port',type=int,default=8766,help='Local server port (default: 8766).')
    parser.add_argument('--data-dir',help='Directory for SkyNex user data.')
    parser.add_argument('--no-browser',action='store_true',help='Do not automatically open a browser.')
    args=parser.parse_args(argv)
    if os.name!='nt':parser.error('SkyNex currently supports Windows only.')
    if not 1<=args.port<=65535:parser.error('Port must be between 1 and 65535.')
    data=args.data_dir or os.environ.get('SKYNEX_DATA_DIR')
    if not data:
        local=os.environ.get('LOCALAPPDATA')
        if not local:parser.error('LOCALAPPDATA is unavailable; use --data-dir.')
        data=str(Path(local)/'SkyNex')
    os.environ['SKYNEX_DATA_DIR']=str(Path(data).expanduser().resolve())
    os.environ['SKYNEX_PORT']=str(args.port)
    root=Path(__file__).resolve().parent
    sys.path.insert(0,str(root))
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1',args.port))==0:
            parser.exit(1,f'Port {args.port} is already in use. Stop the other server or use --port.\n')
    url=f'http://127.0.0.1:{args.port}'
    print(f'SkyNex: {url}\nData: {os.environ["SKYNEX_DATA_DIR"]}\nPress Ctrl+C to stop.',flush=True)
    if not args.no_browser:
        timer=threading.Timer(2,lambda:webbrowser.open(url))
        timer.daemon=True;timer.start()
    runpy.run_path(str(root/'studio_server.py'),run_name='__main__')


if __name__=='__main__':
    main()
