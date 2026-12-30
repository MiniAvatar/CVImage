import io,sys
import numpy as np
from PIL import Image
from shared import *
from catalogue import table
from describe import describe
from extract import webp
from frames import fitz,render

rotations={fid:int(turn) for fid,turn in table('rotations.tsv')}
outside={fid:list(map(float,box))for fid,*box in table('outside.tsv')}

def reframe(box,rect,size,decimals):
    x0,y0,x1,y1=box
    w,h=size
    ratios=[(x1-x0)/w,(y1-y0)/h]*2
    return [round(t+n*r,decimals) if decimals else round(t+n*r) for n,r,t in zip(rect,ratios,[x0,y0,x0,y0])]

def repair(fid,rect,page=False,source_pdf=None,budget=None):
    pid=fid.split('-')[0]
    d=read(DATA/'records'/(pid+'.json'))
    fig=next(f for f in d['figures'] if f['id']==fid)
    original=CACHE/'full'/fid[1:3]/(fid+'.webp')
    raw=original.read_bytes()
    if hashlib.sha256(raw).hexdigest()[:16]!=fig['full']:raise ValueError(fid)
    new=dict(fig,trimmed_from=fig['full'],trim=rect,risk=[])
    left,top,right,bottom=rect
    if page:
        path=CACHE/'pdf'/(pid+'.pdf')
        pdf=source_pdf if source_pdf is not None else path.read_bytes()
        if d.get('subset')not in (None,'pdf-figure') or hashlib.sha256(pdf).hexdigest()!=d.get('digest'):raise ValueError('source changed '+pid)
        if d.get('subset')and (fig['source_hash']!=d['digest'] or fig['source_id']!=d['pdf']+'#page='+str(fig['page'])):raise ValueError('figure source '+pid)
        with fitz.open(stream=pdf,filetype='pdf') as doc:
            pg=doc[fig['page']-1]
            if not 0<=left<right<=pg.rect.width or not 0<=top<bottom<=pg.rect.height:raise ValueError((fid,rect))
            w,h=right-left,bottom-top
            scale=min(4.6,1760/max(w,h),(2150000/(w*h))**.5)
            im=render(pg,scale,rect)
            new.update(box=rect,method='review')
            if fid in outside:
                import math
                x,y,u,v=outside[fid]
                if not left<=x<u<=right or not top<=y<v<=bottom or not(x==left or u==right)or not(y==top or v==bottom):raise ValueError('page edge')
                clip=(math.floor(scale*x)-math.floor(scale*left),math.floor(scale*y)-math.floor(scale*top),math.ceil(scale*u)-math.floor(scale*left),math.ceil(scale*v)-math.floor(scale*top))
                im.paste('white',clip)
                new['outside']=outside[fid]
    else:
        with Image.open(io.BytesIO(raw)) as src:
            w,h=src.size
            if not 0<=left<right<=w or not 0<=top<bottom<=h:raise ValueError((fid,src.size,rect))
            im=src.crop(rect).convert('RGB')
        if fig.get('box'):new['box']=reframe(fig['box'],rect,(w,h),2)
        if fig.get('pixel_crop') or fig.get('source_size'):
            prior=fig.get('pixel_crop') or [0,0]+fig['source_size']
            new['pixel_crop']=reframe(prior,rect,(w,h),0)
    rotation=rotations.get(fid,0)
    if rotation:
        if rotation not in (90,180,270):raise ValueError('rotation '+fid)
        im=im.transpose(getattr(Image.Transpose,'ROTATE_'+str(rotation)))
        new['rotation']=rotation
    thumb=im.copy()
    thumb.thumbnail((500,465),Image.Resampling.LANCZOS)
    new.setdefault('page',1)
    if describe(d,new,thumb) is None:raise ValueError(fid)
    if 'page' not in fig:del new['page']
    new.update(category=fig['category'],kind=fig['kind'])
    blobs=[('full',webp(im,93)),('thumb',webp(thumb,80))]
    for suffix,blob in blobs:
        new[suffix]=hashlib.sha256(blob).hexdigest()[:16]
        new['tb' if suffix=='thumb' else 'bytes']=len(blob)
    new.update(w=im.width,h=im.height,tw=thumb.width,th=thumb.height)
    if budget:budget(sum(len(b) for s,b in blobs)+len(pack(new).encode())+3*8192)
    for suffix,blob in blobs:
        atomic(CACHE/'trim'/suffix/fid[1:3]/(fid+'.webp'),blob)
    save(DATA/'trimmed'/(fid+'.json'),new)
    return new

if __name__=='__main__':
    for is_page,file in enumerate(('trims.tsv','page-crops.tsv')):
        for fid,*xy in table(file):
            if len(sys.argv)>1 and fid not in sys.argv[1:]:continue
            rect=list(map(float if is_page else int,xy))
            path=DATA/'trimmed'/(fid+'.json')
            if len(sys.argv)==1 and path.exists():
                current=read(path)
                if current.get('trim')==rect and current.get('rotation',0)==rotations.get(fid,0)and current.get('outside')==outside.get(fid):continue
            f=repair(fid,rect,is_page)
            print(fid,f['w'],f['h'],f.get('box'))
