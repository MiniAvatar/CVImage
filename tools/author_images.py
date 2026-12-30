import io
from PIL import Image
from shared import *
from catalogue import table
from extract import check,describe,webp
from frames import fitz,render

def apply(entry):
    fid,token,sha,project,url,index,page,*extra=entry
    if not re.fullmatch(r'c[0-9a-f]{12}-[0-9]+',fid)or not index.isdigit() or not page.isdigit():raise ValueError('entry')
    pid,num=fid.split('-')
    paper=read(DATA/'records'/(pid+'.json'))
    old=next(g for g in paper['figures'] if g['id']==fid)
    if token!=old['full'] or old['num']!=num or int(page)!=old['page']or not paper['validation']['verified']:raise ValueError(fid)
    source=CACHE/'origin-check'
    ref=source/(pid+'-'+index)
    proof=read(ref.with_suffix('.json'))
    home=(source/(pid+'.html')).read_bytes()
    raw=ref.with_suffix(Path(url).suffix).read_bytes()
    if (pid,project,url,sha)!=(proof['id'],proof['home'],proof['url'],proof['sha256']):raise ValueError('metadata')
    if hashlib.sha256(raw).hexdigest()!=sha or hashlib.sha256(home).hexdigest()!=proof['root_hash']:raise ValueError('digest')
    if url.rsplit('/',1)[1].encode()not in home:raise ValueError('link')
    f={k:v for k,v in old.items()if k not in ('source_size','source_box','box','pixel_crop','caption_box','risk','qa','embedded_status','transport','pdf_sha256')}
    f.update(method='author',source_hash=sha,project=project,source_id=project,prior=token,risk=[])
    if url.endswith('.pdf'):
        *bounds,title=extra
        box=list(map(float,bounds))
        with fitz.open(stream=raw,filetype='pdf')as book:
            result=check(book,dict(paper,title=title))
            if not result['verified'] or result['title_match']<.99 or result['author_hits']<2:raise ValueError('alias')
            pg=book[int(page)-1]
            if norm(old['cap'])not in norm(pg.get_text()):raise ValueError('caption')
            im=render(pg,1760/(box[2]-box[0]),box)
            f.update(credit='作者项目 · PDF',pdf=url,origin=project,box=box,source_id=url+'#page='+page,source_title=title)
    else:
        if url.encode()not in home or norm(paper['title'])not in norm(home.decode('utf8')):raise ValueError('project')
        with Image.open(io.BytesIO(raw))as img:
            if img.format!='PNG' or list(img.size)!=proof['dimensions']:raise ValueError('format')
            im=img.convert('RGB')
        f.update(credit='作者项目 · PNG',origin=url,source_size=list(im.size))
        im.thumbnail((1760,1760),Image.Resampling.LANCZOS)
    thumb=im.copy()
    thumb.thumbnail((500,465),Image.Resampling.LANCZOS)
    if describe(paper,f,thumb) is None:raise ValueError('image '+fid)
    f.update(category=old['category'],kind=old['kind'],w=im.width,h=im.height,tw=thumb.width,th=thumb.height)
    for kind,data in [('full',webp(im,93)),('thumb',webp(thumb,80))]:
        path=CACHE/'authors'/kind/pid[1:3]/(fid+'.webp')
        f[kind]=hashlib.sha256(data).hexdigest()[:16]
        f['tb' if kind=='thumb'else 'bytes']=len(data)
        if path.exists()and path.read_bytes()!=data:raise ValueError('image conflict')
        if not path.exists():atomic(path,data)
    save(DATA/'authors'/(fid+'.json'),f)
    print('verified',fid,im.size,f['source_hash'])

if __name__=='__main__':
    for entry in table('author-images.tsv'):apply(entry)
