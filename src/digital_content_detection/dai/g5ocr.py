from .g5scan import *
from .detect import placements

def run():
    catalog=read(Path('config/dai.json'))['catalog']
    out=[]
    for step in (2000,1000,500,250):
        target=ROOT/f'rate-{step}'
        target.mkdir(exist_ok=True)
        t=time.perf_counter()
        for sec in (60,1320,2280,3360):
            # First frame on or after each point on the absolute sampling grid.
            with av.open(str(VIDEO)) as movie:
                movie.seek((sec*1000+120)*1000)
                next_ms=sec*1000
                for f in movie.decode(video=0):
                    ms=round(f.pts*f.time_base*1000)-120
                    if ms>=(sec+20)*1000:
                        break
                    if ms>=next_ms:
                        f.reformat(width=768,height=432,format='rgb24').to_image().save(target/f'{ms:09}.jpg',quality=85)
                        next_ms+=step
        before=time.perf_counter()
        subprocess.run(['powershell.exe','-NoProfile','-File',str(Path(__file__).with_name('ocr.ps1')),str(target.resolve())],check=True)
        rows=[dict(ms=int(f.name.split('.')[0]),ocr=read(f)) for f in sorted(target.glob('*.jpg.json'))]
        out.append(dict(step=step,n=len(rows),nonempty=sum(bool(r['ocr']) for r in rows),
                        matches=placements(rows,3600040,catalog,step),ocr_s=time.perf_counter()-before,total_s=time.perf_counter()-t))
        save(ROOT/'rates.json',out)

if __name__=='__main__':
    run()
