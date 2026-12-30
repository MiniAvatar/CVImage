import argparse, difflib, io, os, shutil, time, traceback, csv
from collections import Counter
from shared import *
from frames import fitz, render, pages_with_frames
from describe import describe, finish, KEYS
from series import cluster
from PIL import Image

fitz.TOOLS.mupdf_display_errors(False)
fitz.TOOLS.mupdf_display_warnings(False)
records=DATA/'records'
records.mkdir(exist_ok=True)
decisions={}
labels={}
edits=DATA/'corrections.tsv'
if edits.exists():
    for row in csv.reader(edits.open(encoding='utf-8-sig'),delimiter='\t'):
        if len(row)>=2:
            bank=labels if row[1]=='type' else decisions
            bank[row[0]]=row[1:]

def check(doc,d):
    text=doc[0].get_text()
    t=norm(d['title'])
    full=norm(text[:5200])
    match=t in full
    metadata=norm((doc.metadata or {}).get('title'))
    from_meta=bool(not match and len(t)>=20 and t==metadata and t[-max(18,len(t)//2):] in full[:1500])
    ratio=1.
    if not match:
        longest=difflib.SequenceMatcher(None,t,full[:2500],autojunk=False).find_longest_match()
        pos=max(0,longest.b-longest.a)
        segment=full[pos:pos+len(t)+4]
        ratio=difflib.SequenceMatcher(None,t,segment,autojunk=False).ratio()
    names=[a.strip() for a in d['authors'].split(',') if a.strip()]
    hits=[n for n in names if norm(n) in full and len(norm(n))>=4]
    last=[n for n in names if len(norm(n.split()[-1]))>2 and norm(n.split()[-1]) in full[:2100]]
    valid=bool((match or ratio>=.89 and hits or from_meta and len(hits)>=min(2,len(names)) and hits) and (hits or len(last)>=min(2,len(names)) and names or match and len(t)>32 and d.get('version')=='proceedings'))
    valid&=3<=len(doc)<=170 and not re.search('(?i)^(?:withdrawn|retracted|retraction:|supplementary material)',text.strip())
    result=dict(verified=valid,pages=len(doc),title_match=round(ratio,4),author_hits=len(hits),surname_hits=len(last))
    if from_meta:result['metadata_title']=clean(doc.metadata.get('title'))
    return result

def webp(image,q):
    out=io.BytesIO()
    image.save(out,format='WEBP',quality=q,method=3)
    return out.getvalue()

def extract(d,force=False,stage=None,source=CACHE,raw=None,allocate=None,receipt=None,emit=atomic,first_only=False,only_number=None):
    if only_number is not None and (first_only or not re.fullmatch('[1-9][0-9]{0,2}',only_number)):raise ValueError('invalid figure number')
    selected='1' if first_only else only_number
    pid=d['id']
    path=source/'pdf'/(pid+'.pdf')
    info=source/'proof'/(pid+'.json')
    to=(stage if stage else records)/(pid+'.json')
    if raw is None and not path.exists() or receipt is None and not info.exists():return 'pending'
    if to.exists() and not force:return 'cached'
    if raw is not None and allocate:allocate(0)
    elif shutil.disk_usage(ROOT).free<9*1024**3:raise RuntimeError('disk reserve')
    proof=receipt if receipt is not None else read(info)
    if d.get('reviewed_version') and proof['pdf']!=d['pdf']:raise ValueError('previous arXiv version')
    if proof['sha256']!=hashlib.sha256(path.read_bytes() if raw is None else raw).hexdigest():raise ValueError('digest mismatch')
    with (fitz.open(path) if raw is None else fitz.open(stream=raw,filetype='pdf')) as doc:
        verify=check(doc,d)
        if not verify['verified'] and d.get('atlas_title') and d.get('atlas_authors') and d.get('arxiv') and proof['pdf'].startswith('https://arxiv.org/pdf/'+d['arxiv']+'v'):
            record=read(DATA/'atlas-versions.json').get(d['arxiv'],{})
            if record.get('pid')==pid and record.get('checked') and record.get('matched',0)>=2 and record.get('title')==d['atlas_title'] and record.get('authors')==d['atlas_authors']:
                other=check(doc,dict(d,title=record['title'],authors=record['authors']))
                if other['verified'] and other['author_hits']>=2:
                    verify=dict(other,review='atlas',proceedings_title_match=verify['title_match'],pdf_title=record['title'])
        if not verify['verified'] and decisions.get(pid)==['accept',proof['sha256']]:
            verify.update(verified=True,review='manual',pdf_title=clean(doc[0].get_text())[:140],review_digest=proof['sha256'])
        if not verify['verified']:
            emit(LOG/'verify'/(pid+'.json'),pack(dict(d,head=clean(doc[0].get_text())[:450],validation=verify)).encode())
            return 'verify'
        figs=[]
        dropped=[]
        descs={}
        seq=Counter()
        if selected:
            candidates=[]
            for candidate in pages_with_frames(doc):
                if candidate['num']==selected and not candidate.get('reject'):
                    candidates.append(candidate)
                    break
        else:candidates=list(pages_with_frames(doc))
        for f in candidates:
            slug=f['num'].replace('.','_')
            idx=seq[slug]+1
            fid=pid+'-'+slug+('b'+str(idx) if idx>1 else '')
            action=decisions.get(fid,[])
            if action and action[0]=='omit':f.update(reject='manual')
            if action and action[0]=='box':
                f.pop('reject',None)
                f.update(box=list(map(float,action[1:5])),method='review',risk=[])
            if 'reject' in f:
                dropped.append(f)
                continue
            f.update(id=fid)
            seq[slug]+=1
            x,y,u,v=f['box']
            long=max(u-x,v-y)
            scale=min(4.6,1760/long, (2150000/((u-x)*(v-y)))**.5)
            im=render(doc[f['page']-1],scale,f['box'])
            thumb=im.copy()
            thumb.thumbnail((500,465),Image.Resampling.LANCZOS)
            signature=describe(d,f,thumb)
            if signature is None or max(im.size)<242:
                dropped.append(dict(f,reject='low-contrast'))
                continue
            if 'thin' in f['risk'] and f['method']=='text' and im.width/im.height>9:
                dropped.append(dict(f,reject='thin-uncertain'))
                continue
            high=webp(im,89 if f['category']=='方法主图' else 84)
            tiny=webp(thumb,77)
            if allocate:allocate(len(high),len(tiny))
            for suffix,data in [('full',high),('thumb',tiny)]:
                emit((stage if stage else CACHE)/suffix/pid[1:3]/(fid+'.webp'),data)
                f[suffix]=hashlib.sha256(data).hexdigest()[:16]
            f.update(w=im.width,h=im.height,bytes=len(high),tb=len(tiny),tw=thumb.width,th=thumb.height)
            descs[fid]=signature
            figs.append(f)
        finish(figs)
        for f in figs:
            action=labels.get(f['id'],[])
            if action and action[0]=='type':f.update(category=action[1],kind=action[-1])
        cluster(figs,descs)
        kws=set(KEYS.findall(d['title']+' '+(d.get('abstract') or '')+' '+doc[0].get_text()[:4000]))
        out=dict(d,validation=verify,pdf=proof['pdf'],digest=proof['sha256'],figures=figs,dropped=dropped,keywords=sorted(kws)[:30])
        if selected:
            out['subset']='pdf-figure'
            verify['scope']='figure '+selected
            for f in figs:f.update(credit=pdf_credit(proof['pdf']),source_id=proof['pdf']+'#page='+str(f['page']),source_hash=proof['sha256'])
        if allocate:allocate(len(pack(out).encode()))
        emit(to,pack(out).encode())
        return str(len(figs)) if figs else 'empty'

def process(doc,force,quiet=False):
    t=time.monotonic()
    try:
        result=extract(doc,force)
    except Exception:
        result='error'
        atomic(LOG/'errors'/(doc['id']+'.txt'),traceback.format_exc().encode())
    if result not in ('cached','pending') and not quiet:
        print(doc['id'],result,'%.1fs'%(time.monotonic()-t),flush=True)
    fitz.TOOLS.store_shrink(80)
    return result

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('queue',type=Path)
    ap.add_argument('--force',action='store_true')
    ap.add_argument('--ids',nargs='*')
    ap.add_argument('--limit',type=int)
    args=ap.parse_args()
    count=Counter()
    for d in rows(args.queue):
        if args.ids and d['id'] not in args.ids:continue
        result=process(d,args.force)
        count[result]+=1
        if args.limit and sum(v for k,v in count.items() if k not in ('cached','pending'))>=args.limit:break
    print(count)
