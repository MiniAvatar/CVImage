import argparse
from collections import defaultdict
from shared import *
from frames import render,fitz
from PIL import ImageDraw

def sheets(collection):
    for pid,ids in collection.items():
        pdf=CACHE/'pdf'/(pid+'.pdf')
        if not pdf.is_file():continue
        d=read(DATA/'records'/(pid+'.json'))
        if hashlib.sha256(pdf.read_bytes()).hexdigest()!=d['digest']:raise ValueError('digest '+pid)
        with fitz.open(pdf) as doc:
            for f in d['figures']:
                fid=f['id']
                if fid not in ids:continue
                x,y,r,b=f['box']
                page=doc[f['page']-1]
                lo=max(0,int(y-160))
                hi=min(int(page.rect.height),int(b+41))
                im=render(page,1,(0,lo,page.rect.width,hi))
                draw=ImageDraw.Draw(im)
                for j in range(0,int(page.rect.width),40):
                    draw.text((j,0),str(j),fill='#1853b1')
                    draw.line((j,11,j,14),fill='#1853b1')
                for j in range(lo-lo%20+20,hi,20):
                    draw.text((2,j-lo-7),str(j),fill='#1853b1')
                    draw.line((21,j-lo,27,j-lo),fill='#1853b1')
                draw.rectangle((x,y-lo,r,b-lo),outline='#de3556',width=1)
                im.save(ROOT/'qa'/('frame-'+fid+'.png'))
                print(fid,'current',f['box'])
                for row in page.get_text('blocks'):
                    a,t,c,u,txt=row[:5]
                    if u>lo and t<b and u>=y-75 and min(r,c)-max(x,a)>5 and t<y+5:print([round(v,1) for v in row[:4]],clean(txt)[:55])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('ids',nargs='+')
    p.add_argument('--queue')
    a=p.parse_args()
    docs=defaultdict(list)
    for fid in a.ids:
        if not re.fullmatch('c[0-9a-f]{12}-[A-Za-z0-9_]+',fid):raise ValueError(fid)
        docs[fid.split('-')[0]].append(fid)
    if a.queue:
        if not re.fullmatch('[a-z0-9_-]+',a.queue):raise ValueError(a.queue)
        todo=[]
        for pid in docs:
            if (CACHE/'pdf'/(pid+'.pdf')).exists():continue
            d=read(DATA/'records'/(pid+'.json'))
            proof=read(CACHE/'proof'/(pid+'.json'))
            if d.get('subset') or proof['sha256']!=d['digest']:raise ValueError(pid)
            todo.append(dict(id=pid,pdf=proof['url'],digest=proof['sha256']))
        dump(DATA/(a.queue+'.jsonl'),todo)
        print('restore',len(todo))
    sheets(docs)
