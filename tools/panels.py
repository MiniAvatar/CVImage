import shutil,sys
from PIL import Image
from shared import *
from catalogue import table
from extract import webp
from frames import fitz,render
from describe import describe

def compose(d,f,regions,pdf):
    if len(regions)<2 or not f.get('box')or d.get('subset'):raise ValueError(f['id'])
    pages=[r[0]for r in regions]
    if pages!=sorted(pages)or pages[-1]!=f['page']:raise ValueError('page order')
    if f.get('caption_page',pages[-1])!=pages[-1]:raise ValueError('caption page')
    if not all(1<=n<=len(pdf) and 0<=x<u<=pdf[n-1].rect.width and 0<=y<v<=pdf[n-1].rect.height for n,x,y,u,v in regions):raise ValueError('panel bounds')
    width=max(u-x for n,x,y,u,v in regions)
    height=sum(v-y for n,x,y,u,v in regions)+4*(len(regions)-1)
    scale=min(4.6,3400/max(width,height),(3200000/(width*height))**.5)
    panels=[render(pdf[n-1],scale,box) for n,*box in regions]
    gap=max(1,round(4*scale))
    width=max(im.width for im in panels)
    height=sum(im.height for im in panels)+gap*(len(panels)-1)
    full=Image.new('RGB',(width,height),'white')
    top=0
    for im in panels:
        full.paste(im,((width-im.width)//2,top))
        top+=im.height+gap
    thumb=full.copy()
    thumb.thumbnail((500,465),Image.Resampling.LANCZOS)
    new=dict(f,trimmed_from=f['full'],regions=regions,page=pages[0],caption_page=pages[-1],risk=[],method='review',w=full.width,h=full.height,tw=thumb.width,th=thumb.height,source_digest=d['digest'])
    new.pop('box')
    if describe(d,new,thumb)is None:raise ValueError('low contrast '+f['id'])
    new.update(category=f['category'],kind=f['kind'])
    blobs={'thumb':webp(thumb,81),'full':webp(full,91)}
    for k,data in blobs.items():new[k]=hashlib.sha256(data).hexdigest()[:16]
    new.update(tb=len(blobs['thumb']),bytes=len(blobs['full']))
    return new,blobs

def run(only=()):
    pending={}
    for fid,entry in table('panels.tsv'):
        if only and fid not in only:continue
        if not re.fullmatch('c[a-f0-9]{12}-[A-Za-z0-9_]+',fid):raise ValueError(fid)
        pid=fid.split('-')[0]
        d=read(DATA/'records'/(pid+'.json'))
        f=next(g for g in d['figures']if g['id']==fid)
        path=DATA/'trimmed'/(fid+'.json')
        regions=json.loads(entry)
        if path.exists():
            current=read(path)
            if current.get('trimmed_from')!=f['full']:raise ValueError('conflict '+fid)
            if not current.get('regions'):
                if fid not in only or current.get('method')!='review'or [current.get('page'),*current.get('box',[])]!=regions[-1]:raise ValueError('different final panel '+fid)
                if any(fid==r[0]for name in ('page-crops.tsv','trims.tsv')for r in table(name)):raise ValueError('duplicate crop '+fid)
            elif current['regions']==regions and current['source_digest']==d['digest']:continue
        pending.setdefault(pid,[]).append((d,f,regions))
    for pid,items in pending.items():
        raw=(CACHE/'pdf'/(pid+'.pdf')).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=items[0][0]['digest']:raise ValueError('PDF digest')
        with fitz.open(stream=raw,filetype='pdf')as pdf:
            for d,f,regions in items:
                result,data=compose(d,f,regions,pdf)
                fid=f['id']
                if shutil.disk_usage(ROOT).free<6*2**30+sum(map(len,data.values()))+65536:raise ValueError('reserve')
                for k,blob in data.items():atomic(CACHE/'trim'/k/pid[1:3]/(fid+'.webp'),blob)
                save(DATA/'trimmed'/(fid+'.json'),result)
                print(fid,result['w'],result['h'],result['bytes'],flush=True)

if __name__=='__main__':run(sys.argv[1:])
