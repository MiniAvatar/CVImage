import argparse
import collections
import gc
import gzip
import io
import os
import shutil
import sys
import time
import traceback
from pathlib import Path
import numpy as np
from PIL import Image
from shared import *
from describe import describe,finish,signature,KEYS
from frames import gaps
from series import cluster
from extract import webp
from unify import BULK,read_art
sys.path.insert(0,str(BULK))
import pack as release_pack
import fig1 as atlas

ART=DATA/'art'
RECORDS=DATA/'records'
ART.mkdir(exist_ok=True)
PILOT={r['id'] for r in rows(DATA/'pilot.jsonl')}

def priority():
    ids=collections.defaultdict(dict)
    used=set()
    for pid,kind,ident in rows(DATA/'art-plan.jsonl'):
        if pid in PILOT:continue
        if kind=='r37':used.add(pid)
        if kind=='fig1' and pid in used:continue
        ids[kind][ident]=pid
    return ids

def log(name,detail):
    with (LOG/(name+'.jsonl')).open('a',encoding='utf8') as file:
        file.write(pack(dict(detail,time=int(time.time())))+'\n')

def check_limits(name,reserve):
    if any((LOG/f'{tag}.stop').is_file() for tag in (name,'art','all')):raise SystemExit('stopped '+name)
    for attempt in range(7):
        if shutil.disk_usage(ROOT).free>=reserve*1024**3:return
        if attempt==6:raise SystemExit('disk reserve '+name)
        if not attempt:log(name,dict(event='disk_pause',free=shutil.disk_usage(ROOT).free))
        time.sleep(40)
        if any((LOG/f'{tag}.stop').is_file() for tag in (name,'art','all')):raise SystemExit('stopped '+name)

def inspect(raw):
    if len(raw)>46*1024**2 or not raw.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('not PNG')
    with Image.open(io.BytesIO(raw)) as src:
        w,h=src.size
        if w*h>35000000 or w<230 or h<75 or w/h>17 or h/w>8:raise ValueError('extreme aspect or size')
        src.load()
        if 'A' in src.getbands() or 'transparency' in src.info:
            src=src.convert('RGBA')
            rgb=Image.new('RGB',src.size,'white')
            rgb.paste(src,mask=src.getchannel('A'))
            return rgb
        return src.convert('RGB')

def crop(im,r):
    w,h=im.size
    edge=r.get('caption_y')
    flags=list(r.get('risk',[]))
    if r.get('caption_merge_uncertain') and 'caption_merge_uncertain' not in flags:flags.append('caption_merge_uncertain')
    if r.get('crop_bbox') and r.get('bbox') and not edge:
        x,y,u,v=r['crop_bbox']
        raw_y=r['bbox'][1]
        if v>y and round(h*.18)<(raw_y-y)*h/(v-y)<h-8:
            edge=round((raw_y-y)*h/(v-y))
            flags.append('caption_position')
    if not edge or not 56<edge<h:
        flags.append('no_caption_position')
        return im,flags,None
    band=np.asarray(im.convert('L'))
    line=(band<224).sum(axis=1)
    dose=max(5,min(int(w/30),64))
    spaces=[(i,j) for i,j in gaps(line<=max(1,w//1400)) if i>=edge-3*dose and i<=edge+6 and j-i>=3]
    nearest=[(i,j) for i,j in spaces if j>=edge-13 and j<=edge+34]
    if nearest:
        i,j=min(nearest,key=lambda p:abs(p[1]-edge-6))
        end=min(j-1,max(i+2,(i+j)//2))
    else:
        end=edge-1
        if np.mean(line[max(0,edge-6):edge])>w*.021:flags.append('caption_border')
    end=int(min(end,edge+4,h))
    if end<76 or w/end>14:raise ValueError('empty crop')
    body=band[:end,:]
    dark=body<241
    yy=np.flatnonzero(dark.sum(axis=1)>max(1,w//1800))
    xx=np.flatnonzero(dark.sum(axis=0)>max(1,end//2200))
    if len(yy)<20 or len(xx)<58:raise ValueError('insufficient ink')
    pad=max(5,round(w*.005))
    box=[max(0,int(xx[0])-pad),max(0,int(yy[0])-pad),min(w,int(xx[-1])+pad+1),min(end,int(yy[-1])+pad+1)]
    if box[3]-box[1]<70 or box[2]-box[0]<170:raise ValueError('narrow crop')
    if box[0]>w*.17 or box[1]>end*.19:flags.append('wide_padding')
    if end>w*1.6:flags.append('tall')
    return im.crop(box),flags,box

class OutputBudget:
    def __init__(self,mib,reserve):
        self.left=int(mib*1024**2)-128*1024
        self.reserve=int(reserve*1024**3)
    def charge(self,*sizes):
        alloc=24576+sum((n+4095)//4096*4096 for n in sizes)
        if alloc>self.left:raise SystemExit('output budget reached')
        if shutil.disk_usage(ROOT).free-alloc<self.reserve:raise SystemExit('output reserve reached')
        self.left-=alloc

def render_row(d,row,raw,kind,budget=None):
    src=inspect(raw)
    w,h=src.size
    if kind=='r37':
        im,flags,box=crop(src,row)
    else:im,flags,box=src,[],None
    num=str(row['number'])
    if not re.fullmatch(r'\d{1,3}',num):raise ValueError('invalid number')
    fid=d['id']+'-'+num
    cap=clean(row['caption'])[:1800]
    prefix='Figure '+num+'. '
    if not cap.lower().startswith(('fig.','figure ')):cap=prefix+cap
    sha=hashlib.sha256(raw).hexdigest()
    if kind=='r37' and sha!=row['sha256']:raise ValueError('digest mismatch')
    f=dict(id=fid,num=num,cap=cap,page=int(row.get('page',1)),method=kind,origin=row['image_url'],source_id=row['dataset_id'],source_hash=sha,source_size=[w,h],risk=flags,credit=row['dataset'])
    if kind=='r37':
        f.update(pdf=row['img_pdf'],pdf_sha256=row.get('pdf_sha256',''),caption_box=row.get('bbox'),source_box=row.get('crop_bbox'),pixel_crop=box,qa=row.get('quality',''))
        if row.get('transport'):f['transport']=row['transport']
        if row.get('embedded_status'):f['embedded_status']=row['embedded_status']
        if f.get('source_box') and box:
            x,y,u,v=f['source_box']
            f['box']=[round(a+p*b,2) for a,p,b in zip([x,y,x,y],box,[(u-x)/w,(v-y)/h]*2)]
    else:
        if d.get('arxiv')!=row['arxiv']:raise ValueError('arXiv mismatch')
        f.update(pdf='https://arxiv.org/pdf/'+row['arxiv'],license=row['license'].replace('http://','https://'))
    if im.width/im.height>8 or im.height/im.width>3.8:f['risk'].append('aspect')
    small=im.copy()
    small.thumbnail((500,465),Image.Resampling.LANCZOS)
    desc=describe(d,f,small)
    if desc is None:raise ValueError('low contrast')
    if kind=='fig1':f.pop('page')
    if not f['risk'] and kind=='r37':f['quality']+=9
    if kind=='r37' and f['qa']=='visual_crop_accept':f['quality']+=3
    if kind=='fig1' and not f['risk']:f['quality']+=6
    long=max(im.size)
    scale=min(1,1760/long,(2150000/(im.width*im.height))**.5)
    if scale<1:im=im.resize((round(im.width*scale),round(im.height*scale)),Image.Resampling.LANCZOS)
    high=webp(im,89 if f['category']=='方法主图' else 84)
    tiny=webp(small,77)
    for suffix,blob in [('full',high),('thumb',tiny)]:
        f[suffix]=hashlib.sha256(blob).hexdigest()[:16]
    f.update(w=im.width,h=im.height,tw=small.width,th=small.height,bytes=len(high),tb=len(tiny))
    if budget is not None:budget.charge(len(high),len(tiny),len(pack(f).encode()))
    for suffix,blob in [('full',high),('thumb',tiny)]:
        atomic(CACHE/suffix/fid[1:3]/(fid+'.webp'),blob)
    save(ART/fid[1:3]/(fid+'.json'),f)
    return f

def capture(a,docs,job):
    def complete(row,raw):
        ident=row.get('sha256') or row['file_name']
        pid=job.get(ident)
        if not pid:return False
        d=docs[pid]
        fid=pid+'-'+str(row['number'])
        check_limits(a.name,a.reserve)
        if (ART/fid[1:3]/(fid+'.json')).exists():
            return True
        try:
            f=render_row(d,row,raw,a.mode,getattr(a,'budget',None))
        except (ValueError,OSError,Image.DecompressionBombError) as problem:
            if isinstance(problem,OSError) and problem.errno:raise
            log(a.name,dict(event='reject',id=fid,ident=ident,error=str(problem)[:200]))
            return True
        log(a.name,dict(event='done',id=fid,sha256=f['source_hash'],bytes=f['bytes']+f['tb'],w=f['w'],h=f['h'],risk=f['risk']))
        return True
    return complete

def prepare(a):
    ids=priority()
    keys=ids[a.mode]
    wanted=set(keys.values())
    docs={d['id']:d for d in rows(DATA/'candidates.jsonl') if d['id'] in wanted}
    if a.mode=='fig1':
        versions=DATA/'atlas-versions.json'
        if versions.is_file():
            for ax,record in read(versions).items():
                pid=record['pid']
                if pid in docs and record['checked'] and not docs[pid].get('arxiv'):docs[pid]['arxiv']=ax
        keys={k:pid for k,pid in keys.items() if docs[pid].get('arxiv')}
    return keys,docs

def download(a):
    keys,docs=prepare(a)
    callback=capture(a,docs,keys)
    print('ready',a.mode,len(docs),len(keys),flush=True)
    check_limits(a.name,a.reserve)
    if a.mode=='r37':
        print(release_pack.run(callback,keys,only=a.only,state=a.name,rate='1400k',window_mb=a.window,min_free_mb=int(1024*a.reserve)),flush=True)
        return
    done=0
    errors=0
    failures={r['ident'] for r in rows(LOG/(a.name+'.jsonl')) if r['event']=='reject'}
    for kind,row in read_art():
        if kind!='fig1' or row['file_name'] not in keys:continue
        name=row['file_name']
        pid=keys[name]
        if (ART/pid[1:3]/(pid+'-1.json')).exists() or name in failures:continue
        check_limits(a.name,a.reserve)
        dst=CACHE/'atlas'/name
        dst.parent.mkdir(exist_ok=True)
        saved=BULK/name
        try:
            if not saved.is_file():
                atlas.fetch(name,dst,limit=9*1024**2)
                raw=dst.read_bytes()
            else:raw=saved.read_bytes()
        except Exception as problem:
            text=str(problem)
            log(a.name,dict(event='transfer',id=pid,ident=name,error=text[:155]))
            errors+=1
            if errors>4 or re.search(r'(?:HTTP[/\d. ]*|returned error:\s*)(?:40[13]|429|451)\b',text,re.I):raise
            time.sleep(min(60,6*errors))
            continue
        callback(row,raw)
        errors=0
        if dst.is_file() and dst.resolve().parent==(CACHE/'atlas').resolve():dst.unlink()
        done+=1
        if done%15==0 or done<=2:print('fig1',done,name,flush=True)
        if a.limit and done>=a.limit:break
    print('finished',done,flush=True)

def merge(a):
    bank=collections.defaultdict(list)
    for file in ART.glob('*/*.json'):
        f=read(file)
        bank[f['id'].split('-')[0]].append(f)
    stats=collections.Counter()
    for d in rows(DATA/'candidates.jsonl'):
        pid=d['id']
        if pid not in bank:continue
        dst=RECORDS/(pid+'.json')
        fs=sorted(bank[pid],key=lambda q:int(q['num']))
        if dst.is_file():
            old=read(dst)
            if not old.get('subset') or old.get('subset')=='pdf-figure':continue
            if not a.force and [(r['num'],r['full']) for r in fs]==[(r['num'],r['full']) for r in old['figures']]:continue
        if len(set(f['pdf'] for f in fs))>1:raise ValueError('multiple PDF versions '+pid)
        if len(set(f['source_id'] for f in fs))>1:raise ValueError('mixed sources '+pid)
        if len(fs)>1:
            finish(fs)
            descs={}
            for f in fs:
                with Image.open(CACHE/'thumb'/pid[1:3]/(f['id']+'.webp')) as im:descs[f['id']]=signature(im.convert('RGB'))
            cluster(fs,descs)
        pdf=fs[0]['pdf']
        if not pdf.startswith('https://'):raise ValueError('unexpected source '+pid)
        kind=fs[0]['method']
        validation=dict(verified=True,source=kind,ids=True,match='venue+year+title+authors+source')
        if kind=='r37':
            validation.update(png_embedded=all(not f.get('embedded_status') for f in fs),sha256=True,zip_crc=all(not f.get('transport') for f in fs))
            if not validation['zip_crc']:validation['individual_png']=True
            if not validation['png_embedded']:validation['embedded_status']={f['id']:f.get('embedded_status','exact') for f in fs}
        kws=set(KEYS.findall(d['title']+' '+(d.get('abstract') or '')))
        doc=dict(d,checked=True,validation=validation,pdf=pdf,figures=fs,dropped=[],subset=kind,keywords=sorted(kws)[:30])
        if kind=='fig1' and not doc.get('arxiv'):
            doc['arxiv']=pdf.rsplit('/',1)[-1]
            doc['arxiv_evidence']='Author and title variant matched to Fig1 Atlas, conference record and arXiv metadata'
        if fs[0].get('pdf_sha256'):doc.update(digest=fs[0]['pdf_sha256'])
        save(dst,doc)
        stats[kind]+=1
    print('processed',stats,'local',len(bank),sum(len(v) for v in bank.values()))

def recover(a):
    for attempt in range(8):
        try:
            return download(a)
        except (RuntimeError,TimeoutError) as e:
            message=str(e)
            transient=message.startswith('incomplete ') or re.search(r'curl: \((?:6|7|18|28|35|52|55|56|92)\)',message)
            if not transient or attempt==7:raise
            delay=min(750,55*2**attempt)
            log(a.name,dict(event='pause',seconds=delay,error=message[:150]))
            print('network backoff',delay,message[:150],flush=True)
            for _ in range(delay//5):
                check_limits(a.name,a.reserve)
                time.sleep(5)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['r37','fig1','merge','overview'])
    parser.add_argument('--name')
    parser.add_argument('--reserve',type=float,default=12)
    parser.add_argument('--only',type=int,nargs='+')
    parser.add_argument('--window',type=int,default=12)
    parser.add_argument('--write-limit-mib',type=int)
    parser.add_argument('--limit',type=int)
    parser.add_argument('--force',action='store_true')
    a=parser.parse_args()
    a.name=a.name or a.mode
    if a.write_limit_mib:
        if a.write_limit_mib<1:parser.error('invalid output limit')
        a.budget=OutputBudget(a.write_limit_mib,a.reserve)
    if not re.fullmatch(r'[A-Za-z0-9_-]+',a.name):parser.error('invalid state')
    if a.mode=='merge':merge(a)
    elif a.mode=='overview':
        ids=priority()
        print({k:[len(v),len(set(v.values()))] for k,v in ids.items()})
        print(list(release_pack.plan(ids['r37'],only=a.only,window_mb=a.window)))
    else:recover(a)
