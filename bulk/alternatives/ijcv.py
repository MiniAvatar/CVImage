from pathlib import Path
import re,json,html,unicodedata,hashlib,io,collections
from urllib.parse import unquote,urlsplit
from PIL import Image

ROOT=Path(__file__).resolve().parent
DATA=ROOT.parents[1]/'data'
SAMPLE='c267245bfae31'
JOURNAL='International Journal of Computer Vision'
DOI_RE=r'10\.1007/s11263-\d{3}-\d{5}-[a-z0-9]'
def norm(value):
    return ''.join(x for x in unicodedata.normalize('NFKD',value).casefold()if x.isalnum())
def require(test,label):
    if not test:raise ValueError(label)
def queue():
    oa={r['doi']:r for r in map(json.loads,(DATA.parent/'sources/oa_links.jsonl').open(encoding='utf8'))if r['venue']=='IJCV' and r.get('license')=='cc-by'and r.get('version')=='publishedVersion'}
    blocked={a[0] for a in (z.split('\t')for z in (DATA/'papers.tsv').read_text(encoding='utf-8-sig').splitlines())if len(a)>1 and a[1]in ('omit','hold')}
    for x in map(json.loads,(DATA/'candidates.jsonl').open(encoding='utf8')):
        if x['venue']!='IJCV' or x['year']not in (2024,2025)or x['id']in blocked or x.get('arxiv'):continue
        d=x['doi']
        src=oa.get(d)
        if not src or src['url']!='https://link.springer.com/content/pdf/'+d+'.pdf' or not re.fullmatch(DOI_RE,d):continue
        if norm(x['title'])!=norm(src['title']) or (DATA/'records'/(x['id']+'.json')).exists():continue
        row={k:x[k]for k in ('id','venue','year','title','authors','source','doi')}
        yield dict(row,article='https://link.springer.com/article/'+d,openalex=src['openalex'])
def index(row,raw,exclusions=None):
    text=raw.decode('utf8')
    metas={k:html.unescape(v)for k,v in re.findall(r'<meta name="citation_(\w+)" content="([^"]+)"',text)}
    entities=[json.loads(s).get('mainEntity')for s in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>',text,re.S)]
    doc,=[e for e in entities if isinstance(e,dict)and e.get('@type')=='ScholarlyArticle']
    d=row['doi']
    require(re.fullmatch(DOI_RE,d)and doc['sameAs']==row['source']=='https://doi.org/'+d and metas['doi']==d,'doi')
    require(doc['isAccessibleForFree'] is True and re.fullmatch(r'https?://creativecommons\.org/licenses/by/4\.0/',doc['license']),'license')
    require(metas['journal_title']==doc['isPartOf']['name']==JOURNAL and row['venue']=='IJCV','journal')
    require(metas['publication_date'].split('/')[0]==str(row['year']),'issue year')
    require(norm(row['title'])==norm(doc['headline'])==norm(metas['title']),'title')
    byline=[a['name']for a in doc['author']]
    if [norm(a)for a in byline]!=[norm(a)for a in row['authors'].split(',')]:
        exceptions=(ROOT/'bylines.jsonl')
        candidates=[x for x in map(json.loads,exceptions.read_text(encoding='utf8').splitlines())if x['pid']==row['id']]if exceptions.exists()else[]
        require(len(candidates)==1,'authors')
        ex=candidates[0]
        require(ex['doi']==d and ex['article_sha256']==hashlib.sha256(raw).hexdigest()and ex['authors']==row['authors']and byline==ex['author_metadata'],'byline mismatch')
        row=dict(row,candidate_authors=row['authors'],authors=', '.join(byline),byline_review=ex['reason'])
    images={}
    for url in doc['image']:
        a=urlsplit(url)
        require((a.scheme,a.netloc)==('https','media.springernature.com')and not (a.query or a.fragment),'host')
        path=unquote(a.path)
        m=re.fullmatch(r'/lw1200/springer-static/image/art:'+re.escape(d)+r'/MediaObjects/(11263_\d{4}_\d+_Fig(\d+)_HTML\.(?:png|jpg|jpeg))',path)
        if not m and exclusions is not None and re.fullmatch(r'/lw1200/springer-static/image/art:'+re.escape(d)+r'/MediaObjects/11263_\d{4}_\d+_Fig\d+[a-z]+_HTML\.(png|jpg|jpeg)',path):
            exclusions.append(dict(pid=row['id'],number=re.search('Fig([0-9]+[a-z]+)_HTML',path)[1],article=row['article'],image_url=url,reason='partial figure panel'))
            continue
        if not m and exclusions is not None and re.fullmatch(r'/lw1200/springer-static/image/art:'+re.escape(d)+r'/MediaObjects/11263_\d{4}_\d+_Fig[a-z]+_HTML\.(png|jpg|jpeg|gif)',path):
            exclusions.append(dict(pid=row['id'],number=None,article=row['article'],image_url=url,reason='not a numbered figure'))
            continue
        require(m and m[2]not in images,'image attribution')
        images[m[2]]=(m[1],url)
    rows=[]
    for node in re.findall(r'<figure>(.+?)</figure>',text,re.S):
        n=re.search(r'<b id="Fig(\d+)"',node)
        if not n:continue
        num=n[1]
        if num not in images and exclusions is not None:
            exclusions.append(dict(pid=row['id'],number=num,article=row['article'],reason='no image in structured article index'))
            continue
        fname,url=images[num]
        desc='figure-'+num+'-desc'
        img,=[t for t in re.findall(r'<img [^>]+>',node) if 'aria-describedby="'+desc+'"'in t]
        require('aria-describedby="'+desc+'"'in img and re.search(r'alt="Fig\.\s+'+num+'"',html.unescape(img)) and '/'+fname+'"'in img,'figure mismatch')
        caption,=re.findall(r'<div [^>]*id="'+desc+r'">(.*?)</div>',node,re.S)
        if '<img ' in caption and exclusions is not None:
            exclusions.append(dict(pid=row['id'],number=num,article=row['article'],image_url=url,reason='caption requires inline images'))
            del images[num]
            continue
        caption=' '.join(html.unescape(re.sub(r'<[^>]+>','',caption)).split())
        short_ok=(d,num,caption)==('10.1007/s11263-025-02550-z','3','Pipeline for TOLM')
        if len(caption)<=20 and not short_ok and exclusions is not None:
            exclusions.append(dict(pid=row['id'],number=num,article=row['article'],image_url=url,caption=caption,reason='short caption'))
            del images[num]
            continue
        require(len(caption)>20 or short_ok,'caption')
        flag=bool(re.search(r'\b(copyright|adapted from|reprinted|reproduced|permission|credit|courtesy)\b|©',caption,re.I))
        rows.append(dict(row,number=num,caption=caption,credit_warning=flag,license=doc['license'],volume=metas['volume'],online=doc['datePublished'][:10],image_url=url,article_sha256=hashlib.sha256(raw).hexdigest()))
    require(len(rows)==len(images)>0 and {r['number']for r in rows}==set(images),'ambiguous figures')
    return rows
def describe(row,raw):
    im=Image.open(io.BytesIO(raw))
    require(im.width*im.height<=12000000 and im.format in ('PNG','JPEG'),'format')
    require(row['image_url'].lower().endswith('.png')==(im.format=='PNG'),'mime mismatch')
    im.verify()
    im=Image.open(io.BytesIO(raw))
    im.load()
    return dict(row,width=im.width,height=im.height,sha256=hashlib.sha256(raw).hexdigest(),size=len(raw))
def save(name,rows):
    (ROOT/name).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n'for r in rows),encoding='utf8')
if __name__=='__main__':
    candidates=list(queue())
    sample=next((x for x in candidates if x['id']==SAMPLE),None)
    if sample is None:
        cached=json.loads((ROOT/'sample.jsonl').read_text(encoding='utf8').splitlines()[0])
        sample={k:cached[k]for k in ('id','venue','year','title','authors','source','doi','article','openalex')}
    rows=index(sample,(ROOT/'sample.html').read_bytes())
    for i,r in enumerate(rows):
        if r['number']=='2':
            rows[i]=describe(r,(ROOT/'c267245bfae31-2.png').read_bytes())
    save('oa_queue.jsonl',candidates)
    save('sample.jsonl',rows)
    print(len(candidates),collections.Counter(x['year'] for x in candidates),len(rows))
