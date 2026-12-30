import argparse,os,time
from shared import *

def stages(saved=False):
    seen=set()
    for base in (CACHE/'publisher',CACHE/'upgrade'):
        for path in base.rglob('*.webp'):
            if ('before' in path.parts and not saved) or not re.fullmatch(r'c[a-f0-9]{12}-[A-Za-z0-9_]+\.webp',path.name):continue
            kind,shard=path.parts[-3:-1]
            if kind not in ('thumb','full') or shard!=path.name[1:3]:continue
            src=CACHE/kind/shard/path.name
            entry=media_file(src,CACHE,seen,False)
            if not entry or media_file(path,base,seen).st_size!=entry.st_size or os.path.samefile(src,path):continue
            sha=hashlib.sha256(src.read_bytes()).hexdigest()
            if sha==hashlib.sha256(path.read_bytes()).hexdigest():yield src,path,sha,entry.st_size

def run(apply,saved=False):
    count=0
    total=0
    for src,path,sha,size in stages(saved):
        if apply:
            stage=path.with_suffix('.verified-link')
            if stage.exists() or stage.is_symlink():raise ValueError(str(stage))
            if not path.resolve().is_relative_to(CACHE) or path.is_symlink() or src.is_symlink():raise ValueError('invalid staged image')
            os.link(src,stage)
            if not os.path.samefile(src,stage) or sha!=hashlib.sha256(stage.read_bytes()).hexdigest() or sha!=hashlib.sha256(path.read_bytes()).hexdigest():raise ValueError('content changed')
            stage.replace(path)
            if not os.path.samefile(src,path):raise ValueError('link')
            with (LOG/'coalesced.jsonl').open('a',encoding='utf8') as f:f.write(pack(dict(path=path.relative_to(ROOT).as_posix(),sha256=sha,bytes=size,time=int(time.time())))+'\n')
        count+=1
        total+=size
    print('linked' if apply else 'identical',count,round(total/2**20,2),'MiB')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--apply',action='store_true')
    p.add_argument('--include-identical-backups',action='store_true')
    args=p.parse_args()
    run(args.apply,args.include_identical_backups)
