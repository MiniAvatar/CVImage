import argparse,collections,io,sys,shutil,gzip
from PIL import Image
from shared import *
from extract import webp,records
from series import cluster
from describe import describe,finish,KEYS
from review import sheet
from catalogue import table
from status import safe

folder=ROOT/'bulk'/'alternatives'
approved={}
sys.path.insert(0,str(folder))
from ijcv import index,require

def file_data(name,sha):
    path=(folder/name).resolve()
    require(path.is_relative_to(folder) and path.is_file(),'file path')
    raw=path.read_bytes()
    if path.suffix=='.gz':raw=gzip.decompress(raw)
    require(hashlib.sha256(raw).hexdigest()==sha,'SHA-256 '+name)
    return raw

def prepare(d,group,stage):
    pid=d['id']
    for k in ('doi','year','title','source','venue','article_sha256','article_file','license','authors'):
        require(len({r[k] for r in group})==1,k+' '+pid)
    lead=group[0]
    doi=d['doi'].lower()
    article='https://link.springer.com/article/'+doi
    pdf='https://link.springer.com/content/pdf/'+doi+'.pdf'
    require(d['pdf']==pdf and lead['article']==article and d['venue']=='IJCV' and d['source']==lead['source']=='https://doi.org/'+doi,'metadata '+pid)
    require(d['year']==lead['year'] and norm(d['title'])==norm(lead['title']),'conflict '+pid)
    raw=file_data(lead['article_file'],lead['article_sha256'])
    require(b'retrospective open access cancellation' not in raw.lower(),'OA changed')
    by_id={v['number']:v for v in index(dict(d,article=article),raw,[])}
    require(len(group)==len(set(r['number'] for r in group)),'duplicates')
    figs=[]
    descs={}
    for row in sorted(group,key=lambda s:int(s['number'])):
        number=row['number']
        original=by_id[number]
        original['license']=original['license'].replace('http://','https://')
        reviewed=approved.get(pid+'-'+number)
        require(not (row.get('credit_warning') or original.get('credit_warning')) or bool(reviewed and reviewed==row.get('review')),'third-party credit')
        require(all(row.get(k)==original.get(k) for k in ('caption','image_url','authors','volume','online','license')),'index '+pid)
        require(re.fullmatch(r'\d{1,3}',number) and row['image_url'].startswith('https://media.springernature.com/'),'media source')
        require(row['caption_locator']=='figure-'+number+'-desc','label')
        require(row['license'].replace('http://','https://')=='https://creativecommons.org/licenses/by/4.0/','license')
        fid=pid+'-'+number
        raw=file_data(row['file'],row['sha256'])
        require(len(raw)==row['size'],'size')
        with Image.open(io.BytesIO(raw)) as im:
            require(im.format in ('PNG','JPEG') and im.size==(row['width'],row['height']) and im.width*im.height<=12000000,'image '+fid)
            rgb=Image.new('RGB',im.size,'white')
            if 'A' in im.getbands() or 'transparency' in im.info:
                im=im.convert('RGBA')
                rgb.paste(im,mask=im.getchannel('A'))
            else:rgb=im.convert('RGB')
        w,h=rgb.size
        require(w>=230 and h>=70 and 1/8<w/h<18,'image shape '+fid)
        f=dict(id=fid,num=number,method='springer',cap='Fig. '+number+'. '+clean(row['caption']),credit='Springer Nature · IJCV '+str(row['volume'])+' · CC BY 4.0',source_size=[w,h],source_hash=row['sha256'],source_id=doi,origin=row['image_url'],pdf=pdf,license=row['license'].replace('http://','https://'),risk=[],page=1 if number=='1' else 3)
        thumb=rgb.copy()
        thumb.thumbnail((500,465),Image.Resampling.LANCZOS)
        sig=describe(d,f,thumb)
        require(sig is not None,'low contrast '+fid)
        descs[fid]=sig
        f['quality']+=7
        f.update(w=w,h=h,tw=thumb.width,th=thumb.height)
        for suffix,blob in [('full',webp(rgb,91)),('thumb',webp(thumb,79))]:
            f[suffix]=hashlib.sha256(blob).hexdigest()[:16]
            f['tb' if suffix=='thumb' else 'bytes']=len(blob)
            path=stage/suffix/pid[1:3]/(fid+'.webp')
            if not path.exists() or path.read_bytes()!=blob:atomic(path,blob)
        figs.append(f)
    finish(figs)
    cluster(figs,descs)
    for f in figs:f.pop('page')
    validation=dict(verified=True,source='springer',article=article,article_sha256=lead['article_sha256'],match='DOI+venue+year+authors+title+license+caption+number+image',license=figs[0]['license'],online=lead['online'],volume=lead['volume'])
    credited={r['number']:r['review'] for r in group if r.get('credit_warning')}
    if credited:validation['caption_review']=credited
    if lead.get('byline_review'):validation['byline_review']=lead['byline_review']
    return dict(d,checked=True,validation=validation,confirmed_authors=lead['authors'],authors=lead['authors'],pdf=pdf,figures=figs,subset='springer',license=figs[0]['license'],keywords=sorted(set(KEYS.findall(d['title']+' '+d.get('abstract',''))))[:30],dropped=[])

def install(doc,stage):
    pid=doc['id']
    rec=records/(pid+'.json')
    require(not rec.exists(),'collision '+pid)
    for f in doc['figures']:
        for suffix in ('thumb','full'):
            rel=Path(suffix)/pid[1:3]/(f['id']+'.webp')
            data=(stage/rel).read_bytes()
            require(hashlib.sha256(data).hexdigest()[:16]==f[suffix],'digest')
            dst=CACHE/rel
            if dst.exists():require(dst.read_bytes()==data,'media conflict')
            else:atomic(dst,data)
    save(rec,doc)

def run(a):
    decisions=folder/'decisions.tsv'
    if decisions.is_file():
        for line in decisions.read_text('utf-8-sig').splitlines():
            if not line.strip():continue
            fid,verdict,reason=line.split('\t',2)
            if verdict=='keep':approved[fid]=reason
    group=collections.defaultdict(list)
    skipped={pid for pid,action,*v in table('papers.tsv') if action in ('omit','hold')}
    for r in safe(folder/'ready.jsonl'):
        if r['pid'] in skipped:continue
        if r.get('credit_warning') and r['pid']+'-'+r['number'] not in approved:continue
        require(re.fullmatch(r'c[a-f0-9]{12}',r['pid']),'pid')
        group[r['pid']].append(r)
    documents={d['id']:d for d in rows(DATA/'candidates.jsonl') if d['id'] in group}
    require(len(group)==len(documents),'stale candidate')
    stage=CACHE/'publisher'
    good=[]
    bad=[]
    for pid,g in group.items():
        if shutil.disk_usage(ROOT).free<10*1024**3:raise SystemExit('disk reserve')
        dest=records/(pid+'.json')
        if dest.exists():
            existing=read(dest)
            if existing.get('subset')=='springer':
                require({f['source_hash'] for f in existing['figures']}=={r['sha256'] for r in g},'source changed '+pid)
                continue
            raise ValueError('different source '+pid)
        try:doc=prepare(documents[pid],g,stage)
        except (ValueError,KeyError) as e:
            bad.append(dict(id=pid,error=str(e)))
            print('review',pid,e)
            continue
        save(stage/(pid+'.json'),doc)
        if a.apply:install(doc,stage)
        good.append(doc)
    dump(LOG/'publisher-review.jsonl',bad)
    print('ready',len(good),'articles',sum(len(d['figures']) for d in good),'figures',len(bad),'review')
    if a.sheet and good:sheet([(d,f) for d in good for f in d['figures']],a.sheet,6,6,198,111,storage=stage)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--apply',action='store_true')
    p.add_argument('--sheet')
    a=p.parse_args()
    if a.sheet and not re.fullmatch('[a-zA-Z0-9_-]+',a.sheet):raise ValueError('name')
    run(a)
