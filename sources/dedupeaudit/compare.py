from pathlib import Path
import csv,gzip,json,math,re,unicodedata,html,os
from urllib.parse import unquote,urlsplit
from collections import Counter,defaultdict
from itertools import combinations
from rapidfuzz import fuzz,process
for var in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[var]='1'
B=Path(__file__).resolve().parent
S=B.parent
D=S.parent/'data'
C=S.parent/'catalog/library.json.gz'
def rows(path):
    with path.open(encoding='utf-8-sig')as f:
        for line in f:
            if line.strip():yield json.loads(line)
def tab(path):
    with path.open(encoding='utf-8-sig')as f:return list(csv.reader(f,delimiter='\t'))
def save(fn,headers,rows):
    with (B/fn).open('w',encoding='utf8',newline='')as f:
        w=csv.DictWriter(f,fieldnames=headers.split(),delimiter='\t',lineterminator='\n',extrasaction='ignore')
        w.writeheader();w.writerows(rows)
def load():
    with gzip.open(C,'rt',encoding='utf8')as f:ps=json.load(f)['papers']
    docs={p['id']:p for p in ps}
    ex={r['id']:r for r in rows(D/'candidates.jsonl')if r['id']in docs}
    for row in tab(D/'aliases.tsv'):
        if row[0]in ex:ex[row[0]]['alias']=row[2]
    return docs,ex
def raw(s):
    s=html.unescape(s or '')
    s=re.sub(r'\\(?:mathrm|mathbb|mathcal|operatorname|textbf|mathbf|text|mathit|textrm|rm|bf|emph|mbox|boldsymbol|scriptscriptstyle)\s*|<\/?(?:sup|sub|i|b)>','',s)
    s=s.replace('Ω','omega').replace('ω','omega').replace('π','pi').replace('α','alpha').replace('β','beta').replace('∞','infty')
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c))
def tokens(s):
    return re.findall(r'[a-z0-9]+',raw(s))
def norm(s):
    return ''.join(tokens(s))
def name(a):
    return norm(re.sub(r'\s+\d{4}$','',a.strip()))
def names(a):
    return list(dict.fromkeys(name(x)for x in re.split('[,;]',a) if len(name(x))>=4))
def altname(a):
    return ''.join(sorted(tokens(a)))
def multiple(s):
    names=set()
    for m in re.finditer(r'(?:^|[\s\(\[\.,])([A-Za-z][a-zA-Z0-9_+-]{2,19})(?:[),\];.:\s]|$)',s):
        t=m[1]
        if sum(c.isupper()for c in t)>=2 and len(t)>3:names.add(norm(t))
    return names
def method(t):
    m=re.match(r"^(.{2,31}?)\s*(?::|：| — | - | – |\s+is\s+)",t)
    if not m:return ''
    part=m[1]
    key=norm(part)
    if len(key)<3 or len(key)>22 or len(tokens(part))>5:return ''
    return key
def stem(m):
    return re.sub(r'(?:(?:v|ver|version)?[0-9]+|plus|plusplus|ii|iii|pro|xl|lite)$','',m)or m
def cap(s):
    return ' '.join(tokens(re.sub(r'^(?:figure|fig\.?)\s*[\w.-]{1,7}\s*[:.\-]?\s*','',s,flags=re.I)))
def normalize_url(s):
    a=urlsplit(unquote(s))
    host=a.netloc.casefold().removeprefix('www.')if hasattr(str,'removeprefix')else re.sub(r'^www\.','',a.netloc.casefold())
    return host+a.path.rstrip('/')+('?'+a.query if a.query else'')
def value(l):
    return [s for s in l if isinstance(s,str)and s.strip()]
def identifiers(p,x):
    doi=set();arx=set();forum=set()
    urls=value([p.get(k,'')for k in ['source','pdf','official_pdf']]+[x.get(k,'')for k in ['source','pdf','official','forum','publisher_pdf']]+list(x.get('links',[]))+list(x.get('alternates',[]))+[g.get('pdf','')for g in p['figures']])
    for d in [p,x]:
        for s in value([d.get('doi','')]):doi.add(re.sub(r'^https?://(?:dx\.)?doi.org/','',s.casefold()))
        for s in value([d.get('arxiv',''),d.get('reviewed_version','')]):
            arx.update(re.findall(r'\b(\d{4}\.\d{4,5})(?:v\d+)?\b',s))
    for text in set(urls):
        s=unquote(text)
        if 'arxiv' in s.casefold():arx.update(re.findall(r'/(\d{4}\.\d{4,5})(?:v\d+)?\b',s))
        if 'openreview.net/' in s:forum.update(re.findall(r'[?&]id=([a-zA-Z0-9_-]+)',s))
        for t in re.findall(r'(10\.\d{4,9}/[-._;()/:a-zA-Z0-9]+)',s):doi.add(re.sub(r'\.pdf$','',t.lower()))
    return doi,arx,forum
stop=set('and a the to of in on or for with via from using an at by toward towards based into for learning model models training visual multimodal image video vision language generation reconstruction network representation robust adaptive large efficient diffusion generative free multi task are all understanding inference generalizable how more unified self supervised enhancing improving exploring class practical data scale world end real time network detection object improved effective human open general 3d from as is that can transformer'.split())
def shingles(s,n):
    z=tokens(s)
    if len(z)<n:return set()
    return {' '.join(z[i:i+n])for i in range(len(z)-n+1)}
def compute():
    import numpy as np
    docs,ex=load();ids=list(docs)
    if len(ids)!=len(ex):raise ValueError('missing titles')
    ct=Counter(papers=len(ids))
    idx=defaultdict(lambda:defaultdict(set))
    candidate=defaultdict(set)
    def add(kind,k,i):
        if k:idx[kind][k].add(i)
    def mark(reason,i,j):
        if i!=j:candidate[tuple(sorted([i,j]))].add(reason)
    rs=[]
    for i,k in enumerate(ids):
        d=docs[k];x=ex[k]
        for kind,vals in zip(['doi','arxiv','forum'],identifiers(d,x)):
            for ident in vals:add(kind,ident,i)
        for fld in ('digest','pdf','source','virtual','official_pdf','official_poster','official_slides','dblp'):
            val=d.get(fld,'')
            if val:add(fld,normalize_url(val)if val.startswith('http')else val,i)
        for a in d['assets']:
            ct['assets']+=1
            for z in a['frames']:add('asset_frame',z[0],i)
            add('asset_url',normalize_url(a['url']),i)
        captions=[]
        for g in d['figures']:
            ct['figures']+=1
            for key in ('full','thumb','source_hash'):add(key,g.get(key),i)
            if g.get('source_id'):add('source_id',(g.get('credit',''),g['source_id']),i)
            c=cap(g.get('cap',''))
            if len(c)>=70:add('caption',c,i)
            if len(c)>=26:captions.append(c)
        abstract=' '.join(tokens(x.get('abstract','')))
        if len(abstract)>=135:add('abstract',abstract,i)
        title=d['title'];others=value([d.get('previous_title',''),x.get('version_title',''),x.get('previous_title',''),x.get('alias',''),x.get('title','')])
        for s in set([title]+others):add('title',norm(s),i)
        ts=set(tokens(title))-stop
        for term in ts:add('term',term,i)
        au=names(d['authors'])
        if not au:raise ValueError(k)
        for term in au:add('auth',term,i)
        for a in d['authors'].split(','):
            if len(altname(a))>=5:add('joint',altname(a),i)
        add('first',au[0],i);add('group',' '.join(sorted(au)),i)
        methods={m for t in set([title]+others)for m in [method(t)]if m}
        for m in methods:
            add('method',m,i)
            if len(stem(m))>=4:add('stem',stem(m),i)
        terms=multiple(title+' '+x.get('abstract','')+' '+' '.join(g.get('cap','')[:260]for g in d['figures'][:3]))
        for t in terms:add('inner',t,i)
        bare=re.sub(r'^.{1,30}?[:：]\s*','',title)
        rs.append(dict(title=norm(title),bare=norm(bare),ts=ts,au=au,me=methods,inner=terms,caps=captions,abstract=abstract))
    strong='doi arxiv forum digest pdf source virtual official_pdf official_poster official_slides dblp asset_frame asset_url full thumb source_hash source_id title abstract caption'.split()
    stats=[]
    for kind in strong+['group','method','stem']:
        by=idx[kind];dups={k:v for k,v in by.items()if len(v)>1}
        stats.append(dict(key=kind,papers=len(set().union(*by.values())),distinct=len(by),shared_groups=len(dups),pairs=sum(len(v)*(len(v)-1)//2 for v in dups.values())))
        for k,group in dups.items():
            for i,j in combinations(group,2):mark(kind,i,j)
    save('checks.tsv','key papers distinct shared_groups pairs',stats)
    for kind in ['auth','joint']:
        overlaps=Counter(pair for g in idx[kind].values()if 1<len(g)<=150 for pair in combinations(sorted(g),2))
        ct[kind+'_pairs']=len(overlaps)
        for (i,j),n in overlaps.items():
            if n>=2 or rs[i]['au'][0]==rs[j]['au'][0]:mark(kind,i,j)
            elif fuzz.ratio(rs[i]['title'],rs[j]['title'])>=51 or len(rs[i]['ts']&rs[j]['ts'])>=2:mark(kind,i,j)
    for kind in ['title','bare']:
        seq=[r[kind]for r in rs]
        for start in range(0,len(seq),104):
            scores=process.cdist(seq[start:start+104],seq[start+1:],scorer=fuzz.ratio,score_cutoff=73.0,workers=1,dtype=np.uint8)
            for di,dj in zip(*np.nonzero(scores)):
                i=start+int(di);j=start+int(dj)+1
                if i<j and min(len(seq[i]),len(seq[j]))>=18:mark(kind+'_close',i,j)
    ct['pairs_compared_per_title_form']=len(rs)*(len(rs)-1)//2
    for t,g in idx['inner'].items():
        if 2<=len(g)<=8 and (len(t)>=7 or t in idx['method']):
            for i,j in combinations(sorted(g),2):
                if t in rs[i]['me']or t in rs[j]['me']or len(set(rs[i]['au'])&set(rs[j]['au'])):mark('rare',i,j)
    for kind,window in [('caps',9),('abstract',12)]:
        postings=defaultdict(list)
        for i,r in enumerate(rs):
            text=r[kind]if kind=='abstract'else ' '.join(r[kind])
            for part in shingles(text,window):
                postings[hash(part)].append(i)
        overlap=Counter(pair for g in postings.values()if 2<=len(g)<=10 for pair in combinations(g,2))
        for (i,j),n in overlap.items():
            if n>=2:mark(kind+'_phrase',i,j)
        ct[kind+'_pairs']=len(overlap)
        del postings
    for r in rows(D/'near.jsonl'):
        p=idx['title'].get(norm(r['first']),[]);q=idx['title'].get(norm(r['second']),[])
        for i in p:
            for j in q:mark('prior',i,j)
    for r in rows(S/'version_pairs.jsonl'):
        p=idx['title'].get(norm(r['first']),[]);q=idx['title'].get(norm(r['other']),[])
        for i in p:
            for j in q:mark('prior',i,j)
    ct['shortlist']=len(candidate)
    results=[]
    for (i,j),reasons in sorted(candidate.items()):
        a,b=rs[i],rs[j]
        shared=len(set(a['au'])&set(b['au']))
        frac=shared/max(len(a['au']),len(b['au']))
        first=int(a['au'][0]==b['au'][0])
        jacc=len(a['ts']&b['ts'])/max(1,len(a['ts']|b['ts']))
        title=max(fuzz.ratio(a['title'],b['title']),fuzz.ratio(a['bare'],b['bare']))
        same=a['me']&b['me']
        rare={t for t in a['inner']&b['inner']if len(idx['inner'][t])<=8}
        capscore=max([0]+[fuzz.ratio(s[:550],t[:550]) for s in a['caps']for t in b['caps'] if len(s)>=40 and len(t)>=40])
        ab=fuzz.ratio(a['abstract'][:1000],b['abstract'][:1000])if min(len(a['abstract']),len(b['abstract']))>=130 else 0
        forced=bool(set(strong+['prior','caps_phrase','abstract_phrase','method','stem','group','title_close','bare_close'])&reasons)
        keep=forced or frac>=.5 and max(first,shared>=3)or shared>=2 and (first or title>=55 or jacc>=.19 or ab>=53 or rare or capscore>=65) or (rare and (a['me']&rare or b['me']&rare)) or (shared and (title>=66 or jacc>=.35 or capscore>=70 or ab>=57))
        if not keep:continue
        score=int(title*.42+jacc*26+min(5,shared)*3+frac*24+first*6+ab*.18+capscore*.13+bool(same)*18+min(3,len(rare))*8+bool(set(strong)&reasons)*100)
        results.append(dict(i=ids[i],j=ids[j],score=score,title=round(title,1),tokens=round(jacc,2),authors=shared,overlap=round(frac,2),first=first,abstract=round(ab,1),caption=round(capscore,1),methods=','.join(sorted(same|rare)[:5]),signals=','.join(sorted(reasons))))
    results.sort(key=lambda r:-r['score'])
    ct['retained']=len(results)
    with gzip.open(B/'short.gz','wt',encoding='utf8')as f:json.dump(results,f,ensure_ascii=False,separators=(',',':'))
    (B/'counts.json').write_text(json.dumps(dict(ct),ensure_ascii=False,indent=2),'utf8')
    print(ct)
    print('saved',sum(p.stat().st_size for p in B.iterdir()))
def short():
    with gzip.open(B/'short.gz','rt',encoding='utf8')as f:return json.load(f)
if __name__=='__main__':compute()
