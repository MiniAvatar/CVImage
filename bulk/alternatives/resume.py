import sys,json
from intake import ROOT,pages,freecheck,Stopped
from harvest import compose,grab

def collect():
    freecheck()
    try:
        if not (ROOT/'pause-link.springer.com').exists():pages()
    except Stopped as exc:
        print('Article queue paused',str(exc),flush=True)
    todo=compose()
    if not todo:return
    freecheck()
    if '--first-only'in sys.argv:
        used=set()
        for row in (ROOT/'ready.jsonl').read_text(encoding='utf8').splitlines():
            used.add(json.loads(row)['pid'])
        failed={(x['pid'],x['number'])for x in map(json.loads,(ROOT/'requests.jsonl').read_text(encoding='utf8').splitlines())if x['status']=='image-error'}
        subset=[]
        for row in sorted(todo,key=lambda x:((x['pid'],x['number'])in failed,0 if 't-sne' in x['caption'].casefold()else 1)):
            if row['pid'] not in used:
                used.add(row['pid'])
                subset.append(row)
        todo=subset
    if (ROOT/'pause-media.springernature.com').exists():raise Stopped('media queue paused')
    try:grab(todo)
    finally:compose()
if __name__=='__main__':
    try:collect()
    except Stopped as exc: print('Paused',exc)
