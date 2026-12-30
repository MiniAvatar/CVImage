import argparse,os,time
from shared import *

def authorized(path,folder):
    if not folder.resolve().is_relative_to(ROOT) or not path.resolve().is_relative_to(folder.resolve()) or path.is_symlink() or path.resolve()!=path.absolute():
        raise ValueError('unexpected cache path')
    return path.is_file()

def retired(site,version):
    base=ROOT/'qa'/site
    manifest=read(CACHE/('qa-'+site+'.manifest.json'))
    if manifest['version']!=version:raise ValueError('not the retired QA build')
    if not (base/'index.html').is_file() and not any(names for _,_,names in os.walk(base)):return
    for rel,(size,short) in manifest['files'].items():
        path=base/rel
        if not authorized(path,base):continue
        if path.stat().st_size!=size:raise ValueError('modified QA asset '+rel)
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        if not sha.startswith(short):raise ValueError('modified QA asset '+rel)
        yield path,sha,size

def assets():
    for name,version in [('pages343','d10d23582e630beb'),('pages1894','fd62ebe73aaf9160')]:
        if (ROOT/'qa'/name).exists():yield from retired(name,version)

def grids():
    base=ROOT/'qa'
    candidates=[p for p in base.glob('*.tsv')if authorized(p,base)]
    checked={}
    for file in base.glob('*.jpg'):
        if not authorized(file,base)or time.time()-file.stat().st_mtime<3600:continue
        source=max((s for s in candidates if re.fullmatch(re.escape(s.stem)+r'[1-9]\d*',file.stem)),key=lambda s:len(s.stem),default=None)
        if not source:continue
        if source not in checked:
            valid=True
            entries=source.read_text('utf-8-sig').splitlines()
            if not entries:continue
            for line in entries:
                fields=line.split('\t')
                if len(fields)<7 or not fields[0].isdigit()or not re.fullmatch(r'c[0-9a-f]{12}-[A-Za-z0-9_]+',fields[1]):
                    valid=False
                    break
                fid=fields[1]
                for kind in ('thumb','full'):
                    img=CACHE/kind/fid[1:3]/(fid+'.webp')
                    if not authorized(img,CACHE/kind)or img.stat().st_size<80:
                        valid=False
                        break
                if not valid:break
            checked[source]=valid
        if not checked[source]:continue
        body=file.read_bytes()
        if body.startswith(b'\xff\xd8\xff')and body.endswith(b'\xff\xd9'):
            yield file,hashlib.sha256(body).hexdigest(),len(body)

def copies():
    base=CACHE/'recon'
    for path in base.glob('*.jsonl'):
        if not authorized(path,base) or path.name=='retired.jsonl':continue
        final=DATA/path.name
        if not authorized(final,DATA) or final.stat().st_size!=path.stat().st_size:continue
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        if sha==hashlib.sha256(final.read_bytes()).hexdigest():yield path,sha,path.stat().st_size

def excluded_editions():
    from catalogue import table
    for pid,url,source,decision,*_ in table('editions.tsv'):
        if url!='-' or decision!='hold' or not source.startswith('https://') or not re.fullmatch(r'c[0-9a-f]{12}',pid):continue
        path=CACHE/'pdf'/(pid+'.pdf')
        proof=CACHE/'proof'/(pid+'.json')
        rejection=LOG/'verify'/(pid+'.json')
        if (DATA/'records'/(pid+'.json')).exists() or not authorized(path,CACHE/'pdf') or not proof.is_file() or not rejection.is_file():continue
        info,d=read(proof),read(rejection)
        if time.time()-path.stat().st_mtime<900 or info['id']!=pid or d['id']!=pid or d['validation']['verified']:continue
        if not info['pdf'].startswith('https://arxiv.org/pdf/') or d['pdf'] not in (info['url'],info['pdf']):continue
        if info['size']==path.stat().st_size and info['sha256']==hashlib.sha256(path.read_bytes()).hexdigest():yield path,info['sha256'],info['size']

def verified():
    base=CACHE/'pdf'
    manual={}
    panels={}
    outside={}
    for line in (DATA/'outside.tsv').read_text('utf-8-sig').splitlines():
        if not line.strip():continue
        fid,*box=line.split('\t')
        outside[fid]=[float(v) for v in box]
    for line in (DATA/'panels.tsv').read_text('utf-8-sig').splitlines():
        if not line.strip():continue
        fid,regions=line.split('\t')
        panels.setdefault(fid.split('-')[0],{})[fid]=json.loads(regions)
    for line in (DATA/'page-crops.tsv').read_text('utf-8-sig').splitlines():
        if not line.strip():continue
        fid,*box=line.split('\t')
        manual.setdefault(fid.split('-')[0],{})[fid]=[float(v) for v in box]
    for path in base.glob('c*.pdf'):
        pid=path.stem
        if not re.fullmatch('c[0-9a-f]{12}',pid):continue
        try:age=time.time()-path.stat().st_mtime
        except FileNotFoundError:continue
        if age<600:continue
        proof=CACHE/'proof'/(pid+'.json')
        record=DATA/'records'/(pid+'.json')
        if not authorized(path,base) or not proof.is_file() or not record.is_file():continue
        rec,info=read(record),read(proof)
        if rec.get('subset') or not rec.get('validation',{}).get('verified') or not rec.get('figures') or not info['pdf'].startswith('https://'):continue
        if rec['id']!=info['id'] or info['id']!=pid or info['size']!=path.stat().st_size:continue
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        if sha!=info['sha256'] or rec['digest']!=sha:continue
        checked=set()
        for f in rec['figures']:
            for kind in ('thumb','full'):
                img=CACHE/kind/pid[1:3]/(f['id']+'.webp')
                if not authorized(img,CACHE/kind) or hashlib.sha256(img.read_bytes()).hexdigest()[:16]!=f[kind]:raise ValueError('image missing '+pid)
            if f['id'] in manual.get(pid,{}) or f['id'] in panels.get(pid,{}):
                edit=DATA/'trimmed'/(f['id']+'.json')
                if not edit.is_file():continue
                t=read(edit)
                if t.get('trimmed_from')!=f['full']:continue
                if f['id'] in panels.get(pid,{}):
                    if t.get('source_digest')!=sha or t.get('regions')!=panels[pid][f['id']]:continue
                elif t.get('box')!=manual[pid][f['id']] or t.get('outside')!=outside.get(f['id']):continue
                for kind in ('thumb','full'):
                    img=CACHE/'trim'/kind/pid[1:3]/(f['id']+'.webp')
                    if not authorized(img,CACHE/'trim'/kind) or hashlib.sha256(img.read_bytes()).hexdigest()[:16]!=t[kind]:raise ValueError('repair missing '+pid)
                checked.add(f['id'])
        if checked!=set(manual.get(pid,{}))|set(panels.get(pid,{}))|{fid for fid in outside if fid.split('-')[0]==pid}:continue
        yield path,sha,info['size']

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--expire',action='store_true')
    parser.add_argument('--held',action='store_true')
    parser.add_argument('--grids',action='store_true')
    args=parser.parse_args()
    for group in ((grids,) if args.grids else (copies,verified,assets)+((excluded_editions,) if args.held else ())):
        files=list(group())
        print(group.__name__,len(files),round(sum(f[2] for f in files)/2**20,2),'MiB',flush=True)
        if args.expire:
            with (LOG/'expired-cache.jsonl').open('a',encoding='utf8') as log:
                for path,sha,size in files:
                    if not authorized(path,ROOT) or path.stat().st_size!=size or hashlib.sha256(path.read_bytes()).hexdigest()!=sha:raise ValueError('unexpected cache change')
                    path.unlink()
                    log.write(pack(dict(file=path.relative_to(ROOT).as_posix(),bytes=size,sha256=sha,time=int(time.time())))+'\n')
