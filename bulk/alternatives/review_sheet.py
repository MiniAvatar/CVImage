import sys,math,json,os,hashlib
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
from intake import ROOT,freecheck
def contact(first,count=12):
    freecheck(1024**2)
    docs={x['pid']+'-'+x['number']:x for x in map(json.loads,(ROOT/'all-index.jsonl').read_text(encoding='utf8').splitlines())}
    ledger=list(map(json.loads,(ROOT/'requests.jsonl').read_text(encoding='utf8').splitlines()))
    keys=['c267245bfae31-2']+[x['pid']+'-'+str(x['number'])for x in ledger if x['status']==200 and x.get('number')]
    keys=list(dict.fromkeys(keys))
    choices=keys[first:first+count]
    if not choices:return
    print(first,len(choices),len(keys))
    cols=3
    width,height=405,260
    thumb=Image.new('RGB',(width*cols,height*math.ceil(len(choices)/cols)),(247,247,247))
    draw=ImageDraw.Draw(thumb)
    for path in ('C:/Windows/Fonts/consola.ttf','DejaVuSans.ttf'):
        try:
            font=ImageFont.truetype(path,15)
            break
        except OSError:pass
    else:font=ImageFont.load_default()
    for i,k in enumerate(choices):
        if k not in docs:continue
        fname=ROOT/docs[k]['file']
        if not fname.exists():continue
        im=Image.open(fname).convert('RGBA')
        w,h=im.size
        im.thumbnail((width-12,height-33),Image.Resampling.LANCZOS)
        x,y=(i%cols)*width,(i//cols)*height
        draw.rectangle((x,y,x+width-2,y+height-2),fill='white',outline='#cccccc')
        draw.text((x+9,y+5),f'{first+i:03} {k} {w}x{h}',fill='#122647',font=font)
        thumb.paste(im,(x+(width-im.width)//2,y+25+(height-30-im.height)//2),im.getchannel('A'))
    thumb.save(ROOT/'contact'/'inspection.jpg',quality=88,subsampling=0)
if __name__=='__main__':contact(*(int(a)for a in sys.argv[1:]))
