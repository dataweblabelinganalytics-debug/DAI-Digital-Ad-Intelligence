"""Launch the isolated mock service on loopback only."""
import argparse
import os
from pathlib import Path
import tempfile
import threading
from .app import create_app,worker

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--local-demo',action='store_true')
    mode.add_argument('--offline-analysis',action='store_true')
    parser.add_argument('--port',type=int,default=8010)
    parser.add_argument('--profile',help='Existing local profile name, for isolated restore or QA')
    args=parser.parse_args()
    home=None
    if args.offline_analysis and not args.profile:
        from .bundle import AREA,checked
        selection=AREA/f'desk-{args.port}.profile'
        if selection.exists():
            args.profile=checked(selection).read_text(encoding='utf8').strip()
    if args.profile:
        from .bundle import folder
        home=folder(args.profile)
        if not (home/'demo.sqlite3').is_file() or (home/'bundle.json').exists():
            parser.error('Choose an existing working profile, not a backup.')
    app=create_app(home,demo=args.local_demo,analysis=args.offline_analysis)
    folder=app.config['DAI_HOME']
    tempfile.tempdir=str(folder)
    os.environ.update(TEMP=str(folder),TMP=str(folder),TMPDIR=str(folder))
    stop=threading.Event()
    from .bundle import exclusive
    with exclusive(folder):
        from werkzeug.serving import make_server
        server=make_server('127.0.0.1',args.port,app,threaded=True)
        server.timeout=.5
        signal=folder/f'stop-{args.port}.txt'
        previous=signal.stat().st_mtime_ns if signal.exists() else None
        if args.offline_analysis:
            from . import library,selective
            selective.pause_interrupted(folder)
            library.launch(folder,stop=stop)
        health=app.config['DAI_HEALTH']={}
        thread=threading.Thread(target=worker,args=(folder,stop,health),daemon=True)
        thread.start()
        app.config['DAI_WORKER']=thread
        try:
            print(f'DAI http://127.0.0.1:{args.port}/',flush=True)
            while not (signal.exists() and signal.stat().st_mtime_ns!=previous):
                server.handle_request()
        finally:
            stop.set()
            server.server_close()
            if args.offline_analysis:selective.pause_interrupted(folder)
            thread.join()
            from .bounded_asr import engine
            engine.close()
