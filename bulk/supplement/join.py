import collections
import csv
import gzip
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
BULK = ROOT.parent
DATA = BULK.parent/'data'
ATLAS = 'https://huggingface.co/datasets/fredzzp/fig1-atlas/resolve/6074a53c0c25a7ff0ffc4a3922599aca3198a45f/images/'
TEASER = 'https://raw.githubusercontent.com/qwdwqfwq/topconf-paper-figure-gallery/1b8e1525b7ae54dcff4231241d862c34c7834b44/'
R37 = 'https://huggingface.co/datasets/CIawevy/paper-figure-library/resolve/9be8f962efc26a069cb19ae6d7563e08e82bf61b/'

def norm(s):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', s.lower()))

def rows(src):
    with src.open(encoding='utf8') as fp:
        yield from map(json.loads, fp)

def names(a):
    a = a.split(',') if isinstance(a,str) else a
    return {norm(re.sub(r' \d{4}$', '', n.strip())) for n in a if len(norm(n))>3}

def existing():
    seen = {r[0] for r in rows(DATA/'art-plan.jsonl')} | {r['id'] for r in rows(DATA/'pilot.jsonl')} | {p.stem for p in (DATA/'records').rglob('*.json')}
    if (DATA/'art-candidates.jsonl').is_file():
        seen.update(r['id'] for r in rows(DATA/'art-candidates.jsonl'))
    seen.update(f.stem.split('-')[0] for f in (DATA/'art').rglob('*.json'))
    return seen

def db():
    seen = existing()
    candidates = collections.defaultdict(list)
    old = set()
    for r in rows(DATA/'candidates.jsonl'):
        sig = norm(r['title'])
        if r['id'] in seen:
            old.add(sig)
        else:
            candidates[(r['venue'].lower(), int(r['year']), sig)].append(r)
    return {key:ls[0] for key,ls in candidates.items() if len(ls)==1 and key[2] not in old}

def match(base, venue, year, title, authors):
    p = base.get((venue.lower(),int(year),norm(title)))
    if not p:
        return
    common = names(authors) & names(p['authors'])
    if len(common)<min(2,max(1,len(names(authors)))):
        return
    if not p['source'].startswith(('https://','http://')):
        return
    return p

def credit(r):
    return dict(pid=r['id'], title=r['title'], authors=r['authors'], source=r['source'], venue=r['venue'], year=r['year'])

def license_id(s):
    return (s or '').split('://')[-1].rstrip('/').removeprefix('www.')

def save(name, rows):
    with (ROOT/(name+'.jsonl')).open('w', encoding='utf8', newline='\n') as fp:
        for r in rows:
            fp.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    print(name,len(rows),len(set(r['pid'] for r in rows)), dict(collections.Counter(r['venue']+str(r['year']) for r in rows)), dict(collections.Counter(r.get('reason') for r in rows if r.get('reason'))))

def atlas(base):
    atlas = list(rows(BULK/'fig1.jsonl'))
    ids = {r['arxiv'].split('/')[-1] for r in atlas}
    aliases = {}
    for f in (BULK/'arxiv_13_22.tsv.gz',ROOT/'nov.tsv'):
        if not f.is_file():
            continue
        with (gzip.open(f,'rt',encoding='utf8') if f.suffix=='.gz' else f.open(encoding='utf8')) as fp:
            for line in fp:
                ax,v,l=line.strip().split('\t')[:3]
                if ax in ids:
                    aliases[ax] = license_id(l)
    matched = []
    pending = []
    for r in atlas:
        venue,year = r['venue'].split()
        p = match(base,venue,year,r['title'],r['authors'])
        if not p:
            continue
        ax = r['arxiv'].split('/')[-1]
        cur = license_id(r['license'])
        expected = (p.get('arxiv') or '').split('v')[0]
        l1 = aliases.get(ax)
        l2 = license_id(p.get('arxiv_license')) if expected==ax else ''
        reason = None
        if expected and ax!=expected:
            reason = 'arxiv_mismatch'
        elif not re.fullmatch('(iclr|icml|neurips)26-[0-9]+[.]png', r['file_name']) or not re.fullmatch('[0-9]{4}[.][0-9]{5}',ax):
            reason = 'invalid_ref'
        elif len(r['caption'].strip())<14:
            reason = 'short_caption'
        elif not cur.startswith('creativecommons.org/') or (l1 and cur!=l1) or (l2 and cur!=l2):
            reason = 'license_mismatch'
        elif not l1 and not l2:
            reason = 'unconfirmed_license'
        elif not expected:
            reason = 'missing_ax'
        d = dict(**credit(p), arxiv=ax, arxiv_abs=r['arxiv'], caption=r['caption'], number=1, license=r['license'], image_url=ATLAS+r['file_name'], file_name=r['file_name'], dataset='fredzzp/fig1-atlas', dataset_id=r['id'])
        if reason:
            pending.append(dict(**d,reason=reason))
        else:
            matched.append(d)
    save('fig1_extra',matched)
    save('fig1_pending',pending)

def library(base):
    matched,pending = [], []
    metadata = {}
    for path in (BULK/'pack-stage/library').glob('meta-*.json.gz'):
        with gzip.open(path,'rt',encoding='utf8') as fp:
            metadata.update(json.load(fp))
    with (BULK/'r37.csv').open(encoding='utf-8-sig',newline='') as src:
        for r in csv.DictReader(src):
            if not r['venue'][-4:].isdigit():
                continue
            p = match(base,r['venue'][:-4],r['venue'][-4:],r['title'],json.loads(r['authors']))
            if not p:
                continue
            risk = json.loads(r['delivery_risk'] or '{}')
            crop = dict(metadata.get(r['image_sha256'],{}))
            reason = None
            if p['source']!=r['paper_url'] or (p['venue'] in ('ICCV','CVPR') and r['pdf_url'] not in {p.get('pdf'),p.get('official')}):
                reason = 'source_mismatch'
            elif r['paper_in_current_handoff']!='True' or risk.get('blocking_evidence'):
                reason = 'hold'
            elif crop.pop('dataset_id',None)!=r['paper_id'] or crop.pop('number',None)!=r['number'] or crop.pop('page',None)!=r['page'] or not crop.get('bbox') or not crop.get('crop_bbox'):
                reason = 'missing_crop_metadata'
            elif not r['number'].isdigit() or not r['page'].isdigit() or min(int(r['number']),int(r['page']))<=0 or len(r['caption'].strip())<14 or not re.fullmatch('[a-f0-9]{64}',r['image_sha256']):
                reason = 'invalid'
            if reason:
                pending.append(dict(**credit(p),reason=reason, archive=r['paper_url'], sha256=r['image_sha256']))
                continue
            matched.append(dict(**credit(p), arxiv=p.get('arxiv',''), img_paper=r['paper_url'], img_pdf=r['pdf_url'], page=int(r['page']), caption=r['caption'], number=int(r['number']), image_url=R37+quote(r['image']), sha256=r['image_sha256'], quality=r['qa'], risk=risk.get('risk_flags') or [], dataset='CIawevy/paper-figure-library', dataset_id=r['paper_id']))
            matched[-1].update(crop)
    save('r37_extra',matched)
    save('r37_pending',pending)

def teaser(base):
    meta = {}
    for name in ('20261219-expanded.json','20261219.json','reviewed.json'):
        if (ROOT/name).exists():
            obj = json.loads((ROOT/name).read_bytes())
            if isinstance(obj,dict):
                meta.update(obj)
            else:
                for r in obj:
                    meta[r['id']] = r
    matched, missing = [], []
    for r in json.loads((BULK/'teaser.json').read_bytes()):
        p = match(base,r['venue'],r['year'],r['title'],r['authors'])
        if not p:
            continue
        c = meta.get(r['id'],{})
        num = c.get('figure') or r.get('figure_number')
        page = c.get('page') or r.get('pdf_page')
        box = c.get('bbox') or c.get('box')
        url = r['pdf_source']
        d = dict(**credit(p), img_paper=r['paper'], img_pdf=url, number=num, page=page, bbox=box, image_url=TEASER+quote(r['image']), dataset='qwdwqfwq/topconf-paper-figure-gallery',dataset_id=r['id'], image_size=[r['w'],r['h']])
        reason = None
        ax = re.search(r'/(\d{4}\.\d{5})',url)
        if c.get('pdf_source',url)!=url or (ax and p.get('arxiv') and ax[1]!=p['arxiv'].split('v')[0]):
            reason = 'source_mismatch'
        elif not isinstance(num,int) or num<1:
            reason = 'no_number'
        elif not isinstance(page,int) or page<1 or not box or len(box)!=4 or box[2]<=box[0] or box[3]<=box[1]:
            reason = 'no_box'
        if reason:
            missing.append(dict(**d,reason=reason))
        else:
            matched.append(dict(**d,reason='no_caption'))
    save('teaser_boxes',matched)
    save('teaser_pending',missing)

if __name__=='__main__':
    base = db()
    print('eligible',len(base))
    atlas(base)
    library(base)
    teaser(base)
