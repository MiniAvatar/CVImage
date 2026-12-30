import gzip,io
from shared import *
from PIL import Image
import numpy as np

base=ROOT/'materials'
path=CACHE/'material-layout.json.gz'

def tone(z):
    ids=np.int32(z[:,:,0]//16)*256+np.int32(z[:,:,1]//16)*16+z[:,:,2]//16
    mask=ids==np.bincount(ids.ravel()).argmax()
    return mask,np.median(z[mask],axis=0)

def breaks(ink,axis):
    edges=ink.mean(axis=axis)
    w=len(edges)
    limit=.018 if not axis else .008
    spans=np.where(np.diff(np.r_[False,edges<limit,False].astype('i1')))[0].reshape(-1,2)
    candidates=[]
    for a,b in spans:
        if (a+b)<w*.26 or (a+b)>w*1.74 or (b-a)<max(4,w*(.017 if not axis else .048)):continue
        before=edges[max(0,a-w//7):a]
        after=edges[b:b+w//7]
        if min(before.size,after.size)==0 or min(before.mean(),after.mean())<.058:continue
        candidates.append((b-a,int(round(50*(a+b)/w))))
    chosen=[]
    for width,center in sorted(candidates,reverse=True):
        if all(abs(center-x)>14 for x in chosen):chosen.append(center)
        if len(chosen)==3:break
    return sorted(chosen)

def located_colors(palette,z):
    hits=[]
    h,w=z.shape[:2]
    for label in palette:
        if not re.fullmatch('#[0-9A-Fa-f]{6}',label):continue
        x=np.array(list(bytes.fromhex(label[1:])),dtype='i2')
        if int(x.max()-x.min())<37:continue
        mask=np.max(np.abs(z-x),axis=2)<23
        ys,xs=np.where(mask)
        if len(xs)<w*h*.001:continue
        fy,fx=ys/h,xs/w
        position=''
        if (fy<.24).mean()>.74:position='上方'
        elif (fy>.74).mean()>.74:position='下方'
        elif (fx<.37).mean()>.73:position='左侧'
        elif (fx>.63).mean()>.73:position='右侧'
        elif ((fx>.31)&(fx<.69)).mean()>.78:position='中部'
        if position and all(p!=position for _,p,_ in hits):
            hits.append((len(xs),position,label))
    return [(pos,label)for n,pos,label in sorted(hits,reverse=True)[:2]]

def guide(image,palette):
    image.thumbnail((460,400),Image.Resampling.BILINEAR)
    rgb=np.asarray(image,dtype='i2')[:,:,:3]
    h,w=rgb.shape[:2]
    mask,bg=tone(rgb)
    cues=[]
    if mask.mean()>.21:
        if bg.mean()>235:cues.append('底色以白色或近白色为主')
        elif bg.mean()<66:cues.append('主底色偏深')
        else:cues.append('大面积底色接近 #%02X%02X%02X'%tuple(map(int,bg)))
        ink=np.max(np.abs(rgb-bg),axis=2)>28
        vertical=breaks(ink[int(h*.19):int(h*.9),:],0)
        horizontal=breaks(ink[:,int(w*.04):int(w*.96)],1)
        if vertical:cues.append('距左缘约 '+'、'.join(str(x)+'%' for x in vertical)+' 处有较宽的纵向留白')
        if horizontal:cues.append('距上缘约 '+'、'.join(str(x)+'%'for x in horizontal)+' 处有明显横向间隔')
    colors=located_colors(palette,rgb)
    if colors:cues.append('，'.join(c+' 集中在'+p for p,c in colors))
    return '。'.join(cues)+'。' if cues else ''

def run():
    existing=json.loads(gzip.decompress(path.read_bytes()))if path.exists()else {}
    result={}
    for row in rows(base/'ready.jsonl'):
        for frame in row['pages']:
            origin=base/frame['path']
            if origin.suffix!='.webp' or origin.resolve()!=origin.absolute() or not origin.is_relative_to(base):raise ValueError('source file')
            raw=origin.read_bytes()
            code=hashlib.sha256(raw).hexdigest()[:16]
            if code in existing:
                result[code]=existing[code]
                continue
            with Image.open(io.BytesIO(raw))as im:
                if im.size!=(frame['w'],frame['h']) or im.format!='WEBP':raise ValueError('frame dimensions')
                result[code]=guide(im.convert('RGB'),frame['palette'])
    packed=gzip.compress(pack(result).encode(),mtime=0)
    if len(packed)>768*1024:raise ValueError('guide size')
    atomic(path,packed)
    print('frames',len(result),'with guides',sum(bool(v)for v in result.values()),'bytes',len(packed))

if __name__=='__main__':run()
