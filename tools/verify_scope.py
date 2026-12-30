import argparse,io,collections,csv,os,shutil,time
from urllib.parse import urlsplit
from shared import *
from frames import fitz
from continuations import source
from fetch import get,allow,blocked
from extract import check
from unify import load_ax,transfer

review=LOG/'scope'
figures=re.compile(r'(?i)\b(?:captioning|image[s]?|photo[s]?|camera[s]?|RGB[-D]*|CIFAR(?:[- ]?(?:100?|10))?|ImageNet(?:[- ]?1k)?|ViT|VGG|ResNet|DenseNet|MNIST|Cityscapes|COCO|nuScenes|Argoverse|video[s]?|satellite|LiDAR|radar|segmentation|perception|3D scene|depth map[s]?|3D point[s]?|point cloud[s]?|microscop\w*|pixel[s]?|histopath\w*|spatial transcriptomics|vision|multimodal|visual(?: features?| data| cues| encoder)?|ETH[- ]UCY|map features?|BEV|birds-eye|OpenCLIP|CLIP|medical imaging|U-Net|detection|object recognition|SF-MLearner|DeepMind Lab|Pascal VOC|visual question answering|texture[s]?|tokeniz\w*)\b')
other=re.compile(r'(?i)\b(?:observed|evaluation protocols?|inputs?|experimental setup|datasets?|tasks?|benchmarks?|trajectories|simulation|tabular|vehicles?|text-only|token embedding|protein[s]?|cell[s]?|molecule[s]?|text classification|language model[s]?|GPS|signals?|emission|channel|RSSI|path loss|background|spatiotemporal)\b')
stop=re.compile(r'(?im)^\s*(?:\d+[\.\s]+)?(?:references|bibliography|acknowledg(?:e)?ments)\s*$')

def read_signals(raw,d):
    with fitz.open(stream=raw,filetype='pdf')as doc:
        validation=check(doc,d)
        if not validation['verified']:return {'verified':False}
        evidence=[]
        freq=collections.Counter()
        for index,page in enumerate(doc,1):
            raw_text=page.get_text()
            match=stop.search(raw_text)
            t=clean(re.sub(r'(?<=[a-z])-\s*\n\s*(?=[a-z])','',raw_text[:match.start()] if match else raw_text))
            for term in figures.findall(t):freq[term.lower()]+=1
            for sentence in re.split(r'(?<=\.)\s+(?=[A-Z(])',t):
                matches=[m for m in figures.finditer(sentence)]
                score=min(19,len(matches)*2)+min(5,len(other.findall(sentence)))
                if not score:continue
                center=matches[0].start()if matches else 0
                left=max(0,center-100)
                text=sentence[left:left+288]
                evidence.append((score,index,text))
            if match:break
        evidence.sort(key=lambda r:(-r[0],r[1]))
        return dict(verified=True,pages=len(doc),title_match=validation['title_match'],hits=validation['author_hits'],keywords=freq.most_common(25),passages=evidence[:25])

def run(a):
    review.mkdir(exist_ok=True)
    if review.resolve()!=review.absolute():raise ValueError('folder')
    want=[s['id']for s in rows(DATA/'scope-check.jsonl')]
    ds={d['id']:d for d in rows(DATA/'candidates.jsonl')if d['id']in want}
    ids=[want[i-1]for i in a.index]if a.index else want
    ax=load_ax({d['arxiv']for d in ds.values()if d.get('arxiv')})
    budget=1024**2-sum(4096+f.stat().st_size for f in review.glob('*.json'))
    used=0
    limit=a.mib*1024**2
    spacing=0
    for pid in ids:
        if not re.fullmatch('c[0-9a-f]{12}',pid):raise ValueError(pid)
        d=ds[pid].copy()
        out=review/(pid+'.json')
        if out.exists():continue
        if any((LOG/(s+'.stop')).exists()for s in ('scope','all')):break
        if budget<64000 or shutil.disk_usage(ROOT).free<9*2**30 or used>=limit:break
        receipt=CACHE/'proof'/(pid+'.json')
        old=read(DATA/'records'/(pid+'.json'))
        info=read(receipt)if receipt.exists()else None
        if info:
            if old.get('digest')!=info['sha256'] or info['size']>limit-used:continue
            url=info['url']
        else:
            if not d.get('arxiv') or old.get('arxiv')!=d['arxiv']:continue
            transfer(d,ax)
            url=next((u for u in [d['pdf']]+d.get('alternates',[]) if urlsplit(u).netloc in a.hosts),'')
        if not url or not allow(url) or urlsplit(url).netloc not in a.hosts or urlsplit(url).netloc in blocked:continue
        print(want.index(pid)+1,pid,urlsplit(url).netloc,flush=True)
        if not a.fetch:continue
        time.sleep(max(0,spacing-time.monotonic()))
        spacing=time.monotonic()+6
        try:
            raw=source(info,True)if info else get(url,420,None,460*1024)[0]
            used+=len(raw)
            result=read_signals(raw,d)
            result.update(id=pid,sha256=hashlib.sha256(raw).hexdigest(),url=url,match='same PDF' if info else 'matched preprint',size=len(raw))
            del raw
            content=pack(result).encode()
            if len(content)>50000:raise ValueError('text limit')
            budget-=len(content)+4096
            atomic(out,content)
            print(result['verified'],round(used/2**20,1),flush=True)
        except (ValueError,OSError,RuntimeError)as exc:
            print(type(exc).__name__,str(exc)[:94])
            if getattr(exc,'code',0)in (401,403,429,451):break

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--index',nargs='*',type=int)
    parser.add_argument('--hosts',nargs='+',required=True)
    parser.add_argument('--fetch',action='store_true')
    parser.add_argument('--mib',type=int,default=20)
    run(parser.parse_args())
