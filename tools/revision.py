import argparse,collections,difflib,os,shutil,time
from shared import *
from fetch import fetch,blocked
from extract import extract,records
from catalogue import table
from review import sheet

def journal(name,data):
    with (LOG/(name+'-paper.jsonl')).open('a',encoding='utf8') as f:f.write(pack(dict(data,time=int(time.time())))+'\n')

def updates(stage,d):
    pid=d['id']
    old=records/(pid+'.json')
    if not old.is_file():return [],[],[]
    previous=read(old)
    current=read(stage/(pid+'.json'))
    if previous['venue']!=d['venue'] or previous['year']!=d['year'] or previous.get('arxiv')!=d.get('previous_arxiv',d.get('arxiv')):raise ValueError('different submission '+pid)
    before={f['id']:f for f in previous['figures']}
    after={f['id']:f for f in current['figures']}
    updates=[i for i,f in before.items() if i not in after or after[i]['full']!=f['full']]
    changed=[i for i in updates if i not in after or difflib.SequenceMatcher(None,norm(before[i]['cap']),norm(after[i]['cap'])).ratio()<.72]
    cropped=[i for i in updates if (DATA/'trimmed'/(i+'.json')).is_file()]
    return updates,changed,cropped

def validate(stage,d):
    pid=d['id']
    obj=read(stage/(pid+'.json'))
    proof=read(stage/'proof'/(pid+'.json'))
    if proof['sha256']!=obj['digest'] or d['pdf']!=proof['pdf'] or proof['pdf']!=obj['pdf'] or proof['id']!=pid:raise ValueError('unverified version '+pid)
    if obj.get('subset') or not obj['validation']['verified'] or not obj['figures']:raise ValueError('invalid record '+pid)
    media=[]
    for g in obj['figures']:
        if not re.fullmatch(pid+r'-[A-Za-z0-9_]+',g['id']):raise ValueError(g['id'])
        for kind in ('thumb','full'):
            path=Path(kind)/pid[1:3]/(g['id']+'.webp')
            if hashlib.sha256((stage/path).read_bytes()).hexdigest()[:16]!=g[kind]:raise ValueError('media digest '+g['id'])
            media.append(path)
    return obj,proof,media

def install(stage,d,replace):
    pid=d['id']
    name=pid+'.json'
    obj,proof,media=validate(stage,d)
    dest=records/name
    if dest.is_file() and read(dest).get('digest')==obj['digest']:return 'current'
    updated,shifted,crops=updates(stage,d)
    if crops and not replace:
        print('review crop',pid,crops,flush=True)
        return 'pending'
    history=stage/'before'
    if dest.is_file():
        previous=read(dest)
        if previous.get('reviewed_version') and previous.get('pdf')==d['pdf']:raise ValueError('changed fixed PDF')
        save(history/name,previous)
    annotation={r[0] for filename in ('picks.tsv','trims.tsv','page-crops.tsv','corrections.tsv') for r in table(filename)}
    if any(i in annotation for i in shifted) and not replace:
        print('review labels',pid,shifted,flush=True)
        return 'pending'
    if set(shifted)&{r[0] for r in table('picks.tsv')}:raise ValueError('curated image shift '+pid)
    archived=set(crops)|set(shifted)
    if archived or updated:
        backup=history/'annotations'/pid
        for file in ('trims.tsv','page-crops.tsv','series.tsv','corrections.tsv','reviewed.tsv'):
            orig=list(table(file))
            def keep(fields):
                if file=='series.tsv':return not set(fields).intersection(shifted)
                if file=='corrections.tsv':return fields[0] not in shifted
                if file=='reviewed.tsv':return fields[0] not in updated
                return fields[0] not in archived
            incoming=[s for s in orig if keep(s)]
            if len(incoming)==len(orig):continue
            atomic(backup/file,(DATA/file).read_bytes())
            atomic(DATA/file,''.join('\t'.join(s)+'\n' for s in incoming).encode())
        for i in crops:
            original=DATA/'trimmed'/(i+'.json')
            target=history/'trimmed'/original.name
            if not original.resolve().is_relative_to(DATA/'trimmed') or target.is_file():raise ValueError(i)
            target.parent.mkdir(exist_ok=True,parents=True)
            original.replace(target)
    for rel in media:
        to=CACHE/rel
        if to.is_file():
            if to.read_bytes()==(stage/rel).read_bytes():continue
            atomic(history/rel,to.read_bytes())
        atomic(to,(stage/rel).read_bytes())
    for f in (Path('proof')/name,Path('pdf')/(pid+'.pdf')):
        p=CACHE/f
        if p.is_file():
            archive=history/f
            archive.parent.mkdir(parents=True,exist_ok=True)
            if not archive.is_file():p.replace(archive)
    if (stage/'pdf'/(pid+'.pdf')).is_file():(stage/'pdf'/(pid+'.pdf')).replace(CACHE/'pdf'/(pid+'.pdf'))
    save(CACHE/'proof'/name,proof)
    save(dest,obj)
    print('updated',pid,proof['pdf'],len(obj['figures']),flush=True)
    return 'updated'

def run(a):
    if not re.fullmatch('[a-z0-9_-]+',a.name):raise ValueError('name')
    stage=CACHE/'upgrade'/a.name
    a.storage=stage
    a.quiet=True
    todo=list(rows(a.queue))
    rejected={i for i,rule,*_ in table('papers.tsv') if rule in ('hold','omit')}
    affected=[]
    counts=collections.Counter()
    for d in todo:
        pid=d['id']
        if pid in rejected or a.ids and pid not in a.ids:continue
        if not re.fullmatch('c[a-f0-9]{12}',pid) or not d.get('reviewed_version') or d['pdf']!='https://arxiv.org/pdf/'+d['reviewed_version']:raise ValueError('invalid revision '+pid)
        staged=stage/(pid+'.json')
        record=records/staged.name
        if record.exists() and read(record).get('pdf')==d['pdf']:continue
        if a.apply:
            if staged.is_file():counts[install(stage,d,a.replace_crops)]+=1
            continue
        if a.inspect and not staged.is_file():continue
        if not staged.is_file():
            if 'arxiv.org' in blocked or any((LOG/(key+'.stop')).exists() for key in ['all',a.name]):break
            if shutil.disk_usage(ROOT).free<a.reserve*2**30:break
            state=fetch(d,a)
            if state in ('ok','skip'):state=extract(d,False,stage,stage)
            if not state.isdigit():
                journal(a.name,dict(id=pid,event=state))
                print('pending',pid,state,flush=True)
                counts[state]+=1
                continue
        if not read(staged)['figures']:continue
        rec,proof,_=validate(stage,d)
        revised,retitled,crops=updates(stage,d)
        affected.extend((rec,f) for f in rec['figures'])
        counts['ready']+=1
        print(pid,len(rec['figures']),len(revised),'changed',len(retitled),'captions',len(crops),'crops',flush=True)
    if affected:sheet(affected,a.sheet or a.name,6,7,204,115,storage=stage)
    print(counts,'images',len(affected),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('queue',type=Path)
    p.add_argument('--name',default='revision')
    p.add_argument('--sheet')
    p.add_argument('--reserve',type=float,default=11.5)
    p.add_argument('--apply',action='store_true')
    p.add_argument('--replace-crops',action='store_true')
    p.add_argument('--inspect',action='store_true')
    p.add_argument('--ids',nargs='*')
    p.add_argument('--seconds',type=int,default=720)
    args=p.parse_args()
    if args.sheet and not re.fullmatch('[0-9a-zA-Z_-]+',args.sheet):raise ValueError('sheet')
    run(args)
