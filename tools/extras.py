import argparse,collections,subprocess,time,io
from PIL import Image
from shared import *
from catalogue import table
from art import ART,RECORDS,BULK,atlas,release_pack,capture,check_limits,log,OutputBudget

PREFIX='https://huggingface.co/datasets/CIawevy/paper-figure-library/resolve/9be8f962efc26a069cb19ae6d7563e08e82bf61b/'
SUPP=BULK/'supplement/eligible.jsonl'
EXTRA=BULK/'gaps'

def gap_rows(name):
    manifest=read(EXTRA/'manifest.json')
    label=name+'.jsonl'
    info=manifest['files'][label]
    path=EXTRA/label
    body=path.read_bytes()
    if info['bytes']!=len(body) or info['sha256']!=hashlib.sha256(body).hexdigest():raise ValueError('supplement changed')
    records=list(rows(path))
    if len(records)!=info['rows']:raise ValueError('supplement count')
    variants={(r['source'],r['canonical'],r['other'])for r in rows(DATA/'cvf-variants.jsonl')if r['reason']=='CVF variant'}
    labels={(pid,source,norm(alias))for pid,_,alias,source in table('aliases.tsv')}
    for row in records:
        p=row['provenance']
        names=[clean(a)for a in row['authors'].split(',')if clean(a)]
        aliases=p['indexed_authors']
        if len(names)!=len(aliases)or not names:raise ValueError('author count '+row['pid'])
        for left,right in zip(names,aliases):
            if norm(left)==norm(right):continue
            a,b=left.split(),right.split()
            if name!='fig1' or len(b)<2 or norm(a[0])!=norm(b[0])or norm(a[-1])!=norm(b[-1]):raise ValueError('author '+row['pid'])
        if name=='aliases':
            article=row['img_paper']
            if not article.startswith('https://openaccess.thecvf.com/content/') or article.replace('/html/','/papers/').replace('.html','.pdf')!=row['img_pdf']:raise ValueError('edition')
            if article!=row['source']:
                if (row['pid'],article,norm(p['indexed_title'])) not in labels or not p['doi'] or row['source'].casefold()!='https://doi.org/'+p['doi'].casefold():raise ValueError('DOI alias')
            elif (article,row['title'],p['indexed_title'])not in variants:raise ValueError('unverified variant')
        elif norm(row['title'])!=norm(p['indexed_title']):raise ValueError('title '+row['pid'])
        yield row

def png(url):
    if not url.startswith(PREFIX) or not re.fullmatch(r'[a-zA-Z0-9/.%_()+~-]+\.png',url[len(PREFIX):]) or '..' in url:raise ValueError('url')
    p=subprocess.run(atlas.CURL+['--max-filesize',str(16<<20),url],capture_output=True,timeout=185)
    if p.returncode:raise RuntimeError(str(p.returncode)+' '+p.stderr[:180].decode('utf8','replace'))
    return p.stdout

def atlas_image(name):
    if not re.fullmatch(r'(iclr|icml|neurips)26-\d+\.png',name):raise ValueError(name)
    limit=9<<20
    result=subprocess.run(atlas.CURL+['--limit-rate','600k','--max-filesize',str(limit),atlas.BASE+name],capture_output=True,timeout=185)
    if result.returncode:raise RuntimeError(str(result.returncode)+' '+result.stderr[:180].decode('utf8','replace'))
    if len(result.stdout)>limit:raise ValueError('PNG limit')
    with Image.open(io.BytesIO(result.stdout)) as im:
        if im.format!='PNG' or im.width!=1600 or im.height<75:raise ValueError('invalid PNG')
        im.verify()
    return result.stdout

def prepare(a):
    skip={pid for pid,rule,*_ in table('papers.tsv') if rule in ('omit','hold')}
    skip.update(pid for pid,*_ in table('editions.tsv'))
    source=rows(SUPP)if a.group=='original'else gap_rows(a.mode if a.group=='gaps'else 'aliases')
    candidates=[r for r in source if r['kind'] in ('r37','fig1') and r['pid'] not in skip]
    taken={r['id'] for pattern in ('pilot.jsonl','art-candidates.jsonl','b-*.jsonl') for path in DATA.glob(pattern) for r in rows(path)}
    ids={r['pid'] for r in candidates}
    if ids&taken:raise ValueError('occupied by another queue')
    docs={d['id']:d for d in rows(DATA/'candidates.jsonl') if d['id'] in ids}
    if set(docs)!=ids:raise ValueError('stale provenance')
    active={r['pid'] for r in candidates if r['kind']=='r37'}
    ready=[]
    rejected={r['ident'] for r in rows(LOG/(a.name+'.jsonl')) if r['event']=='reject'}
    for r in candidates:
        pid=r['pid']
        if r['kind']!=a.mode or a.mode=='fig1' and pid in active:continue
        ident=r.get('sha256') or r['file_name']
        if ident in rejected:continue
        if (ART/pid[1:3]/(pid+'-'+str(r['number'])+'.json')).exists():continue
        d=docs[pid]
        record=RECORDS/(pid+'.json')
        if record.is_file() and read(record).get('subset')!=a.mode:continue
        for field in ('source','authors','title','year','venue','arxiv'):
            if str(d.get(field,''))!=str(r.get(field,'')):raise ValueError(field+' '+pid)
        if a.mode=='fig1':
            if not r['arxiv'] or r['image_url']!=atlas.BASE+r['file_name'] or not re.match('https?://creativecommons.org/',r['license']):raise ValueError('invalid atlas evidence')
        elif (a.group!='aliases' and r['img_paper']!=d['source']) or not r.get('pdf_sha256') or not r.get('crop_bbox'):raise ValueError('invalid PDF evidence '+pid)
        ready.append((ident,r))
    return docs,ready

def run(a):
    docs,ready=prepare(a)
    print(a.name,len({r['pid'] for _,r in ready}),'papers',len(ready),'images',flush=True)
    if not a.fetch:return
    if not 1<=a.mib<=32 or a.reserve<11:raise ValueError('supplement disk limits')
    a.budget=OutputBudget(a.mib,a.reserve)
    job={ident:r['pid'] for ident,r in ready}
    callback=capture(a,docs,job)
    errors=0
    for i,(ident,row) in enumerate(ready[:a.limit]):
        check_limits(a.name,a.reserve)
        if i:time.sleep(6 if a.mode=='r37' else 2.6)
        try:
            if a.mode=='r37':
                raw=png(row['image_url'])
                resolution=release_pack.verify(row,raw)
                row=release_pack.locate(row,row,resolution)
                row['transport']='png'
                if not row.get('caption_y'):raise ValueError('unknown caption placement')
            else:
                raw=atlas_image(ident)
        except ValueError as e:
            log(a.name,dict(event='reject',id=row['pid'],ident=ident,error=str(e)[:180]))
            continue
        except (RuntimeError,subprocess.TimeoutExpired) as e:
            errors+=1
            log(a.name,dict(event='transfer',id=row['pid'],ident=ident,error=str(e)[:180]))
            if errors>=3 or re.search(r'\b(401|403|429|451)\b',str(e)):raise
            time.sleep(15*errors)
            continue
        errors=0
        callback(row,raw)
        if i%10==0:print(a.mode,i+1,flush=True)
    print('complete',a.name,flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('mode',choices=['r37','fig1'])
    ap.add_argument('--group',choices=['original','gaps','aliases'],default='original')
    ap.add_argument('--reserve',type=float,default=12)
    ap.add_argument('--fetch',action='store_true')
    ap.add_argument('--mib',type=int,default=32)
    ap.add_argument('--limit',type=int,default=150)
    a=ap.parse_args()
    if a.group=='aliases'and a.mode!='r37':ap.error('aliases require r37')
    a.name='extras_'+a.mode+('' if a.group=='original'else '_'+a.group)
    run(a)
