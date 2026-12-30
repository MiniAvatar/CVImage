import argparse,sys,math,time
from collections import Counter,defaultdict
from PIL import Image,ImageOps
import numpy as np
from shared import *
from review import sheet
from catalogue import table

def runs(mask):
    return np.flatnonzero(np.diff(np.r_[0,mask,0])).reshape(-1,2)

def fingerprint(image):
    pixels=np.array(image.convert('L').resize((17,12),Image.Resampling.LANCZOS))
    mask=np.packbits(pixels[:,1:]>pixels[:,:-1]).tobytes().hex()
    return mask

def metrics(source):
    with Image.open(source) as im:
        rgb=im.convert('RGB')
        data=np.asarray(rgb)
        h,w=data.shape[:2]
        gray=np.asarray(rgb.convert('L'))
        dark=gray<184
        color=(data.max(axis=2)-data.min(axis=2)>24)
        profile=(gray<230).mean(axis=1)
        ink=dark.mean(axis=1)
        cuts=runs(profile<.003)
        flags=[]
        def text_part(part):
            return int(np.sum(dark[:part]))>104 and np.mean(color[:part])<.011
        bars=np.flatnonzero(ink>.64)
        for i,j in cuts:
            if not max(4,h*.023)<i<h*.78 or j-i<max(4,.009*w) or j>=h*.82:continue
            if not text_part(i):continue
            if len(bars)>1 and i>23 and np.sum((bars>=i-5)&(bars<i)) and np.mean(color[j:])>.022:
                flags.append('table')
                break
            if i<.16*h and i<.09*w and j-i>=max(7,.018*w) and np.mean(color[j:])>.022:
                flags.append('heading')
                break
            if i>26 and j-i>max(6,.021*w) and np.mean(color[j:])>.045 and np.sum(ink[:i]>.13)>5 and len(runs(profile[:i]>.012))>=4:
                flags.append('prose')
                break
        if h>32:
            if np.mean(ink[:2])>.24 and np.mean(color[:2])<.04:flags.append('edge')
            if w>=280 and h>=90 and np.mean(dark[:,:2])>.065:
                cols=(gray<228).mean(0)
                if any(2<i<.07*w and j-i>=max(5,.013*w) for i,j in runs(cols<.003)) and np.mean(color[:,:int(.05*w)])<.03:flags.append('left')
        if (gray<225).mean()<.025:flags.append('sparse')
        if np.mean(color)<.006 and np.mean(ink)>.048 and len(bars)>2 and len(runs(profile>.01))>5:flags.append('grid')
        return dict(flags=flags,hash=fingerprint(rgb),ratio=round(w/h,2),color=round(float(color.mean()),3))

def analyse(a):
    snap=ROOT/'qa/metrics.jsonl'
    history={m['thumb']:m for m in rows(snap)}
    edits={i:values[0] for i,*values in table('corrections.tsv') if values[0]=='omit'}
    trimmed={p.stem:read(p) for p in (DATA/'trimmed').glob('*.json')}
    seen={i for i, in table('reviewed.tsv')}
    held={i for i,rule,*_ in table('papers.tsv') if rule in ('omit','hold')}
    for f in a.exclude:
        for line in (ROOT/'qa'/(f+'.tsv')).read_text('utf8').splitlines():
            cols=line.split('\t')
            if len(cols)>1:seen.add(cols[1])
    pairs=[]
    checks=defaultdict(list)
    posts=defaultdict(list)
    scores=Counter()
    new=0
    snapshot_names=sorted((DATA/'records').glob('*.json'))
    with snap.open('a',encoding='utf8',newline='\n') as stream:
        for p in snapshot_names:
            d=read(p)
            if d['id'] in held:continue
            if a.venue and d['venue'] not in a.venue:continue
            if a.subset and d.get('subset','pdf') not in a.subset:continue
            for r in d['figures']:
                fid=r['id']
                if fid in edits:continue
                root=CACHE
                if fid in trimmed:
                    r=trimmed[fid]
                    root/='trim'
                if r['thumb'] not in history:
                    m=metrics(root/'thumb'/fid[1:3]/(fid+'.webp'))
                    m['thumb']=r['thumb']
                    history[m['thumb']]=m
                    stream.write(pack(m)+'\n')
                    new+=1
                m=history[r['thumb']]
                checks[m['hash']].append((d['id'],r['id'],r['full'],m['ratio']))
                if fid in seen or fid in trimmed:continue
                flags=set(m['flags'])
                if 'column' in r['risk']:flags.add('column')
                if 'top' in r['risk'] and r['method']=='text':flags.add('start')
                if r['method']=='r37' and ('caption_border' in r['risk'] or 'no_caption_position' in r['risk']):flags.add('caption')
                if r['method']=='r37' and r['risk'] and 'tall' in r['risk']:flags.add('tall')
                if r['cap'].count('Figure ')>=3 or re.search(r'(?i)references\s+\[1\]|\d\s+(?:introduction|related work|conclusion|preliminaries)\b',r['cap']):flags.add('wording')
                scores.update(flags)
                if not flags or a.flags and not flags.intersection(a.flags):continue
                if a.priority and r['category']!='方法主图':continue
                pr=sum({'table':8,'heading':7,'prose':7,'left':7,'column':5,'edge':3,'start':5,'caption':3,'grid':4,'tall':2,'wording':3}.get(k,1) for k in flags)
                review=dict(r,risk=sorted(flags))
                pairs.append((-pr,fid,d,review))
                for flag in flags:posts[flag].append(fid)
    dup=[ids for ids in checks.values() if len(ids)>1 and len({v[0] for v in ids})>1]
    dump(ROOT/'qa'/(a.name+'-duplicates.jsonl'),dup)
    pairs.sort(key=lambda x:(x[0],x[1]))
    picked=[(d,r) for _,_,d,r in pairs[a.start:a.start+a.limit]]
    if picked:sheet(picked,a.name,cols=a.cols,n=a.rows,width=a.width,height=a.height,offset=a.start)
    print('scanned',sum(map(len,checks.values())),'new',new,'flagged',len(pairs),'shown',len(picked),'lookalikes',len(dup),scores)
    save(ROOT/'qa'/(a.name+'-risk.json'),posts)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('--exclude',nargs='*',default=[])
    parser.add_argument('--flags',nargs='*')
    parser.add_argument('--venue',nargs='*')
    parser.add_argument('--subset',nargs='*')
    parser.add_argument('--priority',action='store_true')
    parser.add_argument('--start',type=int,default=0)
    parser.add_argument('--limit',type=int,default=96)
    parser.add_argument('--cols',type=int,default=6)
    parser.add_argument('--rows',type=int,default=6)
    parser.add_argument('--width',type=int,default=196)
    parser.add_argument('--height',type=int,default=112)
    analyse(parser.parse_args())
