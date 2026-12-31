"""One offline, interruptible Large V3 process with a machine-wide lease."""
import atexit
import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
from . import resources

class SpeechPressure(RuntimeError):
    def __init__(self,code,reading=None):
        super().__init__(code)
        self.code=code
        self.reading=reading or {}

def singleton():
    if os.name=='nt':
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.CreateMutexW.restype=ctypes.c_void_p
        kernel.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
        handle=kernel.CreateMutexW(None,1,'Global\\DAI_LargeV3_Whisper_v1')
        if not handle or ctypes.get_last_error()==183:
            raise SpeechPressure('WORKER_BUSY')
        return handle  # retained until child exit
    import fcntl
    from .speech_cache import MODEL
    lock=(MODEL.parent/'.large-v3.lock').open('a+b')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError as exc:raise SpeechPressure('WORKER_BUSY') from exc
    return lock

def child():
    def offline(event,args):
        if event in ('socket.connect','socket.getaddrinfo','socket.sendto'):
            raise RuntimeError('Offline inference only')
    sys.addaudithook(offline)
    def send(**values):
        print(json.dumps(values,allow_nan=False),flush=True)
    try:lease=singleton()
    except SpeechPressure as exc:
        send(error=exc.code)
        return
    from .speech_cache import decode
    for line in sys.stdin.buffer:
        phase='EXTRACTION'
        def change(value):
            nonlocal phase
            phase=value
            send(phase=phase)
        try:
            data=decode(*json.loads(line),announce=change)
            if data['state']=='MISSING_AUDIO':raise SpeechPressure('INVALID_AUDIO')
            send(result=data)
        except Exception as exc:
            message=str(exc).lower()
            if isinstance(exc,SpeechPressure):code=exc.code
            elif 'cuda' in message and 'memory' in message:code='GPU_MEMORY'
            elif isinstance(exc,MemoryError) or 'out of memory' in message:code='RAM_'+phase
            elif isinstance(exc,subprocess.TimeoutExpired):code='DECODER_TIMEOUT'
            elif phase=='LOADING':code='MODEL_INIT_FAILED'
            elif phase=='EXTRACTION':code='DECODER_FAILURE'
            else:code='INFERENCE_FAILURE'
            send(error=code)
            return

def reader(proc,replies):
    try:
        for line in proc.stdout:replies.put(json.loads(line))
    finally:replies.put(dict(error='WORKER_CRASH'))

class Decoder:
    def __init__(self):
        self.lock=threading.RLock()
        self.proc=None
        self.loaded=False
        self.started=0
        self.last=0
        self.loads=0
        self.phase='UNLOADED'
        self.low=False
        try:self.idle=max(1,int(os.getenv('DAI_ASR_IDLE_SECONDS','120')))
        except ValueError:self.idle=120

    def status(self):
        proc=self.proc
        alive=proc is not None and proc.poll() is None
        return dict(loaded=self.loaded and alive,phase=self.phase if alive else 'UNLOADED',
                    pid=proc.pid if alive else None,starts=self.started,loads=self.loads,
                    health='READY' if alive else 'EXITED' if proc else 'IDLE',idle_seconds=self.idle)

    def close(self):
        with self.lock:
            p=self.proc
            if p:
                try:
                    p.stdin.close()
                    p.wait(timeout=1)
                except (OSError,subprocess.TimeoutExpired):
                    p.kill()
                    p.wait()
                p.stdout.close()
            self.proc=None
            self.loaded=False
            self.phase='UNLOADED'

    def maintain(self,heavy=False):
        if not self.lock.acquire(False):return
        try:
            if self.proc:
                m=resources.sample()
                if (self.proc.poll() is not None or time.monotonic()-self.last>=self.idle
                    or resources.guard(m,low=self.low) or heavy and
                    (self.low or m['available']<1800 or m.get('commit_free',9999)<2200)):
                    self.close()
        finally:self.lock.release()

    def start(self):
        env=dict(os.environ,HF_HUB_OFFLINE='1',OMP_NUM_THREADS='3',OPENBLAS_NUM_THREADS='1',
            MKL_NUM_THREADS='3',ONEDNN_PRIMITIVE_CACHE_CAPACITY='0',DNNL_PRIMITIVE_CACHE_CAPACITY='0',
            CT2_USE_EXPERIMENTAL_PACKED_GEMM='0')
        cmd=[getattr(sys,'_base_executable',sys.executable),'-B','-c',
             'import sys,json;sys.path[:]=json.loads(sys.argv[1]);from digital_content_detection.logging_api.bounded_asr import child;child()',json.dumps(sys.path)]
        self.proc=subprocess.Popen(cmd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.started+=1
        self.replies=queue.Queue()
        threading.Thread(target=reader,args=(self.proc,self.replies),daemon=True).start()
        # Poll even during long visual jobs or while another profile owns the scheduler.
        def watch(proc):
            while self.proc is proc and proc.poll() is None:
                time.sleep(1)
                if self.proc is proc:self.maintain()
        threading.Thread(target=watch,args=(self.proc,),daemon=True).start()

    def run(self,path,lo,hi,cfg,check_cancel):
        with self.lock:
            self.maintain()
            start=time.monotonic()
            if check_cancel:check_cancel()
            m=resources.sample()
            code=resources.guard(m,'INFERENCE' if self.loaded else 'BEFORE_LOAD',self.low)
            if code:
                self.close()
                raise SpeechPressure(code,m)
            try:
                if not self.proc:self.start()
                self.phase='EXTRACTION'
                self.proc.stdin.write(json.dumps([str(path),lo,hi,cfg]).encode()+b'\n')
                self.proc.stdin.flush()
                while True:
                    try:reply=self.replies.get(timeout=.5)
                    except queue.Empty:reply={}
                    if 'phase' in reply:self.phase=reply['phase']
                    if self.phase=='INFERENCE' and not self.loaded:
                        self.loads+=1
                        self.loaded=True
                    if 'error' in reply:raise SpeechPressure(reply['error'],resources.sample())
                    if 'result' in reply:
                        self.last=time.monotonic()
                        self.phase='READY'
                        self.maintain()
                        return reply['result']
                    m=resources.sample(self.proc.pid)
                    code=resources.guard(m,self.phase,self.low)
                    if code:raise SpeechPressure(code,m)
                    if time.monotonic()-start>900:raise SpeechPressure('INFERENCE_TIMEOUT',m)
                    if check_cancel:check_cancel()
            except OSError as exc:
                self.close()
                raise SpeechPressure('WORKER_CRASH') from exc
            except BaseException:
                self.close()
                raise

engine=Decoder()
atexit.register(engine.close)

def decode(path,lo,hi,cfg,check_cancel=None):
    return engine.run(path,lo,hi,cfg,check_cancel)
