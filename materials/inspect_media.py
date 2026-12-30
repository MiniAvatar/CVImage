from collections import Counter
import argparse
import hashlib
import json
import math
from PIL import Image, ImageDraw, ImageFont
from events import ROOT, clean, dump, now, read, write, records


def sheet(name, entries, cols, rows, width, height):
    dst = ROOT / "review"
    dst.mkdir(exist_ok=True)
    try:
        font = ImageFont.truetype("segoeuib.ttf", 14)
    except OSError:
        font = ImageFont.load_default()
    size = cols * rows
    for offset in range(0, len(entries), size):
        sample = entries[offset:offset + size]
        sheet = Image.new("RGB", (width * cols, (height + 25) * math.ceil(len(sample) / cols)), "#e7ecf3")
        draw = ImageDraw.Draw(sheet)
        for i, (label, path) in enumerate(sample):
            x, y = (i % cols) * width, (i // cols) * (height + 25)
            draw.text((x + 7, y + 2), label, font=font, fill="#1d3555")
            with Image.open(ROOT / path) as im:
                im.thumbnail((width - 8, height - 4), Image.Resampling.LANCZOS)
                sheet.paste(im.convert("RGB"), (x + (width - im.width) // 2, y + (height - im.height) // 2 + 22))
        target = dst / f"{name}-{offset // size + 1:02d}.jpg"
        sheet.save(target, quality=89, subsampling=0)
        print(target.name, len(sample))


def provenance(rows, broken):
    originals = {(r["url"], r["sha256"]) for r in records(ROOT / "network.jsonl") if r.get("sha256")}
    success = {r["id"]: r for r in records(ROOT / "results.jsonl") if r["code"] == "OK"}
    excluded = {r["id"] for r in records(ROOT / "excluded.jsonl")}
    pending = {r["id"] for r in records(ROOT / "pending.jsonl")}
    active = {r["id"] for r in rows}
    other = {r["alternate"] for r in rows if r.get("alternate")}
    urls = {r[k] for r in rows for k in ("url", "alternate") if r.get(k)}
    events = {(e["venue"], e["year"], clean(e["title"]), e["source"], e[k]) for e in records(ROOT / "events.jsonl")
              for k in ("poster", "slides") if e.get(k) in urls}
    for row in rows:
        tag = row["id"]
        for field in ("url", "alternate"):
            if row.get(field) and (row["venue"], row["year"], clean(row["title"]), row["source"], row[field]) not in events:
                broken.append([tag, "unknown official link", field])
        if (row["url"], row["digest"]) not in originals:
            broken.append([tag, "unverified source hash"])
        if success.get(tag, {}).get("sha256") != row["digest"]:
            broken.append([tag, "unverified rendering"])
    aliases = 0
    for tag, log in success.items():
        source = ROOT / "records" / (tag + ".json")
        if not source.is_file() or read(source).get("digest") != log["sha256"] or (log["url"], log["sha256"]) not in originals:
            broken.append([tag, "inconsistent source record"])
        if tag in active or tag in excluded or tag in pending:
            continue
        if log["url"] in other:
            aliases += 1
        else:
            broken.append([tag, "unused attachment"])
    keys = Counter((r["venue"], r["year"], clean(r["title"])) for r in rows)
    return dict(raw=len(success), consolidated=aliases, excluded_rendered=len(excluded & success.keys()),
                pending=len(pending), papers=len(keys), paired=sum(v == 2 for v in keys.values()),
                relabeled=sum(r["id"].endswith("-slides") and r["kind"] == "poster" for r in rows),
                alternate_links=len(other))


def inspect(rows, verify):
    broken, seen, duplicate = [], {}, []
    colors, blank = [], []
    bytes_by_type = Counter()
    by_type = Counter()
    evidence = []
    sources = provenance(rows, broken) if verify else None
    for row in rows:
        tag = row["id"]
        by_type[row["kind"]] += 1
        if not 1 <= row["cover"] <= len(row["pages"]):
            broken.append([tag, "cover"])
        if (row["kind"] == "poster") != (len(row["pages"]) == 1):
            broken.append([tag, "page count"])
        for i, info in enumerate([{"path": row["thumb"]}, *row["pages"]]):
            path = ROOT / info["path"]
            if not path.is_file():
                broken.append([tag, i, "missing"])
                continue
            bytes_by_type[row["kind"] if i else "thumb"] += path.stat().st_size
            if i and len(info["palette"]) < 4:
                colors.append([tag, i])
            if not verify:
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            evidence.append(f"{digest}  {info['path']}\n")
            if i and digest in seen and seen[digest][0] != tag:
                duplicate.append([seen[digest], [tag, i]])
            if i:
                seen[digest] = [tag, i]
            try:
                with Image.open(path) as image:
                    image.load()
                    if i and image.size != (info["w"], info["h"]):
                        broken.append([tag, i, "size"])
                    if not i and (image.width > 680 or image.height > 500):
                        broken.append([tag, "thumbnail size"])
                    if i:
                        low, high = image.convert("L").getextrema()
                        if high - low < 30:
                            blank.append([tag, i])
            except Exception as e:
                broken.append([tag, i, str(e)])
    report = dict(materials=dict(by_type), pages=sum(len(r["pages"]) for r in rows), verified=verify, bytes=dict(bytes_by_type),
                  broken=broken, repeats_across_sources=duplicate, low_color=colors, low_contrast=blank)
    if verify:
        report.update(provenance=sources, checked_at=now(), verified=not broken and not duplicate and not sources["pending"])
    print(dump({k: len(v) if isinstance(v, list) else v for k, v in report.items()}))
    if verify:
        write(ROOT / "media.sha256", "".join(evidence))
    write(ROOT / ("verified.json" if verify else "current.json"), json.dumps(report, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--sheets", action="store_true")
    parser.add_argument("--deck", nargs="+", default=[])
    parser.add_argument("--latest", type=int)
    parser.add_argument("--range", type=int, nargs=2, metavar=("FIRST", "LAST"))
    parser.add_argument("--compact", action="store_true")
    opts = parser.parse_args()
    rows = [json.loads(s) for s in (ROOT / "ready.jsonl").read_text("utf-8").splitlines() if s]
    inspect(rows, opts.verify)
    files = sorted((ROOT / "records").glob("*.json"), key=lambda path: path.stat().st_mtime)
    records = [read(f) for f in (files[-opts.latest:] if opts.latest else files)]
    if opts.range:
        logs = [json.loads(s) for s in (ROOT / "results.jsonl").read_text("utf-8").splitlines() if s]
        seen = list(dict.fromkeys(r["id"] for r in logs if r["code"] == "OK"))
        selected = set(seen[opts.range[0]-1:opts.range[1]])
        records = [v for v in records if v["id"] in selected]
        print("Inspected range", opts.range, "of", len(seen), "items")
    if opts.sheets:
        latest = {r["id"] for r in records}
        if opts.compact:
            published = {r["id"]:r for r in rows}
            items = []
            for raw in records:
                item = published.get(raw["id"], raw)
                label = f"{item['id'].rsplit('-',1)[0]} {item['cover']}/{len(item['pages'])}"
                if item["id"] not in published:
                    label += " *" + ",".join(raw.get("flags", []))
                items.append((label, item["thumb"]))
            sheet("compact", items, 5, 6, 310, 174)
            return
        for kind in ("poster", "slides", "pending"):
            items = []
            for item in (records if kind == "pending" else rows):
                if item["id"] not in latest:
                    continue
                flagged = bool(item.get("flags"))
                if kind == "pending":
                    if not flagged:
                        continue
                elif item["kind"] != kind:
                    continue
                label = f"{item['id'].rsplit('-',1)[0]} {item['cover']}/{len(item['pages'])} {','.join(item.get('flags',[]))}"
                items.append((label, item["thumb"]))
            sheet(kind, items, 4, 5, 402, 235)
    for key in opts.deck:
        item = read(ROOT / "records" / f"{key}.json")
        sheet(key, [(f"{i} / {len(item['pages'])}", r["path"]) for i, r in enumerate(item["pages"], 1)], 4, 6, 365, 219)


if __name__ == "__main__":
    main()
