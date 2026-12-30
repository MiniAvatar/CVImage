import re,sys,json,csv,gzip,collections,unicodedata
from pathlib import Path
from xml.etree import ElementTree
B=Path(__file__).resolve().parent
S=B.parent
D=S.parent/'data'
R=D/'records'

def tab(path):
    with path.open(encoding='utf-8-sig')as f:return list(csv.reader(f,delimiter='\t'))

def read(path):
    with path.open(encoding='utf8')as f:
        for line in f:yield json.loads(line)

def clean(s):
    return ' '.join(unicodedata.normalize('NFKC',s or'').split())

def abstracts():
    out={}
    for folder in [S/'early',S/'scope',S/'versionaudit',S/'versionaudit'/'more',S/'versionaudit'/'rest']:
        for path in folder.glob('*.xml.gz'):
            with gzip.open(path,'rb')as f:doc=ElementTree.fromstring(f.read())
            for e in doc.findall('{*}entry'):
                key=e.findtext('{*}id','').split('/')[-1]
                out[key]=clean(e.findtext('{*}summary',''))
    return out

V=re.compile(r'\b(?:images?|videos?|visuals?|pixels?|camera|RGB[D]?|pictures?|photographs?|photos?|visible|rendering|textures?|landmarks?|frames?|optical|segmentation|perception|detection|depth|CNN|motion|objects?|RGB|foreground|background|drones?|reconstruction|stereo|photogrammetry|point clouds?|gaussians?|3d|2d|voxel|geometry|anatomical|mri|fmri|pet scan|ct scan|ultrasound|ray|tomography|pathology|x-ray|CIFAR|ImageNet|COCO|MNIST|vision|VQA|OCR|multiview|satellite|medical imaging)\b',re.I)
W=re.compile(r'\b(?:images?|videos?|pixels?|cameras?|RGB\b|photos?|point clouds?|gaussian splatt?ing|3[Dd]|voxel|MRI|fMRI|ultrasound|tomography|radiograph|radiance fields?|CT images?|object detection|segmentation|CIFAR|ImageNet|COCO|MNIST|VQA|OCR|stereo|photometric|satellite|captions?|rendering|diffusion process)\b',re.I)
patterns=[
('signals',r'time[- ]series|temporal forecasting|EEG|ECG|EMG|brain signal|brain network|physiological|nerve signal|neural signals|electroencephal|biosignal|wearable|electrocardio|seism|Wi-?Fi|CSI\b|IMU\b|wireless|radar signal|inertial|gyroscop|RF signal'),
('sound',r'\baudio\b|acoustic|speech|sounds?\b|spectrogram|speaker|singing|phonetic|music|auditory|soundscape|waveform|ASR\b|text-to-speech'),
('language',r'linguistic|language models?|text-only|reasoning|language understanding|translation|chatbot|dialogue|language generation|textual|machine translation|language tasks?|prompting|tokenization|word embeddings|sentiment|LLMs?\b|question answering|commonsense|code generation|chain.of.thought'),
('graphs',r'graph neural|graph network|graph representation|graph classification|graph learning|GNN|GAT\b|node classification|link prediction|network embedding|knowledge graph|recommendation|molecular|molecules|proteins?|chemical|materials?|enzyme|genomic|event log|social networks?|graph data'),
('numerical',r'atmosph|precipitation|meteorolog|weather|climate|wind field|wind speed|ocean|rainfall|flood|temperature data|ERA5|PDE\b|fluid|scientific computing|power system|spatiotemporal forecasting|earth system|energy consumption|financial|numerical simulation'),
('movement',r'vehicle|traffic|path planning|motion planning|navigation|trajectory|game theory|tactile|rewards?|collision|dynamics|manipulation|autonomous driving|reinforcement learning|human pose|track prediction|optimal control|locomotion|policy learning|robots?'),
('general',r'explainability|interpretability|federated|federation|fairness|private learning|bias|forgetting|robust optimization|universal approximation|causal|entropy|causality|statistical|adversarial|test.time adapt|conformal|theoretical|optimizer|distribution shift|fine.tuning|large.models?|classification|anomaly detection|contrastive|adapter|pre.training|out.of.distribution'),
('software',r'web agent|user interface|GUI\b|user experience|software development|programming|compiler|web page|human.computer|computational design|data visuali[sz]ation|dashboard|spreadsheet|interface design|document parsing|mouse interactions?|mobile apps?|UX\b|HCI\b|screen reader'),
('other',r'electromagnetic|frequency response|finance|symbolic|mathematical|chemistry|ecommerce|economic|health records?|disease progression|electronic medical|audio processing|wearable|clinical notes|commerce|circuit design|EDA\b|algorithmic reasoning')]
groups=[(name,re.compile(pattern,re.I))for name,pattern in patterns]
CORE={'CVPR','ICCV','IJCV','TPAMI','TIP'}
def risk(r):
    title=r['title']
    body=r['abstract']+' '+ ' '.join(f[1]for f in r['caps'])
    text=title+' '+body
    tags={name:(2 if pat.search(title)else 1)for name,pat in groups if pat.search(text)}
    strong=sum(1 for _ in W.finditer(text))
    visible=sum(1 for _ in V.finditer(text))
    penalty=12*bool(W.search(title))+min(24,strong*3)+min(15,visible)
    added=sum(w*(7 if n in {'signals','sound','graphs','numerical','other'}else 4 if n in {'movement','software','language'}else 2)for n,w in tags.items())
    score=min(30,added)+(8 if r['venue']not in CORE else 0)+(4 if r['venue']in {'ACL','ACM MM','KDD','JMLR','SIGIR','WWW','CHI','UbiComp','MobiCom'}else 0)+(5 if not V.search(title)else 0)+8*bool(not strong)-penalty
    return dict(r,tags=tags,score=score,strong=strong,visible=visible)

def plan():
    ids={f.stem for f in R.glob('*.json')}
    ruled={x[0]for name in ('papers.tsv','relevance.tsv')for x in tab(D/name)}
    prev={x[0]for name in ('sample.tsv','early_vision.tsv')for x in tab(S/'scope'/name)}
    ids-=ruled|prev
    arc=abstracts()
    pool=[]
    for p in read(D/'candidates.jsonl'):
        k=p['id']
        if k not in ids:continue
        f=R/(k+'.json')
        if not f.exists():continue
        z=json.loads(f.read_text('utf8'))
        if not z.get('figures'):continue
        pdf=z.get('pdf','')
        q=re.search(r'(\d{4}\.\d{4,5}v\d+)',pdf)
        aid=q[1]if q else''
        origin='record'
        body=clean(z.get('abstract',''))
        if not body:
            origin='candidate';body=clean(p.get('abstract',''))
        if not body and aid in arc:
            origin='https://arxiv.org/abs/'+aid;body=arc[aid]
        caps=[(str(g.get('num','')),clean(g.get('cap',''))[:720])for g in z['figures'][:4]if g.get('cap')]
        if not caps and not body:continue
        r=dict(id=k,venue=p['venue'],year=p['year'],title=p['title'],source=p['source'],pdf=pdf,arxiv=aid,tasks=p.get('tasks',[]),abstract=body[:2600],origin=origin if body else'',caps=caps)
        pool.append(risk(r))
    pool.sort(key=lambda r:(-r['score'],r['id']))
    print('eligible',len(pool),'peak',pool[0]['score'],'rank200',pool[199]['score'],'rank500',pool[499]['score'],'old',len(prev),'rules',len(ruled))
    picks=pool[:310]
    other=[r for r in pool[310:]if any(r['tags'].get(name,0)==2 for name in ['sound','signals','graphs','numerical','other','software'])]
    picks.extend(other[:72])
    print('picks',len(picks),'body',sum(bool(x['abstract'])for x in picks),collections.Counter(x['venue']for x in picks))
    raw=''.join(json.dumps(x,separators=(',',':'),ensure_ascii=False)+'\n' for x in picks).encode('utf8')
    if len(raw)>3000000:raise ValueError(len(raw))
    with gzip.open(B/'sample.jsonl.gz','wb',compresslevel=5)as f:f.write(raw)

def load():
    if not(B/'sample.jsonl.gz').exists():plan()
    with gzip.open(B/'sample.jsonl.gz','rt',encoding='utf8')as f:pool=[json.loads(s)for s in f]
    lookup={r['source']:r for r in pool}
    path=B/'extended.json.gz'
    if not path.exists():
        extras={}
        with gzip.open(S/'inventory.jsonl.gz','rt',encoding='utf8')as f:
            for line in f:
                obj=json.loads(line)
                url=obj.get('source','')
                if url not in lookup or obj['title']!=lookup[url]['title']:continue
                abstract=clean(obj.get('abstract',''))
                if len(abstract)>len(lookup[url]['abstract']):extras[url]=abstract
        with gzip.open(path,'wt',encoding='utf8')as f:json.dump(extras,f,ensure_ascii=False)
    with gzip.open(path,'rt',encoding='utf8')as f:
        for url,t in json.load(f).items():
            lookup[url].update(abstract=t,origin='inventory')
    return pool
if __name__=='__main__':load()
