import collections
import gzip
import json
import re
import zlib
from ingest import BASE, base, clean, export, lines, pages, norm
from select_cv import csvfile

STORE=BASE/'public'
COMPLETED=STORE/'dblp-selected.jsonl.gz'
PREFIX=STORE/'dblp-prefix.jsonl.gz'
OUTPUT=BASE/'imports'/'additional.jsonl'
CONFERENCES={'ppopp':'PPoPP','dac':'DAC','hpca':'HPCA','micro':'MICRO','asplos':'ASPLOS','isca':'ISCA','usenix':'ATC','eurosys':'EuroSys','hpdc':'HPDC','infocom':'INFOCOM','ccs':'CCS','eurocrypt':'EUROCRYPT','sp':'S&P','crypto':'CRYPTO','uss':'USENIX Security','ndss':'NDSS','pldi':'PLDI','popl':'POPL','sigsoft':'FSE','oopsla':'OOPSLA','kbse':'ASE','issta':'ISSTA','fm':'FM','sigmod':'SIGMOD','stoc':'STOC','soda':'SODA','cav':'CAV','focs':'FOCS','lics':'LICS','siggraph':'SIGGRAPH','vr':'VR','visualization':'IEEE VIS','cscw':'CSCW','rtss':'RTSS','sc':'SC'}
SKIP=re.compile(r'\b(?:abstracts?|student research competition|lightning talks?|workshops?|tutorials?|short papers?|demonstrations?|companion|doctoral symposium|keynote|demonstration|posters?|panel discussion|withdrawn|retraction|retracted|dissertation|errata|corrigendum|sessions?|SIGGRAPH Asia|art gallery|technical briefs|research highlights|posters and demos)\b',re.I)
JOURNALS={'pacmpl':{'PLDI':'PLDI','POPL':'POPL','OOPSLA1':'OOPSLA','OOPSLA2':'OOPSLA'},'pacmse':{'FSE':'FSE','ISSTA':'ISSTA'},'pacmhci':{'CSCW1':'CSCW','CSCW2':'CSCW','CSCW':'CSCW'}}
LIMITS={'DAC':6,'INFOCOM':8,'SODA':8,'SIGGRAPH':8,'VR':8,'IEEE VIS':8,'FSE':9,'USENIX Security':8}

def records():
    if COMPLETED.is_file() or PREFIX.is_file():
        with gzip.open(COMPLETED if COMPLETED.is_file() else PREFIX,'rt',encoding='utf8') as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
        return
    partial=COMPLETED.with_suffix('.gz.part')
    if not partial.exists():
        return
    decompress=zlib.decompressobj(16+zlib.MAX_WBITS)
    carry=b''
    with partial.open('rb') as stream:
        while True:
            b=stream.read(256*1024)
            if not b:
                break
            chunk=carry+decompress.decompress(b)
            parts=chunk.split(b'\n')
            carry=parts.pop()
            for part in parts:
                if part:
                    yield json.loads(part)

def article(x):
    section,code,key=x['key'].split('/',2)
    year=int(x['year'])
    if year not in (2024,2025,2026):
        return
    title=re.sub(r'\.$','',x['title'])
    track=x.get('booktitle',x.get('journal',''))
    if section=='journals':
        issue=x.get('number','').upper()
        venue=JOURNALS.get(code,{}).get(issue)
        if code=='pacmhci':
            year_issues={'8':('CSCW1','CSCW2'),'9':('2','7'),'10':('2','6')}
            venue='CSCW' if issue in year_issues.get(x.get('volume'),()) else None
        if not venue:
            return
        track+=' '+issue
    else:
        venue=CONFERENCES.get(code)
        if not venue:
            return
        if not re.fullmatch(r'conf/'+code+r'/'+str(year)+r'(?:-\d+)?',x.get('crossref','')):
            return
        if venue=='ATC' and not re.search(r'\bATC\b',track):
            return
        if venue=='SIGGRAPH' and not re.search(r'conference|^SIGGRAPH$',track,re.I):
            return
    official=any(re.match(r'^https://(?:www\.)?(?:usenix\.org/conference/(?:usenixsecurity|atc)2[456]/presentation/|ndss-symposium\.org/ndss-paper/)',url)for url in x.get('ee',[]))
    full_session=official and not x.get('pages') and venue in ('USENIX Security','ATC','NDSS')
    if SKIP.search(title+' '+track) or pages(x.get('pages',''))<LIMITS.get(venue,8) and not full_session:
        return
    doi=next((u[16:]for u in x.get('ee',[])if u.startswith('https://doi.org/')),'')
    pdf=next((u for u in x.get('ee',[]) if re.fullmatch(r'https://(?:www\.)?(?:usenix\.org|ndss-symposium\.org|drops\.dagstuhl\.de|arxiv\.org)/[^ ]+\.pdf',u)),'')
    source='https://doi.org/'+doi if doi else next((u for u in x.get('ee',[]) if u.startswith('https://')),'')
    if not source:
        return
    return base(title,venue,year,x['author'],source,pdf,doi,'https://dblp.org/rec/'+x['key'],track,volume=x.get('volume'),issue=x.get('number'),pages=x.get('pages'))

def main():
    known=set()
    for f in (BASE/'imports').glob('*.jsonl'):
        if f!=OUTPUT:
            known.update((p['venue'],norm(p['title']))for p in lines(f))
    with gzip.open(BASE/'inventory.jsonl.gz','rt',encoding='utf8') as f:
        for row in f:
            p=json.loads(row)
            if p['venue'] in ('VR','SC','SIGGRAPH','SIGMOD','IEEE VIS') and not p.get('bulk_source'):
                known.add((p['venue'],norm(p['title'])))
    tracks=collections.Counter()
    extra=[]
    for x in records():
        code=x['key'].split('/')[1]
        k=(code,x['year'],x.get('crossref',x.get('number','')),x.get('booktitle',x.get('journal','')))
        tracks[k]+=1
        if code not in CONFERENCES and code not in JOURNALS:
            continue
        p=article(x)
        if not p:
            continue
        if (p['venue'],norm(p['title'])) in known:
            continue
        p['bulk_source']='DBLP 2026-12-01'
        extra.append(p)
    csvfile(BASE/'conference_tracks.csv',['venue_key','year','volume_or_track','title','count'],([*k,v]for k,v in sorted(tracks.items())))
    if extra:
        OUTPUT.parent.mkdir(exist_ok=True)
        export(OUTPUT,sorted(extra,key=lambda p:(p['venue'],p['year'],p['title'])))
    print('Snapshot', 'complete' if COMPLETED.is_file() else 'partial',sum(tracks.values()),'added',len(extra),collections.Counter(p['venue']for p in extra))

if __name__=='__main__':
    main()
