import argparse,os,shutil
from shared import *
from extract import extract,records
from review import sheet

def preserve(src,dst):
    if dst.resolve()!=dst.absolute() or not dst.is_relative_to(CACHE) or src.resolve()!=src.absolute() or not src.is_relative_to(CACHE):raise ValueError('path')
    dst.parent.mkdir(exist_ok=True,parents=True)
    if dst.exists() and os.path.samefile(src,dst):return
    tmp=dst.with_suffix('.newlink')
    if tmp.exists() or tmp.is_symlink():raise ValueError('existing link')
    os.link(src,tmp)
    tmp.replace(dst)

def replace(d,stage,old):
    pid=d['id']
    obj=read(stage/(pid+'.json'))
    if not obj.get('figures') or obj['id']!=pid or not obj['validation']['verified']:raise ValueError(pid)
    if obj.get('subset'):
        if obj['subset']!='pdf-figure' or not old.get('subset') or len(obj['figures'])!=1 or len(old['figures'])!=1:raise ValueError('invalid selected replacement')
        first=obj['figures'][0]
        if first['id']!=old['figures'][0]['id'] or first['num']!=old['figures'][0]['num'] or first['id']!=pid+'-'+first['num']:raise ValueError('figure identity')
        if first['credit']!=pdf_credit(obj['pdf']):raise ValueError('PDF credit')
        if first['source_hash']!=obj.get('digest') or first['source_id']!=obj['pdf']+'#page='+str(first['page']):raise ValueError('incorrect figure evidence')
    receipt=CACHE/'proof'/(pid+'.json')
    staged=stage/'proof'/(pid+'.json')
    proof=read(staged if staged.is_file() else receipt)
    if obj['digest']!=proof['sha256'] or proof['id']!=pid or obj['pdf']!=proof['pdf']:raise ValueError('receipt')
    if staged.is_file() and receipt.is_file() and read(receipt)['sha256']!=proof['sha256']:raise ValueError('existing proof '+pid)
    if old.get('digest')==obj['digest'] and not old.get('subset') and old['figures']==obj['figures']:return
    if norm(old['title'])!=norm(d['title']) or (old['venue'],old['year'])!=(obj['venue'],obj['year']):raise ValueError('metadata')
    if old.get('digest') and not old.get('subset') and old['digest']!=obj['digest']:raise ValueError('pdf changed')
    old_media={g['id']:g for g in old['figures']}
    new_media={g['id']:g for g in obj['figures']}
    if set(old_media)-set(new_media):raise ValueError('missing figures '+pid+' '+str(set(old_media)-set(new_media)))
    dest=stage/'before'
    for fid,g in old_media.items():
        if (DATA/'trimmed'/(fid+'.json')).exists() and g['full']!=new_media[fid]['full']:raise ValueError('existing manual crop '+fid)
    for fid,g in new_media.items():
        for kind in ('thumb','full'):
            name=Path(kind)/pid[1:3]/(fid+'.webp')
            target=stage/name
            if hashlib.sha256(target.read_bytes()).hexdigest()[:16]!=g[kind]:raise ValueError('new image '+fid)
            if fid in old_media:
                raw=(CACHE/name).read_bytes()
                if hashlib.sha256(raw).hexdigest()[:16]!=old_media[fid][kind]:raise ValueError('source image '+fid)
                if staged.is_file():preserve(CACHE/name,dest/name)
                else:atomic(dest/name,raw)
    save(dest/(pid+'.json'),old)
    if staged.is_file() and not receipt.is_file():save(receipt,proof)
    for fid,g in new_media.items():
        for kind in ('thumb','full'):
            name=Path(kind)/pid[1:3]/(fid+'.webp')
            if g[kind]!=old_media.get(fid,{}).get(kind):
                if staged.is_file():preserve(stage/name,CACHE/name)
                else:atomic(CACHE/name,(stage/name).read_bytes())
    save(records/(pid+'.json'),obj)
    print('switched',pid,'to',len(new_media),'figures')

def run(a):
    if not re.fullmatch('[a-z0-9_-]+',a.name):raise ValueError('tag')
    stage=CACHE/'upgrade'/a.name
    for d in rows(a.queue):
        pid=d['id']
        if not re.fullmatch(r'c[a-f0-9]{12}',pid):raise ValueError('paper id')
        old=read(records/(pid+'.json'))
        if set(a.ids or ()) and pid not in a.ids:continue
        if not d.get('title'):d={k:v for k,v in old.items() if k not in ('figures','dropped','keywords','validation')}
        if a.apply:
            replace(d,stage,old)
            continue
        n=extract(d,force=True,stage=stage)
        print(pid,n,flush=True)
        if n.isdigit() and int(n):
            obj=read(stage/(pid+'.json'))
            sheet([(obj,f) for f in obj['figures']],a.name+'-'+pid,6,10,202,119,storage=stage)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('queue',type=Path)
    p.add_argument('--ids',nargs='*')
    p.add_argument('--name',required=True)
    p.add_argument('--apply',action='store_true')
    run(p.parse_args())
