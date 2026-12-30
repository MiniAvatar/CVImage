import argparse
import hashlib
import json
import os
import re
import subprocess
import time
import xml.etree.ElementTree as xml
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
BASE = "https://storage.googleapis.com/arxiv-dataset/"
CURL = ["curl.exe" if os.name == "nt" else "curl", "--disable", "--proto", "=https", "-fsS", "--connect-timeout", "14", "--max-time", "180", "--limit-rate", "4M", "-A", "CVImage/1.0 (academic figure index)"]
ID = re.compile(r"(?:2[0-6]|1[0-9])(0[1-9]|1[0-2])\.\d{4,5}")
_next = 0.0

def run(args):
    global _next
    time.sleep(max(0, _next - time.monotonic()))
    _next = time.monotonic() + 1.5
    result = subprocess.run(CURL + args, capture_output=True, timeout=192)
    if result.returncode:
        raise OSError(f"curl {result.returncode} {result.stderr.decode('utf8', 'replace')[:140]}")
    return result.stdout

def versions(ax, directory=ROOT):
    if not ID.fullmatch(ax):
        raise ValueError(ax)
    path = directory / (ax + ".versions.json")
    if path.is_file():
        return json.loads(path.read_bytes())
    prefix = f"arxiv/arxiv/pdf/{ax[:4]}/{ax}v"
    url = BASE + "?" + urlencode({"prefix": prefix, "max-keys": 200})
    document = xml.fromstring(run(["--max-filesize", "150000", url]))
    if document.findtext("{*}IsTruncated") != "false":
        raise ValueError("incomplete version index")
    rows = []
    for item in document.findall("{*}Contents"):
        path_match = re.fullmatch(re.escape(prefix) + r"(\d+)\.pdf", item.findtext("{*}Key", ""))
        if not path_match:
            continue
        rows.append(dict(revision=int(path_match[1]), size=int(item.findtext("{*}Size")), md5=item.findtext("{*}ETag").strip('"'), modified=item.findtext("{*}LastModified")))
    rows.sort(key=lambda r: r["revision"])
    if rows:
        save(path, rows)
    return rows

def save(path, value):
    part = path.with_suffix(path.suffix + ".tmp")
    part.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    part.replace(path)

def download(ax, record, directory=ROOT, limit=30000000):
    version = record["revision"]
    size = record["size"]
    if not ID.fullmatch(ax) or not isinstance(version, int) or version < 1 or not 8500 < size <= limit:
        raise ValueError((ax, version, size))
    name = f"{ax}v{version}"
    pdf = directory / (name + ".pdf")
    part = pdf.with_suffix(".pdf.part")
    url = f"{BASE}arxiv/arxiv/pdf/{ax[:4]}/{name}.pdf"
    if pdf.is_file():
        part = pdf
    if not part.is_file() or part.stat().st_size < size:
        if part == pdf:
            raise ValueError("local pdf size mismatch")
        run(["--max-filesize", str(size), "--continue-at", "-", "-o", str(part), url])
    if part.stat().st_size != size:
        raise ValueError("unexpected length")
    data = part.read_bytes()
    if not data.startswith(b"%PDF") or b"%%EOF" not in data[-1800:]:
        raise ValueError("invalid PDF")
    if hashlib.md5(data, usedforsecurity=False).hexdigest() != record["md5"]:
        raise ValueError("unexpected MD5")
    if part != pdf:
        part.replace(pdf)
    metadata = dict(**record, arxiv=ax, url=url, pdf=f"https://arxiv.org/pdf/{name}", source=f"https://arxiv.org/abs/{name}", sha256=hashlib.sha256(data).hexdigest())
    save(pdf.with_suffix(".json"), metadata)
    return metadata

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arxiv")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--revision", type=int)
    options = parser.parse_args()
    records = versions(options.arxiv)
    print(records, flush=True)
    if options.fetch:
        found = [row for row in records if options.revision in (None, row["revision"])]
        if not found:
            raise SystemExit("revision unavailable in public archive")
        print(download(options.arxiv, found[-1]), flush=True)
