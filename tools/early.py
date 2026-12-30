import argparse,csv,collections
from shared import *

def supplement():
    path=ROOT/'sources'/'coverageaudit'/'early.tsv'
    if not path.is_file():return {}
    review={}
    with path.open(encoding='utf-8-sig') as data:
        for row in csv.DictReader(data,delimiter='\t'):
            version=row['version']
            ax=row['arxiv']
            text=row['declaration']
            if row['year']!='2027' or not re.fullmatch(r'v[1-9]\d*',version):raise ValueError('version '+row['id'])
            if not re.fullmatch(r'2[456]\d{2}\.\d{4,5}',ax) or row['posted_by'][:4]!='2026':raise ValueError('public date '+row['id'])
            if row['venue'] not in text or not re.search(r'2027|\b27\b',text) or re.search(r'(?i)workshop|under review|submitted to|withdrawn',text):raise ValueError('venue '+row['id'])
            if row['id'] in review:raise ValueError('repeated supplement')
            review[row['id']]=dict(row,version=version[1:],published='',updated='',available_by=row['posted_by'],archive_title='',archive_version='')
    return review

def evidence():
    source=ROOT/'sources'/'early_review.tsv'
    if not source.is_file():return {}
    with source.open(encoding='utf-8-sig') as stream:
        data=list(csv.DictReader(stream,delimiter='\t'))
    review={r['id']:r for r in data}
    if len(review)!=len(data):raise ValueError('duplicate reviews')
    if (DATA/'topic-hints.tsv').exists():
        more=supplement()
        if set(more)&set(review):raise ValueError('conflicting year audit')
        review.update(more)
    return review

def sync(d,review):
    if d['year']!=2027 or not review:return d
    r=review[d['id']]
    if (d['venue'],d['arxiv'],norm(d['title']))!=(r['venue'],r['arxiv'],norm(r['title'])):raise ValueError('stale review '+r['id'])
    target=r['arxiv']+'v'+r['version']
    if r['source']!='https://arxiv.org/abs/'+target or r['pdf']!='https://arxiv.org/pdf/'+target:raise ValueError('invalid version '+d['id'])
    if not (r['available_by'][:4] in ('2024','2025','2026') and (not r['published'] or r['published']<=r['available_by'])):raise ValueError('date '+d['id'])
    d.update(authors=r['authors'],source=r['source'],public_by=r['available_by'],reviewed_version=target)
    if r['archive_title'] and norm(r['archive_title'])!=norm(r['title']):d['previous_title']=r['archive_title']
    if d.get('pdf')!=r['pdf']:
        d['pdf']=r['pdf']
        d['alternates']=[]
        d['links']=[r['pdf']]
        if r['archive_version'] and r['archive_version']!=r['version']:d.pop('arxiv_license',None)
    return d

def apply():
    review=evidence()
    if not review:raise ValueError('no 2027 review file')
    for name in ['candidates','pdf-plan']:
        path=DATA/(name+'.jsonl')
        docs=[sync(d,review) for d in rows(path)]
        count=sum(d['year']==2027 for d in docs)
        if name=='candidates' and count!=len(review):raise ValueError('review incomplete')
        dump(path,docs)
        print(name,count,'version-pinned papers')

def queue():
    from catalogue import table
    skip={pid for pid,rule,*rest in table('papers.tsv') if rule in ('hold','omit')}
    revisions=[]
    new=[]
    for d in rows(DATA/'pdf-plan.jsonl'):
        pid=d['id']
        if d['year']!=2027 or pid in skip:continue
        if not d.get('reviewed_version'):raise ValueError('not pinned')
        path=DATA/'records'/(pid+'.json')
        receipt=CACHE/'proof'/(pid+'.json')
        if path.exists() or receipt.exists():
            old=read(path if path.exists() else receipt)
            if old.get('pdf')!=d['pdf']:revisions.append(d)
            continue
        new.append(d)
    for group,items in [('revisions',revisions),('pinned',new)]:
        dump(DATA/(group+'.jsonl'),items)
        print(group,len(items),collections.Counter(d['venue'] for d in items))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--apply',action='store_true')
    a=p.parse_args()
    if a.apply:apply()
    queue()
