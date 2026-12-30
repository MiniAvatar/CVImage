import argparse
import collections
import gzip
import hashlib
import json
import os
import re
import subprocess
import time
import unicodedata
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
REVISION = "6074a53c0c25a7ff0ffc4a3922599aca3198a45f"
BASE = f"https://huggingface.co/datasets/fredzzp/fig1-atlas/resolve/{REVISION}/images/"
CURL = ["curl.exe" if os.name == "nt" else "curl", "--disable", "--proto", "=https", "-fsSL", "--connect-timeout", "14", "--max-time", "180", "--limit-rate", "2M", "-A", "CVImage/1.0 (academic figure index)"]
_next = 0.0

def norm(s):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', s).lower())

def fetch(name, dst, limit=5000000):
    global _next
    if not (name == "metadata.jsonl" or re.fullmatch(r"(iclr|icml|neurips)26-\d+\.png", name)):
        raise ValueError(name)
    if dst.exists():
        return
    part = dst.with_suffix(dst.suffix + '.part')
    time.sleep(max(0, _next-time.monotonic()))
    _next = time.monotonic() + 1.8
    args = CURL + ['--max-filesize', str(limit), '--continue-at','-', '-o', str(part), BASE+name]
    p = subprocess.run(args, capture_output=True, timeout=186)
    if p.returncode:
        raise RuntimeError((p.returncode,p.stderr[:120]))
    if part.stat().st_size > limit:
        raise ValueError('limit exceeded')
    if name.endswith('.png'):
        with Image.open(part) as im:
            if im.format != 'PNG' or im.width != 1600 or im.height < 75:
                raise ValueError(im.size)
            im.verify()
    elif part.stat().st_size != 9211121:
        raise ValueError('incomplete index')
    part.replace(dst)

def match(candidates):
    db = {}
    aliases = {}
    for line in candidates.open(encoding='utf8'):
        r = json.loads(line)
        if r['year'] == 2026 and r['venue'] in {'ICLR','ICML','NeurIPS'}:
            db[(r['venue'].lower(), norm(r['title']))] = r
    src = ROOT/'fig1.jsonl'
    fetch('metadata.jsonl',src,limit=10000000)
    atlas = list(map(json.loads,src.open(encoding='utf8')))
    ids = {r['arxiv'].split('/')[-1] for r in atlas}
    with gzip.open(ROOT/'arxiv_13_22.tsv.gz','rt',encoding='utf8') as inp:
        for line in inp:
            ax, revision, license = line.rstrip().split('\t')[:3]
            if ax in ids:
                aliases[ax] = (revision, license)
    stats = collections.Counter()
    matched = []
    for r in atlas:
        venue = r['venue'].split()[0].lower()
        paper = db.get((venue, norm(r['title'])))
        if not paper:
            stats['outside'] += 1
            continue
        ax = r['arxiv'].split('/')[-1]
        authors = {norm(a) for a in r['authors'].split(',') if len(norm(a)) > 3}
        common = authors & set(map(norm,paper['authors'].split(',')))
        if len(common) < min(2,max(1,len(authors))):
            stats['authors'] += 1
            continue
        if paper.get('arxiv') and ax != paper['arxiv'].split('v')[0]:
            stats['conflict'] += 1
            continue
        if ax not in aliases or aliases[ax][1] != r['license'].split('://')[-1].rstrip('/'):
            stats['license'] += 1
            continue
        if not r['caption'].strip() or len(r['caption']) < 14:
            stats['caption'] += 1
            continue
        stats[venue] += 1
        matched.append(dict(title=paper['title'], authors=paper['authors'], source=paper['source'], venue=paper['venue'], year=paper['year'], arxiv=ax, arxiv_abs=r['arxiv'], caption=r['caption'], number=1, license=r['license'], image_url=BASE+r['file_name'], file_name=r['file_name'], dataset='fredzzp/fig1-atlas', dataset_id=r['id']))
    with (ROOT/'fig1_matches.jsonl').open('w',encoding='utf8',newline='\n') as dst:
        for r in matched:
            dst.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    print(len(db), len(atlas), len(matched),stats)
    print(collections.Counter(r['license'] for r in matched))
    for r in [r for r in matched if re.search('framework|architecture|pipeline|overview of',r['caption'],re.I) and '/by/4.0' in r['license']][:15]:
        print(r['file_name'],r['title'])

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidates',type=Path)
    parser.add_argument('--sample')
    opts = parser.parse_args()
    if opts.candidates:
        match(opts.candidates)
    if opts.sample:
        found = next((r for r in map(json.loads,(ROOT/'fig1_matches.jsonl').open(encoding='utf8')) if r['file_name']==opts.sample),None)
        if not found:
            raise SystemExit('not a verified match')
        dest = ROOT/found['file_name']
        fetch(found['file_name'],dest)
        print(found, dest.stat().st_size,hashlib.sha256(dest.read_bytes()).hexdigest())
