from collections import Counter, defaultdict
from pathlib import Path
import argparse
import hashlib
import math
import re
import sys
import time
from urllib.parse import urlsplit
from events import MEDIA, ROOT, SITES, clean, download, dump, logs, now, read, write, records
from manual import DECISIONS
sys.path.insert(0, str(ROOT.parent / "tools"))
from palette import sample
import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageOps

VERSION = 1
MIB = 1024 ** 2
MEDIA_DIR = ROOT / "webp"
META_DIR = ROOT / "records"
TEMP_DIR = ROOT / "input"
BLOCKED = {"401", "403", "429", "451"}
RESAMPLE = Image.Resampling.LANCZOS


def match(paths):
    items = (paper for path in paths for paper in records(path))
    matched, conflicts = match_papers(items)
    write(ROOT / "matches.jsonl", "".join(dump(row) + "\n" for row in matched.values()))
    write(ROOT / "conflicts.jsonl", "".join(dump(row) + "\n" for row in conflicts))
    return matched


def match_papers(items):
    byname = defaultdict(list)
    for row in records(ROOT / "events.jsonl"):
        byname[(row["venue"], row["year"], clean(row["title"]))].append(row)
    conflicts = []
    matched = {}
    for paper in items:
        key = (paper["venue"], int(paper["year"]), clean(paper["title"]))
        possible = byname.get(key)
        if not possible:
            continue
        authors = clean(paper.get("authors") or "")
        candidates = []
        for row in possible:
            n = sum(bool(clean(name)) and clean(name) in authors for name in row["authors"])
            confirmed = row["source"] in {paper.get("source"), paper.get("url"), paper.get("virtual")}
            if n or confirmed or (len(key[2]) >= 25 and not authors):
                candidates.append((n, bool(row["slides"]), bool(row["poster"]), row["id"], row))
        if not candidates:
            conflicts.append(dict(venue=key[0], year=key[1], title=paper["title"], authors=paper.get("authors"), candidates=possible))
            continue
        candidates.sort(reverse=True)
        for kind in ("slides", "poster"):
            event = next((r[-1] for r in candidates if r[-1][kind]), None)
            if event is None:
                continue
            link = urlsplit(event[kind])
            if (link.scheme != "https" or link.netloc != SITES[key[0]][0] or link.query or link.fragment
                    or not re.fullmatch(MEDIA, link.path) or ".." in link.path):
                raise ValueError("Unverified conference media link")
            stem = f"{key[0]}-{key[1]}-{event['id']}-{kind}"
            matched[stem] = dict(id=stem, pid=paper.get("id", ""), title=paper["title"], venue=key[0], year=key[1], source=event["source"],
                                 kind=kind, url=event[kind], event_title=event["title"], event_authors=event["authors"])
    return matched, conflicts


def palette(im):
    principal = sample(im)
    if len(principal) >= 5:
        return principal
    ratio = min(1, 840 / max(im.size))
    size = tuple(max(1, round(n * ratio)) for n in im.size)
    reduced = im.resize(size, Image.Resampling.NEAREST)
    pixels = np.asarray(reduced.convert("RGB"), dtype=np.int16).reshape(-1, 3)
    chroma = pixels.max(axis=1) - pixels.min(axis=1)
    intensity = pixels.sum(axis=1)
    colored = pixels[(chroma >= 20) & (intensity > 78) & (intensity < 705)]
    ids = (colored // 22) @ np.array([256, 16, 1], dtype=np.int16)
    weights = np.bincount(ids)
    centers = [np.bincount(ids, weights=channel) for channel in colored.T]
    candidates = []
    for index in weights.argsort()[-110:]:
        count = int(weights[index])
        if count < 3:
            continue
        c = tuple(round(float(ch[index]) / count) for ch in centers)
        chroma = max(c) - min(c)
        candidates.append(((count ** .53) * (1 + min(124, chroma) / 50), c))
    colors = [tuple(bytes.fromhex(s[1:])) for s in principal]
    for dist in (75, 44, 26, 11):
        while len(colors) < 6:
            pool = []
            for base, candidate in candidates:
                gap = min((math.dist(existing, candidate) for existing in colors), default=255)
                if gap >= dist:
                    pool.append((base * (min(185, gap) / 140) ** .77, candidate))
            if not pool:
                break
            colors.append(max(pool)[1])
        if len(colors) == 6:
            break
    if not colors:
        q = reduced.quantize(colors=18, method=Image.Quantize.MEDIANCUT)
        pal = q.getpalette()
        colors = [tuple(pal[i * 3:i * 3 + 3]) for count, i in sorted(q.getcolors(), reverse=True)
                  if 25 <= sum(pal[i * 3:i * 3 + 3]) / 3 <= 210][:5]
    return ["#%02X%02X%02X" % c for c in colors]


def score(im, label, index, total):
    sample = np.asarray(im.resize((168, 104), Image.Resampling.BILINEAR), dtype=np.int16)[12:-7, 6:-6]
    gray = sample.mean(axis=2)
    colored = (sample.max(axis=2) - sample.min(axis=2) > 37).mean()
    detail = (np.abs(np.diff(gray, axis=1)) > 26).mean()
    ink = (gray < 218).mean()
    value = min(.32, colored) * 4.4 + min(.26, detail) * 3.0 + min(62, gray.std()) * .011
    value += min(.38, ink) * 1.1 - max(0, detail - .29) * 2.8
    value -= .45 * abs(.43 - index / max(1, total - 1))
    value -= .88 * (index in {0, total - 1})
    value += .82 * bool(re.search(r"\b(architecture|overview|framework|our approach|our method|pipeline|methodology|workflow|design)\b", label[:200], re.I))
    value -= 1.9 * bool(re.search(r"\b(thank you|thank[s!]|questions|references|acknowledg[e]?ments|conclusion|QR code[s]?|social media|contact us)\b", label[:160], re.I))
    value -= min(1.0, max(0, len(label) - 540) / 520)
    return round(float(value), 4), round(float(gray.std()), 2)


def save_webp(im, path, quality):
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(".part")
    im.save(temp, format="WEBP", method=3, quality=quality)
    temp.replace(path)
    return path.relative_to(ROOT).as_posix()


def new_page(im, key, num, quality):
    path = save_webp(im, MEDIA_DIR / f"{key}-{num:03d}.webp", quality)
    return dict(path=path, w=im.width, h=im.height, palette=palette(im))


def set_cover(item, index):
    if not 1 <= index <= len(item["pages"]):
        raise ValueError("Invalid cover page")
    page = item["pages"][index - 1]
    path = MEDIA_DIR / f"{item['id']}-t{index:03d}.webp"
    if not path.is_file():
        with Image.open(ROOT / page["path"]) as im:
            im.thumbnail((680, 500), RESAMPLE)
            save_webp(im, path, 84)
    item.update(cover=index, thumb=path.relative_to(ROOT).as_posix())


def poster(path, item):
    with Image.open(path) as source:
        if source.width * source.height > 55_000_000 or min(source.size) < 340:
            raise ValueError("Unexpected poster dimensions")
        item["dimensions"] = list(source.size)
        item["format"] = source.format
        full = ImageOps.exif_transpose(source)
        if "A" in full.mode or full.info.get("transparency") is not None:
            rgba = full.convert("RGBA")
            im = Image.new("RGB", rgba.size, "white")
            im.paste(rgba, mask=rgba.getchannel("A"))
        else:
            im = full.convert("RGB")
        im.thumbnail((4100, 4100), RESAMPLE)
        if score(im, "", 0, 1)[1] < 5:
            raise ValueError("Poster appears blank")
        item["pages"].append(new_page(im, item["id"], 1, 91))
        set_cover(item, 1)


def deck(path, item):
    with pdfium.PdfDocument(path) as doc:
        size = len(doc)
        if not 1 <= size <= 160:
            raise ValueError("Unexpected page count")
        first_pages = []
        quality = []
        ratios = []
        flat = []
        for j in range(size):
            page = doc.get_page(j)
            w, h = page.get_size()
            ratios.append(w / h)
            if min(w, h) <= 10 or max(w, h) / min(w, h) > 4:
                raise ValueError("Unexpected slide dimensions")
            textpage = page.get_textpage()
            label = " ".join(textpage.get_text_bounded().split())
            textpage.close()
            if j < 2:
                first_pages.append(label[:1300])
            if j == 0:
                item["dimensions"] = [round(w), round(h)]
            span = 4100 if size == 1 else 1728
            bitmap = page.render(scale=span / max(w, h), rev_byteorder=True)
            im = bitmap.to_pil().convert("RGB")
            bitmap.close()
            page.close()
            value, contrast = score(im, label, j, size)
            quality.append(value)
            if contrast < 3.5:
                flat.append(j + 1)
            item["pages"].append(new_page(im, item["id"], j + 1, 91 if size == 1 else 86))
    if len(flat) == size:
        raise ValueError("No nonblank slides")
    words = set(re.findall("[a-z0-9]{4,}", item["title"].lower()))
    first = clean(" ".join(first_pages))
    overlap = sum(word in first for word in words) / max(1, len(words))
    flags = []
    if size == 1:
        flags.append("single")
    elif size == 2:
        flags.append("short")
    elif sum(ratio < 1 for ratio in ratios) / size > .5:
        flags.append("portrait")
    if len(first) > 80 and len(words) >= 4 and overlap < .38:
        flags.append("headline")
    if flat:
        flags.append("empty")
    item.update(score=quality, overlap=round(overlap, 3), flags=flags, empty=flat)
    set_cover(item, max((k for k in range(size) if k + 1 not in flat), key=quality.__getitem__) + 1)


def collect(job, store, reserve_gib=13):
    key = job["id"]
    path = TEMP_DIR / (key + (".pdf" if job["kind"] == "slides" else ".png"))
    if path.exists():
        info = {"code": "200", "url": job["url"], "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "size": path.stat().st_size}
    else:
        info = download(job["url"], path, 52 * MIB, reserve_gib)
    if "error" in info:
        code = "incomplete" if info["code"] == "200" else info["code"]
        logs("results.jsonl", {"id": key, **info, "code": code})
        return code
    try:
        item = dict(**job, pages=[], version=VERSION, color_version=3, digest=info["sha256"], original_bytes=info["size"], at=now())
        if job["kind"] == "poster":
            poster(path, item)
        else:
            deck(path, item)
        write(META_DIR / f"{key}.json", dump(item) + "\n")
        logs("results.jsonl", dict(id=key, code="OK", url=job["url"], sha256=info["sha256"],
                                  pages=len(item["pages"]), flags=item.get("flags", [])))
        if not store:
            path.unlink(missing_ok=True)
        return "OK"
    except Exception as error:
        logs("results.jsonl", dict(id=key, code="render_error", url=job["url"], error=str(error)[:255]))
        return "render_error"


def decisions():
    return {**DECISIONS, **(read(ROOT / "review.json") if (ROOT / "review.json").is_file() else {})}


def release():
    corrections = decisions()
    ready = {}
    audit = []
    excluded = [{"id": key, "reason": edit["reject"]} for key, edit in sorted(corrections.items()) if edit.get("reject")]
    for path in sorted(META_DIR.glob("*.json")):
        item = read(path)
        key = item["id"]
        edits = corrections.get(key, {})
        if edits.get("reject"):
            continue
        if not edits.get("accept") and any(flag in ("single", "short", "portrait", "headline") for flag in item.get("flags", [])):
            audit.append({"id": key, "reason": item["flags"]})
            continue
        if "cover" in edits:
            set_cover(item, int(edits["cover"]))
        if "kind" in edits:
            item["kind"] = edits["kind"]
        if item["kind"] == "poster" and item.get("poster_link"):
            item["alternate"] = item["poster_link"]
        identity = (item["venue"], item["year"], clean(item["title"]), item["kind"])
        if identity in ready:
            previous = ready[identity]
            if item["url"].endswith(".pdf") and not previous["url"].endswith(".pdf"):
                item["alternate"] = previous["url"]
            else:
                previous["alternate"] = item["url"]
                continue
        ready[identity] = {k: item[k] for k in ("id", "title", "venue", "year", "source", "kind", "url",
                                                "thumb", "pages", "cover", "alternate", "digest") if k in item}
    write(ROOT / "ready.jsonl", "".join(dump(v) + "\n" for v in ready.values()))
    write(ROOT / "pending.jsonl", "".join(dump(r) + "\n" for r in audit))
    write(ROOT / "excluded.jsonl", "".join(dump(r) + "\n" for r in excluded))
    print("Ready", dict(Counter(row["kind"] for row in ready.values())), "pages",
          sum(len(row["pages"]) for row in ready.values()), "held for review", len(audit), flush=True)
    return ready


def storage():
    return sum(f.stat().st_size for f in ROOT.rglob("*") if f.is_file()) / MIB


def run(args):
    if args.recolor:
        for marker in META_DIR.glob("*.json"):
            item = read(marker)
            if item.get("color_version") == 3:
                continue
            for info in item["pages"]:
                with Image.open(ROOT / info["path"]) as im:
                    info["palette"] = palette(im)
            item["color_version"] = 3
            write(marker, dump(item) + "\n")
    if not args.papers:
        if not args.publish and not args.recolor:
            raise ValueError("Specify --papers or --publish")
        release()
        return
    jobs = match(args.papers)
    print("Matched", dict(Counter((v["venue"], v["year"], v["kind"]) for v in jobs.values())), flush=True)
    if args.match_only:
        return
    existing = {e["id"]: e for e in records(ROOT / "results.jsonl")} if (ROOT / "results.jsonl").exists() else {}
    tally = Counter()
    spent = Counter()
    last = {}
    paused = set()
    planned = []
    for key, job in jobs.items():
        marker = META_DIR / f"{key}.json"
        if marker.is_file():
            record = read(marker)
            if record.get("version") == VERSION and record["url"] == job["url"] and all(
                    (ROOT / p).is_file() for p in [record["thumb"], *(v["path"] for v in record["pages"])]):
                tally["cached"] += 1
                continue
        if key in existing and existing[key]["code"] != "OK" and (not args.retry or existing[key]["code"] in BLOCKED):
            tally["prior"] += 1
            continue
        if args.failed_only and (key not in existing or existing[key]["code"] == "OK"):
            continue
        if args.kind and args.kind != job["kind"]:
            continue
        planned.append(job)
    if args.prefer:
        planned.sort(key=lambda p: p["id"] not in args.prefer)
    budget = args.max_mib - storage()
    for job in planned:
        host = urlsplit(job["url"]).hostname
        kind = job["kind"]
        if host in paused or spent[kind] >= (args.slides if kind == "slides" else args.posters):
            continue
        if budget < 64:
            print("Storage budget reached", flush=True)
            break
        time.sleep(max(0, last.get(host, 0) + max(2.5, args.interval) - time.monotonic()))
        last[host] = time.monotonic()
        result = collect(job, args.store)
        spent[kind] += 1
        tally[result] += 1
        if result in BLOCKED or (result in ("000", "503", "502") and tally[result] >= 4):
            paused.add(host)
        if sum(spent.values()) % 8 == 0 or sum(spent.values()) == 1:
            release()
            budget = args.max_mib - storage()
            print("Progress", dict(tally), "remaining MiB", round(budget), "paused", sorted(paused), flush=True)
        elif result != "OK":
            print(job["id"], result, flush=True)
    release()
    print("Done", dict(tally), "size MiB", round(storage(), 1), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--papers", nargs="+", type=Path)
    parser.add_argument("--match-only", action="store_true")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--recolor", action="store_true")
    parser.add_argument("--kind", choices=["slides", "poster"])
    parser.add_argument("--store", action="store_true")
    parser.add_argument("--retry", action="store_true")
    parser.add_argument("--failed-only", action="store_true")
    parser.add_argument("--max-mib", type=int, default=896)
    parser.add_argument("--posters", type=int, default=60)
    parser.add_argument("--slides", type=int, default=36)
    parser.add_argument("--interval", type=float, default=11)
    parser.add_argument("--prefer", nargs="+")
    options = parser.parse_args()
    if options.failed_only:
        options.retry = True
    run(options)
