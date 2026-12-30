import collections
import json
import re
from lxml import html
from urllib.parse import urljoin
from ingest import BASE, base, clean, export, lines, norm, pages, read, digest
from select_cv import csvfile
from meetings import annual

CACHE=BASE/'public'
OUT=BASE/'imports'
ISSUES={'10.1145/3641519':'SIGGRAPH','10.1145/3721238':'SIGGRAPH','10.1145/3799902':'SIGGRAPH','10.1145/3767308':'ACM MM'}
VENUES={v.upper():v for v in 'AAAI ICLR IJCAI SIGMOD VLDB KDD WWW CHI UIST SIGIR UbiComp ICDE NSDI VR DAC ICSE FAST SIGGRAPH CCS CVPR ICML ACL ICCV NeurIPS'.split()}
VENUES.update({'SIGKDD':'KDD','THE WEB CONFERENCE':'WWW'})
venue_re='|'.join(sorted(VENUES,key=len,reverse=True))
YEAR=r"[- ’'–:()]*?(?:20)?27\b"
NEXT=re.compile(r'(?:\b('+venue_re+r')'+YEAR+r'|\b2027 +('+venue_re+r')\b|\b(AAAI) conference on artificial intelligence[^.]{0,20}2027\b)',re.I)
NO=re.compile(r'\b(?:workshops?|symposi(?:um|a)|tutorials?|competitions?|doctoral|student abstract|challenge|grand challenge|bridge program|demo(?:nstration)?(?:s)?|extended abstracts?|short papers?|under review|submitt?ed|submission|pending|not accepted|not been accepted|withdrawn|rejected|retracted|companion|non archival|findings|industry day|tech(?:nical)? report only|review version)\b',re.I)
ACCEPT=re.compile(r'\b(?:accept(?:ed|ance)?|camera[ -]?ready|to appear|in press|will appear|published|proceedings of|publication at|appearing|oral presentation|main (?:technical )?(?:track|conference))\b',re.I)

def upcoming():
    dedup={}
    tally=[]
    count=collections.Counter()
    for path in sorted(CACHE.glob('arxiv-*.html')):
        code=path.name.split('-')[1]
        tree=html.fromstring(path.read_text('utf8'))
        for dt in tree.xpath('//dt[.//a[starts-with(@href,"/abs/")]]'):
            ax=next(iter(dt.xpath('.//a[starts-with(@href,"/abs/")]/@id')),None)
            if not ax or not re.fullmatch(r'2[456]\d{2}\.\d{5}',ax):
                continue
            count[code]+=1
            dd=dt.getnext()
            title=' '.join(clean(n.text_content()).split(':',1)[-1].strip() for n in dd.xpath('.//div[contains(@class,"list-title")]'))
            names=[clean(n.text_content()) for n in dd.xpath('.//div[contains(@class,"list-authors")]/a')]
            text=' '.join(clean(n.text_content()) for n in dd.xpath('.//div[contains(@class,"list-comments") or contains(@class,"list-journal-ref")]'))
            if not title or not names:
                continue
            record=dedup.setdefault(ax,dict(title=title,authors=names,facts=text,cats=[],origin=path.name))
            if code not in record['cats']:
                record['cats'].append(code)
            if len(text)>len(record['facts']):
                record['facts']=text
    print('Monthly lists',dict(count),'unique',len(dedup),flush=True)
    export(BASE/'arxiv_recent.jsonl.gz',([ax,p['title'],p['authors'],p['cats']] for ax,p in dedup.items()))
    for ax,p in dedup.items():
        title=p['title']
        text=p['facts']
        group=NEXT.search(text)
        if not group:
            continue
        label=next(g for g in group.groups() if g)
        venue=VENUES[label.upper()]
        status='accepted'
        if NO.search(text) or re.search(r'(?i)\b(?:ASP[- ]DAC|NAACL|EACL|ChinaVR|ICA?CVIP|AAMAS|non-archival|satellite (?:workshop|conference))\b',text):
            status='exclude or needs track check'
        elif not ACCEPT.search(text) and not re.search(r'\bJournal-ref:',text):
            status='no explicit acceptance'
        elif venue in ('CVPR','ICML','ACL','ICCV','NeurIPS','IJCAI','SIGGRAPH'):
            status='acceptance timeline unverified'
        elif venue in ('CHI','VR') and 'journal-ref:' not in text.lower() and 'main' not in text.lower() and 'full paper' not in text.lower():
            status='track unverified'
        elif re.search(r'\b(?:withdrawn|retracted)\b',title,re.I):
            status='withdrawn'
        tally.append((ax,venue,status,title,','.join(p['cats']),text))
        if status!='accepted':
            continue
        origin=URLS[p['origin']]
        link='https://arxiv.org/abs/'+ax
        pdf='https://arxiv.org/pdf/'+ax
        yield base(title,venue,2027,p['authors'],link,pdf,'',origin,'Conference',arxiv=ax,public_year=2000+int(ax[:2]),public_month=int(ax[2:4]),accepted_by='author declaration',announcement=text[:360],categories=p['cats'])
    csvfile(BASE/'year2027.csv',['arxiv','venue','decision','title','categories','evidence'],tally)

def crossref():
    done=set()
    supplement={}
    for path in sorted(CACHE.glob('*.json')):
        if not re.match(r'^(siggraph|vr|vis|mm)-\d{4}-',path.name):
            continue
        info=read(path)
        year=int(path.name.split('-')[1])
        for x in info['message']['items']:
            doi=x.get('DOI','').lower()
            if not doi or doi in done or not x.get('title'):
                continue
            proceedings=x['container-title'][0]
            venue=ISSUES.get(doi.rsplit('.',1)[0])
            if not venue and re.fullmatch(r'202[456] IEEE Conference (?:on )?Virtual Reality and 3D User Interfaces \(VR\)',proceedings):
                venue='VR'
            if not venue and re.fullmatch(r'202[456] IEEE Visualization and Visual Analytics \(VIS\)',proceedings):
                venue='IEEE VIS'
            if not venue or 'workshop' in proceedings.lower():
                continue
            done.add(doi)
            names=[' '.join([a.get('given',''),a.get('family','')]).strip() for a in x.get('author',[])]
            title=clean(re.sub('<[^>]*>','',x['title'][0]))
            if not title or not names and venue!='ACM MM':
                continue
            if venue=='ACM MM':
                supplement[norm(title)]={'doi':doi,'source':'https://doi.org/'+doi,'pages':x.get('page','')}
            elif pages(x.get('page',''))>=8:
                yield base(title,venue,year,names,'https://doi.org/'+doi,'',doi,URLS[path.name],proceedings,pages=x.get('page'))
    (BASE/'mm_doi.json').write_text(json.dumps(supplement,ensure_ascii=False,separators=(',',':')),encoding='utf8')

def vldb():
    path=CACHE/'vldb20.html'
    if not path.exists():
        return
    root=json.JSONDecoder().raw_decode(path.read_text('utf8').split('"groupedIssues":',1)[1])[0]
    for key,vol in root.items():
        if int(key)>4:
            continue
        for i in vol:
            if i.get('end_page',0)-i.get('start_page',0)<7:
                continue
            authors=i['authors'].replace(' and ', ', ')
            yield base(i['title'],'VLDB',2027,authors,URLS[path.name],i['pdf'],'',URLS[path.name],'PVLDB',volume='20',issue=key,pages=f"{i['start_page']}-{i['end_page']}",public_year=2026)

def vis():
    for year in [2024,2025]:
        path=CACHE/f'vispapers-{year}.json'
        if not path.exists():
            continue
        for i in read(path):
            if i.get('event_id')!='v-full' or i.get('paper_type')!='full':
                continue
            preprint=i.get('preprint_link') or ''
            m=re.match(r'https://arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})',preprint)
            doi=i.get('doi') or ''
            doi=doi if doi.startswith('10.') else ''
            source='https://doi.org/'+doi if doi else f'https://ieeevis.org/year/{year}/program/papers.html'
            pdf='https://arxiv.org/pdf/'+m[1] if m else ''
            p=base(i['title'],'IEEE VIS',year,[a['name'] for a in i['authors']],source,pdf,doi,URLS[path.name],'VIS Full Papers',i.get('abstract',''),paper_id=i['UID'])
            if m:
                p.update(arxiv=m[1],arxiv_evidence='conference program')
            yield p
    path=CACHE/'fullpapers-2026.html'
    if path.exists():
        src=URLS[path.name]
        tree=html.fromstring(path.read_text('utf8'))
        for n in tree.xpath('//*[@data-event-key="v-full"][@data-type="full"]'):
            link=n.xpath('.//*[@class="program-card__title-link"]')[0]
            authors=[a.text_content() for a in n.xpath('.//*[@class="program-card__person-link"]')]
            yield base(link.text_content(),'IEEE VIS',2026,authors,urljoin(src,link.get('href')),origin=src,track='VIS Full Papers',abstract=n.get('data-abstract',''),paper_id=n.get('data-paper-id'))

def manifest():
    urls={i['name']:i['url'] for i in lines(BASE/'requests.jsonl') if i['valid']}
    export(BASE/'public_inputs.jsonl',(dict(name=p.name,url=urls[p.name],bytes=p.stat().st_size,sha256=digest(p))for p in sorted(CACHE.iterdir()) if p.name in urls))

def main():
    OUT.mkdir(exist_ok=True)
    global URLS
    URLS={i['name']:i['url'] for i in lines(BASE/'requests.jsonl') if i['valid']}
    for name,fn in [('declared',upcoming),('crossref',crossref),('vldb',vldb),('vis',vis),('meetings',annual)]:
        items=list(fn())
        export(OUT/(name+'.jsonl'),items)
        print(name,len(items),collections.Counter((p['venue'],p['year'])for p in items),flush=True)
    manifest()

if __name__=='__main__':
    main()
