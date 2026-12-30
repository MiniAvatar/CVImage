import argparse
import collections
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
SOURCES = {
    'CVPR2024': ('cvpr2024.parquet', 'd71a9de9b8b4b34397093a81e3bceab52fe31044'),
    'CVPR2025': ('cvpr2025.parquet', '451f7691e2b983d1cb465279ca2c7295bdf35f3c'),
    'ICCV2025': ('iccv2025.parquet', 'b23ab75a2ff16b72e027cd95515c0f2f091c8c21'),
    'CVPR2026': ('cvpr26.parquet', '6f2770890162605c4e59258825bf3034604bef39')
}

def norm(text):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', text).lower())

def main(dblp):
    mapped = {}
    for name in ('conf_cvpr.jsonl', 'conf_iccv.jsonl'):
        with (dblp / name).open(encoding="utf8") as src:
            for r in map(json.loads, src):
                if r['book'] not in ('CVPR', 'ICCV'):
                    continue
                mapped[(r["book"], int(r["year"]), norm(r['title']))] = r
    inputs = {}
    axids = set()
    report = {}
    for event, (path, revision) in SOURCES.items():
        file = ROOT / path
        inputs[event] = pq.ParquetFile(file).read().to_pylist()
        axids.update(row['arxiv_id'] for row in inputs[event] if row['arxiv_id'])
        report[event] = dict(source=f"https://huggingface.co/datasets/ai-conferences/{event}/resolve/{revision}/data/train-00000-of-00001.parquet", filename=path, sha256=hashlib.sha256(file.read_bytes()).hexdigest(), bytes=file.stat().st_size)
    arxiv = {}
    with (dblp / "axwriters.jsonl").open(encoding="utf8") as src:
        for line in src:
            if line[2:12] not in axids:
                continue
            ax, title, author = json.loads(line)
            arxiv[ax] = (norm(title), set(norm(n.strip()) for n in author.split(',')))
    out = ROOT / 'cvf_hints.jsonl'
    part = out.with_suffix('.part')
    with part.open('w', encoding="utf8", newline='\n') as dst:
        for event, papers in inputs.items():
            stats = collections.Counter()
            venue, year = event[:4], int(event[4:])
            for row in papers:
                record = mapped.get((venue, year, norm(row['title'])))
                authors = row['authors']
                names = {norm(s) for s in authors if len(norm(s)) > 3}
                ax = row['arxiv_id'] or ''
                ax_title, ax_names = arxiv.get(ax, ('', set()))
                if not ax:
                    flag = 'no_arxiv'
                elif not ax_title:
                    flag = 'unindexed_arxiv'
                elif not (names & ax_names):
                    flag = 'check_author'
                elif norm(row['title']) != ax_title:
                    flag = 'check_title'
                else:
                    flag = 'matched'
                stats[flag] += 1
                stats['papers'] += 1
                stats['dblp'] += int(bool(record))
                stats['link_'+str(row['arxiv_id_source'])] += 1
                result = dict(title=row['title'], authors=', '.join(authors), venue=venue, year=year, source=row['cvf_url'], pdf=row['pdf_url'], arxiv=ax, arxiv_source=row['arxiv_id_source'] or '', abstract=row['abstract'] or '', dblp=record['key'] if record else '', ax_match=flag)
                dst.write(json.dumps(result, ensure_ascii=False, separators=(',',':')) + '\n')
            report[event]['counts'] = dict(stats)
            print(event, stats, flush=True)
    part.replace(out)
    (ROOT / 'cvf_sources.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', 'utf8')

if __name__ == '__main__':
    opts = argparse.ArgumentParser()
    opts.add_argument('dblp', type=Path)
    main(opts.parse_args().dblp)
