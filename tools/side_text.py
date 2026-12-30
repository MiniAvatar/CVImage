import argparse,gzip,collections
import numpy as np
from PIL import Image
from shared import *
from review import sheet
from catalogue import table

def runs(mask):
    return np.flatnonzero(np.diff(np.r_[0,mask,0])).reshape(-1,2)

def side(gray,rgb):
    height,width=gray.shape
    if height<50 or width<80:return 0
    touch=(gray[:,0]<209)|(gray[:,1]<190)
    hits=int(touch.sum())
    edge=int((gray[:,0]<167).sum())
    if hits<2:return 0
    span=max(4,int(width*.025))
    stripe=gray[:,:span]
    density=(stripe<197).mean()
    if density>.55:return 0
    crossing=np.sum(np.diff(touch.astype('b'))>0)
    p=min(1.4,3*hits/height)+min(2,crossing*.31)+min(1.2,edge*.19)
    if np.mean(np.ptp(rgb[:,:span],axis=2)>24)>.045:p*=.15
    strip=gray[:,:int(width*.47)]
    spaces=runs((strip<238).sum(axis=0)==0)
    best=0
    for x,y in spaces:
        if x<3 or y-x<max(3,.009*width)or y>=strip.shape[1]:continue
        part=gray[:,:x]
        profile=(part<207).mean(axis=1)
        if profile.mean()>.36 or profile.sum()<1.3:continue
        if np.mean(np.ptp(rgb[:,:x],axis=2)>24)>.027:continue
        ink=runs(profile>.025)
        ink=ink[ink[:,1]-ink[:,0]>=2]
        if not len(ink):continue
        lengths=ink[:,1]-ink[:,0]
        count=len(ink)
        lines=sum(1 for n in lengths if 2<=n<max(20,.15*height))
        if count>2:
            pitch=np.diff((ink[:,1]+ink[:,0])*.5)
            periodic=np.mean(np.abs(pitch-np.median(pitch))<.16*np.median(pitch))
        else:periodic=0
        best=max(best,1.5+min(2,80*(y-x)/width)+min(lines,6)*.65+periodic*min(3,count*.5)+int((profile>.77).sum()>=1))
    return round(p+best,2)

def scores(path):
    with Image.open(path)as img:
        plain=np.asarray(img.convert('L'))
        rgb=np.asarray(img.convert('RGB'))
        return [side(plain,rgb),side(plain[:,::-1],rgb[:,::-1]),side(plain.T,rgb.transpose(1,0,2)),side(plain.T[:,::-1],rgb.transpose(1,0,2)[:,::-1])]

def run(a):
    root=ROOT/'qa'
    dest=root/'side-scores.jsonl'
    known=dict(rows(dest))
    seen={r[0]for r in table('reviewed.tsv')}
    seen.update(r[0]for r in table('corrections.tsv')if r[1]=='omit')
    seen.update(p.stem for p in (DATA/'trimmed').glob('*.json'))
    for tag in a.exclude:
        seen.update(line.split('\t')[1] for line in (root/(tag+'.tsv')).read_text('utf-8').splitlines())
    with gzip.open(ROOT/'catalog/library.json.gz','rt',encoding='utf8')as f:docs=json.load(f)['papers']
    count=collections.Counter()
    queue=[]
    with dest.open('a',encoding='utf-8',newline='\n')as cache:
        for d in docs:
            if d.get('subset')and not a.all:continue
            for r in d['figures']:
                fid=r['id']
                if fid in seen:continue
                digest=r['thumb']
                if digest not in known:
                    known[digest]=scores(CACHE/'thumb'/fid[1:3]/(fid+'.webp'))
                    cache.write(pack([digest,known[digest]])+'\n')
                    count['new']+=1
                    if count['new']%3000==0:print(dict(count),flush=True)
                values=known[digest]
                maximum=max(values)
                if maximum<a.minimum:continue
                i=values.index(maximum)
                count['LRTB'[i]]+=1
                obj=dict(r,quality=maximum,risk=['LRTB'[i]],method='edge')
                queue.append((-maximum,fid,d,obj))
    queue.sort(key=lambda item:item[:2])
    print(dict(count),'flagged',len(queue))
    items=[(d,r)for pr,fid,d,r in queue[:a.limit]]
    if items:sheet(items,a.name,a.cols,a.rows,a.width,a.height)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('name')
    p.add_argument('--minimum',type=float,default=3.4)
    p.add_argument('--limit',type=int,default=216)
    p.add_argument('--cols',type=int,default=6)
    p.add_argument('--rows',type=int,default=6)
    p.add_argument('--width',type=int,default=196)
    p.add_argument('--height',type=int,default=111)
    p.add_argument('--all',action='store_true')
    p.add_argument('--exclude',nargs='*',default=[])
    run(p.parse_args())
