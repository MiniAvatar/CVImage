import argparse,base64,collections,gzip,os
from shared import *

SAFE=re.compile(r'(?:_headers|LICENSE\.txt|(?:index|404)\.html(?:\.gz)?|v/[a-zA-Z0-9]+-[0-9a-f]{16}\.js(?:\.gz)?|p/[0-9a-f]{16}\.bin|m/[a-f0-9]{2}/[0-9a-f]{16}\.webp)')
SITE=re.compile(r'(?:dist|(?:versions|qa)/[a-zA-Z0-9_-]+|publish/(?:[0-9a-f]{16}/)?[a-zA-Z0-9_-]+)')

def folder(name):
    if not SITE.fullmatch(name):raise ValueError('site must be inside the project')
    path=ROOT/name
    if path.resolve()!=path.absolute() or not path.resolve().is_relative_to(ROOT):raise ValueError('invalid target')
    return path

def receipt(name):
    folder(name)
    return CACHE/(name.replace('/','-')+'.manifest.json')

def manifest(name):
    saved=folder(name).with_suffix('.manifest.json')
    path=receipt(name)
    if not path.is_file() and name!='dist' and saved.is_file():
        if saved.is_symlink() or saved.resolve()!=saved.absolute():raise ValueError('manifest path')
        return read(saved)
    return read(path)

def file_at(base,name,parents,required=True):
    if not SAFE.fullmatch(name):raise ValueError('unexpected filename '+name)
    path=base/name
    media_file(path,base,parents,required)
    return path

def activate(src,dst):
    if src==dst:raise ValueError('same path')
    origin,target=folder(src),folder(dst)
    m=manifest(src)
    if dst!='dist' and target.exists() and any(target.iterdir()):
        if manifest(dst)!=m:raise ValueError('destination already in use')
        return
    if dst=='dist' and not src.startswith('versions/'):raise ValueError('restore a snapshot')
    files=m['files']
    folders=set()
    prepared=set()
    for name in sorted(files,key=lambda n:(2 if n=='index.html' else 1 if n=='index.html.gz' else 0,n)):
        source=file_at(origin,name,folders)
        dest=file_at(target,name,folders,False)
        if dest.is_file() and os.path.samefile(source,dest):continue
        if dst=='dist' and dest.is_file() and name.startswith(('p/','m/','v/')):
            if hashlib.sha256(dest.read_bytes()).hexdigest()[:16]!=files[name][1]:raise ValueError('immutable name conflict')
            continue
        if dst=='dist' and name=='index.html' and 'index.html.gz' not in files:
            if (target/'index.html.gz').exists():atomic(target/'index.html.gz',gzip.compress(source.read_bytes(),mtime=0))
        if dest.parent not in prepared:
            dest.parent.mkdir(exist_ok=True,parents=True)
            prepared.add(dest.parent)
        if not dest.exists():
            os.link(source,dest)
            continue
        stage=dest.with_name(dest.name+'.next')
        if stage.exists():
            if not os.path.samefile(stage,source):raise ValueError('unrecognized partial file')
        else:os.link(source,stage)
        stage.replace(dest)
    save(receipt(dst),m)
    print('activated',dst,m['version'],len(files),flush=True)

def readjs(raw):
    if not raw.startswith(b'window.cvReceive(') or not raw.rstrip().endswith(b')'):raise ValueError('invalid script payload')
    return json.loads(b'['+raw.rstrip()[17:-1]+b']')

def check(site,match=False,out=False,mapped=None):
    if mapped is not None and out:raise ValueError('cannot freeze a memory-only layout')
    base=folder(site)if mapped is None else None
    m=manifest(site)if mapped is None else mapped.manifest
    files=m['files']
    def require(ok,label):
        if not ok:raise ValueError(label)
    require(m['bytes']==sum(x[0] for x in files.values()),'bytes')
    if site!='dist' and mapped is None:
        live={p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()}
        require(live==set(files),'extra or missing files '+str(sorted(live^set(files))[:3]))
    metadata={}
    sums={}
    limits={}
    slices=collections.defaultdict(dict)
    media=set()
    folders=set()
    def contents(name):
        if mapped is not None:return mapped.read(name)
        return file_at(base,name,folders).read_bytes()
    for name,(size,short) in sorted(files.items()):
        raw=contents(name)
        full=hashlib.sha256(raw).hexdigest()
        require(len(raw)==size and full[:16]==short and size<=(25<<20),name)
        sums[name]=full
        if name.endswith('.gz'):
            require(name[:-3] in files and hashlib.sha256(gzip.decompress(raw)).hexdigest()==sums[name[:-3]],'compressed '+name)
        elif name.endswith('.js'):
            require(name.endswith('-'+short+'.js'),'hash '+name)
            if not name.startswith('v/ui-'):
                label,doc=readjs(raw)
                require(name.startswith('v/'+label+'-'),'data '+name)
                metadata[name]=doc
        elif name.endswith('.webp'):
            require(name=='m/'+short[:2]+'/'+short+'.webp' and raw[:4]==b'RIFF' and raw[8:12]==b'WEBP',name)
            media.add(short)
        elif name.endswith('.bin'):
            require(name=='p/'+short+'.bin',name)
            limits[short]=len(raw)
        elif name=='index.html':
            require(short==m['version'],'version')
            html=raw.decode()
            ui=re.search(r'<script src="([^"]+)" defer>',html)[1]
            require(ui in files and ui.startswith('v/ui-'),'ui')
            startup=re.search(r'<script id="preload">(.*?)</script>',html,re.S)
            if startup:
                token=base64.b64encode(hashlib.sha256(startup[1].encode()).digest()).decode()
                require(("script-src 'self' 'sha256-"+token+"'") in contents('_headers').decode(),'preload policy')
            if 'href="LICENSE.txt"' in html:require('LICENSE.txt' in files and contents('LICENSE.txt').decode()==(ROOT/'LICENSE').read_text('utf8'),'code license')
            cfg=json.loads(re.search(r'<script id="library"[^>]*>(.*?)</script>',html,re.S)[1])
    used=set()
    observed=set()
    def part(name):
        used.add(name)
        return metadata[name]
    def image(code,expected=None):
        if ':' in code:
            digest,start,size=code.split(':')
            i,n=int(start),int(size)
            require(i>=0 and n>0 and i+n<=limits[digest],code)
            old=slices[digest].get(i)
            if old:
                require(old[0]==n and (not old[1] or not expected or old[1]==expected),code)
            slices[digest][i]=(n,expected or (old and old[1]))
        else:
            require(code in media and (not expected or code==expected),code)
            observed.add(code)
    library={}
    if match:
        data=(ROOT/'catalog/library.json.gz').read_bytes()
        require(hashlib.sha256(data).hexdigest()==m['catalog_sha256'],'catalog')
        lib=json.loads(gzip.decompress(data))
        require(lib['picks']==[r[0] for r,p in cfg['home']],'featured')
        library={p['id']:p for p in lib['papers']+lib.get('supplements',[])}
    db=part(cfg['index'])
    papers=db['papers']
    views={name:[r for group in groups for r in part(group)] for name,groups in db['views'].items()}
    items={r[0]:r for v in ('gallery','posters','slides') for r in views[v]}
    require(len(items)==sum(len(views[t]) for t in ('gallery','posters','slides')),'duplicate entry')
    if 'filters' in cfg:
        index=part(cfg['filters'])
        require(index['terms']==db['terms'],'filter terms')
        def fragment(path):
            data=part(path)
            require({str(row[1]):papers[row[1]]for row in data['items']}==data['papers'],'filter papers '+path)
            return data['items']
        seen=set()
        owners={}
        for i,(year,venues,path) in enumerate(index['groups']):
            for row in fragment(path):
                entry=papers[row[1]]
                require(entry[2]in venues and entry[3]==year and items[row[0]]==row and row[0]not in seen,'filter scope '+path)
                owners[row[1]]=i
                seen.add(row[0])
        require(seen=={r[0]for r in views['gallery']},'filter rows')
        models=index.get('models',{})
        if models or cfg.get('routes'):
            import unicodedata
            def fields(values):
                return '|'.join(re.sub(r'[\W_]','',unicodedata.normalize('NFKC',str(v)).lower()) for v in values)
            paper_text=[fields([p[1],p[2],p[3],*p[4],*p[5],p[6]]) for p in papers]
            row_text=[fields([r[3],r[4],*r[8],'Fig. '+str(r[2]),r[0]]) for r in views['gallery']]
            matches={word:set(ids)for path in db['terms'] for word,ids in part(path).items()if word in models}
            for word,path in models.items():
                hits=matches.get(word,set())
                require(re.fullmatch('[a-z]+[0-9][a-z0-9]*',word),'model '+word)
                expected=[r for i,r in enumerate(views['gallery'])if word in row_text[i] or word in paper_text[r[1]] or i in hits]
                require(fragment(path)==expected,'search coverage '+word)
        if cfg.get('routes'):
            require(cfg['shards']==db['views'],'list shards')
            routes={}
            prefixes=collections.defaultdict(list)
            for i,path in enumerate(cfg['routes']):
                for word,groups in part(path).items():
                    h=0
                    for c in word:h=(h*31+ord(c))&0xffffffff
                    require(h%len(cfg['routes'])==i and re.fullmatch('[a-z0-9]{5,36}',word),'route key '+word)
                    require(groups and groups==sorted(set(groups)) and min(groups)>=0 and max(groups)<len(index['groups']),'route groups '+word)
                    routes[word]=groups
                    prefixes[word[:5]].append(word)
            def check_field(value,group):
                for i in range(len(value)-4):
                    for word in prefixes.get(value[i:i+5],()):
                        if value.startswith(word,i):require(group in routes[word],'missing title or figure '+word)
            for p,group in owners.items():check_field(paper_text[p],group)
            for r,text in zip(views['gallery'],row_text):check_field(text,owners[r[1]])
            for path in db['terms']:
                for word,ids in part(path).items():
                    if word in routes:
                        require(all(owners[views['gallery'][j][1]] in routes[word]for j in ids),'missing caption '+word)
        for name in ('posters','slides'):
            require(fragment(cfg['materials'][name])==views[name],'filter '+name)
    for term in db['terms']:
        for word,ids in part(term).items():
            require(ids and min(ids)>=0 and max(ids)<len(views['gallery']),'token '+word)
    for name,addr in cfg.get('first',{}).items():
        info=part(addr)
        if name=='frequency':
            for axis,rank in info.items():
                require(rank['total']==len(views['methods' if axis=='layout' else 'gallery']),axis)
                for label,n,byyear,hits in rank['values']:
                    require(sum(byyear.values())==n and n<=hits,label)
        else:
            require(info['total']==len(views[name]) and info['distinct']==len({r[1] for r in views[name]}),name)
            fragment=info
            all_ids=set()
            visible=0
            while fragment:
                for r in fragment['items']+fragment['other']:
                    require(items[r[0]]==r and r[0] not in all_ids,'landing '+r[0])
                    require(fragment['papers'][str(r[1])][0]==papers[r[1]][0],'landing paper')
                    all_ids.add(r[0])
                visible+=len(fragment['items'])
                fragment=part(fragment['next']) if fragment.get('next') else None
            if 'next' in info:
                require(all_ids=={r[0] for r in views[name]} and visible==info['visible'],'incomplete view '+name)
    if 'directory' in cfg:
        index=part(cfg['directory'])
        require(index==[[max(metadata[link]),link] for link in dict.fromkeys(p[7] for p in papers)],'directory')
    for row,p in cfg['home']:
        require(items[row[0]]==row and p[0]==papers[row[1]][0] and p[7]==papers[row[1]][7],'feature '+row[0])
    for code,name in cfg.get('leads',{}).items():
        raw=base64.b64decode(part(name)[code],validate=True)
        require(code in {r[5] for r,p in cfg['home'][:12]} and raw[:4]==b'RIFF' and raw[8:12]==b'WEBP','preview '+code)
    require({r[0] for r in views['methods']}=={r[0] for r in views['gallery'] if r[3]=='方法主图'},'methods')
    pages=0
    found=set()
    for i,p in enumerate(papers):
        pid=p[0]
        doc=part(p[7])[pid]
        require(p[8]==len(doc['figs']) and bool(p[8]or doc['media']),'empty record '+pid)
        require(doc['source'].startswith('https://') and doc['pdf'].startswith('https://'),pid)
        if 'record' in doc:require(doc['record']==[i]+p[1:5],pid)
        if match:
            original=library[pid]
            figs={x['id']:x for x in original['figures']}
            assets={x['type']:x for x in original['assets']}
            require(set(figs)==set(doc['figs']) and set(assets)==set(doc['media']),pid)
        for fid,f in doc['figs'].items():
            found.add(fid)
            r=items[fid]
            require(r[1]==i and (not r[7] or items[r[7]][1]==i and not items[r[7]][7]),fid)
            image(r[5],figs[fid]['thumb'] if match else None)
            image(f['full'],figs[fid]['full'] if match else None)
            if match:require(f.get('regions')==figs[fid].get('regions'),'multipage '+fid)
            if match:
                for prop in ('source_size','pixel_crop','direction','source_title','project','origin','caption_source','page','box','credit'):
                    require(f.get(prop)==figs[fid].get(prop),prop+' '+fid)
            if f.get('pixel_crop'):
                w,h=f['source_size']
                x,y,u,v=f['pixel_crop']
                require(0<=x<u<=w and 0<=y<v<=h and f.get('origin'),'source rectangle '+fid)
            if f.get('regions'):
                regions=f['regions']
                require(f['page']==regions[0][0] and f['caption_page']==regions[-1][0] and 'box'not in f,fid)
                require(all(1<=n and 0<=x<u and 0<=y<v for n,x,y,u,v in regions),fid)
        for kind,v in doc['media'].items():
            fid=pid+'-'+kind
            found.add(fid)
            r=items[fid]
            require(r[1]==i and 1<=v['cover']<=len(v['frames']),fid)
            image(r[5],assets[kind]['thumb'] if match else None)
            if kind=='slides':pages+=len(v['frames'])
            if match:
                require(v.get('guides',{})==assets[kind].get('guides',{}),'layout '+fid)
                require(v.get('notes',{})==assets[kind].get('notes',{}),'page note '+fid)
                require(len(v['frames'])==len(assets[kind]['frames']) and v['cover']==assets[kind]['cover'],'frame count '+fid)
                require(all(a[1:]==b[1:] for a,b in zip(v['frames'],assets[kind]['frames'])),'frame metadata '+fid)
            for j,entry in enumerate(v['frames']):image(entry[0],assets[kind]['frames'][j][0] if match else None)
        for r in doc.get('rows',[]):require(items[r[0]][:8]==r,'paper row '+r[0])
    require(set(items)==found and set(metadata)==used and observed==media and set(slices)==set(limits),'orphan asset')
    for digest,spans in slices.items():
        raw=contents('p/'+digest+'.bin')
        pos=0
        for i,(n,expected) in sorted(spans.items()):
            section=raw[i:i+n]
            require(i==pos and section[:4]==b'RIFF' and section[8:12]==b'WEBP',digest)
            if expected:require(hashlib.sha256(section).hexdigest()[:16]==expected,digest)
            pos+=n
        require(pos==len(raw),'trailing bytes')
    counts=dict(papers=len({r[1]for r in views['gallery']}),figures=len(views['gallery']),series=sum(bool(r[7]) for r in views['gallery']),picks=len(cfg['home']),pages=pages,**{n:len(views[n]) for n in ('methods','posters','slides')})
    require(counts==m['counts']==cfg['counts'],str(counts))
    if mapped is not None:mapped.sums=sums
    if out:
        if site=='dist':raise ValueError('freeze the release before exporting checksums')
        atomic(base.with_suffix('.sha256'),''.join(f'{sha}  {name}\n' for name,sha in sums.items()).encode())
        save(base.with_suffix('.manifest.json'),m)
    print('verified',site,m['version'],len(files),'files',len(slices),'packs',sum(len(a) for a in slices.values()),'slices',pack(counts),flush=True)
    return m

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('mode',choices=['check','freeze','restore'])
    ap.add_argument('site',nargs='?',default='dist')
    ap.add_argument('--catalog',action='store_true')
    ap.add_argument('--sums',action='store_true')
    ap.add_argument('--to')
    a=ap.parse_args()
    current=check(a.site,a.catalog,a.sums and a.mode=='check')
    if a.mode=='freeze':
        target=a.to or 'versions/'+current['version']
        if not target.startswith(('versions/','publish/','qa/')):raise ValueError('invalid snapshot')
        activate(a.site,target)
        check(target,a.catalog,a.sums)
    if a.mode=='restore':
        if not a.site.startswith('versions/'):raise ValueError('restore a snapshot')
        target=a.to or 'dist'
        if target=='dist' and receipt('dist').is_file():
            before=check('dist')
            backup='versions/'+before['version']
            activate('dist',backup)
            check(backup)
        if target!='dist' and not target.startswith('qa/'):raise ValueError('only restore to dist or a QA folder')
        activate(a.site,target)
        check(target,a.catalog)
