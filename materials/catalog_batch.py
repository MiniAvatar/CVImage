import argparse
from collections import Counter
import datetime as dt
import gzip
import json
import re
import shutil
import time
from urllib.parse import urlsplit
import collect
from events import ROOT, clean, dump, logs, read, records, SITES, write
from inspect_media import sheet


def snapshot():
    library = json.loads(gzip.decompress((ROOT.parent / "catalog" / "library.json.gz").read_bytes()))
    papers = {p["id"]: p for p in library["papers"] if p["figures"] and p["venue"] in SITES}
    jobs, conflicts = collect.match_papers(papers.values())
    print("Catalogue", len(papers), "conference papers", len(jobs), "attachments", len(conflicts), "unresolved", flush=True)
    picks = {key.split("-")[0] for key in library.get("picks", [])}
    return papers, jobs, picks


def available(papers, jobs, picks, slides, posters, paused):
    history = {r["id"] for r in records(ROOT / "results.jsonl")}
    decisions = collect.decisions()
    present = set()
    counts = Counter()
    seen = set()
    for path in (ROOT / "records").glob("*.json"):
        row = read(path)
        change = decisions.get(row["id"], {})
        if change.get("reject"):
            continue
        kind = change.get("kind", "poster" if len(row["pages"]) == 1 else row["kind"])
        key = (row["venue"], row["year"], clean(row["title"]))
        present.add((*key, kind))
        seen.add(key)
        counts[row["venue"], row["year"], kind] += 1
    pool = {}
    for key, job in jobs.items():
        venue = job["venue"]
        yr = job["year"]
        kind = job["kind"]
        pid = job["pid"]
        paper = papers[pid]
        name = clean(paper["title"])
        index = (venue, yr, name)
        if key in history or key in decisions or (*index, kind) in present or venue in paused:
            continue
        if any(a["type"] == kind for a in paper.get("assets", [])):
            continue
        if kind == "slides" and (*index, "poster") in present:
            continue
        if not any(clean(a) and clean(a) in clean(paper["authors"]) for a in job["event_authors"]):
            continue
        if (ROOT / "records" / (key + ".json")).exists():
            continue
        if not re.fullmatch("https://" + re.escape(SITES[venue][0]) + "/virtual/" + str(yr) + "/(poster|oral)/[0-9]+", job["source"]):
            continue
        figs = paper["figures"]
        quality = max((f["quality"] for f in figs if f["category"] == "\u65b9\u6cd5\u4e3b\u56fe"), default=0)
        colors = max((len(f["palette"]) for f in figs), default=0)
        visual = min(quality, 100) / 100 + min(9, len(figs)) * .04 + colors * .035
        named = bool(re.search(r"^\S{2,23}:", paper["title"]))
        priority = .3 * named + .7 * visual + 1.7 * (pid in picks) + .55 * (index in seen)
        task = next(iter(paper.get("tasks", [])), "")
        pool[pid, kind] = dict(job, route="catalog", task=task, rank=round(priority, 2))
    limits = dict(slides=slides, poster=posters)
    selected = []
    used = set()
    tasks = Counter()
    tally = Counter()
    venue_count = Counter()
    for _ in range(sum(limits.values())):
        best = None
        for (pid, kind), row in pool.items():
            venue = row["venue"]
            year = row["year"]
            if pid in used or tally[kind] >= limits[kind]:
                continue
            if kind == "poster" and (pid, "slides") in pool and tally["slides"] < limits["slides"]:
                continue
            balance = (counts[venue, year, kind] + 1) / (9 if kind == "slides" else 20)
            style = .22 * tasks[row["task"], kind] + .06 * venue_count[venue]
            spacing = 2.9 * int(bool(selected) and venue == selected[-1]["venue"])
            spacing += .9 * int(len(selected) >= 2 and venue == selected[-2]["venue"])
            stage = 5 * tally[kind] / limits[kind]
            rank = (round(balance + style + spacing + stage - row["rank"], 4), pid)
            if best is None or rank < best[0]:
                best = rank, row
        if not best:
            break
        row = best[1]
        pid, kind = row["pid"], row["kind"]
        if kind == "slides" and (pid, "poster") in pool and pool[pid, "poster"]["source"] == row["source"]:
            row["poster_link"] = pool[pid, "poster"]["url"]
        used.add(pid)
        tasks[row["task"], kind] += 1
        counts[row["venue"], row["year"], kind] += 1
        tally[kind] += 1
        venue_count[row["venue"]] += 1
        selected.append(row)
    return selected


def current_work():
    return [r for r in records(ROOT / "batches.jsonl") if r.get("source") == "catalog"]


def review(batch):
    output = []
    for row in current_work():
        if row.get("batch") != batch:
            continue
        path = ROOT / "records" / (row["id"] + ".json")
        if path.is_file():
            item = read(path)
            n = len(item["pages"])
            label = item["id"].rsplit("-", 1)[0]
            status = ",".join(item.get("flags", []))
            if n > 1:
                output.append((label + " 1/" + str(n) + " " + status, item["pages"][0]["path"]))
            output.append((label + " " + str(item["cover"]) + "/" + str(n) + " " + status, item["thumb"]))
            print(label, n, item["title"][:94], item.get("overlap", ""), item.get("empty", []), flush=True)
    sheet("batch-" + str(batch), output, 4, 5, 380, 200)


def run(args):
    start = time.time()
    deadline = dt.datetime.fromisoformat(args.until).timestamp()
    if args.review:
        review(args.batch)
        return
    if args.fetch and any(x.get("batch") == args.batch for x in current_work()):
        raise ValueError("Use a new batch number")
    blocked = set(args.skip)
    attempts = {r["id"] for r in current_work()}
    for r in records(ROOT / "results.jsonl"):
        if r["id"] in attempts and r["code"] in collect.BLOCKED:
            blocked.add(r["id"].split("-")[0])
    papers, jobs, picks = snapshot()
    plan = available(papers, jobs, picks, args.slides, args.posters, blocked)
    print("Selection", dict(Counter((r["venue"], r["year"], r["kind"]) for r in plan)), flush=True)
    if not args.fetch:
        for r in plan:
            print(r["id"], r["title"])
        return
    token = ROOT / ("catalog-plan-" + str(args.batch) + ".jsonl")
    if token.exists():
        raise ValueError("Plan already exists")
    write(token, "".join(dump(r) + "\n" for r in plan))
    previous = {}
    for r in records(ROOT / "network.jsonl"):
        previous[urlsplit(r["url"]).hostname] = dt.datetime.fromisoformat(r["time"]).timestamp()
    save = collect.save_webp
    def bounded(im, path, quality):
        if bytes_left[0] < 10 * collect.MIB:
            raise OSError("Insufficient remaining space for page")
        name = save(im, path, quality)
        bytes_left[0] -= path.stat().st_size
        return name
    collect.save_webp = bounded
    missed = Counter()
    tally = Counter()
    for i, row in enumerate(plan):
        host = urlsplit(row["url"]).hostname
        venue = row["venue"]
        if venue in blocked:
            continue
        time.sleep(max(0, previous.get(host, 0) + 12 - time.time()))
        space = collect.storage()
        free = shutil.disk_usage(ROOT).free / 1024**3
        if time.time() >= deadline or space > args.limit - 79 or free < 300.1:
            print("Stopping at boundary", space, free, flush=True)
            break
        logs("batches.jsonl", dict(batch=args.batch, source="catalog", id=row["id"], pid=row["pid"], task=row["task"]))
        bytes_left = [(args.limit - space - 55) * collect.MIB]
        result = collect.collect(row, False, 300)
        previous[host] = time.time()
        tally[result] += 1
        if result != "OK":
            missed[venue] += 1
            if result in collect.BLOCKED or missed[venue] >= 3:
                blocked.add(venue)
        else:
            missed[venue] = 0
        print(i + 1, row["id"], result, round(time.time() - start, 1), round(space, 2), flush=True)
    print("Batch complete", dict(tally), sorted(blocked), round(collect.storage(), 2), flush=True)
    review(args.batch)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--slides", type=int, default=24)
    parser.add_argument("--posters", type=int, default=14)
    parser.add_argument("--batch", type=int, default=1)
    parser.add_argument("--skip", nargs="*", default=[])
    parser.add_argument("--limit", type=float, required=True)
    parser.add_argument("--until", required=True)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--review", action="store_true")
    run(parser.parse_args())

