from audit import *
from difflib import SequenceMatcher
def material():
    previous={r['id']:r for r in tab(M/'coverage_all_sources.csv')}
    urls={r['url']for r in rows(M/'ready.jsonl')}
    reviewed={'c934f5942c845','c26c202aaebaf','c9992b4e63ee4','cac203f2fb5b1','ccbb77cc40244','c05da7292da93','cda8954873688','c2bc9dfdc96d8','cb182dfc5c042'}
    ms=[];seen=set()
    for r in tab(B/'material.tsv'):
        if r['status']=='review'and r['id']not in reviewed:continue
        old=previous.get(r['id'],{})
        if old.get('status')not in ('not_matched','no_media_in_event'):continue
        if any(r[k] and r[k]in urls for k in ('poster','slides')):continue
        if r['id']in seen:continue
        seen.add(r['id'])
        r['coverage_status']=old['status']
        r['check']='人工核过同题异写'if r['id']in reviewed else'规范化题名与署名'
        if old.get('event'):r['prior_event']=old['event']
        ms.append(r)
    save('material_links.tsv','id venue year title event_title matches ratio official poster slides source present coverage_status check prior_event',ms)
    print('link',len(ms),Counter((r['venue'],r['year'])for r in ms),Counter(r['coverage_status']for r in ms),'post',sum(bool(r['poster'])for r in ms),'ppt',sum(bool(r['slides'])for r in ms))
def classifications(docs):
    with (D/'papers.tsv').open(encoding='utf-8-sig')as f:prev={r[0]for r in csv.reader(f,delimiter='\t')}
    prev|=skipped()
    clear=[
    ('医学影像',r'\b(?:computed tomography|optical coherence tomography|chest x[- ]?ray|mammograph\w*|histolog\w*|digital pathology|histopatholog\w*|angiograph\w*|positron emission|microscopy|lesion\w*|ultrasound imaging|fundus|retina\w*|medical imaging|ct[ -]to[ -]mri|brain mri|ultrasound|magnetic resonance imaging|whole[- ]slide)\b'),
    ('3D 视觉',r'\b(?:semantic scene completion|(?:3d |4d )?occupancy (?:prediction|forecasting)|motion capture|gaussian splatt?ing|(?:face|body|surface|scene|shape) reconstruc\w*|novel view|two[- ]view (?:correspondence|matching)|neural (?:radiance |implicit )?fields?|depth from focus|light fields?|rgb[- ]?d|visual odometry|splatting|structure from motion|neural rendering|disparity estimation)\b'),
    ('遥感',r'\b(?:earth imagery|satellite imagery|aerial imagery|earth observation|synthetic aperture radar|hyperspectral images?)\b'),
    ('跟踪',r'\b(?:person search|re-id|person retrieval|tracklet\w*)\b'),
    ('视频',r'\b(?:action quality assessment|event cameras?|slow.motion|frame (?:interpolation|extrapolation)|action anticipation|spatio[- ]temporal action|lip reading|sign language translation)\b'),
    ('人体与姿态',r'\b(?:body pose|human pose|facial expression\w*|co.speech gesture|body motion|motion retargeting|facial animation|motion transfer|avatar\w*|gait recognition)\b'),
    ('场景文字与文档',r'\b(?:visual information extraction|ocr|document understanding|math(?:ematical)? expression recognition|table structure|handwrit\w* recognition|mathematical formula recognition)\b'),
    ('多模态视觉',r'\b(?:vision[- ]language|mllms?|lvlms?|llava|text[- ]to[- ](?:image|video)|visual question answering|text[- ]image|visual dialogue|visual dialog|lipreading|image captioning)\b'),
    ('图像复原',r'\b(?:image rescal\w*|image harmoniz\w*|portrait relighting|image recolori\w*|image retouch\w*|color correction|image interpolation|rain streak|image decloud\w*|image upsampl\w*)\b'),
    ('生成与编辑',r'\b(?:virtual try.on|try.on|virtual makeup|image manipulation|style transfer|portrait animation|image compositing|font transfer|virtual dressing)\b'),
    ('成像与压缩',r'\b(?:raw[- ]to[- ]srgb|camera pipelines?|color constancy|image quality|bitrate allocation|image signal processor|image signal processing|visual quality|camera calibration|image steganograph\w*|inverse tone mapping)\b'),
    ('检测',r'\b(?:weakly supervised object localization|pedestrian detection|gaze object prediction)\b')]
    rx=[(k,re.compile(p,re.I))for k,p in clear]
    out=[]
    for k,r in docs.items():
        if r['tasks']!=['视觉学习']or k in prev:continue
        for task,pat in rx:
            m=pat.search(r['title'])
            if m:
                if k in {'c7872645674f9','c548754c4c9cf','c7f4d76eca50d'}:break
                override={'cc4daf4b9fbc0':('医学影像','Dynamic CT Reconstruction'),'c08e30eb3428f':('医学影像','Colonoscopic Visual Odometry'),'cc0a99c0ce101':('成像与压缩','Optical Coherence Tomography'),'c58366736dd34':('生成与编辑','Bokeh Creation')}
                task,reason=override.get(k,(task,m[0]))
                out.append(dict(id=k,title=r['title'],venue=r['venue'],year=r['year'],source=r['source'],tasks=task,current_tasks='视觉学习',evidence='题名含 '+reason,present=int((D/'records'/(k+'.json')).exists())))
                break
    save('tasks.tsv','id venue year title source current_tasks tasks evidence present',out)
    print('tasks',len(out),Counter(r['tasks']for r in out))
def pairs(docs):
    incoming=list(rows(B/'recover.jsonl.gz'))+tab(B/'early.tsv')
    by=defaultdict(list)
    for r in docs.values():
        for name in names(r):by[name].append(r['id'])
    suspicious=[];allpapers=docs.copy()
    for x in incoming:
        k=pid(x['title'])
        a=names(x);t=norm(x['title'])
        for i,n in Counter(i for name in a for i in by[name]).items():
            if n<2 and len(a)>1:continue
            base=allpapers[i];u=norm(base['title'])
            if min(len(t),len(u))<.60*max(len(t),len(u)):continue
            ratio=SequenceMatcher(None,t,u,autojunk=False).ratio()
            if ratio>=.78:
                suspicious.append((k,i,n,round(ratio,3),x['title'][:58],base['title'][:58]))
        allpapers[k]=x
        for name in a:by[name].append(k)
    print('similar',len(suspicious),suspicious[:12])
if __name__=='__main__':
    docs=candidates();material();classifications(docs);pairs(docs);print('size',sum(p.stat().st_size for p in B.iterdir()))
