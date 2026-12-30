import argparse,io,shutil
from PIL import Image
from shared import *
from extract import describe,webp
from catalogue import table

def restore(folder,pid,num,page,box,reframe=False,panel_caption=None,reserve=9.5):
    direct=folder==CACHE
    if direct and (reframe or panel_caption is not None or reserve<7):raise ValueError('only verified missing figures')
    record=(DATA/'records' if direct else folder)/(pid+'.json')
    doc=read(record)
    proof=read(folder/'proof'/(pid+'.json'))
    items=doc['figures' if reframe else 'dropped']
    if panel_caption is not None:
        if reframe or reserve<9 or any(f['num']==num for f in items)or not panel_caption.startswith('(a)')or '(b)' not in panel_caption:raise ValueError('panel label')
        items.append(dict(num=num,page=page,cap=panel_caption))
    caption=next(g for g in items if g['num']==num)
    fid=pid+'-'+num
    if proof['sha256']!=doc['digest'] or doc.get('subset') or not doc['validation']['verified'] or any(g['id']==fid for g in doc['figures'])!=reframe:raise ValueError('identity')
    if reframe and (page!=caption['page'] or (folder/'before'/(pid+'.json')).exists()):raise ValueError('only staged images can be reframed')
    source=folder/'proof'/(pid+'-'+str(page)+'.page.png')
    if direct:
        from frames import fitz,render
        raw=(CACHE/'pdf'/(pid+'.pdf')).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=doc['digest']or proof['id']!=pid or doc['id']!=pid or proof['pdf']!=doc['pdf']:raise ValueError('PDF evidence')
        if len([g for g in items if g['num']==num])!=1 or any(g['num']==num for g in doc['figures']):raise ValueError('ambiguous label')
        with fitz.open(stream=raw,filetype='pdf')as book:
            if page!=caption['page']or not 1<=page<=len(book):raise ValueError('page')
            buffer=io.BytesIO()
            render(book[page-1],3).save(buffer,format='PNG')
            saved=buffer.getvalue()
    else:saved=source.read_bytes()
    with Image.open(io.BytesIO(saved)) as im:
        x,y,r,b=[round(v*3) for v in box]
        if not 0<=x<r<=im.width or not 0<=y<b<=im.height:raise ValueError('crop')
        large=im.crop((x,y,r,b)).convert('RGB')
    large.thumbnail((1760,1760),Image.Resampling.LANCZOS)
    small=large.copy()
    small.thumbnail((500,465),Image.Resampling.LANCZOS)
    obj=dict(id=fid,num=num,page=page,cap=caption['cap'],box=box,method='review',risk=[])
    if page!=caption['page']:obj['caption_page']=caption['page']
    if describe(doc,obj,small) is None:raise ValueError('contrast')
    obj.update(w=large.width,h=large.height,tw=small.width,th=small.height)
    changes=[]
    for kind,image,q in [('full',large,92),('thumb',small,80)]:
        raw=webp(image,q)
        if direct:
            if len(raw)>512*1024 or shutil.disk_usage(ROOT).free<reserve*2**30+2*2**20:raise ValueError('space')
        elif len(raw)>2*1024**2 or shutil.disk_usage(ROOT).free<max(9,reserve)*2**30+len(raw):raise ValueError('space')
        target=folder/kind/pid[1:3]/(fid+'.webp')
        if target.exists() and target.read_bytes()!=raw:
            prior=target.read_bytes()
            if not reframe or hashlib.sha256(prior).hexdigest()[:16]!=caption[kind]:raise ValueError('existing frame')
            atomic(folder/'draft'/kind/(caption[kind]+'.webp'),prior)
        changes.append((target,raw))
        obj[kind]=hashlib.sha256(raw).hexdigest()[:16]
        obj['tb' if kind=='thumb' else 'bytes']=len(raw)
    items.remove(caption)
    doc['figures'].append(obj)
    doc['figures'].sort(key=lambda f:(f['page'],float(f['num']) if f['num'].isdecimal() else 1000))
    rule=[fid,doc['digest'],str(page),str(caption['page']),*map(str,box),hashlib.sha256(saved).hexdigest()]
    prev={r[0]:r for r in table('restored.tsv')}
    if fid in prev and rule!=prev[fid]:raise ValueError('existing rule')
    for dest,raw in changes:atomic(dest,raw)
    prev[fid]=rule
    atomic(DATA/'restored.tsv',''.join('\t'.join(r)+'\n' for r in prev.values()).encode())
    save(record,doc)
    print(fid,obj['w'],obj['h'],obj['category'],obj['cap'][:60])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage')
    p.add_argument('id')
    p.add_argument('num')
    p.add_argument('page',type=int)
    p.add_argument('box',nargs=4,type=float)
    p.add_argument('--reframe',action='store_true')
    p.add_argument('--reserve',type=float,default=9.5)
    a=p.parse_args()
    if not re.fullmatch(r'[a-z0-9_]+',a.stage) or not re.fullmatch(r'c[0-9a-f]{12}',a.id) or not re.fullmatch(r'[A-Z]?\d+',a.num):raise ValueError('argument')
    restore(CACHE if a.stage=='verified_pdf'else CACHE/'upgrade'/a.stage,a.id,a.num,a.page,a.box,a.reframe,reserve=a.reserve)
