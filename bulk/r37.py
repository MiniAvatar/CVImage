import argparse
import collections
import csv
import gzip
import hashlib
import json
import os
import re
import subprocess
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote, unquote

from PIL import Image

ROOT = Path(__file__).resolve().parent
REVISION = "9be8f962efc26a069cb19ae6d7563e08e82bf61b"
BASE = f"https://huggingface.co/datasets/CIawevy/paper-figure-library/resolve/{REVISION}/"
CURL = ["curl.exe" if os.name == "nt" else "curl", "--disable", "--proto", "=https", "-fsSL", "--connect-timeout", "15", "--max-time", "320", "--limit-rate", "2M", "-A", "CVImage/1.0 (academic figure index)"]
_next = 0.0

def norm(s):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', s).lower())

def fetch(name, dst, digest='', limit=6000000):
    global _next
    if not (name == 'DEFAULT_INDEX.csv' or re.fullmatch(r'partial_batches/[0-9TZ-]+[0-9a-f]{8}/images/(CVPR2026|ICCV2025|ICML2025|ICLR2026)/[^/\\?]+\.png', name)):
        raise ValueError(name)
    part = dst if dst.exists() else dst.with_suffix(dst.suffix + '.part')
    if part != dst:
        time.sleep(max(0, _next-time.monotonic()))
        _next = time.monotonic() + 2
        args = CURL + ['--max-filesize', str(limit), '--continue-at','-', '-o', str(part), BASE+quote(name)]
        p = subprocess.run(args, capture_output=True, timeout=330)
        if p.returncode:
            raise RuntimeError((p.returncode,p.stderr[:120]))
    if part.stat().st_size > limit:
        raise ValueError('limit exceeded')
    if digest:
        if hashlib.sha256(part.read_bytes()).hexdigest() != digest:
            raise ValueError('wrong sha256')
        with Image.open(part) as im:
            if im.format != 'PNG' or min(im.size) < 70:
                raise ValueError(im.size)
            im.verify()
    elif part.stat().st_size != 20660117:
        raise ValueError('incomplete index')
    if part != dst:
        part.replace(dst)
    return dst

def checked_png(row, dst):
    if not row['image_url'].startswith(BASE):
        raise ValueError('unexpected archive')
    name = unquote(row['image_url'][len(BASE):])
    path = fetch(name, dst, row['sha256'])
    with Image.open(path) as im:
        keys = {
            "Conference": row['venue'] + str(row['year']),
            "Source": row['img_paper'],
            "PDF": row['img_pdf'],
            "Page": str(row['page']),
            "Figure": str(row['number']),
        }
        conflicts = [key for key,value in keys.items() if key in im.info and im.info[key] != value]
        if 'Title' in im.info and norm(im.info['Title']) != norm(row['title']):
            conflicts.append('Title')
        if 'Caption' in im.info and norm(im.info['Caption']) != norm(row['caption']):
            conflicts.append('Caption')
        if conflicts:
            raise ValueError(('embedded metadata', conflicts))
    return path

def match(candidates):
    db = {}
    for path in (ROOT/'cvf_hints.jsonl', candidates):
        with path.open(encoding='utf8') as src:
            for r in map(json.loads,src):
                name = r['venue'] + str(r['year'])
                if name in ('CVPR2026','ICCV2025','ICML2025','ICLR2026'):
                    db[(name, norm(r['title']))] = r
    index = fetch('DEFAULT_INDEX.csv',ROOT/'r37.csv',limit=20660117)
    stats = collections.Counter()
    kinds = collections.Counter()
    matched = []
    papers = collections.defaultdict(set)
    with index.open(encoding='utf-8-sig',newline='') as inp:
        for r in csv.DictReader(inp):
            venue = r['venue']
            paper = db.get((venue, norm(r['title'])))
            if not paper:
                stats['outside'] += 1
                continue
            names = {norm(a) for a in json.loads(r['authors']) if len(norm(a)) > 3}
            common = names & set(map(norm,paper['authors'].split(',')))
            if len(common) < min(2,max(1,len(names))):
                stats['authors'] += 1
                continue
            if not r['number'].isdigit() or not r['page'].isdigit() or int(r['page'])<1 or int(r['number'])<1:
                stats['number'] += 1
                continue
            if not r['caption'].strip() or len(r['caption'])<14:
                stats['caption'] += 1
                continue
            if not all(u.startswith('https://') for u in (r['paper_url'],r['pdf_url'])):
                stats['paper_urls'] += 1
                continue
            if paper['source'] != r['paper_url'] or (venue in ('CVPR2026','ICCV2025') and paper['pdf'] != r['pdf_url']):
                stats['source_conflict'] += 1
                continue
            if r['paper_in_current_handoff'] != 'True' or not re.fullmatch(r'[0-9a-f]{64}',r['image_sha256']):
                stats['past'] += 1
                continue
            risk = json.loads(r['delivery_risk'] or '{}')
            if risk.get('blocking_evidence'):
                stats['hold'] += 1
                continue
            stats[venue] += 1
            kinds[r['qa']] += 1
            papers[venue].add(r['paper_id'])
            matched.append(dict(title=paper['title'], authors=paper['authors'], source=paper['source'], venue=paper['venue'], year=paper['year'], arxiv=paper.get('arxiv',''), img_paper=r['paper_url'], img_pdf=r['pdf_url'], page=int(r['page']), caption=r['caption'], number=int(r['number']), image_url=BASE+quote(r['image']), sha256=r['image_sha256'], quality=r['qa'], risk=risk.get('risk_flags') or [], dataset='CIawevy/paper-figure-library', dataset_id=r['paper_id']))
    with gzip.open(ROOT/'r37_matches.jsonl.gz','wt',encoding='utf8',newline='\n',compresslevel=5) as dst:
        for r in matched:
            dst.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    print(len(matched),stats)
    print(kinds,{k:len(v) for k,v in papers.items()})

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidates',type=Path)
    parser.add_argument('--sample')
    opts = parser.parse_args()
    if opts.candidates:
        match(opts.candidates)
    if opts.sample:
        with gzip.open(ROOT/'r37_matches.jsonl.gz','rt',encoding='utf8') as src:
            found = next((r for r in map(json.loads,src) if r['sha256']==opts.sample),None)
        if not found or not re.fullmatch('[a-f0-9]{64}',opts.sample):
            raise SystemExit('not a valid image hash')
        dest = checked_png(found,ROOT/('r37-'+opts.sample[:12]+'.png'))
        print(found['title'], dest, dest.stat().st_size)
