import argparse,base64,collections,gzip,hashlib,json,math,os,re,shutil,sys,unicodedata
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'tools'))
from shared import CACHE,atomic,pack,read,key,media_file
from display import title as display_title
SITE=ROOT/'site'
CAT=ROOT/'catalog'
WORDS=re.compile('[a-z0-9]{2,}')
COMPOUND=re.compile(r'\b[a-z0-9]{1,20}(?:[-‐‑–_/][a-z0-9]{1,12}){1,4}\b')
MODEL_VERSION=re.compile(r'\b(sam|dino|resnet|yolo|qwen|gpt|llava|llama|vgg|convnext|sd|swin|clip|gemini|flux|imagen|gemma|stable diffusion)[\s_\-‐‑–]*(v?\d{1,3}(?:\.\d{1,2})?[a-z]?)\b')
MODEL_LIMIT=64
SEARCH_BUCKETS=32
PAGE_BUDGET=19300+SEARCH_BUCKETS

def caption_terms(text):
    text=unicodedata.normalize('NFKC',text).lower()
    result=set(WORDS.findall(text))
    for match in COMPOUND.finditer(text):
        word=re.sub('[^a-z0-9]','',match[0])
        if len(word)>=3 and any(c.isalpha()for c in word):result.add(word)
    for model,number in MODEL_VERSION.findall(text):
        name=model.replace(' ','')
        result.add(name+number.replace('.',''))
        if '.' in number:result.add(name+number.split('.')[0])
    return sorted(w for w in result if len(w)<=36)

def fields(values):
    return '|'.join(''.join(c for c in unicodedata.normalize('NFKC',str(v)).lower() if c.isalnum()) for v in values)

def version_views(meta,gallery,tokens):
    paper=[fields([p[1],p[2],p[3],*p[4],*p[5],p[6]]) for p in meta]
    row=[fields([r[3],r[4],*r[8],'Fig. '+str(r[2]),r[0]]) for r in gallery]
    candidates={w for w in tokens if MODEL_VERSION.fullmatch(w)}
    for p in meta:
        candidates.update(w for w in caption_terms(' | '.join([p[1],*p[5]])) if MODEL_VERSION.fullmatch(w))
    versions=[]
    for word in sorted(candidates):
        docs={i for i,v in enumerate(paper) if word in v}
        hits=set(tokens.get(word,()))
        if len(hits)>620:continue
        found=[r for i,r in enumerate(gallery) if i in hits or r[1] in docs or word in row[i]]
        if 3<=len(found)<=620:versions.append((word,found))
    return sorted(versions,key=lambda pair:(-len(pair[1]),pair[0]))[:MODEL_LIMIT]

def digest(b):
    return hashlib.sha256(b).hexdigest()[:16]

def bucket(word,n):
    h=0
    for c in word:h=(h*31+ord(c))&0xffffffff
    return h%n

def read_library():
    with gzip.open(CAT/'library.json.gz','rt',encoding='utf8') as stream:
        return json.load(stream)

def term_count(n):
    return 2**max(1,min(10,math.ceil(math.log2(max(1,n/450)))))

def front_covers(papers):
    gallery=[f for p in papers for f in p['figures'] if not f.get('parent')]
    gallery.sort(key=lambda f:(-f['quality'],f['id']))
    for view in (gallery,[f for f in gallery if f['category']=='方法主图']):
        yield from (f['thumb'] for f in view[:48])
    for kind in ('poster','slides'):
        ordered=sorted((-p['year'],display_title(p.get('display_title')or p['title']).casefold(),a['id'],a['thumb']) for p in papers for a in p['assets'] if a['type']==kind)
        yield from (r[-1] for r in ordered[:48])

def media_order(papers,todo):
    rows=sorted((f for p in papers for f in p['figures']),key=lambda f:(-f['quality'],f['id']))
    ordered=collections.defaultdict(list)
    def cover(group,i,code):
        block=0 if i<48 else 1+(i-48)//9
        ordered[group+str(block)].append(code)
    gallery=methods=0
    for f in rows:
        if f.get('parent'):
            ordered['series'].append(f['thumb'])
            continue
        if f['category']=='方法主图':
            cover('methods',methods,f['thumb'])
            methods+=1
        else:cover('gallery',gallery,f['thumb'])
        gallery+=1
    for kind in ('poster','slides'):
        covers=sorted((-p['year'],display_title(p.get('display_title')or p['title']).casefold(),m['id'],m['thumb']) for p in papers for m in p['assets'] if m['type']==kind)
        for i,r in enumerate(covers):cover(kind+'Thumb',i,r[-1])
    ordered['full']=[f['full']for f in rows if f['category']=='方法主图']+[f['full']for f in rows if f['category']!='方法主图']
    for kind in ('poster','slides'):ordered[kind]=todo[kind]
    if collections.Counter(c for ids in ordered.values()for c in ids)!=collections.Counter(c for ids in todo.values()for c in ids):raise ValueError('media order')
    return ordered

def pack_limits(kind):
    if kind=='full':return 524288,6
    if kind in ('poster','slides'):return 524288,3
    if kind.startswith(('posterThumb','slidesThumb')):return 245760,3
    if kind=='series':return 196608,6
    return 327680,9

def split_scopes(papers):
    groups=collections.defaultdict(list)
    for i,p in enumerate(papers):
        groups[p['year'],p['venue']].append(i)
    small=collections.defaultdict(list)
    for (year,venue),indices in sorted(groups.items()):
        total=sum(len(papers[i]['figures'])for i in indices)
        if total<410:
            small[year].extend(indices)
            continue
        bucket=[]
        count=0
        for i in indices:
            n=len(papers[i]['figures'])
            if bucket and count+n>2150:
                yield bucket
                bucket=[]
                count=0
            bucket.append(i)
            count+=n
        if bucket:yield bucket
    for year,indices in sorted(small.items()):
        bucket=[]
        count=0
        for i in indices:
            n=len(papers[i]['figures'])
            if bucket and count+n>1520:
                yield bucket
                bucket=[]
                count=0
            bucket.append(i)
            count+=n
        if bucket:yield bucket

def search_routes(out,meta,gallery,groups,tokens):
    bits={}
    words=set(tokens)
    def add(values,flag):
        for run in re.findall('[a-z0-9]{5,}',fields(values)):
            for i in range(len(run)-4):
                part=run[i:i+5]
                bits[part]=bits.get(part,0)|flag
    for i,p in enumerate(meta):
        if not p[8]:continue
        add([p[1],p[2],p[3],*p[4],*p[5],p[6]],1<<groups[i])
        words.update(caption_terms(' | '.join([p[1],*p[5]])))
    for r in gallery:
        add([r[3],r[4],*r[8],'Fig. '+str(r[2]),r[0]],1<<groups[r[1]])
    routes=[{} for _ in range(SEARCH_BUCKETS)]
    for word in sorted(words):
        if not re.fullmatch('[a-z0-9]{5,36}',word):continue
        flags=bits.get(word[:5],0)
        for i in range(1,len(word)-4):
            flags&=bits.get(word[i:i+5],0)
        for j in tokens.get(word,()):
            flags|=1<<groups[gallery[j][1]]
        if 1<=flags.bit_count()<=7:
            routes[bucket(word,len(routes))][word]=[k for k in range(flags.bit_length())if flags>>k&1]
    return [out.data('route'+str(i),d)for i,d in enumerate(routes)]

def filter_sections(out,papers,meta,views,terms,tokens):
    by_paper=collections.defaultdict(list)
    for row in views['gallery']:by_paper[row[1]].append(row)
    chunks=[]
    def fragment(name,rows):
        info={r[1]:meta[r[1]] for r in rows}
        return out.data(name,dict(papers=info,items=rows))
    groups={}
    for i,indices in enumerate(split_scopes(papers)):
        for j in indices:groups[j]=i
        rows=[r for index in indices for r in by_paper[index]]
        venues=sorted({meta[j][2]for j in indices})
        year=meta[indices[0]][3]
        chunks.append([year,venues,fragment('scope'+str(i),rows)])
    assets={name:fragment('filter'+name,views[name]) for name in ('posters','slides')}
    models={word:fragment('model'+str(i),rows)for i,(word,rows) in enumerate(version_views(meta,views['gallery'],tokens))}
    routes=search_routes(out,meta,views['gallery'],groups,tokens)
    return dict(routes=routes,filters=out.data('scopeIndex',dict(groups=chunks,terms=terms,models=models)),materials=assets)

def compact_plan(papers,todo,keep,lengths,ceiling):
    keep.update(front_covers(papers))
    if len(todo['poster'])+len(todo['slides'])<=ceiling//4:
        keep.update(todo['poster'])
        keep.update(todo['slides'])
    seen=set()
    groups=[]
    ranked=[]
    for kind,ids in todo.items():
        batch=[]
        for code in dict.fromkeys(ids):
            if code in seen or code in keep:continue
            seen.add(code)
            size=lengths[code]
            batch.append((code,size))
            ranked.append((size,code))
        groups.append((*pack_limits(kind),batch))
    counts=[len(todo['full']),sum(f['category']=='方法主图' for p in papers for f in p['figures'])]
    counts.extend(sum(a['type']==kind for p in papers for a in p['assets']) for kind in ('poster','slides'))
    overhead=17+math.ceil(len(papers)/24)+term_count(counts[0])+sum(math.ceil(n/3200)+math.ceil(max(n-48,0)/144) for n in counts)
    overhead+=3+MODEL_LIMIT+SEARCH_BUCKETS+sum(1 for _ in split_scopes(sorted(papers,key=lambda p:p['id'])))
    ranked.sort(reverse=True)
    def estimate(count):
        direct=keep.union(code for _,code in ranked[:count])
        files=overhead+len(direct)
        added=0
        for limit,members,entries in groups:
            n=0
            size=0
            for code,length in entries:
                if code in direct:continue
                if size+length>limit or n>=members:n=size=0
                if n==0:files+=1
                n+=1
                size+=length
                added+=length
        return direct,files,added
    lo,hi=0,min(len(ranked),ceiling)
    while lo<hi:
        mid=(lo+hi+1)//2
        if estimate(mid)[1]<=ceiling:lo=mid
        else:hi=mid-1
    direct,files,added=estimate(lo)
    if files>ceiling:raise ValueError('file budget too small')
    print('compact',files,'files,',len(direct),'WebPs,',round(added/2**20,1),'MiB packed',flush=True)
    return direct

class Output:
    def __init__(self,dest,precompress,limit=0,reserve=0):
        self.dest=dest
        self.precompress=precompress
        self.limit=int(limit*1024**2)
        self.reserve=int(reserve*1024**3)
        self.charged=0
        self.last_checked=-1
        self.files={}
        self.paths={}
        self.used=set()
        self.origins={}

    def charge(self,n,force=False):
        self.charged+=n
        if self.limit and self.charged>self.limit:raise SystemExit('build would exceed --write-limit-mib')
        if self.reserve and (force or self.charged//524288!=self.last_checked):
            self.last_checked=self.charged//524288
            if shutil.disk_usage(ROOT).free<self.reserve+n+524288:raise SystemExit('build paused at --reserve-gib')

    def account(self,raw):
        self.charge(1024+4096*math.ceil(len(raw)/4096))

    def track(self,name,size,sha):
        if size>25*1024**2:raise ValueError('asset too large '+name)
        self.files[name]=[size,sha]

    def write(self,name,raw):
        path=self.dest/name
        if isinstance(raw,str):raw=raw.encode()
        sha=digest(raw)
        if not path.is_file() or path.stat().st_size!=len(raw) or digest(path.read_bytes())!=sha:
            self.account(raw)
            atomic(path,raw)
        self.track(name,len(raw),sha)
        if self.precompress and path.suffix in ('.html','.js','.css') and len(raw)>580:
            self.write(name+'.gz',gzip.compress(raw,compresslevel=7,mtime=0))
        return name

    def code(self,label,source):
        payload=source.encode()
        return self.write('v/'+label+'-'+digest(payload)+'.js',payload)

    def data(self,label,obj):
        return self.code(label,'window.cvReceive('+pack(label)+','+pack(obj)+')\n')

    def pack_group(self,name,raw,buffer,paths):
        self.write(name,raw)

    def map_image(self,name,src,size,code):
        return False

    def media(self,lib,args):
        papers=lib['papers']+lib.get('supplements',[])
        pinned=set(lib['picks'])
        todo=collections.defaultdict(list)
        keep=set()
        for d in papers:
            for f in d['figures']:
                todo['thumb'].append(f['thumb'])
                todo['full'].append(f['full'])
                if f['id'] in pinned:keep.update([f['thumb'],f['full']])
            for f in d['assets']:
                todo['thumb'].append(f['thumb'])
                for entry in f['frames']:todo[f['type']].append(entry[0])
        source=read(CACHE/'media.json') if not args.media else {}
        if args.media:args.media=args.media.resolve()
        paths={}
        lengths={}
        parents=set()
        destinations=set()
        for code in dict.fromkeys(c for group in todo.values() for c in group):
            if not re.fullmatch('[a-f0-9]{16}',code):raise ValueError('unsafe asset')
            name='m/'+code[:2]+'/'+code+'.webp'
            src=args.media/name if args.media else ROOT/source[code][1]
            if src.suffix!='.webp':raise ValueError('missing WebP '+code)
            lengths[code]=media_file(src,args.media or ROOT,parents).st_size
            paths[code]=src
        if args.compact:
            todo=media_order(papers,todo)
            keep=compact_plan(papers,todo,keep,lengths,args.max_files)
            if args.plan:return
        for kind,ids in todo.items():
            buffer=[]
            n=0
            def flush():
                nonlocal n
                if not buffer:return
                raw=b''.join(data for code,data in buffer)
                token=digest(raw)
                self.pack_group('p/'+token+'.bin',raw,buffer,paths)
                pos=0
                for code,data in buffer:
                    self.paths[code]=token+':'+str(pos)+':'+str(len(data))
                    pos+=len(data)
                buffer.clear()
                n=0
            for code in dict.fromkeys(ids):
                if code in self.used:continue
                self.used.add(code)
                name='m/'+code[:2]+'/'+code+'.webp'
                src=paths[code]
                size=lengths[code]
                if args.compact and code not in keep:
                    limit,count=pack_limits(kind)
                    if n+size>limit or len(buffer)>=count:flush()
                    data=src.read_bytes()
                    if digest(data)!=code:raise ValueError('media digest '+code)
                    buffer.append([code,data])
                    n+=size
                    continue
                if self.map_image(name,src,size,code):
                    self.paths[code]=code
                    continue
                if args.verify and digest(src.read_bytes())!=code:raise ValueError('digest '+code)
                dest=self.dest/name
                if dest.parent not in destinations:
                    if dest.parent.resolve()!=dest.parent.absolute():raise ValueError('unexpected output folder')
                    dest.parent.mkdir(exist_ok=True,parents=True)
                    destinations.add(dest.parent)
                existing=media_file(dest,self.dest,destinations,False)
                if args.hardlinks:
                    if not existing or not os.path.samefile(src,dest):
                        self.charge(1024)
                        if existing and (existing.st_size!=size or digest(dest.read_bytes())!=code):raise ValueError('stale asset '+code)
                        if not args.verify and digest(src.read_bytes())!=code:raise ValueError('media digest '+code)
                        if existing:
                            temp=dest.with_name(code+'.link')
                            if media_file(temp,self.dest,destinations,False):
                                if not os.path.samefile(src,temp):raise ValueError('conflicting staged link '+code)
                            else:os.link(src,temp)
                            temp.replace(dest)
                        else:os.link(src,dest)
                        if not os.path.samefile(src,dest):raise ValueError('hard link failed '+code)
                elif not existing:
                    self.charge(1024)
                    try:os.link(src,dest)
                    except OSError:
                        self.charge(size+4096)
                        shutil.copyfile(src,dest)
                elif existing.st_size!=size or args.verify and digest(dest.read_bytes())!=code:raise ValueError('stale asset '+code)
                self.track(name,size,code)
                self.paths[code]=code
            flush()

def endpoints(out,meta,views):
    result={}
    def first48(key,rows):
        siblings=collections.defaultdict(list)
        sorted_rows=[]
        if key in ('gallery','methods'):
            ids={r[0] for r in rows}
            for r in sorted(rows,key=lambda s:(-s[6],s[0])):
                if r[7] and r[7] in ids:siblings[r[7]].append(r)
                else:sorted_rows.append(r)
        else:
            sorted_rows=sorted(rows,key=lambda s:(-meta[s[1]][3],meta[s[1]][1].casefold(),s[0]))
        def fragment(items,link):
            more=[sub for row in items for sub in siblings[row[0]]]
            papers={r[1]:[item if j not in (5,6) else [] if j==5 else '' for j,item in enumerate(meta[r[1]])] for r in items+more}
            return dict(papers=papers,items=items,other=more,next=link)
        link=''
        for start in reversed(range(48,len(sorted_rows),144)):
            link=out.data('browse'+key+str(start),fragment(sorted_rows[start:start+144],link))
        return dict(fragment(sorted_rows[:48],link),visible=len(sorted_rows),total=len(rows),distinct=len({r[1] for r in rows}))
    for name,rs in views.items():result[name]=out.data('first'+name,first48(name,rs))
    summary={}
    for axis in ('category','task','layout','venue'):
        stats={}
        for row in views['gallery']:
            if axis=='layout' and row[3]!='方法主图':continue
            p=meta[row[1]]
            for k in p[4] if axis=='task' else [p[2] if axis=='venue' else row[4] if axis=='layout' else row[3]]:
                g=stats.setdefault(k,dict(ids=set(),years=collections.Counter(),n=0))
                if p[0] not in g['ids']:g['years'][p[3]]+=1
                g['ids'].add(p[0])
                g['n']+=1
        summary[axis]=dict(values=[[k,len(g['ids']),g['years'],g['n']] for k,g in sorted(stats.items())],total=sum(1 for r in views['gallery'] if axis!='layout' or r[3]=='方法主图'),distinct=len({r[1] for r in views['gallery'] if axis!='layout' or r[3]=='方法主图'}))
    result['frequency']=out.data('counts',summary)
    return result

def generate(out,lib):
    papers=sorted(lib['papers']+lib.get('supplements',[]),key=lambda p:p['id'])
    names={}
    rows=[]
    gallery=[]
    methods=[]
    posters=[]
    slides=[]
    meta=[]
    detail={}
    directory=[]
    toks=collections.defaultdict(list)
    freq=collections.Counter()
    summary=collections.Counter()
    facets=collections.defaultdict(set)
    pfx=out.paths
    for i,p in enumerate(papers):
        if not p['figures']and not(p.get('subset')=='media-only'and p['assets']):raise ValueError('empty entry')
        facets['venue'].add(p['venue'])
        facets['year'].add(p['year'])
        facets['task'].update(p['tasks'])
        info={k:p[k] for k in ('source','pdf','official_pdf','doi','virtual','license','public_year','public_month','announcement','accepted_by','subset','official_poster','official_slides','edition_source') if p.get(k)}
        info['authors']=p['authors']
        if re.fullmatch(r'\d{4}\.\d{4,5}',p.get('arxiv','')):info['arxiv']=p['arxiv']
        paper_title=display_title(p.get('display_title') or p['title'])
        info['record']=[i,paper_title,p['venue'],p['year'],p['tasks']]
        info['rows']=[]
        info['figs']={}
        info['media']={}
        pid=p['id']
        keywords=list(p.get('keywords',[]))
        if p.get('alias') and p['alias']!=paper_title:keywords.append(p['alias'])
        if paper_title!=p['title']:keywords.append(p['title'])
        if p.get('previous_title'):keywords.append(p['previous_title'])
        if p.get('arxiv'):keywords.append(p['arxiv'])
        if p.get('doi'):keywords.append(p['doi'])
        meta.append([pid,paper_title,p['venue'],p['year'],p['tasks'],keywords,p['authors'],None,len(p['figures']),[a['type'] for a in p['assets']]])
        numbers=collections.Counter(f['num'] for f in p['figures'])
        for f in p['figures']:
            fid=f['id']
            cat=f['category']
            facets['category'].add(cat)
            if cat=='方法主图':facets['layout'].add(f['kind'])
            pub={k:f[k] for k in ('cap','caption_source','page','caption_page','box','regions','outside','rotation','source_size','pixel_crop','w','h','cols','rows','bg','orientation','direction','palette','origin','credit','license','pdf','project','source_title') if k in f}
            pub['full']=pfx[f['full']]
            info['figs'][fid]=pub
            idx=len(gallery)
            shown=f['num']+(' · p.'+str(f['page']) if numbers[f['num']]>1 and f.get('page') else '')
            item=[fid,i,shown,cat,f['kind'],pfx[f['thumb']],f['quality'],f.get('parent',''),f.get('keywords',[]),idx]
            gallery.append(item)
            info['rows'].append(item[:8])
            names[fid]=item
            if cat=='方法主图':methods.append(item)
            for word in caption_terms(f.get('cap','')):toks[word].append(idx)
            summary['series']+=int(bool(item[7]))
        for x in p['assets']:
            typ=x['type']
            title='Poster' if typ=='poster' else 'PPT'
            item=[x['id'],i,len(x['frames']),title,title,pfx[x['thumb']],0,'',[],-1]
            val={k:x[k] for k in ('source','url','cover','alternate','guides','notes') if x.get(k)}
            val['frames']=[[pfx[h],w,height,colors] for h,w,height,colors in x['frames']]
            info['media'][typ]=val
            info['rows'].append(item[:8])
            (posters if typ=='poster' else slides).append(item)
            if typ=='slides':summary['pages']+=len(x['frames'])
        detail[pid]=info
        if len(detail)>=24 or i==len(papers)-1:
            name=out.data('detail'+str(i//24),detail)
            directory.append([pid,name])
            for j in range(i-len(detail)+1,i+1):meta[j][7]=name
            detail={}
    n=term_count(len(gallery))
    buckets=[{} for _ in range(n)]
    for word,indices in toks.items():
        buckets[bucket(word,n)][word]=indices
    text=[out.data('terms'+str(i),doc) for i,doc in enumerate(buckets)]
    chunks={}
    views=dict(gallery=gallery,methods=methods,posters=posters,slides=slides)
    first=endpoints(out,meta,views)
    for label,arr in views.items():
        chunks[label]=[out.data(label+str(i//3200),arr[i:i+3200]) for i in range(0,len(arr),3200)]
    db=out.data('index',dict(papers=meta,views=chunks,terms=text))
    summary.update(papers=len(lib['papers']),figures=len(gallery),methods=len(methods),posters=len(posters),slides=len(slides))
    picks=[]
    for fid in lib['picks']:
        r=names[fid]
        p=list(meta[r[1]])
        p[5]=[]
        p[6]=''
        picks.append([r,p])
    summary.update(picks=len(picks))
    bundles={}
    if (CAT/'leads.json.gz').exists():
        lead=json.loads(gzip.decompress((CAT/'leads.json.gz').read_bytes()))
        originals={f['thumb']:f['full'] for p in papers for f in p['figures'] if f['thumb'] in lead}
        for start in range(0,min(len(picks),12),3):
            codes=[r[5] for r,_ in picks[start:start+3]]
            assets={code:lead[code][1] for code in codes if code in lead and lead[code][0]==originals.get(code)}
            if assets:
                name=out.data('lead'+str(start//3),assets)
                for code in assets:bundles[code]=name
    sections=filter_sections(out,papers,meta,views,text,toks)
    return dict(counts=summary,home=picks,leads=bundles,index=db,shards=chunks,first=first,directory=out.data('directory',directory),facets={k:sorted(v,reverse=k=='year') for k,v in facets.items()},**sections)

def build(args):
    dest=ROOT/args.out
    if not dest.resolve().is_relative_to(ROOT) or dest.resolve()==ROOT:raise ValueError('destination must be a project subdirectory')
    if not re.fullmatch('[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*',args.out):raise ValueError(args.out)
    if args.compact and args.precompress:raise ValueError('Use --compact for Pages or --precompress for a local server')
    if args.plan and not args.compact:raise ValueError('Use --plan with --compact')
    if args.compact and not 1<=args.max_files<=20000:raise ValueError('file cap')
    if args.compact and not args.plan and dest.exists() and any(dest.iterdir()):raise ValueError('Choose an empty compact build directory')
    if min(args.write_limit_mib,args.reserve_gib)<0:raise ValueError('storage limits')
    out=Output(dest,args.precompress,args.write_limit_mib,args.reserve_gib)
    if not args.plan:out.charge(1024*1024,True)
    manifest=assemble(out,args)
    if args.plan:return
    atomic(CACHE/(args.out.replace('/','-')+'.manifest.json'),pack(manifest).encode())
    print('estimated writes',round(out.charged/2**20,2),'MiB',flush=True)
    print(manifest['version'],len(out.files),'files',round(manifest['bytes']/1e6,2),'MB',pack(manifest['counts']))

def assemble(out,args):
    lib=read_library()
    out.media(lib,args)
    if args.plan:return
    cfg=generate(out,lib)
    source=(SITE/'app.js').read_text('utf8')
    ui=out.code('ui',source)
    logo=(SITE/'logo.svg').read_text('utf8').strip()
    style=(SITE/'style.css').read_text('utf8')
    doc=(SITE/'index.html').read_text('utf8').replace('@@UI@@',ui).replace('@@LOGO@@',logo).replace('@@STYLE@@',style)
    leads=list(dict.fromkeys(cfg['leads'].values()))
    if any(not re.fullmatch('v/lead[0-3]-[0-9a-f]{16}.js',p)for p in leads):raise ValueError('lead path')
    preload="if(!location.hash||location.hash==='#picks'){const max=innerWidth<=610?1:innerWidth<=960?2:innerWidth>=1700?4:3;for(const href of "+pack(leads)+".slice(0,max)){const l=document.createElement('link');l.rel='preload';l.as='script';l.href=href;l.fetchPriority='high';document.head.append(l)}}"
    signature=base64.b64encode(hashlib.sha256(preload.encode()).digest()).decode()
    doc=doc.replace('@@PRELOAD@@',preload)
    doc=doc.replace('@@ICON@@','data:image/svg+xml;base64,'+base64.b64encode(logo.encode()).decode())
    doc=doc.replace('@@CONFIG@@',pack(cfg).replace('<',r'\u003c').replace('&',r'\u0026'))
    doc=doc.replace('@@COUNT@@',format(cfg['counts']['figures'],','))
    if '@@' in doc or 'file:///' in doc or 'C:/Users/' in doc:raise ValueError('unexpected path')
    policy=f"default-src 'self'; script-src 'self' 'sha256-{signature}'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    headers=f"""/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  X-Frame-Options: DENY
  Permissions-Policy: camera=(), microphone=(), geolocation=()
  Content-Security-Policy: {policy}
/
  Cache-Control: no-cache, must-revalidate
/index.html
  Cache-Control: no-cache, must-revalidate
/v/*
  Cache-Control: public, max-age=31536000, immutable
/m/*
  Cache-Control: public, max-age=31536000, immutable
/p/*
  Cache-Control: public, max-age=31536000, immutable
"""
    out.write('_headers',headers)
    out.write('LICENSE.txt',(ROOT/'LICENSE').read_text('utf8'))
    out.write('404.html','<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CVImage</title><a href="/">返回 CVImage 图库</a></html>')
    if args.compact and len(out.files)>=args.max_files:raise ValueError('Pages file quota')
    out.charge(len(out.files)*96+4096,True)
    out.write('index.html',doc)
    version=digest(doc.encode())
    manifest=dict(version=version,counts=cfg['counts'],files=out.files,bytes=sum(f[0] for f in out.files.values()),catalog_sha256=hashlib.sha256((CAT/'library.json.gz').read_bytes()).hexdigest())
    return manifest

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',default='dist')
    parser.add_argument('--media',type=Path)
    parser.add_argument('--verify',action='store_true')
    parser.add_argument('--hardlinks',action='store_true')
    parser.add_argument('--compact',action='store_true')
    parser.add_argument('--max-files',type=int,default=PAGE_BUDGET)
    parser.add_argument('--write-limit-mib',type=int,default=0)
    parser.add_argument('--reserve-gib',type=float,default=0)
    parser.add_argument('--plan',action='store_true')
    parser.add_argument('--precompress',action='store_true')
    build(parser.parse_args())
