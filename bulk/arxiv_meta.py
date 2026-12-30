import argparse
import collections
import gzip
import io
import os
import re
import subprocess
import time
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
URL = "https://huggingface.co/datasets/t14n/arxiv-complete-with-pdf-text/resolve/953179ab022061df191982102ba247e8e285e0c5/metadata/train-00000-of-00001.parquet"
SIZE = 1455667222
COLS = ["paper_id", "license", "n_versions"]
CURL = ["curl.exe" if os.name == "nt" else "curl", "--disable", "--proto", "=https", "-fLsS", "--connect-timeout", "15", "--max-time", "60", "--limit-rate", "2M", "-A", "CVImage/1.0 (academic figure index)"]
_next = 0.0

def fetch(path, first, count):
    global _next
    if not (0 < count <= 1048576 and 0 <= first < first + count <= SIZE):
        raise ValueError((first, count))
    if not path.exists():
        time.sleep(max(0, _next - time.monotonic()))
        _next = time.monotonic() + 1.8
        args = CURL + ["--max-filesize", str(count), "--range", f"{first}-{first+count-1}", "--write-out", "%{stderr}%{http_code}", URL]
        p = subprocess.run(args, capture_output=True, timeout=65)
        if p.returncode or len(p.stdout) != count or p.stderr != b'206':
            raise RuntimeError((p.returncode, len(p.stdout), p.stderr[:96]))
        temp = path.with_suffix('.tmp')
        temp.write_bytes(p.stdout)
        temp.replace(path)
    data = path.read_bytes()
    if len(data) != count:
        raise ValueError(path)
    return data

class Columns(io.RawIOBase):
    def __init__(self, parts):
        self.parts = parts
        self.offset = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.offset

    def seek(self, offset, whence=0):
        self.offset = [0, self.offset, SIZE][whence] + offset
        return self.offset

    def read(self, n=-1):
        off = self.offset
        for pos, data in self.parts.items():
            if pos <= off and off + n <= pos + len(data):
                self.offset += n
                return data[off-pos:off-pos+n]
        raise ValueError((off,n))

def resolve(group, metadata, parts, target, fetch_latest=False):
    fields = COLS + (['latest_version_date'] if fetch_latest else [])
    rg = metadata.row_group(group)
    for i in range(metadata.num_columns):
        col = rg.column(i)
        if col.path_in_schema not in fields:
            continue
        start = col.dictionary_page_offset or col.data_page_offset
        parts[start] = fetch(target / f"{group:02d}-{i:02d}.bin", start, col.total_compressed_size)
    pf = pq.ParquetFile(Columns(parts), metadata=metadata, pre_buffer=False)
    return pf.read_row_group(group, fields, use_threads=False)

def main(first, last, fetch_latest):
    dst = ROOT / 'meta'
    dst.mkdir(exist_ok=True)
    footer = fetch(ROOT / 'arxiv.footer', SIZE - 1048576, 1048576)
    metadata = pq.read_metadata(io.BytesIO(footer))
    parts = {SIZE-len(footer):footer}
    matched = collections.Counter()
    output = ROOT / f"arxiv_{first}_{last}.tsv.gz"
    with gzip.open(output.with_suffix('.part'), 'wt', encoding='utf8', newline='\n', compresslevel=5) as fp:
        for group in range(last, first-1, -1):
            table = resolve(group, metadata, parts, dst, fetch_latest)
            keys = table['paper_id'].to_pylist()
            print(group, len(keys), keys[0], keys[-1], flush=True)
            for ax, license, nv, *date in zip(*table.to_pydict().values()):
                if not license or not nv or not re.fullmatch(r'2[0-6]\d{2}\.\d{5}',ax):
                    continue
                licensed = license.split("://")[-1].removeprefix("www.").rstrip("/")
                matched[licensed] += 1
                fp.write('\t'.join(map(str,[ax,nv,licensed,*date]))+'\n')
    output.with_suffix('.part').replace(output)
    print(output.name,sum(matched.values()), matched.most_common(15))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--first', type=int, default=13)
    parser.add_argument('--last', type=int, default=22)
    parser.add_argument('--dates', action='store_true')
    opts = parser.parse_args()
    main(opts.first,opts.last,opts.dates)
