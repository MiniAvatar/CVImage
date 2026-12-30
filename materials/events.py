from pathlib import Path
import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
SITES = {
    "CVPR": ("cvpr.thecvf.com", "CV"),
    "ICCV": ("iccv.thecvf.com", "IV"),
    "ICLR": ("iclr.cc", "IL"),
    "ICML": ("icml.cc", "MC"),
    "NeurIPS": ("neurips.cc", "NP"),
}
KINDS = {"Poster": "poster", "Slides": "slides"}
MEDIA = r"/media/(?:PosterPDFs/[A-Za-z0-9%.-]+/[A-Za-z0-9_.-]+\.png|[A-Za-z0-9_-]+/Slides/[A-Za-z0-9_.-]+\.pdf)"


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def clean(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKD", html.unescape(str(s)).casefold()))


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(f"{path.suffix}.{os.getpid()}.part")
    temp.write_text(data, encoding="utf-8")
    temp.replace(path)


def read(path):
    return json.loads(path.read_text("utf-8-sig"))


def fixes(name):
    path = ROOT.parent / "data" / name
    if not path.is_file():
        return {}
    fields = [line.strip().split("\t") for line in path.read_text("utf-8-sig").splitlines()]
    return {parts[0]: parts[1:] for parts in fields if len(parts) >= 2}


def publishable(row, removed, trimmed):
    pid = row["id"]
    if not re.fullmatch("c[0-9a-f]{12}", pid):
        return False
    for figure in row["figures"]:
        fid = figure["id"]
        if fid in removed or not re.fullmatch(pid + "-[A-Za-z0-9_]+", fid):
            continue
        base = ROOT.parent / "cache"
        if fid in trimmed:
            base = base / "trim"
        if all((base / mode / pid[1:3] / (fid + ".webp")).is_file() for mode in ("full", "thumb")):
            return True
    return False


def records(path):
    if path.is_dir():
        active = path.resolve() == ROOT.parent / "data" / "records"
        if active:
            papers = fixes("papers.tsv")
            removed = {k for k, edit in fixes("corrections.tsv").items() if edit[0] == "omit"}
            trimmed = {p.stem for p in (path.parent / "trimmed").glob("*.json")}
        for file in sorted(path.glob("*.json")):
            row = read(file)
            if isinstance(row, dict) and (row.get("validation", {}).get("verified") or row.get("checked")) and row.get("figures"):
                if active and (papers.get(row["id"], [""])[0] in {"hold", "omit"} or not publishable(row, removed, trimmed)):
                    continue
                yield row
    else:
        with path.open(encoding="utf-8-sig") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)


def logs(name, record):
    with (ROOT / name).open("a", encoding="utf-8") as f:
        f.write(dump({"time": now(), **record}) + "\n")


def download(url, target, cap, reserve_gib=13):
    target.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(ROOT).free < reserve_gib * 1024**3 + cap:
        raise OSError(f"The next file could reduce free disk space to less than {reserve_gib:g} GiB")
    temp = target.with_suffix(target.suffix + ".part")
    cmd = ["curl", "--globoff", "--proto", "=https", "--compressed", "--max-time", "450",
           "--max-filesize", str(cap), "--connect-timeout", "20", "-fsS",
           "-A", "CVImage/1.0 computer vision research gallery", "-w", "%{http_code}", "-o", str(temp), url]
    result = subprocess.run(cmd, capture_output=True)
    code = result.stdout.decode(errors="replace").strip()[-3:]
    record = {"url": url, "code": code, "return": result.returncode}
    if result.returncode == 0 and code == "200" and temp.is_file():
        content = temp.read_bytes()
        valid = {".json": (b"{",), ".pdf": (b"%PDF-",),
                 ".png": (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")}.get(target.suffix, ())
        is_image = target.suffix == ".png" and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
        if (content.lstrip().startswith(valid) or is_image) and len(content) <= cap:
            record.update(sha256=hashlib.sha256(content).hexdigest(), size=len(content))
            temp.replace(target)
        else:
            record.update(error="Invalid file signature or length")
    else:
        record.update(error=result.stderr.decode(errors="replace")[:240])
    temp.unlink(missing_ok=True)
    logs("network.jsonl", record)
    return record


def get_batch(venue, year, cache, fetch, without):
    host, code = SITES[venue]
    index = f"https://{host}/static/virtual/data/{venue.lower()}-{year}-orals-posters.json"
    url = index
    rows = {}
    history = []
    total = None
    last_error = None
    for part in range(70):
        file = ROOT / "lists" / f"{venue}-{year}-{part}.json"
        if part == 0 and cache and not file.exists():
            candidate = cache / ("exhibits/lists" if code in ("CV", "IV") else "ml/raw") / f"{code}{year}.json"
            if not candidate.is_file() and (code, year) == ("CV", 2026):
                candidate = cache / "refs/cache/cvpr26poster.json"
            if candidate.is_file():
                file = candidate
        if not file.is_file():
            if not fetch:
                break
            time.sleep(3)
            result = download(url, file, 64 * 1024**2)
            if "error" in result:
                last_error = result
                print(venue, year, part, result["code"], result["error"], flush=True)
                break
        payload = file.read_bytes()
        data = json.loads(payload)
        condensed = "exhibits" in file.parts
        history.append({"url": url, "snapshot_sha256": hashlib.sha256(payload).hexdigest(), "records": len(data["results"]),
                        "format": "selected event fields" if condensed else "official event response"})
        total = int(data.get("count") or len(data["results"]))
        for row in data["results"]:
            if not re.fullmatch(f"/virtual/{year}/(?:poster|oral)/[0-9]+", row.get("virtualsite_url") or ""):
                continue
            if re.search(r"\b(?:withdrawn|retracted)\b", row.get("name", ""), re.I):
                continue
            row_id = int(row["id"])
            rows[row_id] = row
        if not data.get("next"):
            break
        nxt = urlsplit(data["next"])
        query = parse_qs(nxt.query)
        if nxt.hostname != host or nxt.path != "/api/miniconf/events" or query.get("visible") != ["true"] or not query.get("offset"):
            break
        url = f"https://{host}{nxt.path}?{nxt.query}"
        if any(h["url"] == url for h in history):
            break
    listing = []
    for num, row in sorted(rows.items()):
        obj = dict(venue=venue, year=year, title=html.unescape(row["name"]).strip(),
                   authors=[a["fullname"].strip() for a in row["authors"] if a.get("fullname")],
                   id=num, source="https://" + host + row["virtualsite_url"], poster="", slides="")
        for media in sorted(row.get("eventmedia") or [], key=lambda x: x.get("modified") or "", reverse=True):
            kind = KINDS.get(media.get("name"))
            if not kind or obj[kind] or not media.get("visible") or media.get("detailed_kind") == "thumb":
                continue
            path = media.get("file") or media.get("uri") or ""
            if not re.fullmatch(MEDIA, path) or path.endswith("-thumb.png"):
                continue
            if path.endswith(".pdf" if kind == "slides" else ".png"):
                obj[kind] = f"https://{host}{path}"
        if obj["poster"] or obj["slides"]:
            listing.append(obj)
        else:
            without.append({k: obj[k] for k in ("title", "venue", "year", "source")})
    data = dict(venue=venue, year=year, expected_events=total, collected_events=sum(h["records"] for h in history),
                unique_main_events=len(rows), available=len(listing), poster=sum(bool(r["poster"]) for r in listing),
                slides=sum(bool(r["slides"]) for r in listing), error=last_error, sources=history)
    print(venue, year, data["collected_events"], "/", total, data["poster"], data["slides"], flush=True)
    return listing, data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--fetch", action="append", default=[])
    args = parser.parse_args()
    report = []
    lines = []
    without = []
    for venue in SITES:
        for year in ([2025] if venue == "ICCV" else range(2024, 2027)):
            rows, info = get_batch(venue, year, args.cache, f"{venue}{year}" in args.fetch or "all" in args.fetch, without)
            lines.extend(dump(row) + "\n" for row in rows)
            report.append(info)
    previous = read(ROOT / "sources.json") if (ROOT / "sources.json").is_file() else []
    failures = {(r["venue"], r["year"]): r["error"] for r in previous if r.get("error")}
    for r in report:
        if not r["error"] and r["collected_events"] != r["expected_events"]:
            r["error"] = failures.get((r["venue"], r["year"]))
    old_counts = {(r["venue"], r["year"]): r["collected_events"] for r in previous}
    if not lines or any(r["collected_events"] < old_counts.get((r["venue"], r["year"]), 0) for r in report):
        raise ValueError("No complete source catalog supplied")
    write(ROOT / "events.jsonl", "".join(lines))
    write(ROOT / "unlisted.jsonl", "".join(dump(r) + "\n" for r in without))
    write(ROOT / "sources.json", json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
