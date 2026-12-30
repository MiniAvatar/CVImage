import argparse, collections, random
from shared import *

def cvf(base,events):
    docs={}
    counts=collections.Counter()
    for venue in ('CVPR','ICCV'):
        for r in rows(base/'dblp'/('conf_'+venue.lower()+'.jsonl')):
            if r['book']!=venue or int(r['year']) not in (2024,2025,2026,2027):
                continue
            if re.search(r'^(?:withdrawn|retracted|front matter|author index|organizing committee|message from|program committee|preface|chair.s message)',r['title'],re.I):
                continue
            counts[(venue,r['year'])]+=1
            k=norm(r['title'])
            e=events.get((venue,r['year'],k),{})
            href=next((u for u in r['ee'] if u.startswith('https://openaccess.thecvf.com/')),None)
            doi=next((u[16:] for u in r['ee'] if u.startswith('https://doi.org/')),'')
            if not r['authors'] or not k:continue
            d=dict(title=r['title'],venue=venue,year=r['year'],authors=r['authors'],source=href or e.get('source') or ('https://doi.org/'+doi if doi else 'https://dblp.org/rec/'+r['key']),doi=doi,virtual=e.get('source',''),dblp='https://dblp.org/rec/'+r['key'],pdf='',alternates=[],official=(href or '').replace('/html/','/papers/').replace('.html','.pdf'))
            docs[k]=standard(d)
    for ax,title,a in rows(base/'dblp/axwriters.jsonl'):
        d=docs.get(norm(title))
        if not d or not authors_match(d['authors'],a) or not re.fullmatch(r'\d{4}\.\d{4,5}',ax):continue
        if int(ax[:2])>26 or int(ax[:2])<int(d['year'])-2004:continue
        if d['pdf']:continue
        d.update(pdf='https://arxiv.org/pdf/'+ax,version='arXiv',arxiv=ax)
    print('DBLP main',counts,'unique',len(docs),'open',collections.Counter((d['venue'],d['year']) for d in docs.values() if d['pdf']))
    dump(DATA/'cvf.jsonl',docs.values())
    return list(docs.values())

def choose(base,cv,events):
    groups=collections.defaultdict(list)
    for d in cv:
        if d['pdf']:groups[d['venue'],d['year']].append(d)
    for r in rows(base/'ml/catalog.jsonl'):
        if r['venue'] not in ('ICLR','NeurIPS','ICML') or not r['pdf'] or r['year'] not in (2024,2025,2026):continue
        if not re.search(r'(?:image|object|vision|video|visual|segment|3D |neural radiance|gaussian splat|multi-view|point cloud|VQA|CLIP\b)',r['title'],re.I):continue
        if re.search(r'withdrawn|language only|time series|molecular|objectiv|biolog|point clouds? for protein|graph classification|electroencephal|protein|reinforcement learning|math proof|theory of|backdoor|provable',r['title'],re.I):continue
        if re.search(r'ASR\b|boundary segmentation for speech|DNA segmentation',r['title'],re.I):continue
        if not r['pdf'].startswith('https://') or not r['url'].startswith('https://'): continue
        d=standard(dict(title=r['title'],venue=r['venue'],year=r['year'],authors=r['authors'],source=r['url'],pdf=r['pdf'],doi=r.get('doi',''),virtual=r.get('virtual',''),abstract=r['abstract'][:900],alternates=[],version='proceedings'))
        groups[r['venue'],r['year']].append(d)
    rng=random.Random(20261229)
    slots=collections.Counter()
    used=set()
    out=[]
    def score(d,prefer):
        e=events.get((d['venue'],d['year'],norm(d['title'])),{})
        a=d['title'].split(':')[0]
        model=':' in d['title'] and 2<len(a)<=18
        named=bool(re.match(r'^(Depth Anything|Florence|SAM 2|YOLO|DINO|Diffusion Model[s]? for|Grounding DINO|Swin|LLaVA|GaussianEditor|MobileCLIP|UniDepth|DUSt3R|VGGT|MASt3R|Paint by|Marigold|OpenScene|DreamGaussian|Semantic-SAM|FastSAM|Stable Video|CogVideo|MambaVision|VAR:|Hunyuan|InstantMesh|V-JEPA|SigLIP)',d['title'],re.I))
        return (2.2*bool(e.get('slides')) if prefer else 0)+.7*bool(e.get('poster'))+model+3.0*named-1.4*slots[d['tasks'][0]]+.1*rng.random()
    for i in range(18):
        for k,g in sorted(groups.items()):
            if i >= (18 if k[0] in ('CVPR','ICCV') else 7):continue
            cand=[r for r in g if r['id'] not in used and r['tasks'][0] in [x[0] for x in RULES[:11]]]
            if not cand:continue
            d=max(cand,key=lambda x:score(x,i%3==0))
            used.add(d['id'])
            slots[d['tasks'][0]]+=1
            out.append(d)
    out.extend(d for d in cv if d['title'].startswith('VGGT:') and d['id'] not in used)
    dump(DATA/'pilot.jsonl',out)
    print('pilot',len(out),collections.Counter((d['venue'],d['year']) for d in out),slots)
    print('posters + slides',sum(bool(events.get((d['venue'],d['year'],norm(d['title'])),{}).get('slides')) for d in out))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('metadata',type=Path)
    p.add_argument('--pilot',action='store_true')
    a=p.parse_args()
    events={(r['venue'],r['year'],norm(r['title'])):r for r in rows(ROOT/'materials/events.jsonl')}
    cv=cvf(a.metadata,events)
    if a.pilot:choose(a.metadata,cv,events)
