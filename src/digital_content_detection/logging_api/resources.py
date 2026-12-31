"""Local telemetry. Keep system commit separate from physical and process address space."""
import ctypes
import os
from pathlib import Path
import subprocess
import threading
import time
import psutil

MIB=1024**2
_gpu={}
_last=-60
_gate=threading.Lock()
_process=psutil.Process()
_cpu_lock=threading.Lock()
_previous=psutil.cpu_times()
_cpu=0.0

def utilization():
    # Dashboard requests use short-lived threads. Use one sampling interval across them.
    global _previous,_cpu
    with _cpu_lock:
        current=psutil.cpu_times()
        elapsed=sum(getattr(current,k)-getattr(_previous,k) for k in ('user','system','idle'))
        if elapsed>=.2:
            _cpu=round(max(0,min(100,100*(1-(current.idle-_previous.idle)/elapsed))),1)
            _previous=current
        return _cpu

def gpu():
    global _last,_gpu
    if time.monotonic()-_last>30 and _gate.acquire(False):
        try:
            _last=time.monotonic()
            exe=Path(os.getenv('ProgramFiles',''))/'NVIDIA Corporation/NVSMI/nvidia-smi.exe'
            args=[str(exe) if exe.is_file() else 'nvidia-smi','--query-gpu=name,utilization.gpu,memory.total,memory.free','--format=csv,noheader,nounits']
            line=subprocess.check_output(args,timeout=2,text=True,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).splitlines()[0]
            name,pct,total,free=line.split(', ')
            _gpu=dict(name=name,percent=int(pct),total=int(total),available=int(free))
        except (ValueError,IndexError,OSError,subprocess.SubprocessError):
            _gpu={}
        finally:_gate.release()
    return _gpu

def sample(pid=None):
    vm=psutil.virtual_memory()
    mem=_process.memory_info()
    info=dict(total=vm.total//MIB,available=vm.available//MIB,app=mem.rss//MIB,
              cpu=utilization(),worker=0,app_private=getattr(mem,'private',mem.vms)//MIB)
    if os.name=='nt':
        # MEMORYSTATUSEX begins with two DWORDs, followed by seven DWORDLONGs.
        values=(ctypes.c_ulonglong*8)()
        values[0]=64
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(values)):
            info['unavailable']=True
        else:
            info.update(available=values[2]//MIB,commit_free=values[4]//MIB,
                        committed=(values[3]-values[4])//MIB,virtual_free=values[6]//MIB)
    if pid:
        try:
            child=psutil.Process(pid)
            m=child.memory_info()
            info.update(worker=m.rss//MIB,worker_private=getattr(m,'private',m.vms)//MIB,
                        peak=getattr(m,'peak_wset',m.rss)//MIB)
        except psutil.Error:pass
    return info

def guard(m,phase='INFERENCE',low=False):
    if m.get('unavailable'):return 'RESOURCE_GUARD'
    loading=phase=='BEFORE_LOAD'
    reserve=650 if low else 450
    # Keep the original hard floors even during loading. Reserve extra commit for
    # the ~1.55B INT8 weights and conversion buffers before admitting a cold load.
    if m['available']<=reserve+(1700 if loading else 0):return 'RAM_'+phase
    if m.get('commit_free',99999)<=850+(2400 if loading else 0):return 'COMMIT_'+phase
    if m.get('virtual_free',99999)<=850:return 'ADDRESS_SPACE_LIMIT'
    return None
