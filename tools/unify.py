from collections import defaultdict,Counter
from difflib import SequenceMatcher
import argparse,csv,gzip,io,math,random,sys
from urllib.parse import urlsplit
from shared import *

BULK=ROOT/'bulk'
VENUES=ROOT/'sources'
ORDER=['CVPR','ICCV','NeurIPS','ICML','ICLR','AAAI','IJCAI','ACM MM','TPAMI','IJCV']
def key_for(d):
    return (d['venue'],int(d['year']),norm(d['title']))

def good_ax(ax):
    return bool(re.fullmatch(r'(?:1\d|2[0-6])(?:0[1-9]|1[0-2])\.\d{4,5}',ax or ''))

def cvf_records():
    hints={key_for(d):d for d in rows(BULK/'cvf_hints.jsonl')}
    docs=list(rows(DATA/'cvf.jsonl'))
    fresh={key_for(d):d for d in docs}
    missing=set(fresh)-set(hints)
    choices=defaultdict(list)
    for k in missing:choices[k[:2]].append(k)
    aliases=[]
    for k,h in hints.items():
        d=fresh.get(k)
        if d is None:
            similar=[(SequenceMatcher(None,k[2],m[2],autojunk=False).ratio(),m) for m in choices[k[:2]] if authors_match(fresh[m]['authors'],h['authors'])]
            ratio,m=max(similar,default=(0,None))
            if ratio>=.88:
                d=fresh[m]
                aliases.append(dict(reason='CVF variant',similarity=round(ratio,4),canonical=d['title'],other=h['title'],source=h['source']))
            else:
                aliases.append(dict(reason='CVF pending',canonical='',other=h['title'],source=h['source']))
                continue
        if not authors_match(d['authors'],h['authors']) and norm(d['authors'])!=norm(h['authors']):continue
        if h['source'].startswith('https://openaccess.thecvf.com/content/') and '/html/' in h['source']:
            d.update(source=h['source'],official=h['pdf'])
        if not (d['id']=='c8b1b106d155f' and 'spatialscore' in norm(h.get('abstract',''))):
            d['abstract']=h.get('abstract','')[:1200]
        if h.get('ax_match')=='matched' and good_ax(h.get('arxiv')) and not d.get('arxiv'):
            d.update(arxiv=h['arxiv'],pdf='https://arxiv.org/pdf/'+h['arxiv'])
    dump(DATA/'cvf-variants.jsonl',aliases)
    print('CVF',len(docs),Counter(a['reason'] for a in aliases))
    return docs

def read_art():
    r37=BULK/'r37_matches.jsonl.gz'
    if r37.is_file():
        with gzip.open(r37,'rt',encoding='utf8') as stream:
            for line in stream:yield 'r37',json.loads(line)
    for f in rows(BULK/'fig1_matches.jsonl'):yield 'fig1',f

def load_ax(need):
    data={}
    table=BULK/'arxiv_13_22.tsv.gz'
    if table.exists():
        with gzip.open(table,'rt',encoding='utf-8') as f:
            for line in f:
                ax,n,url=line.rstrip().split('\t')
                if ax in need and n.isdigit():data[ax]=(int(n),'https://'+url)
    return data

def transfer(d,ax_db):
    urls=[]
    ax=d.get('arxiv','')
    publisher=d.get('pdf','')
    official=d.get('official','')
    pool=list(dict.fromkeys([publisher,official]+list(d.get('alternates') or [])))
    easy=('ijcai.org','www.ijcai.org','aclanthology.org','www.jmlr.org','jmlr.org','ojs.aaai.org')
    if urlsplit(publisher).netloc in easy:urls.append(publisher)
    if good_ax(ax):
        if ax in ax_db:
            n,lic=ax_db[ax]
            d['arxiv_license']=lic
            urls.append(f'https://storage.googleapis.com/arxiv-dataset/arxiv/arxiv/pdf/{ax[:4]}/{ax}v{n}.pdf')
        else:urls.append('https://arxiv.org/pdf/'+ax)
    for url in pool:
        if url and url.startswith('https://') and url not in urls and urlsplit(url).netloc not in ('openaccess.thecvf.com','openreview.net'):urls.append(url)
    if good_ax(ax) and 'https://arxiv.org/pdf/'+ax not in urls:urls.append('https://arxiv.org/pdf/'+ax)
    d['links']=[url for url in pool if url and url.startswith('https://')]
    d['pdf']=urls[0] if urls else ''
    d['alternates']=urls[1:]
    d['version']='arXiv' if 'arxiv' in d['pdf'] else 'proceedings'

def canonical():
    pilot={key_for(d):d for d in rows(DATA/'pilot.jsonl')}
    inp=cvf_records()+list(rows(VENUES/'candidates.jsonl'))
    names={key_for(d):d for d in inp}
    for d in rows(DATA/'restore.jsonl'):
        if key_for(d) not in names:
            inp.append(d)
            names[key_for(d)]=d
    for t,d in pilot.items():
        if t not in names:inp.append(d)
    inp.sort(key=lambda d:(key_for(d) not in pilot,ORDER.index(d['venue']) if d['venue'] in ORDER else 50,int(d['year'])))
    docs={}
    indirect={}
    tags={}
    dup=[]
    near=[]
    authors=defaultdict(list)
    for s in inp:
        if s['year']==2027 and not (s.get('public_year') in (2024,2025,2026) and s.get('accepted_by') and s.get('announcement')):continue
        d=standard(s)
        title=norm(d['title'])
        if not title or len(title)<4:continue
        codes=[('title',title)]
        if d.get('doi'):codes.append(('doi',d['doi'].lower()))
        if good_ax(d.get('arxiv')):codes.append(('arxiv',d['arxiv']))
        dupe=next(((tag,tags[tag]) for tag in codes if tag in tags),None)
        if dupe:
            tag,k=dupe
            other=docs[k]
            if tag[0]=='arxiv' and not authors_match(other['authors'],d['authors']) and norm(other['title'])!=title:
                dup.append(dict(reason='arXiv ambiguous',reference=tag[1],canonical=other['id'],title=d['title'],source=d['source']))
                d.pop('arxiv',None)
                d['alternates']=[u for u in d.get('alternates',[]) if tag[1] not in u]
                if tag[1] in d.get('pdf',''):d['pdf']=''
                codes.remove(tag)
            else:
                indirect[key_for(d)]=k
                dup.append(dict(reason=tag[0],reference=tag[1],canonical=other['id'],title=d['title'],source=d['source'],venue=d['venue'],year=d['year']))
                continue
        leader=norm(d['authors'].split(',')[0])
        previous=None
        if leader and len(leader)>=5:
            for k in authors[leader]:
                base=docs[k]
                t=norm(base['title'])
                if min(len(title),len(t))<.75*max(len(title),len(t)):continue
                if d['venue']==base['venue'] and d['year']==base['year']:continue
                sim=SequenceMatcher(None,t,title,autojunk=False).ratio()
                if sim<.82:continue
                count=len(set(norm(a) for a in base['authors'].split(','))&set(norm(a) for a in d['authors'].split(',')))
                review=dict(similarity=round(sim,4),authors=count,canonical=base['id'],first=base['title'],second=d['title'],source_a=base['source'],source_b=d['source'])
                if sim>=.93 and count>=2 and not re.search(r'\b(?:part|version|vol|volume|ii|[012345](?:\.\d)?)\b|\+\+',d['title']+' '+base['title'],re.I):
                    previous=k
                    dup.append(dict(review,reason='near title and authors'))
                    break
                near.append(review)
        if previous:
            indirect[key_for(d)]=previous
            continue
        k=d['id']
        docs[k]=d
        indirect[key_for(d)]=k
        authors[leader].append(k)
        for tag in codes:tags[tag]=k
    dump(DATA/'merged.jsonl',dup)
    dump(DATA/'near.jsonl',near)
    print('dedup',len(docs),Counter(r['reason'] for r in dup),'review',len(near))
    return docs,indirect

def balanced(docs):
    pools=defaultdict(list)
    for d in docs:pools[d['venue'],d['year']].append(d)
    priority=Counter()
    items=[]
    for key,group in sorted(pools.items()):
        weight=(1.65 if key[0] in ORDER else .42)
        need=Counter()
        buckets=defaultdict(list)
        def importance(d):
            title=d['title']
            named=bool(re.match(r'^(?:DINOv[23]|DINO |SAM [23]|Depth Anything|CLIP|Grounding|YOLO|VGGT|Swin|Qwen|InternVL|LLaVA|DUSt3R|MASt3R|UniDepth|Florence|MoE|FastSAM|ImageBind|Diffusion Transformer|Stable Diffusion|V-JEPA|Hunyuan|CogVideo|Segment Anything)',title,re.I))
            cues=4*named+1*bool(d.get('has_slides'))+.2*bool(d.get('has_poster'))+.5*bool(':' in title and len(title.split(':')[0])<19)+.8*(d.get('confidence',5)>=5)
            return (-cues,d['id'])
        for d in sorted(group,key=importance):buckets[d['tasks'][0]].append(d)
        seq=sorted([(i,importance(d),d) for key2,group2 in buckets.items() for i,d in enumerate(group2)])
        for rank,(_,score,d) in enumerate(seq):
            items.append(((rank/weight)**.8,score,d))
    items.sort(key=lambda r:(r[0],r[1]))
    return [d for _,_,d in items]

def union():
    import early
    inputs=[DATA/'pilot.jsonl',DATA/'cvf.jsonl',DATA/'restore.jsonl',VENUES/'candidates.jsonl',BULK/'cvf_hints.jsonl',BULK/'r37_matches.jsonl.gz',BULK/'fig1_matches.jsonl',BULK/'arxiv_13_22.tsv.gz',ROOT/'materials/events.jsonl']
    if (DATA/'topic-hints.tsv').exists():
        from augment import BASE,input_file
        inputs.extend([VENUES/'early_review.tsv',input_file('recover'),input_file('early')])
        inputs.extend(BASE/(n+'.tsv')for n in ('early','recover','tasks','aliases','material_links'))
    missing=[p.relative_to(ROOT).as_posix()for p in inputs if not p.is_file()or not p.stat().st_size]
    if missing:raise SystemExit('Missing collection inputs. Use build.py with offline media for a static rebuild. Missing files: '+', '.join(missing))
    review=early.evidence()
    docs,keys=canonical()
    events={key_for(e):e for e in rows(ROOT/'materials/events.jsonl')}
    presentations=0
    expected=[]
    for kind,r in read_art():
        k=keys.get(key_for(r))
        if not k:continue
        d=docs[k]
        if d['venue']!=r['venue'] or d['year']!=int(r['year']):continue
        if not authors_match(d['authors'],r['authors']) and norm(d['authors'])!=norm(r['authors']):continue
        if not d.get('art') or kind not in d['art']:d.setdefault('art',[]).append(kind)
        expected.append([k,kind,r.get('sha256',r.get('file_name'))])
    dump(DATA/'art-plan.jsonl',expected)
    print('art',Counter(r[1] for r in expected),len({r[0] for r in expected}))
    ax=load_ax({d['arxiv'] for d in docs.values() if d.get('arxiv')})
    for d in docs.values():
        transfer(d,ax)
        early.sync(d,review)
        evt=events.get(key_for(d))
        if evt and authors_match(d['authors'],', '.join(evt['authors'])):
            d['virtual']=evt['source']
            if evt.get('poster'):d['has_poster']=evt['poster']
            if evt.get('slides'):d['has_slides']=evt['slides']
            presentations+=1
        if len(d.get('abstract',''))>1000:d['abstract']=d['abstract'][:1000]
    print('matched official events',presentations)
    dump(DATA/'candidates.jsonl',docs.values())
    pilot={d['id'] for d in rows(DATA/'pilot.jsonl')}
    from fetch import allow,blocked
    q=[d for d in docs.values() if d['id'] not in pilot and not d.get('art') and d.get('pdf') and any(allow(u) and urlsplit(u).netloc not in blocked for u in [d['pdf']]+d['alternates'])]
    ordered=balanced(q)
    dump(DATA/'pdf-plan.jsonl',ordered)
    print('pdf',len(ordered),Counter(urlsplit(d['pdf']).netloc for d in ordered))
    print('first 150',Counter((d['venue'],d['year']) for d in ordered[:150]))
    print('pilot absent',pilot-set(docs))
    if (DATA/'topic-hints.tsv').exists():
        from augment import prepare
        prepare(True)

if __name__=='__main__':union()
