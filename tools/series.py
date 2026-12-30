import re
import numpy as np

skip={'of','the','and','for','on','to','with','in','at','are','is','from','by','our','as','more','a','we','this','an','it','results','present','show','example','examples','figure','fig','visualization','visual','comparisons','comparison','qualitative','different','using'}
def tokens(text):
    return set(re.findall(r'[a-z]{2,}',text.lower()))-skip

def cosine(a,b):
    return float(np.multiply(a,b).sum()/(np.linalg.norm(a)*np.linalg.norm(b)+1e-8))

def similarity(f,g,x,y):
    r1,r2=f['w']/f['h'],g['w']/g['h']
    ratio=min(r1,r2)/max(r1,r2)
    if ratio<.83 or f['category']=='方法主图' or g['category']=='方法主图':return 0
    a,b=tokens(f['cap']),tokens(g['cap'])
    text=len(a&b)/max(len(a|b),1)
    same=f['category']==g['category']
    lead=lambda s:re.sub(r'^(?:figure|fig\.?)\s*[a-z0-9.\-:]+\s*','',s.casefold())[:26]
    template=lead(f['cap'])==lead(g['cap']) and len(lead(f['cap']))>14
    if not same and not template and text<.59:return 0
    common=cosine(x,y)
    profile=min(cosine(x.mean(0),y.mean(0)),cosine(x.mean(1),y.mean(1)))
    similar=common>.94 and profile>.97 and ratio>.95 and (text>.16 or template)
    similar|=text>=.52 and profile>.85 and (common>.57 or template)
    similar|=template and ratio>.91 and profile>.88 and common>.63
    similar|=same and text>.25 and ratio>.95 and common>.78 and profile>.93 and len(a&b)>=4
    if not similar:return 0
    return round((text+ratio+common+profile)*.25,3)

def cluster(figs,descs):
    heads=[]
    for f in sorted(figs,key=lambda x:-x['quality']):
        choices=[(similarity(f,g,descs[f['id']],descs[g['id']]),g['id']) for g in heads]
        best=max(choices,default=(0,''))
        if best[0]:
            f['parent']=best[1]
            f['similarity']=best[0]
        else:heads.append(f)
