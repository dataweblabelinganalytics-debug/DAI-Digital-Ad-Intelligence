"""Local compatibility checks. Only the explicit download command contacts the model host."""
from pathlib import Path
import importlib.metadata as meta
import hashlib, json, os, shutil, subprocess, sys, tempfile
# Same fallback as phase1.py for older installations. Prefer the project venv.
import site
for path in (site.getusersitepackages(), str(Path(sys.base_prefix)/'Lib/site-packages')):
    if Path(path).is_dir() and path not in sys.path:
        sys.path.append(path)
ROOT=Path(__file__).resolve().parents[1]
model=ROOT/'work/models/large-v3'
manifest=json.loads((ROOT/'config/large_v3_manifest.json').read_text())
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def download():
    from huggingface_hub import hf_hub_download
    model.mkdir(parents=True,exist_ok=True)
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    for name,h in manifest['files'].items():
        p=model/name
        if not p.exists():
            with tempfile.TemporaryDirectory(dir=model) as stage:
                src=Path(hf_hub_download(repo_id=manifest['model'],revision=manifest['revision'],
                    filename=name,local_dir=stage,token=False))
                if digest(src)!=h:raise ValueError('Unexpected hash '+name)
                if p.exists():raise FileExistsError(p)
                src.rename(p)
        if digest(p)!=h:raise ValueError('Existing model file differs, preserved '+str(p))
        print('OK',name)

def verify():
    import av,flask,openpyxl,cryptography,psutil,ctranslate2,scipy,faster_whisper
    print('Python',sys.version.split()[0], 'logical CPUs',psutil.cpu_count(),'available MiB',psutil.virtual_memory().available//2**20)
    for exe in ('ffmpeg','ffprobe'):
        print(subprocess.check_output([exe,'-version'],text=True).splitlines()[0])
    for name,version in [('faster-whisper','1.2.1'),('ctranslate2','4.8.2'),('av','18.1.1')]:
        print(name,meta.version(name))
        if meta.version(name)!=version:raise ValueError('Check cache compatibility')
    print('CPU types',ctranslate2.get_supported_compute_types('cpu'))
    try:
        print('CUDA devices',ctranslate2.get_cuda_device_count())
        print('CUDA types',ctranslate2.get_supported_compute_types('cuda'))
    except RuntimeError as e:print('CUDA unavailable. Dashboard uses CPU INT8.',e)
    for name,h in manifest['files'].items():
        if not (model/name).is_file() or digest(model/name)!=h:
            raise SystemExit('Large V3 file missing or changed: '+name+' . Run setup.ps1 -DownloadModel or copy exact weights.')
    print('Large V3 validated, no model loaded.')
    if not (ROOT/'templates/Template.xlsx').exists():raise SystemExit('Run setup.ps1')
    if (ROOT/'work/dai/phase1/desk-8011.profile').exists():
        import transfer
        home=transfer.active()
        if (home/'handoff.json').exists():
            with transfer.bundle.exclusive(home):transfer.verify(home)
        else:print('Original profile selected. No remap needed.')
    else:print('No database selected. Restore before starting.')

if __name__=='__main__':
    if sys.argv[1:]==['download']:download()
    else:verify()
