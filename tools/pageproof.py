import argparse,io,shutil
from shared import *
from frames import render,fitz
from continuations import source
from PIL import Image,ImageDraw
from review import font

def show(a):
    if not re.fullmatch('c[a-f0-9]{12}',a.pid) or not 1<=a.start<=a.end<=a.start+24:raise ValueError('invalid pages')
    if not 6<=a.reserve<=1024 or not 1<=a.max_mib<=62:raise ValueError('budget')
    pid=a.pid
    paper=read(DATA/'records'/(pid+'.json'))
    info=read(CACHE/'proof'/(pid+'.json'))
    cap=a.max_mib*2**20
    file=CACHE/'pdf'/(pid+'.pdf')
    if paper['digest']!=info['sha256'] or info['id']!=pid or info['size']>cap:raise ValueError('receipt')
    if file.resolve()!=file.absolute() or file.is_symlink():raise ValueError('cache')
    def check(extra):
        if shutil.disk_usage(ROOT).free<extra+a.reserve*2**30:raise ValueError('disk reserve')
    check((0 if file.exists() or not a.keep else info['size'])+3*2**20)
    raw=source(info,a.fetch)
    if a.keep and not file.exists():
        check(len(raw)+3*2**20)
        atomic(file,raw)
    with fitz.open(stream=raw,filetype='pdf') as doc:
        w,h=225,304
        count=a.end-a.start+1
        cols=min(5,count)
        canvas=Image.new('RGB',(cols*w,h*((count+cols-1)//cols)),'#d1dae3')
        draw=ImageDraw.Draw(canvas)
        for j,n in enumerate(range(a.start,a.end+1)):
            x,y=w*(j%cols),h*(j//cols)
            pg=doc[n-1]
            scale=min((w-5)/pg.rect.width,(h-21)/pg.rect.height)
            img=render(pg,scale)
            canvas.paste(img,(x,y))
            ids=[]
            for f in paper['figures']:
                if f.get('page')!=n or not f.get('box'):continue
                l,t,r,b=f['box']
                draw.rectangle((x+scale*l,y+scale*t,x+scale*r,y+scale*b),outline='#ce1432')
                ids.append(f['num'])
            draw.text((x+8,y+h-19),'p.'+str(n)+'   '+', '.join(ids),font=font(12),fill='#173155')
        out=io.BytesIO()
        canvas.save(out,format='JPEG',quality=86)
        target=ROOT/'qa'/('pages-'+pid+'-'+str(a.start)+'.jpg')
        if out.tell()>3*2**20 or target.is_symlink():raise ValueError('montage limit')
        check(out.tell())
        atomic(target,out.getvalue())
        print(target.name,out.tell(),len(raw),'bytes',len(doc),'pages',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('pid')
    p.add_argument('start',type=int)
    p.add_argument('end',type=int)
    p.add_argument('--fetch',action='store_true')
    p.add_argument('--keep',action='store_true')
    p.add_argument('--reserve',type=float,default=9)
    p.add_argument('--max-mib',type=int,default=12)
    show(p.parse_args())
