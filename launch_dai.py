"""Start or safely stop only this checkout's loopback dashboard."""
from pathlib import Path
import argparse,sys,time,os,subprocess,hashlib,http.client,webbrowser,json

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
from digital_content_detection.logging_api.bundle import checked,folder,AREA,exclusive

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--stop',action='store_true')
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--port',type=int,default=8011)
    args=parser.parse_args()
    port=args.port
    url=f'http://127.0.0.1:{port}/'
    profile=checked(AREA/f'desk-{port}.profile').read_text().strip()
    home=folder(profile)
    checked(home/'demo.sqlite3')
    token=hashlib.sha256(str(home.resolve()).encode()).hexdigest()[:24]
    def active():
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
        try:
            conn.request('GET','/studio/status')
            result=conn.getresponse()
            if result.status==200 and json.loads(result.read(512)).get('instance')==token:return True
            raise SystemExit('A different service owns the port. Stop that service first.')
        except ConnectionRefusedError:return False
        finally:conn.close()

    if args.stop:
        if active():
            signal=home/f'stop-{port}.txt'
            if signal.exists():checked(signal)
            with signal.open('x' if not signal.exists() else 'w') as f:f.write(str(time.time_ns()))
            for i in range(120):
                time.sleep(.5)
                try:
                    with exclusive(home):break
                except RuntimeError:continue
            else:raise SystemExit('Waiting for current media operation to checkpoint. Do not force close.')
        print('DAI stopped')
        return
    lock=AREA/f'launcher-{port}'
    lock.mkdir(exist_ok=True)
    with exclusive(checked(lock)):
        if not active():
            with (home/'server.log').open('ab') as log:
                process=subprocess.Popen([sys.executable,'-B','phase1.py','--offline-analysis','--port',str(port),'--profile',profile],
                    cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            for _ in range(90):
                time.sleep(.5)
                if active():break
                if process.poll() is not None:raise SystemExit('Startup failed. Check the selected profile server.log.')
            else:raise SystemExit('Still starting. Check server.log.')
        print(url)
        if not args.no_browser:webbrowser.open(url)
if __name__=='__main__':main()
