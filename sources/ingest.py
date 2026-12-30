import argparse
import collections
import gzip
import hashlib
import html
import json
import os
import re
import unicodedata
from pathlib import Path

BASE = Path(__file__).resolve().parent
YEARS = {2024, 2025, 2026}
TRACKS = re.compile(r'^(?:AAAI (?:Technical|Special) Track|Intelligent Robots|Main Track|AI |AI4Tech|Survey Track|Human-Centred AI|Uncertainty in AI|Search|Research Track|Applied Data Science|Datasets and Benchmarks|Proceedings)')
JOURNALS = dict(zip('tmm tmc pami tifs bioinformatics tvcg tip tkde tit tdsc tcad ijcv ton jsac chinaf tsc tc tosem tog tse tpds tois ijmms ai taco iandc vldb tochi siamcomp pieee jacm tos joc tocs tods toplas'.split(),'TMM TMC TPAMI TIFS Bioinformatics TVCG TIP TKDE TIT TDSC TCAD IJCV ToN JSAC SCIS TSC TC TOSEM TOG TSE TPDS TOIS IJHCS AI TACO IANDC VLDBJ TOCHI SICOMP PIEEE JACM TOS JoC TOCS TODS TOPLAS'.split()))
CONFERENCES = {'mm': ('ACM MM',8), 'acl':('ACL',0),'chi':('CHI',8),'sigir':('SIGIR',8),'icde':('ICDE',9),'uist':('UIST',8),'mobicom':('MobiCom',8),'sc':('SC',8),'icse':('ICSE',9),'sigcomm':('SIGCOMM',8),'sosp':('SOSP',8),'osdi':('OSDI',8),'nsdi':('NSDI',8),'fast':('FAST',8)}
CCF = 'https://www.ccf.org.cn/Academic_Evaluation/By_category/2026-03-31/870181.shtml'
MM_PROGRAM = 'https://2026.acmmm.org/site/technical-programme.html'

def read(path):
    return json.loads(path.read_text('utf-8-sig'))

def lines(path):
    with path.open(encoding='utf-8-sig') as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)

def clean(text):
    return ' '.join(html.unescape(str(text or '')).replace('\u200b','').replace('\ufeff','').split())

def norm(text):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', text).lower())

def author_names(authors):
    return {norm(re.sub(r'\s+\d{4}$', '', a.strip())) for a in authors.split(',') if a.strip()}

def web(value):
    url = clean(value)
    return url if re.fullmatch(r'https?://[a-zA-Z0-9.-]+/[^ <>"]+',url) else ''

def pages(string):
    m = re.search(r'(\d+)[–-](?:\d+:)?(\d+)', string or '')
    return int(m[2])-int(m[1])+1 if m else 0

def base(title, venue, year, authors, source, pdf='', doi='', origin='', track='', abstract='', **kw):
    if isinstance(authors,list):
        authors = ', '.join(authors)
    item = {'title':clean(title),'venue':venue,'year':int(year),'authors':clean(authors),'source':web(source),'pdf':web(pdf),'doi':clean(doi),'origin':web(origin),'track':clean(track),'abstract':clean(abstract),'alternates':[]}
    item.update({k:v for k,v in kw.items() if v})
    return item

def ml(root):
    supplements = {k:read(root/'ml'/f) for k,f in [('IL','supplement_IL26.json'),('MC','supplement_MC26.json'),('NP','raw/NP26abs2.json')]}
    for i in lines(root/'ml/catalog.jsonl'):
        if i['venue']=='TMLR' or i['year'] not in YEARS:
            continue
        forum = web(i.get('forum'))
        if not re.fullmatch(r'https://openreview\.net/forum\?id=[\w-]+',forum):
            forum=''
        virtual = web(i.get('virtual'))
        abstract = i.get('abstract') or supplements.get(i['code'],{}).get(virtual.rsplit('/',1)[-1],'')
        p = base(i['title'],i['venue'],i['year'],i['authors'],i['url'],i['pdf'],i['doi'],i['source'],i['track'],abstract,forum=forum,virtual=virtual,topic=i['topic'])
        if not valid_pdf(p['pdf']):
            p['pdf']=''
        if forum:
            pdf = forum.replace('/forum?', '/pdf?')
            if not p['pdf']:
                p['pdf']=pdf
            elif p['pdf']!=pdf:
                p['alternates'].append(pdf)
        yield p

def valid_pdf(link):
    return link.endswith('.pdf') or re.match(r'https://(openreview\.net/pdf\?id=|arxiv\.org/pdf/)',link)

def listings(root):
    vision=set()
    for year in sorted(YEARS):
        f=root/'dm'/('ij%d.html'%year)
        text=f.read_text('utf8',errors='replace')
        for section in re.findall(r'<h3[^>]*>\s*Computer Vision\s*</h3>(.*?)</ul>',text,re.S|re.I):
            vision.update((year,n) for n in re.findall(r'\bid="paper([0-9]+)"',section))
    for code in ('IJ','AA','KD','WW'):
        for i in read(root/'dm'/(code+'_listing.json')):
            if i['year'] not in YEARS:
                continue
            if not TRACKS.match(i['track']) or not i.get('pages') or isinstance(i['pages'],list) and i['pages'][-1]<8:
                continue
            topic = 'Computer Vision' if code=='IJ' and (i['year'],i['number']) in vision else ''
            p=base(i['title'],i['venue'],i['year'],i['authors'],i['url'],i['pdf'],i['doi'],i['source'],i['track'],i.get('abstract'),pages=i.get('pages'),topic=topic)
            if code=='IJ' and p['pdf'].startswith('https://ijcai.org/'):
                p['alternates'].append(p['pdf'].replace('://ijcai.org/','://www.ijcai.org/'))
            if code in ('KD','WW'):
                p['authors']=p['authors'].replace('; ', ', ')
                p['publisher_pdf']=p['pdf']
                p['pdf']=''
            yield p

def mm(root):
    supplement=read(BASE/'mm_doi.json') if (BASE/'mm_doi.json').exists() else {}
    def papers(node):
        if isinstance(node,list):
            for child in node:
                yield from papers(child)
        if isinstance(node,dict):
            if 'title' in node and str(node.get('paper_id','')).startswith('mfp'):
                yield node
            else:
                for child in node.values():
                    yield from papers(child)
    done=set()
    for i in papers(read(root/'refs/cache/mmprogram.json')):
        if i['paper_id'] in done:
            continue
        done.add(i['paper_id'])
        title=re.sub(r'\$?</?(?:sup|sub)>\$?','',clean(i['title']),flags=re.I)
        metadata=supplement.get(norm(title),{})
        yield base(title,'ACM MM',2026,i['authors'],metadata.get('source',MM_PROGRAM),doi=metadata.get('doi',''),origin=MM_PROGRAM,track=i['track'],abstract=i.get('abstract'),paper_id=i['paper_id'],pages=metadata.get('pages'))

def proceedings(root):
    for code,(venue,length) in CONFERENCES.items():
        f=root/'dblp'/('conf_'+code+'.jsonl')
        if not f.is_file():
            continue
        for i in lines(f):
            if i['year'] not in YEARS:
                continue
            links=i['ee']
            doi=next((x[16:] for x in links if x.startswith('https://doi.org/')),'')
            source='https://doi.org/'+doi if doi else next(iter(links),'')
            pdf=next((url for url in links if url.endswith('.pdf')),'')
            if venue=='ACL':
                source=next((x for x in links if re.fullmatch(r'https://aclanthology.org/202[456]\.acl-long\.\d+/?',x)), '')
                if not source:
                    continue
                source=source.rstrip('/')+'/'
                pdf=source.rstrip('/')+'.pdf'
            else:
                full_session=i['year']==2024 and not i.get('pages') and (venue=='SC' and doi.startswith('10.1109/SC41406.2024.') or venue=='NSDI' and source.startswith('https://www.usenix.org/conference/nsdi24/presentation/'))
                if not i['track'].endswith('/'+str(i['year'])) or pages(i['pages'])<length and not full_session:
                    continue
            if not source:
                continue
            yield base(i['title'],venue,i['year'],i['authors'],source,pdf,doi,'https://dblp.org/rec/'+i['key'],i['book'],pages=i['pages'])

def journals(root):
    for i in lines(root/'ccf_journal_audit/sweep_full.jsonl'):
        y=int(i['year'])
        if y not in YEARS or i['journal'] not in JOURNALS:
            continue
        title=re.sub(r'\.$','',i['title'])
        venue=JOURNALS[i['journal']]
        doi=i.get('doi','')
        origin='https://dblp.org/rec/journals/'+i['journal']+'/'+i['key']
        source='https://doi.org/'+doi if doi else origin
        yield base(title,venue,y,i['authors'],source,'',doi,origin,'Journal',volume=i.get('volume'),issue=i.get('number'),pages=i.get('pages'))

def designated(root):
    calendars={}
    for year in YEARS:
        for v,key in [('SIGMOD','s24b' if year==2024 else 's%d'%(year%100)),('UbiComp','u%d'%(year%100))]:
            calendars[v,year]=read(root/'ccf_journal_audit'/(key+'.json'))['url']
    for i in lines(root/'ccf_journal_audit/sweep_full.jsonl'):
        if i['journal'] not in {'imwut','pacmmod'}:
            continue
        y=int(i['year'])
        number=int(i['number'])
        if i['journal']=='imwut':
            venue='UbiComp'
            year=y+int(number==4)
            if number not in (1,2,3,4):
                continue
        else:
            venue='SIGMOD'
            year=y+int(number in (4,6))
            if number not in (1,3,4,6) or y==2023:
                continue
        if year not in YEARS or pages(i.get('pages',''))<8:
            continue
        link='https://dblp.org/rec/journals/'+i['journal']+'/'+i['key']
        yield base(re.sub(r'\.$','',i['title']),venue,year,i['authors'],'https://doi.org/'+i['doi'],'',i['doi'],link,i['journal'].upper(),volume=i['volume'],issue=i['number'],pages=i['pages'],public_year=y,program=calendars[venue,year],year_basis='proceedings volume and issue')

def vldb(root):
    for i in lines(root/'dblp/journals_pvldb.jsonl'):
        year=int(i['volume'])+2007
        if year not in YEARS or int(i['number'])>11 or pages(i['pages'])<8:
            continue
        doi=next((x[16:] for x in i['ee'] if x.startswith('https://doi.org/')),'')
        pdf=next((x for x in i['ee'] if x.startswith('https://www.vldb.org/') and x.endswith('.pdf')),'')
        origin='https://dblp.org/rec/'+i['key']
        yield base(i['title'],'VLDB',year,i['authors'],'https://doi.org/'+doi if doi else origin,pdf,doi,origin,'PVLDB',volume=i['volume'],issue=i['number'],pages=i['pages'],public_year=i['year'])

def extras():
    for path in sorted((BASE/'imports').glob('*.jsonl')):
        yield from lines(path)

def arxiv(root,pool):
    candidates=collections.defaultdict(list)
    for p in pool:
        candidates[norm(p['title'])].append(p)
    for ax,title,names in lines(root/'dblp/axwriters.jsonl'):
        if not re.fullmatch(r'2[1-6]\d{2}\.\d{4,5}',ax):
            continue
        for p in candidates.get(norm(title),[]):
            matches=author_names(p['authors']) & author_names(names)
            if not matches or int(ax[:2])+2000 > p['year']+1:
                continue
            if len(matches)==1 and min(len(author_names(p['authors'])),len(author_names(names)))>=4 and norm(names.split(',')[0]) not in matches:
                continue
            pdf='https://arxiv.org/pdf/'+ax
            if p.get('arxiv') and ax!=p['arxiv']:
                continue
            p.update(arxiv=ax,arxiv_evidence='exact title and %d author match(es)'%len(matches))
            if not p['pdf']:
                p['pdf']=pdf
            elif pdf!=p['pdf'] and pdf not in p['alternates']:
                p['alternates'].append(pdf)
    path=BASE/'arxiv_recent.jsonl.gz'
    if path.exists():
        with gzip.open(path,'rt',encoding='utf8') as stream:
            for line in stream:
                ax,title,authors,cats=json.loads(line)
                for p in candidates.get(norm(title),[]):
                    if p.get('arxiv') and p['arxiv']!=ax or p['year']<2025:
                        continue
                    matches=author_names(', '.join(authors))&author_names(p['authors'])
                    first=norm(authors[0])
                    if len(matches)<2 and first not in matches:
                        continue
                    p.update(arxiv=ax,categories=cats,arxiv_evidence='exact recent arXiv title and %d shared names'%len(matches))
                    pdf='https://arxiv.org/pdf/'+ax
                    if not p['pdf']:
                        p['pdf']=pdf
                    elif p['pdf']!=pdf and pdf not in p['alternates']:
                        p['alternates'].append(pdf)
    return pool

def export(path,items):
    temp=path.with_suffix(path.suffix+'.part')
    with (gzip.open(temp,'wt',encoding='utf-8',compresslevel=4) if path.name.endswith('.gz') else temp.open('w',encoding='utf-8',newline='\n')) as out:
        for item in items:
            out.write(json.dumps(item,ensure_ascii=False,separators=(',',':'))+'\n')
    os.replace(temp,path)

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for piece in iter(lambda: stream.read(2**20),b''):
            h.update(piece)
    return h.hexdigest()

def run(root):
    all_papers=[]
    for fn in ml,listings,mm,proceedings,journals,vldb,designated:
        group=list(fn(root))
        print(fn.__name__,len(group),collections.Counter(i['venue'] for i in group),flush=True)
        all_papers.extend(group)
    all_papers.extend(extras())
    arxiv(root,all_papers)
    files=['ml/catalog.jsonl','ml/supplement_IL26.json','ml/supplement_MC26.json','ml/raw/NP26abs2.json','dblp/axwriters.jsonl','ccf_journal_audit/sweep_full.jsonl','refs/cache/mmprogram.json']
    files.extend('dm/'+x+'_listing.json' for x in ('IJ','AA','KD','WW'))
    files.extend('dm/ij%d.html'%y for y in YEARS)
    files.extend('dblp/conf_'+code+'.jsonl' for code in CONFERENCES)
    files.append('dblp/journals_pvldb.jsonl')
    files.extend('ccf_journal_audit/'+k+'.json' for k in ['s24b','s25','s26','u24','u25','u26'])
    receipts=[dict(name=f,bytes=(root/f).stat().st_size,sha256=digest(root/f)) for f in sorted(files) if (root/f).exists()]
    export(BASE/'inputs.jsonl',receipts)
    export(BASE/'inventory.jsonl.gz',all_papers)
    print('Inventory',len(all_papers),sum('arxiv' in i for i in all_papers),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('snapshot',type=Path)
    run(parser.parse_args().snapshot)
