import argparse,datetime,shutil,time,os
from collections import Counter
from shared import *

def safe(path):
    if not path.is_file():return
    with path.open('r',encoding='utf-8-sig') as stream:
        for line in stream:
            if line.strip() and line.endswith('\n'):
                try:yield json.loads(line)
                except json.JSONDecodeError:continue

def show():
    now=time.time()
    print(datetime.datetime.now(datetime.timezone.utc).strftime('%y-%m-%d %H:%M UTC'),'free %.2f GiB'%(shutil.disk_usage(ROOT).free/2**30))
    for f in LOG.glob('*-current.json'):
        m=read(f)
        papers=list(safe(LOG/(m['session']+'-paper.jsonl')))
        rate=sum(q['event']=='ok' and now-q['time']<3600 for q in papers)
        print(m['session'],m['status'],m['left'],'pending',m['figs'],'figs',rate,'last hour','%.1f MiB'%(sum(r.get('images',0) for r in papers)/2**20),'idle',int(now-m['time']),'s')
    for log in sorted(LOG.glob('*.jsonl')):
        if log.stem.endswith('-paper') or log.stat().st_size==0:continue
        data=list(safe(log))
        if not data or 'event' not in data[0]:continue
        usable=[r for r in data if r.get('event')=='done']
        if not usable:continue
        print(log.stem,len(set(r['id'].split('-')[0] for r in usable)),'papers',dict(Counter(r['event'] for r in data)),'%.1f MiB'%(sum(r.get('bytes',0) for r in usable)/2**20),sum(1 for r in usable if now-r['time']<3600),'last hour','idle',int(now-data[-1]['time']),'s')
    for p in (ROOT/'bulk/pack-stage').glob('*/progress.jsonl'):
        spans=[q for q in safe(p) if q['event']=='span']
        if not spans:continue
        size=sum(r['end']-r['start']+1 for r in spans)/2**20
        print(p.parent.name,'pack',spans[-1]['pack'],'ranges',len(spans),'%.1f MiB at %.1f KiB/s'%(size,size*1024/max(1,sum(r['seconds'] for r in spans))))
    print('records',sum(1 for _ in (DATA/'records').glob('*.json')),'art',sum(1 for _ in (DATA/'art').glob('*/*.json')),'material',dict(Counter(q.get('kind') for q in safe(ROOT/'materials/ready.jsonl'))))
    if (CACHE/'dist.manifest.json').is_file():
        m=read(CACHE/'dist.manifest.json')
        print('preview',m['version'],m['counts'],'%.1f MiB'%(m['bytes']/2**20))
    print('parts',sorted((q.name,round(q.stat().st_size/1048576,1)) for q in (CACHE/'pdf').glob('*.part'))[:10])

def volume():
    seen=set()
    for folder in ['data','sources','materials','bulk','cache/pdf','cache/full','cache/thumb','cache','catalog','dist','qa','versions','publish']:
        size=0
        for root,_,files in os.walk(ROOT/folder):
            for file in files:
                try:st=os.stat(os.path.join(root,file))
                except FileNotFoundError:continue
                if st.st_ino in seen:continue
                seen.add(st.st_ino)
                size+=st.st_size
        print(folder,'%.2f MiB'%(size/1048576))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--disk',action='store_true')
    args=parser.parse_args()
    show()
    if args.disk:volume()
