from collections import Counter,defaultdict
from dataclasses import dataclass,replace
import math,re,unicodedata
import numpy as np
import pymupdf as fitz
from PIL import Image
from shared import clean

FIG=re.compile(r'^(?:(?:supplement(?:al|ary)?|appendix|extended data)\s+)?(?:fig(?:ure)?\.?|fig\.)\s*((?:[A-Z]{1,2}[.\-]?)?\d{1,3}(?:\.\d{1,2})?|[A-Z])\s*(?:[.:：|–—]\s*|\s+-\s+|$)',re.I)
OTHER=re.compile(r'^(?:(?:tab(?:le)?\.?|algorithm|listing)\s*[a-z]?\d+[.:]|table\s+[ivxlcdm]{1,8}(?:\b|[.:])|table\s+\d+$|algorithm\s+\d+\s+[A-Z])',re.I)
PART=re.compile(r'^\s*[\[(][a-j0-9ivx]+[\])]',re.I)
PLAIN=re.compile(r'^(?:fig(?:ure)?\.?)\s*((?:[A-Z][.\-]?)?\d{1,3})\s+(?=\S)',re.I)
EMPHASIS=re.compile(r'bold|cmbx|sfbx|[-._]bd\b|black|heavy|semibold|NanumSquare(?:_ac)?EB\b',re.I)

@dataclass
class Line:
    block:int
    x:float
    t:float
    r:float
    b:float
    y:float
    s:float
    font:str
    text:str
    marked:bool

    @property
    def width(self):
        return self.r-self.x

def lines_for(page):
    text=page.get_text('dict',flags=fitz.TEXT_PRESERVE_WHITESPACE|fitz.TEXT_MEDIABOX_CLIP|fitz.TEXT_USE_CID_FOR_UNKNOWN_UNICODE)
    result=[]
    for i,b in enumerate(text['blocks']):
        for l in b.get('lines',()):
            if l['dir'][0]<.98:continue
            spans=l['spans']
            t=clean(unicodedata.normalize('NFKC',''.join(s['text'] for s in spans)).replace('\u200b',''))
            if not t:continue
            x,y,u,v=l['bbox']
            if u<0 or x>=page.rect.width or y<0 or v>page.rect.height or v-y>82:continue
            main=max(spans,key=lambda s:len(s['text'].strip()))
            lead=next((s for s in spans if s['text'].strip()),main)
            marked=bool(lead.get('flags',0)&16 or EMPHASIS.search(lead['font']))
            result.append(Line(i,x,y,u,v,main['origin'][1],main['size'],main['font'],t,marked))
    return result

def layout(pages,w):
    body=[l for ls in pages[:9] for l in ls if 7<=l.s<=13 and l.width>w*.26 and len(l.text)>31 and l.text.count(' ')>=4]
    if not body:return w*.095,w*.905,w/2,True,10,''
    font,size=Counter((l.font,round(l.s,1)) for l in body).most_common(1)[0][0]
    samples=[l for l in body if l.font==font and abs(l.s-size)<.6]
    left=[l.x for l in samples if l.x<w*.36]
    right=[l.r for l in samples if l.r>w*.61]
    starts=[l.x for l in samples if w*.478<l.x<w*.6]
    ends=[l.r for l in samples if w*.4<l.r<w*.521]
    x=float(np.percentile(left,10)) if left else w*.09
    r=float(np.percentile(right,90)) if right else w*.91
    two=min(len(starts),len(ends))>len(samples)*.12
    mid=(float(np.median(starts))+float(np.median(ends)))/2 if two else (x+r)/2
    return x,r,mid,two,size,font

def anchors(doc):
    lookup=defaultdict(list)
    try:names=doc.resolve_names()
    except Exception:return lookup
    for name,d in names.items():
        if not re.match(r'(?i)^(?:figure|fig|subfigure)(?:\*?\.|:)',name):continue
        page=d.get('page',-1)
        target=d.get('to')
        if not target or not 0<=page<len(doc):continue
        x,y=target
        y=doc[page].rect.height-y
        if y>15:lookup[page].append((x,y,name))
    return lookup

def label(line):
    if re.match(r'(?i)^fig(?:ure)?s\.?\s*(?:$|\d|[.,:])',line.text):return
    return FIG.match(line.text) or (PLAIN.match(line.text) if line.marked else None)

def caption_lines(ls):
    pending=[]
    linked={}
    for line in ls:
        original=line.block
        if original in linked:line=replace(line,block=linked[original])
        if pending:
            prev=pending[-1]
            size=max(prev.s,line.s)
            gap=line.x-prev.r
            if prev.block!=line.block and 5.7<=size<=15 and -.58*size<gap<.44*size and abs(prev.y-line.y)<size*.41 and prev.x+2<line.x and line.r>prev.r and not (label(line) or OTHER.match(line.text)):
                main=line if prev.s<.8*line.s else prev
                joiner='' if gap<.65 or prev.text.endswith(('′','^','_')) else ' '
                if prev.block!=original and (label(prev) or prev.block in linked.values()):
                    linked[original]=prev.block
                pending[-1]=Line(prev.block,prev.x,min(prev.t,line.t),line.r,max(prev.b,line.b),main.y,main.s,main.font,prev.text+joiner+line.text,prev.marked)
                continue
        pending.append(line)
    return pending

def captions(ls):
    result=[]
    if not any(label(l) for l in ls):return result
    ls=caption_lines(ls)
    bare=Counter(l.block for l in ls if re.fullmatch(r'(?i)fig(?:ure)?\.?\s*[a-z]?\d{1,3}',l.text))
    for i,l in enumerate(ls):
        if l.s<5.8 or l.s>15 or l.y<28:continue
        if bare[l.block]>=4:continue
        m=label(l)
        if not m:continue
        num=m[1].upper().strip('.')
        tail=l.text[m.end():]
        if not tail and l.text.endswith(num) and len(l.text.split())>2:continue
        neighbors=[b for b in ls if b.block==l.block and b is not l and b.s>4]
        if any(4<l.y-b.y<1.6*l.s and abs(b.s-l.s)<.35 and b.font==l.font and b.width>103 and len(b.text)>24 and b.x<=l.x+14 and b.r>=l.x+50 and not PART.match(b.text) for b in neighbors):continue
        kept=[l]
        for b in neighbors:
            if b.y<l.y-2 or b.y-l.y>165 or b.x<l.x-23:continue
            if label(b) or OTHER.match(b.text):continue
            if abs(b.y-l.y)<2 and b.x<l.r-1:continue
            if not (.58*l.s<=b.s<=1.23*l.s):continue
            kept.append(b)
        kept.sort(key=lambda b:(round(b.y/3),b.x))
        if max(b.r for b in kept)-l.x>140:
            for _ in range(4):
                last=kept[-1]
                if last.text.endswith(('.','?','!','.)','.]')):break
                continuation=[b for b in ls if b.block!=l.block and b not in kept and .8*l.s<b.y-last.y<1.48*l.s and abs(b.x-l.x)<2.2 and abs(b.s-l.s)<.4 and b.r<=max(k.r for k in kept)+4 and len(b.text)>6 and not (label(b) or OTHER.match(b.text) or PART.match(b.text))]
                if len(continuation)!=1:break
                if last.text.endswith((')',']')) and (last.width<.84*max(t.width for t in kept) or not continuation[0].text[0].islower()):break
                kept.append(continuation[0])
        txt=' '.join(b.text for b in kept)
        txt=re.sub(r'(?<=[a-z])-\s+(?=[a-z])','',txt)
        if re.match(r'(?i)^fig(?:ure)?\.?\s+\d+\s+fig(?:ure)?[.-]?\s*$',txt):continue
        if len(txt)<11 and not re.search('[.:]',l.text):continue
        result.append(dict(num=num,cap=txt[:1800],x=l.x,r=max(b.r for b in kept),end=max(b.b for b in kept),y=l.y,top=max(l.t,l.y-l.s*.92),s=l.s,block=l.block))
    return result

def window(c,ls,peers,lay,w):
    left,right,mid,two,fs,font=lay
    x,r,y=c['x'],c['r'],c['y']
    a,b=max(25,left-13),min(w-25,right+13)
    both=x+3<mid<r-3
    near=[q for q in ls if y-3<=q.y<=c['end']+1 and q.block!=c['block'] and len(q.text)>6 and q.s>6 and q.width>24]
    if not both:
        if r<mid+4 and (two or any(t.x>=mid for t in near) or any(t['x']>=mid-3 and abs(y-t['y'])<60 for t in peers)):
            b=mid-.7
        if x>mid-4 and (two or any(t.r<=mid for t in near) or any(t['r']<=mid+3 and abs(y-t['y'])<60 for t in peers)):
            a=mid+.7
        if not two and abs(.5*(x+r)-mid)>62:
            if x>mid+4:a=mid+.7
            if r<mid-4:b=mid-.7
    if not two:
        right_near=[q.x for q in near if q.x>=r-2]
        left_near=[q.r for q in near if q.r<=x+2]
        if right_near:b=min(b,(r+min(right_near))/2)
        if left_near:a=max(a,(x+max(left_near))/2)
        if not both and r<mid+5 and right_near and min(right_near)>r+10:b=min(w-20,min(right_near)-1)
        if not both and x>mid-5 and left_near and max(left_near)<x-10:a=max(20,max(left_near)+1)
    return max(19,min(a,x-1)),min(w-19,max(b,r+1))

def render(page,scale,box=None,gray=False):
    pm=page.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=fitz.Rect(box) if box else None,colorspace=fitz.csGRAY if gray else fitz.csRGB,alpha=False,annots=False)
    return Image.frombytes('L' if gray else 'RGB',(pm.width,pm.height),pm.samples)

def gaps(mask):
    return np.flatnonzero(np.diff(np.r_[0,mask,0])).reshape(-1,2)

def panel_top(page,left,right,above,bottom):
    rects=[]
    for mode,(x,y,u,v),*_ in page.get_bboxlog():
        if mode!='fill-path' or u-x<(right-left)*.65 or v-y<8:continue
        if x<left-3 or u>right+3 or y<above-2 or v>bottom+1:continue
        rects.append((x,y,u,v))
    if not rects:return None
    x,top,u,end=max(rects,key=lambda r:r[3])
    if not 0<bottom-end<23:return None
    for l,y,r,t in sorted(rects,key=lambda r:-r[1]):
        if abs(x-l)<4 and abs(u-r)<4 and -1<top-t<12 and y<top:top=y
    if end-top<52:return None
    return top

def below_table(page,ls,spaces,a,b,start,bottom):
    labels=[l for l in ls if l.y>start-72 and l.y<bottom-34 and l.x<b-18 and l.r>a+18 and (OTHER.match(l.text) or l.marked and re.match(r'(?i)^tab(?:le)?\.?\s*[a-z]?\d+\s',l.text))]
    if not labels:return start
    title=max(labels,key=lambda l:l.y)
    rules=sorted(v for mode,(x,y,r,v),*_ in page.get_bboxlog() if mode in ('stroke-path','fill-path') and min(b,r)-max(a,x)>max(67,(b-a)*.31) and (a-8<x and r<b+8 or r-x>(b-a)*1.15) and 0<=v-y<2.5 and start-4<y<bottom-27)
    before=[v for v in rules if v<title.t]
    if len(before)>=2 and title.t-before[-1]<27 and before[-1]-before[0]>15:
        gaps_below=[(i,j) for i,j in spaces if title.y-1<i<title.y+72 and j-i>5 and j<bottom-22]
        if gaps_below:return max(start,.5*sum(gaps_below[0]))
    after=[v for v in rules if v>title.y]
    if len(after)<2 or after[0]>title.y+77:return start
    for v in after[1:]:
        if v-after[0]<18:continue
        cuts=[(i,j) for i,j in spaces if -.9<=i-v<=3.5 and j-i>=6.2 and j<bottom-20]
        if cuts:return max(start,.5*sum(cuts[0]))
    return start

def widen(ink,z,limits,top,bottom,c,peers,ls,lay):
    a,b=limits
    left,right,mid,two,fs,font=lay
    y0,y1=round(top*z),round(bottom*z)
    if y1-y0<22*z:return a,b
    region=ink[y0:y1]
    width=region.shape[1]/z
    profile=region.sum(axis=0)
    channels=[(i/z,j/z) for i,j in gaps(profile==0) if j-i>=3*z]
    if b-a>=(right-left)*.81:
        if not c['x']<mid<c['r']:return a,b
        for side,pos in ((-1,a),(1,b)):
            u=round(pos*z)
            if u<5 or u>len(profile)-5 or np.count_nonzero(profile[u-4:u+5])<6:continue
            if region[:,u-3:u+4].any(axis=1).mean()<.045:continue
            outer=[i if side>0 else j for i,j in channels if (i-pos)*side>0 and (j-pos)*side>0]
            if not outer:continue
            stop=min(outer,key=lambda p:abs(p-pos))
            if abs(stop-pos)>width*.115:continue
            if side<0:a=max(2,min(a,stop-2.5))
            else:b=min(width-2,max(b,stop+2.5))
        return a,b
    for side in (-1,1):
        pos=a if side<0 else b
        if abs(pos-mid)>width*.17:continue
        if side<0 and c['x']<mid-5 or side>0 and c['r']>mid+5:continue
        if abs(pos-mid)<6:
            opposite=two and any(q is not c and top<q['y']<bottom+59 and (q['r']<mid+4 if side<0 else q['x']>mid-4) for q in peers)
            table=any(top-12<l.y<bottom-16 and (OTHER.match(l.text) or l.marked and re.match(r'(?i)^tab(?:le)?\.?\s*[a-z]?\d+\s',l.text)) and (l.r<mid+4 if side<0 else l.x>mid-4) for l in ls)
            if opposite or table:
                gaps_mid=[(i/z,j/z) for i,j in gaps(profile<=max(1,round((y1-y0)*.014))) if j-i>=4*z and i/z<mid+6 and j/z>mid-6 and i/z>mid-32 and j/z<mid+32]
                boundary=min((.5*(i+j) for i,j in gaps_mid),key=lambda v:abs(v-mid),default=pos)
                if opposite or gaps_mid:
                    if side<0:a=min(c['x']-1,boundary)
                    else:b=max(c['r']+1,boundary)
                    continue
        u=round(pos*z)
        if np.count_nonzero(region[:,max(0,u-4):u+4].any(axis=1))<max(3,(y1-y0)*.009):continue
        outside=[(i,j) for i,j in channels if (i-pos)*side>-.5 and (j-pos)*side>-.5 and min(abs(i-pos),abs(j-pos))<width*.19]
        if outside:
            i,j=min(outside,key=lambda s:min(abs(s[0]-pos),abs(s[1]-pos))-.6*min(12,s[1]-s[0]))
            boundary=(i+j)*.5
        else:boundary=left-6 if side<0 else right+6
        neighbors=[l for l in ls if l.block!=c['block'] and top<l.y<c['end']+3 and len(l.text)>25 and l.width>98 and (l.font==font and abs(fs-l.s)<1 or OTHER.match(l.text))]
        if side>0:
            if any(q['x']>=pos-2 and top<q['y']<c['end']+14 for q in peers if q is not c):continue
            nearest=min([l.x-1 for l in neighbors if l.x>pos]+[right+8])
            b=max(b,min(boundary,nearest))
        else:
            if any(q['r']<=pos+2 and top<q['y']<c['end']+14 for q in peers if q is not c):continue
            nearest=max([l.r+1 for l in neighbors if l.r<pos]+[left-8])
            a=min(a,max(boundary,nearest))
    return a,b

def separate_frame(ink,z,left,top,right,bottom,method):
    x,y,r,b=[max(0,round(v*z)) for v in (left,top,right,bottom)]
    area=ink[y:b,x:r]
    rr=np.flatnonzero(area.sum(axis=1)>1)
    cc=np.flatnonzero(area.sum(axis=0)>1)
    if not len(rr) or not len(cc):return
    if rr[-1]-rr[0]<42*z or cc[-1]-cc[0]<88*z:return
    density=area.mean()
    if not .017<density<.98:return
    rect=[max(left,(x+cc[0])/z-2.6),max(top,(y+rr[0])/z-2.6),min(right,(x+cc[-1]+1)/z+2.6),min(bottom,(y+rr[-1]+1)/z+2.6)]
    return dict(box=[round(float(v),2) for v in rect],method=method,risk=[],ink=round(float(density),3))

def lateral(c,peers,ls,lay,refs,ink,z,images):
    left,right,mid,two,fs,font=lay
    if two:return
    width=right-left
    x,y,end=c['x'],c['top'],c['end']
    if x<mid-.13*width or c['r']-x<80:return
    for i,j,r,b in images:
        if abs(i-left)>9 or r>x-3 or r<x-38 or r-i<width*.36 or b-j<60:continue
        if not j+12<y<end<b-6 or c['r']<right-21:continue
        if any(abs(q['top']-y)<32 and q is not c and q['x']<r for q in peers):continue
        obj=separate_frame(ink,z,left-4,max(23,j-3),min(x-1,r+4),b+2,'side-caption')
        if obj and obj['box'][1]<y and obj['box'][3]>end:
            c['end']=max(end,obj['box'][3])
            return obj
    if x>mid+.044*width and end-y>=33 and c['r']>right-18:
        ahead=[ay for ax,ay,k in refs if ax<x-90 and abs(ax-left)<13 and y-45<ay<y+4 and k.startswith('figure.caption.')]
        if ahead:
            start=max(ahead)
            vertical=ink[round(start*z):round(end*z)].sum(axis=0)
            cuts=[(i+j)/(2*z) for i,j in gaps(vertical==0) if x-22<i/z<x-1 and x-3<=j/z<x+9 and j-i>=3*z]
            if cuts:
                split=max(cuts)
                profile=ink[:,round((left-4)*z):round(split*z)].sum(axis=1)
                ends=[i/z for i,j in gaps(profile==0) if end-15<i/z<end+55 and j-i>=7*z]
                if ends and not any(l.x<split-5 and l.r>left+10 and l.width>105 and len(l.text)>28 and l.font==font and l.s>=fs-.5 and start<l.y<min(ends) for l in ls):
                    obj=separate_frame(ink,z,left-4,start,split,min(ends)+2,'side-caption')
                    if obj and obj['box'][3]>end-16 and obj['box'][1]<y+7 and obj['box'][2]>split-35:return obj
    tables=[l for l in ls if OTHER.match(l.text) and l.x<left+18 and y-365<l.y<y-42 and l.r<x-2]
    for t in sorted(tables,key=lambda l:-l.y):
        edge=max(q.r for q in ls if q.block==t.block)
        if edge>x-2 or edge<left+.28*width or edge>mid+.16*width:continue
        if any(q is not c and t.y<q['y']<y for q in peers):continue
        bottom=y-1
        channels=ink[round(t.t*z):round(bottom*z)].sum(axis=0)
        gaps_x=[(i/z,j/z) for i,j in gaps(channels==0) if edge-5<i/z<edge+14 and j-i>=3.5*z and j/z<mid+.17*width and x-15<j/z<x+14]
        if not gaps_x:continue
        a=sum(gaps_x[0])/2
        profile=ink[:,round(a*z):round((right+3)*z)].sum(axis=1)
        spaces=[j/z for i,j in gaps(profile==0) if t.t-48<j/z<t.y+8 and j-i>5*z]
        if not spaces:continue
        top=max(spaces)-2
        if any(l.x>a and l.width>90 and len(l.text)>22 and l.font==font and l.s>=fs-.7 and top<l.y<bottom for l in ls):continue
        obj=separate_frame(ink,z,a,top,right+3,bottom,'beside-table')
        if obj and obj['box'][3]>bottom-36 and obj['box'][0]<a+25 and obj['box'][2]>right-20:return obj

def tiled_start(c,images,ls,above,bottom,a,b):
    candidates=[(x,y,r,v) for x,y,r,v in images if x>=a-5 and r<=b+5 and y>=above-1 and v<=bottom+2 and min(r-x,v-y)>31]
    if len(candidates)<8 or max(v for x,y,r,v in candidates)<bottom-22:return
    rows=[]
    for box in sorted(candidates,key=lambda p:-p[1]):
        if rows and rows[-1][0][1]-box[3]>78:break
        if not rows or abs(rows[-1][0][1]-box[1])>4:rows.append([])
        rows[-1].append(box)
    if len(rows)<3 or min(map(len,rows))<2:return
    if max(map(len,rows))>2*min(map(len,rows)):return
    y0=min(p[1] for p in rows[-1])
    labels=[l for l in ls if y0-59<l.y<bottom and a<l.x<b and l.width<(b-a)*.56]
    if not sum(l.text.startswith(('...','…')) for l in labels)>=3:return
    if any(l.width>(b-a)*.65 and len(l.text)>30 and y0<l.y<bottom for l in ls):return
    heads=[l.t for l in labels if y0-59<l.y<y0+1 and (l.text.startswith(('...','…')) or re.search(r'\b(?:CFG|Ours|Input|Prompt|GT)\b',l.text,re.I))]
    return max(above,min([y0]+heads)-2)

def frame(page,c,peers,ls,lay,refs,images,ink,z):
    w,h=page.rect.width,page.rect.height
    alternative=lateral(c,peers,ls,lay,refs,ink,z,images)
    if alternative:return alternative,None
    a,b=window(c,ls,peers,lay,w)
    inline=[q for q in peers if q is not c and (abs(q['y']-c['y'])<8 or abs(q['y']-c['y'])<20 and abs(q['end']-c['end'])<12)]
    dividers=[]
    for q in inline:
        if q['r']<=c['x']+1:dividers.append((-1,(q['r']+c['x'])/2))
        if q['x']>=c['r']-1:dividers.append((1,(c['r']+q['x'])/2))
    if dividers:
        a=max([lay[0]-10]+[pos for side,pos in dividers if side<0])
        b=min([lay[1]+10]+[pos for side,pos in dividers if side>0])
    fs,font=lay[4:]
    bottom=c['top']-.35
    if b-a<(lay[1]-lay[0])*.69 and not dividers:
        whole=[x for mode,x,*_ in page.get_bboxlog() if mode in ('fill-path','fill-image') and lay[0]-18<x[0]<a+68 and x[2]<lay[1]+18 and x[2]-x[0]>(lay[1]-lay[0])*.70 and x[3]-x[1]>34 and -2<bottom-x[3]<28 and x[1]>24]
        beside=any(abs(l.s-fs)<.7 and l.font==font and l.width>125 and len(l.text)>20 and bottom-92<l.y<bottom and (l.r<a or l.x>b) for l in ls)
        if whole and not beside and not any(q is not c and min(r[1] for r in whole)<q['y']<c['end']+12 for q in peers):
            a,b=lay[0]-7,lay[1]+7
    earlier=[q['end'] for q in peers if q['end']<bottom-7 and min(q.get('right',q['r']),b)-max(q.get('left',q['x']),a)>12]
    start=max([h*.058]+earlier)+.6
    valid=[(x,y,k) for x,y,k in refs if start-4<y<bottom-16 and a-6<x<b-2]
    if (inline or b-a<w*.49) and not valid and not lay[3]:
        valid=[(x,y,k) for x,y,k in refs if start-4<y<bottom-16 and x<=b and k.startswith('figure.caption.')]
    targets=[y for x,y,k in valid if 'caption' in k or '*' in k]
    target=max(targets) if targets else 0
    relevant=[l for l in ls if l.y<bottom-1 and l.y>start-2 and min(b,l.r)-max(a,l.x)>min(15,l.width*.58) and l.s>5.5 and l.block!=c['block']]
    real=[]
    embedded=set()
    if sum(1 for x,y,r,v in images if v-y>15 and r-x>18 and x>a-9 and r<b+9 and start-3<y<v<bottom+2)>=2:
        embedded={l.block for l in relevant if l.font!=font and re.match(r'(?i)^(?:(?:input|edited|original|source|target|positive|negative|text|editing|image)\s+)?(?:prompt|question|instruction|answer|caption)\s*[：:]',l.text)}
    labels=[l for l in relevant if l.font!=font and len(l.text)<=48 and l.s<fs*1.45 and any(x<=l.r+2 and r>=l.x-2 and r-x>18 and v-y>14 and 0<y-l.y<14 for x,y,r,v in images)]
    labels=[l for l in labels if embedded or any(l is not b and abs(l.y-b.y)<3.5 and abs(l.x-b.x)>30 for b in labels)]
    for l in relevant:
        if l.block in embedded and l.font!=font or l in labels:continue
        if PART.match(l.text) and len(l.text)<82:continue
        if l.text.startswith(('#','No. of')) or l.width<126 and re.search(r'(?:\([^()]{1,12}\)|\[.+\])$',l.text) and not re.search(r'^(\d+\.|Table)',l.text):continue
        reg=l.font==font and abs(l.s-fs)<.8
        para=l.text.count(' ')>=3 and len(l.text)>23 and l.width>min(145,.6*(b-a)) and l.s>=fs*.84
        margin=l.x<lay[0]+10 or lay[3] and lay[2]<l.x<lay[2]+22
        head=(l.s>=fs*1.06 and len(l.text)>4 or 'Bold' in l.font and l.s>=fs and len(l.text)>9) and (margin or l.y<.24*h and (len(l.text)>32 or l.s>fs*1.35 or page.number==0))
        affiliation=page.number==0 and l.y<h*.47 and re.search(r'@|github\.com|^https?://|(?:university|institute of|laborato(?:ry|ries)|univ\. |school of|corresponding author|equal contribution)\b',l.text,re.I) and l.width>66
        heading=abs(l.x-lay[0])<4 and re.match(r'^(?:[A-Z]|\d{1,2}(?:\.\d{1,2}){1,2})$',l.text) and l.s>fs*.93 and any(abs(q.y-l.y)<2 and l.r<q.x<l.r+30 and len(q.text)>5 and (q.text.isupper() or q.s>fs*1.08 and q.text[0].isupper()) for q in ls)
        running=l.y<h*.112 and len(l.text)>20 and l.s>6.5 and (margin or l.y<h*.085 or len(l.text)>34 or page.number==0)
        if para or head or reg and len(l.text)>9 and l.width>35 or OTHER.match(l.text) or running or affiliation or heading:real.append(l)
    method='text'
    if target and (re.search(r'prompt|instruct|dialog|template|example|question|case study',c['cap'],re.I) or sum(l.y>target+5 and l.font==font and len(l.text)>38 and l.s>fs*.93 for l in real)<=2):
        start=max(start,target-.4)
        method='anchor'
    else:
        if real:start=max(start,max(l.y+min(3,l.s*.245) for l in real))
        subs=[y for x,y,k in valid if k.startswith('subfigure')]
        if subs and min(subs)<start and min(subs)>start-65:
            start=min(subs)
            method='subpanel'
    if method=='text' and real and (bottom-start<180 or page.number>=8) and re.search(r'caption|grounding|detection|compari|segmentation|question|answer|example|prompt|dialog|reason|output|gpt|conversat|instruction|extract|model response|choices?:|ground truth|response',c['cap']+' '+' '.join(l.text for l in real),re.I):
        panel=panel_top(page,a,b,max([h*.058]+earlier),bottom)
        if panel and panel+2<start:
            method='panel'
            start=panel-1.8
            titles=[l.t for l in ls if panel-13<l.t<panel+3 and l.x>a and l.r<b and l.width<.85*(b-a) and len(l.text)>3 and l.s>=7]
            if titles:start=min(start,min(titles)-2)
    for x,y,r,t in images:
        if x<a-6 or r>b+6 or r-x<24 or t>bottom+3 or t-y<17:continue
        if method=='anchor' and 4<start-y<65 and y>max(earlier+[39]) and y<start<t-12 and r-x>(b-a)*.59 and t>bottom-23:
            if not any(l.font==font and len(l.text)>24 and y<l.y<start for l in real):start=y-2
        if method not in ('anchor','panel') and y+2<start<t-5 and y>max(earlier+[23]) and not any(y<l.y<start+1 and l.font==font and l.s>fs*.94 and len(l.text)>14 for l in real):
            start=y-1
            method='image'
    if start<h*.064 and page.number>0:
        upper=[l.b for l in ls if h*.02<l.y<start-4 and l.s>=6 and len(l.text)>18 and l.x<b and l.r>a]
        floor=max([h*.036]+earlier+upper)+1
        if floor<start-2 and ink[round((start-1)*z):round((start+1.5)*z),round(a*z):round(b*z)].any():
            start=floor
    grid=tiled_start(c,images,ls,max([h*.058]+earlier)+.6,bottom,a,b)
    if grid and grid+10<start:
        start=grid
        method='image-grid'
    if bottom-start<17 or b-a<50:return None,'short'
    if not dividers:a,b=widen(ink,z,(a,b),start,bottom,c,peers,ls,lay)
    x0,x1=[round(v*z) for v in (a,b)]
    if dividers and bottom-start>25:
        for side in set(s for s,t in dividers):
            pos=x0 if side<0 else x1
            xlo=max(0,pos-round(47*z))
            xhi=min(ink.shape[1],pos+round(47*z))
            profile=ink[round(start*z):round(bottom*z),xlo:xhi].sum(axis=0)
            cuts=[((i+j)/2+xlo,j-i) for i,j in gaps(profile==0) if j-i>=3*z]
            if not cuts:continue
            cut=int(min(cuts,key=lambda r:abs(r[0]-pos)-min(14*z,r[1])*.9)[0])
            if side<0:x0,a=cut,cut/z
            else:x1,b=cut,cut/z
    profile=ink[:,x0:x1].sum(axis=1)
    spaces=[(i/z,j/z) for i,j in gaps(profile==0)]
    if method=='anchor' and b-a<(lay[1]-lay[0])*.74 and profile[round(start*z)]>3:
        higher=[(i,j) for i,j in spaces if start-48<j<start-1 and j-i>=3.5 and (j-i>7 or j>start-12)]
        if higher:
            previous=higher[-1][1]
            if not any(l.y>=previous and l.y<start+1 and l.font==font and l.s>=fs-.6 and l.width>75 for l in relevant):
                start=previous-1.5
    if method=='panel' and start<h*.28 and b-a>(lay[1]-lay[0])*.82 and profile[round(start*z)]>1:
        high=[j for i,j in spaces if h*.046<j<start-4 and j-i>6]
        if high and not any(l.y>high[-1] and (OTHER.match(l.text) or l.font==font and l.width>112) for l in real):start=high[-1]-1.8
    start=below_table(page,ls,spaces,a,b,start,bottom)
    if method=='text':
        above_tables=[l.y for l in ls if l.y<bottom-38 and OTHER.match(l.text) and l.x<b-8 and l.r>a+5]
        if above_tables:
            threshold=max(above_tables)
            bars=[p/z for p in np.flatnonzero(profile>(x1-x0)*.45) if max(start-1,threshold+12)<p/z<bottom-38]
            cuts=[(i,j) for i,j in spaces if j-i>6 and any(0<=i-v<=2.6 for v in bars)]
            if cuts:start=max(start,sum(cuts[0])*.5)
    near=[(i,j) for i,j in spaces if i<=start+3 and j>=start-1.5 and j-i>=1]
    if near:
        i,j=min(near,key=lambda g:abs(g[1]-start))
        start=max(i+.3,min(start,j-.4))
    else:
        higher=[(i,j) for i,j in spaces if start-16<j<start+1 and j-i>3]
        if method=='anchor' and higher and profile[round(start*z)]>1 and not any(abs(l.y-start)<7 and len(l.text)>12 and l.x<b-5 and l.r>a+5 for l in ls):start=higher[-1][1]-.6
    if method=='text' and page.number>0 and start<h*.4 and profile[round(start*z)]>.11*(x1-x0):
        paragraphs=[l.b for l in relevant if l.y<start and l.font==font and abs(l.s-fs)<.85 and len(l.text)>25 and l.width>min(108,(b-a)*.39)]
        guard=max([h*.058]+earlier+paragraphs)+.45
        if guard<start-3:
            above=[(i,j) for i,j in spaces if i>=guard-3 and j<=start+2 and j-i>16]
            if above:guard=max(guard,sum(above[-1])*.5)
            if profile[round(guard*z):round(start*z)].sum()>16:start=guard
    if method=='text' and page.number==0 and start<h*.5:
        affiliations=[l for l in ls if l.y<start+12 and l.b>start-7 and re.search(r'(?i)university|institute of|@|laborator(?:y|ies)|school of',l.text) and l.r>a+5 and l.x<b-5]
        if affiliations:
            cutoff=max(l.b for l in affiliations)
            space=[(i,j) for i,j in spaces if cutoff-6<=i<cutoff+5 and j-i>6 and j<bottom-22]
            if space:start=max(start,.5*sum(space[0]))
        heads=[l for l in ls if abs(l.y-start)<21 and (l.text.lower().startswith(('index terms','keywords','key words')) or 'abstract' in l.text.lower()[:12])]
        if heads:
            seg=[(i,j) for i,j in spaces if start-1<i<start+48 and j-i>7 and j<bottom-26]
            if seg:start=sum(seg[-1])*.5
    if method=='text':
        horizontal=[(i/z,j/z) for i,j in gaps(profile>.64*(x1-x0)) if start-2<=i/z<bottom-40 and j-i<6*z]
        if len(horizontal)>=2:
            bar=horizontal[-1][1]
            clear=[(i,j) for i,j in spaces if -1<i-bar<3 and j-i>=5 and j<bottom-30]
            tabular=any(OTHER.match(l.text) or re.match(r'(?i)^table\s+[\divx]+',l.text) for l in ls if start-80<l.y<bar and l.r>a and l.x<b)
            if clear and tabular and horizontal[-1][0]-horizontal[0][0]>24:start=max(start,sum(clear[0])*.5)
    if method=='anchor' or method=='image':
        clean_top=[(i,j) for i,j in spaces if start-1<=i<start+13 and j-i>=2.6 and j<bottom-20]
        if clean_top and any(start-3<=l.y<=start+12 and l.x<b-6 and l.r>a+6 and len(l.text)>=13 and (l.font==font or l.s>fs*.91) for l in ls):
            start=.5*sum(clean_top[0])
    if method=='text' and start<h*.10:
        first_space=[(i,j) for i,j in spaces if start+1<i<start+19 and j-i>=6 and j<bottom-25]
        if first_space and any(start-3<=l.y<start+15 and len(l.text)>25 for l in ls):start=.5*sum(first_space[0])
    if method=='text':
        equations=[l for l in relevant if start-5<l.y<min(bottom-65,start+38) and l.r>b-26 and re.fullmatch(r'\(\d{1,3}[a-z]?\)',l.text) and any(abs(t.y-l.y)<6 and t.r<l.x and re.search('[∇∑Σ=⟩≤≥∫]',t.text) for t in relevant)]
        if equations:
            eq=max(l.y for l in equations)
            space=[(i,j) for i,j in spaces if eq<i<eq+25 and j-i>=9 and j<bottom-28]
            if space:start=max(start,.5*sum(space[0]))
    if start<h*.09:
        heads=[l.b for l in ls if 15<l.y<h*.065 and l.s>=6 and l.width>90 and len(l.text)>18 and l.x<lay[0]+12 and re.search('journal|transactions|proceedings|volume|conference paper|accepted |vol\\.',l.text,re.I)]
        if heads and start<max(heads)+1<bottom-39:
            gutter=[(i,j) for i,j in spaces if max(heads)-4<i<max(heads)+3 and j-i>=3.5]
            if gutter:start=.5*sum(gutter[0])
        heads=[(i,j) for i,j in spaces if start-1.5<=i<start+6 and j-i>3 and j<bottom-30]
        if heads and max(profile[max(0,round((start-2)*z)):round((start+4)*z)],default=0)>.84*(x1-x0):start=.5*sum(heads[0])
    last=[(i,j) for i,j in spaces if i<bottom+1.6 and j>bottom-3.6 and j-i>.55]
    if last:bottom=min(bottom+.6,.5*sum(last[-1]))
    if bottom-start<17:return None,'small'
    y0,y1=map(round,[start*z,bottom*z])
    region=ink[y0:y1,x0:x1]
    rr=np.flatnonzero(region.sum(axis=1)>1)
    cc=np.flatnonzero(region.sum(axis=0)>1)
    if not len(cc) or not len(rr):return None,'empty'
    y0,y1=y0+rr[0],y0+rr[-1]+1
    x0,x1=x0+cc[0],x0+cc[-1]+1
    if y1-y0<18*z or x1-x0<53*z or (y1-y0)*(x1-x0)<4000*z*z:return None,'small'
    if method=='text' and y0<h*.11*z and not any(y0/z-1<=l.y<=y0/z+17 for l in labels):
        header=[(i,j) for i,j in spaces if y0/z+1<i<y0/z+17 and j-i>=5 and j<y1/z-37]
        if header and header[0][1]<h*.145:y0=round(header[0][1]*z)
    area=ink[y0:y1,x0:x1]
    density=area.mean()
    risk=[]
    if density<.033:risk.append('sparse')
    if max(area[:,0].mean(),area[:,-1].mean())>.13 and (x0/z-a<.9 or b-x1/z<.9):risk.append('column')
    if area[0].mean()>.24 and y0/z-start<1:risk.append('top')
    if bottom-y1/z<.7 and area[-1].mean()>.15:risk.append('base')
    if y1-y0<35*z:risk.append('thin')
    if y1-y0>z*.72*h:risk.append('large')
    if density<.01:return None,'density'
    if method=='text' and sum(a-1<l.x and l.r<b+1 and y0/z<l.y<y1/z+1 and l.font==font and abs(l.s-fs)<.5 and len(l.text)>27 for l in ls)>=3:return None,'paragraph'
    bbox=(max(a,x0/z-2.4),max(start,y0/z-2.4),min(b,x1/z+2.4),min(bottom,y1/z+2.4))
    return dict(box=[round(float(x),2) for x in bbox],method=method,risk=risk,ink=round(float(density),3)),None

def pages_with_frames(doc):
    pages=[lines_for(page) for page in doc]
    lay=layout(pages,doc[0].rect.width)
    refs=anchors(doc)
    for i,ls in enumerate(pages):
        caps=captions(ls)
        if not caps:continue
        page=doc[i]
        if page.rotation or page.rect.width>1200 or page.rect.height>1500:continue
        images=[r['bbox'] for r in page.get_image_info()]
        z=1.5
        ink=np.asarray(render(page,z,gray=True))<235
        layout_here=lay if abs(page.rect.width-doc[0].rect.width)<15 else layout([ls],page.rect.width)
        collected={}
        for c in sorted(caps,key=lambda q:q['y']):
            result,err=frame(page,c,caps,ls,layout_here,refs[i],images,ink,z)
            if result:c.update(left=min(c['x'],result['box'][0]),right=max(c['r'],result['box'][2]))
            collected[id(c)]=dict(page=i+1,num=c['num'],cap=c['cap'],**(result or dict(reject=err)))
        for c in caps:yield collected[id(c)]
