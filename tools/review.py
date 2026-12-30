import argparse,math,random
from collections import Counter
from PIL import Image,ImageDraw,ImageFont,ImageOps
from shared import *

def font(px):
    for path in ('C:/Windows/Fonts/msyh.ttc','DejaVuSans.ttf'):
        try:return ImageFont.truetype(path,px)
        except OSError:pass
    return ImageFont.load_default()

def sheet(items,prefix,cols=4,n=6,width=328,height=186,offset=0,storage=None):
    output=ROOT/'qa'
    output.mkdir(exist_ok=True)
    batch=cols*n
    f=font(13)
    ft=font(11)
    text=[]
    for start in range(0,len(items),batch):
        records=items[start:start+batch]
        img=Image.new('RGB',(width*cols,(height+39)*math.ceil(len(records)/cols)),'#d7dadd')
        draw=ImageDraw.Draw(img)
        for j,(d,r) in enumerate(records):
            x,y=j%cols*width,j//cols*(height+39)
            idx=j+start+1+offset
            draw.rectangle([x+1,y+1,x+width-1,y+height+38],fill='white')
            base=storage or ((CACHE/'trim') if (DATA/'trimmed'/(r['id']+'.json')).is_file() else CACHE)
            with Image.open(base/'thumb'/r['id'][1:3]/(r['id']+'.webp')) as src:
                im=ImageOps.contain(src,(width-12,height-10))
                img.paste(im,(x+(width-im.width)//2,y+(height-im.height)//2))
            bad=' !' if r['risk'] else ''
            name=str(idx)+'    '+d['title'].split(':')[0][:21]+'  ·  '+r['num']+'   '+r['category']+bad
            draw.text((x+7,y+height),name,font=f,fill='#bc4126' if bad else '#102e36')
            draw.text((x+7,y+height+18),r['id']+'   '+r['method']+'   '+str(r['quality'])+(' →'+r['parent'].split('-')[-1] if r.get('parent') else ''),font=ft,fill='#506368')
            text.append('\t'.join([str(idx),r['id'],d['title'],r['category'],r['kind'],r['cap'][:175],','.join(r['risk'])]))
        img.save(output/(prefix+str(start//batch+1)+'.jpg'),quality=91,subsampling=0)
    atomic(output/(prefix+'.tsv'),('\n'.join(text)+'\n').encode())

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('name')
    p.add_argument('--mode',choices=['methods','other','repr','risk','series','all','sample'],default='all')
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--count',type=int,default=120)
    p.add_argument('--cols',type=int,default=4)
    p.add_argument('--rows',type=int,default=6)
    p.add_argument('--width',type=int,default=328)
    p.add_argument('--height',type=int,default=186)
    p.add_argument('--queue',default='data/pilot.jsonl')
    p.add_argument('--only',nargs='*')
    a=p.parse_args()
    docs=[]
    current={p.stem for p in (DATA/'records').glob('*.json')}
    docs_in=({'id':pid} for pid in sorted(current)) if a.queue=='all' else rows(ROOT/a.queue)
    for d in docs_in:
        if d['id'] not in current:continue
        path=DATA/'records'/(d['id']+'.json')
        if not a.only or d['id'] in a.only:docs.append(read(path))
    pairs=[(d,r)for d in docs for r in d['figures']]
    counts=Counter(r['category'] for d,r in pairs)
    print(len(docs),'papers',len(pairs),'figures',sum(len(d['dropped']) for d in docs),'rejected',sum(bool(r['risk']) for d,r in pairs),'risk',sum(bool(r.get('parent')) for d,r in pairs),'siblings')
    print(counts)
    print('MB',round(sum(r['bytes']+r['tb'] for d,r in pairs)/1e6,1),'thumb kB',round(sum(r['tb'] for d,r in pairs)/max(1,len(pairs))/1000,1))
    parents={r['parent'] for d,r in pairs if r.get('parent')}
    if a.mode=='methods':pairs=[(d,r) for d,r in pairs if r['category']=='方法主图']
    if a.mode=='repr':pairs=[(d,r) for d,r in pairs if r['category']=='表征可视化']
    if a.mode=='other':pairs=[(d,r) for d,r in pairs if r['category']!='方法主图' and not r.get('parent')]
    if a.mode=='risk':pairs=[(d,r) for d,r in pairs if r['risk']]
    if a.mode=='series':pairs=[(d,r) for d,r in pairs if r['id'] in parents or r.get('parent')]
    if a.mode=='sample':random.Random(261229).shuffle(pairs)
    if a.mode in ['methods','other','repr']:pairs.sort(key=lambda item:-item[1]['quality'])
    print('eligible',len(pairs))
    sheet(pairs[a.start:a.start+a.count],a.name,a.cols,a.rows,a.width,a.height,a.start)
