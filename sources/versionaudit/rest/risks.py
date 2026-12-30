from remainder import *
import unicodedata
SYN={
'TPAMI':r'\b(?:T?\s*[-.]?\s*PAMI|Pattern Analysis and Machine Intelligence)\b',
'TMM':r'\b(?:T-?MM|Transactions on Multimedia)\b',
'TIFS':r'\b(?:T-?IFS|Information Forensics and Security)\b',
'TIP':r'\b(?:T-?IP|Transactions on Image Processing)\b',
'TVCG':r'\b(?:TV[C]?G|Transactions on Visualization and Computer Graphics)\b',
'TOG':r'\b(?:TOG|Transactions on Graphics|ACM Trans\.? Graph\.?)\b',
'IJCV':r'\b(?:IJCV|International Journal of Computer Vision|Int\.? J\.? Comput\.? Vis\.?)\b',
'ACM MM':r'\b(?:ACM\s*(?:MM|Multimedia)|ACM International Conference on Multimedia|MM[^\w]{0,2}(?:20)?2[456])',
'SIGGRAPH':r'\bSIGGRAPH',
'IEEE VIS':r'\b(?:IEEE[ -]VIS|IEEE Visualization|VIS[ \'’]*(?:20)?2\d)\b'}
OTHER=re.compile(r'\b(?:WACV|CVPR|ICCV|ECCV|CV4Animals|AAAI|ICLR|ICML|IJCAI|IROS|ICRA|AISTATS|MICCAI|KDD|3DV|ICIP|ICPR|ISMAR|ISBI|NeurIPS|NIPS|BMVC|ACCV|IJCNN|ICME|ICRA|CVPRW|SSVM|ICASSP|AAAI|SIGIR|ICMR|MMAsia|SIGGRAPH|INTERSPEECH|WACV|EUSIPCO|conference|workshop|Proceedings of|CVPRW|MM[ -]?Asia|TCSVT|TNNLS|Pattern Recognition Letters|Pattern Recognition Journal|IEEE Access|IEEE Trans(?:actions)?\.? on (?:Circuits|Neural|Geosci|Multimedia|Visualization|Image|Computational|Pattern|Information))(?=\b|[0-9])',re.I)
RETRACT=re.compile(r'withdraw[nal]*|removed from|retract(?:ed|ion)?|has been rejected',re.I)
SUBMIT=re.compile(r'(?<!not )\bsubmi(?:t|ssion)|under (?:peer )?review|in review|in submission',re.I)
VERSION=re.compile(r'\bv(?:ersion)?\s*[.:]?[1-9]\d?\b',re.I)
DATA=re.compile(r'(?:accepted|appeared|published|presented|to appear|presenting|publication|journal|paper) (?:by|to|at|in|of) [^,;\n]{1,48}',re.I)

def evidence(i,r,p,f):
    q=A[r['aid']]
    signature=p['comment']+' '+p['ref']
    oldkey=r['aid']+'v'+str(p['version'])
    newkey=r['aid']+'v'+str(q['version'])
    olddoi=O.get(oldkey,'')
    newdoi=O.get(newkey,'')
    if olddoi:
        f.add('doi_match'if r['doi'].lower()==olddoi else'doi_conflict'if r['doi']else'doi_new')
    declared={v for v,pattern in SYN.items()if re.search(pattern,signature,re.I)}
    if r['venue']in declared:f.add('same')
    if r['venue']in ('TVCG','IEEE VIS'):declared-={'IEEE VIS','TVCG'}
    elif r['venue']in ('TOG','SIGGRAPH'):declared-={'TOG','SIGGRAPH'}
    if declared-{r['venue']}:f.add('other')
    if OTHER.search(signature)and not f&{'extension','same'}:f.add('mentioned')
    if RETRACT.search(signature):f.add('retracted')
    if SUBMIT.search(signature):f.add('submitted')
    if VERSION.search(signature):f.add('numbered')
    if DATA.search(signature):f.add('venue_text')
    if r['year']<int(p['published'][:4]):f.add('later_upload')
    if r['year']-int(p['updated'][:4])>=3:f.add('very_old')
    a,b=author_names(r['authors']),author_names(', '.join(p['authors']))
    if max(len(a-b),len(b-a))>=2:f.add('author_shift')
    if not a&b:f.add('no_overlap')
    if a==b and author_names(r['authors'].split(', ')[0])!=author_names(p['authors'][0]):f.add('lead')
    return f

def ready():
    for i,r,p,f in rows():yield i,r,p,evidence(i,r,p,f)

def check(start=0,end=9999,mode='all'):
    for i,r,p,f in ready():
        if i<start or i>end:continue
        author='author_count'in f or 'author_shift'in f
        venue='other'in f or 'mentioned'in f or 'conference'in f and not f&{'same','extension'}
        if r['venue']in('TVCG','TOG')and re.search(r'VIS |SIGGRAPH|ISMAR|IEEE VR|IEEE Visual|IEEE VIS',p['comment']+' '+p['ref'],re.I)and 'other'not in f:venue=False
        if mode=='venue'and not venue:continue
        if mode=='author'and not author:continue
        if mode=='title'and ('title'not in f or 'same'in f):continue
        if mode=='all'and not (author or venue or f&{'title','retracted','doi_conflict','very_old','newer','lead'}):continue
        a,b=author_names(r['authors']),author_names(', '.join(p['authors']))
        print(i,r['venue']+str(r['year'])[-2:]+'/'+p['updated'][2:7],r['title'][:27],'=>'+p['title'][:28]if 'title'in f else'',','.join(sorted(a-b))[:49]+' / '+','.join(sorted(b-a))[:49]if 'authors'in f else'',(p['comment']+' '+p['ref'])[:85],'doi'if 'doi_match'in f else'')
