import argparse,csv,gzip,io,shutil,subprocess,zipfile
from pathlib import Path
from shared import ROOT,CACHE,atomic,read,hashlib,json,re

def verify(meta):
    public=ROOT/'catalog'
    info=read(public/'coverage.json')
    digest=hashlib.sha256((public/'library.json.gz').read_bytes()).hexdigest()
    lib=json.loads(gzip.decompress((public/'library.json.gz').read_bytes()))
    if meta['catalog_sha256']!=digest or info['counts']!=meta['counts']:raise ValueError('catalog mismatch')
    n=info['counts']
    ids={p['id']for p in lib['papers']}
    figures=sum(len(p['figures'])for p in lib['papers'])
    if len(ids)!=n['papers']or figures!=n['figures']:raise ValueError('data mismatch')
    with gzip.open(public/'papers.csv.gz','rt',encoding='utf-8-sig')as f:
        papers=list(csv.DictReader(f))
    with gzip.open(public/'evidence.jsonl.gz','rt',encoding='utf8')as f:
        evidence=list(map(json.loads,f))
    for rows,field in ((papers,'id'),(evidence,'paper')):
        if len(rows)!=len(ids)or {r[field]for r in rows}!=ids or sum(int(r['figures'])for r in rows)!=figures:raise ValueError(field)
    with gzip.open(public/'queue.csv.gz','rt',encoding='utf-8-sig')as f:
        queue=[r['id']for r in csv.DictReader(f)]
    if ids.intersection(queue)or len(set(queue))!=len(queue)or len(ids)+len(queue)!=info['covered']['candidates']:raise ValueError('coverage')
    other=lib.get('supplements',[])
    if other:
        expected={(r['id'],a['type'],a['url']) for r in other for a in r['assets']}
        with (public/'materials-only.csv').open(encoding='utf-8-sig',newline='')as f:
            actual={(r['id'],r['type'],r['url']) for r in csv.DictReader(f)}
        if expected!=actual or not {x[0] for x in expected}<=set(queue):raise ValueError('supplementary materials')
    for k,kind in [('posters','poster'),('slides','slides')]:
        if n[k]!=sum(a['type']==kind for r in lib['papers']+other for a in r['assets']):raise ValueError(k)
    if info['version']not in (ROOT/'docs/COVERAGE.md').read_text('utf8'):raise ValueError('report')
    return info['version']

def release(version,source=None):
    if not re.fullmatch('[0-9a-f]{16}',version):raise ValueError('version')
    base=ROOT/'publish'
    if base.resolve()!=base.absolute():raise ValueError('path')
    meta=read(base/'metadata'/(version+'.json'))
    if meta['version']!=version:raise ValueError('bundle')
    offline=verify(meta)
    repository=(source or ROOT).resolve()
    if source and not (repository/'.git').is_dir():raise ValueError('source repository')
    selected=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z'],cwd=repository)
    paths=sorted(set(selected.decode().strip('\0').split('\0')))
    if not {'tools/physical.py','tools/export_pages.py','tools/readme.py','catalog/materials-only.csv'}.issubset(paths):raise ValueError('release inputs')
    if not {'LICENSE','README.md','README.en.md','catalog/library.json.gz','site/app.js','build.py','tools/webpackage.py','tools/pack_index.py','tools/release.py','tools/shared.py','tools/topics.py','preview.py'}.issubset(paths):raise ValueError('incomplete sources')
    allowed={'tools','site','data','catalog','bulk','docs','materials','sources'}
    allowed_files={'LICENSE','.gitignore','.gitattributes','README.md','README.en.md','build.py','preview.py','requirements-collection.txt'}
    data=io.BytesIO()
    hashes={}
    with zipfile.ZipFile(data,'w')as z:
        for name in paths:
            path=ROOT/name
            if path.resolve()!=path.absolute()or path.stat().st_size>24*2**20:raise ValueError('source path '+name)
            if name not in allowed_files:
                if name.split('/')[0]not in allowed or path.suffix not in ('.md','.tsv','.py','.csv','.js','.css','.svg','.html','.webp','.gz','.json'):raise ValueError('inspect '+name)
                if path.suffix=='.webp'and not name.startswith('docs/previews/'):raise ValueError('unexpected binary')
                if path.suffix in ('.gz','.json')and not (name.startswith('catalog/')or name in ('sources/coverageaudit/recover-index.jsonl.gz','sources/coverageaudit/early-index.jsonl.gz')):raise ValueError('unexpected archive')
            body=path.read_bytes()
            if repository!=ROOT:
                original=repository/name
                if original.resolve()!=original.absolute() or not original.is_file() or original.read_bytes()!=body:raise ValueError('unsynced source '+name)
            if path.suffix not in ('.gz','.webp'):
                s=body.decode('utf-8-sig')
                if re.search(r'(?i)(?:https?://[^\s]+[?&](?:access_token|api_key|x-amz-signature)=[^&\s]{6,}|-----BEGIN [\w ]*PRIVATE KEY-----|[a-z]:[\\/]users[\\/][a-z0-9_-]+[\\/])',s):raise ValueError('check manually '+name)
            hashes[name]=hashlib.sha256(body).digest()
            item=zipfile.ZipInfo(name,(2024,1,1,0,0,0))
            item.create_system=3
            item.external_attr=0o100644<<16
            z.writestr(item,body,compress_type=zipfile.ZIP_STORED if path.suffix in ('.gz','.webp')else zipfile.ZIP_DEFLATED,compresslevel=6)
    raw=data.getvalue()
    if len(raw)>28*2**20 or shutil.disk_usage(ROOT).free-len(raw)<6*2**30:raise ValueError('space')
    file=base/('CVImage-source-'+version+'.zip')
    proof=file.with_suffix('.zip.sha256')
    for target,payload in [(file,raw),(proof,(hashlib.sha256(raw).hexdigest()+'  '+file.name+'\n').encode())]:
        if target.is_symlink()or target.exists()and target.read_bytes()!=payload:raise ValueError('immutable release '+target.name)
        if not target.exists():atomic(target,payload)
        if target.read_bytes()!=payload:raise ValueError('write '+target.name)
    with zipfile.ZipFile(file)as z:
        if z.namelist()!=paths:raise ValueError('source listing')
        for name in paths:
            if hashlib.sha256(z.read(name)).digest()!=hashes[name]:raise ValueError(name)
    print(file.name,'bytes',len(raw),'files',len(paths),'offline',offline,'sha256',hashlib.sha256(raw).hexdigest())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('version')
    parser.add_argument('--source',type=Path)
    params=parser.parse_args()
    release(params.version,params.source)
