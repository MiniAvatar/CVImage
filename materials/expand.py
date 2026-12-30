from collections import Counter
import argparse
import datetime as dt
import shutil
import time
from urllib.parse import urlsplit
from collect import BLOCKED, META_DIR, MIB, collect, decisions, match_papers, release, storage
from events import ROOT, clean, dump, fixes, logs, read, records, write

DATA = ROOT.parent / "data"
RATES = {
    ("ICML", 2025): (66, 31),
    ("CVPR", 2026): (58, 5),
    ("ICCV", 2025): (83, 61),
    ("ICLR", 2026): (41, 25),
    ("ICML", 2026): (17, 12),
    ("NeurIPS", 2026): (18, 12),
}
MAX_WORK = 0.9 * 1024


def eligible(verified_only=False):
    pilot = {r["id"]: r for r in records(DATA / "pilot.jsonl")}
    verified = {r["id"]: r for r in records(DATA / "records")}
    if verified_only:
        plan = {}
        pilot = {pid: row for pid, row in pilot.items() if pid in verified}
    else:
        plan = {pid: source for pid, source, _ in records(DATA / "art-plan.jsonl") if source in {"r37", "fig1"}}
    papers = {r["id"]: r for r in records(DATA / "candidates.jsonl") if r["id"] in plan}
    papers.update(pilot)
    papers.update(verified)
    for path in (DATA / "records").glob("*.json"):
        if path.stem not in verified:
            papers.pop(path.stem, None)
    for pid, edit in fixes("papers.tsv").items():
        if edit[0] in {"hold", "omit"}:
            papers.pop(pid, None)
        elif edit[0] == "tasks" and pid in papers:
            papers[pid]["tasks"] = edit[1:]
    sources = {}
    for pid in papers:
        sources[pid] = "pilot" if pid in pilot else "verified" if pid in verified else plan[pid]
    return papers, sources


def done():
    found = {}
    edits = decisions()
    for marker in META_DIR.glob("*.json"):
        item = read(marker)
        change = edits.get(item["id"], {})
        if change.get("reject"):
            continue
        kind = change.get("kind", "poster" if len(item["pages"]) == 1 else "slides")
        found[clean(item["title"]), kind] = item
    return found


def last_seen():
    history = {r["id"]: r for r in records(ROOT / "results.jsonl")} if (ROOT / "results.jsonl").is_file() else {}
    recent = {}
    if (ROOT / "network.jsonl").is_file():
        for r in records(ROOT / "network.jsonl"):
            host = urlsplit(r["url"]).hostname
            recent[host] = dt.datetime.fromisoformat(r["time"]).timestamp()
    return history, recent


def selection(opts, paused, retry):
    papers, source = eligible(opts.verified_only)
    by_title = {clean(r["title"]): pid for pid, r in papers.items()}
    jobs, conflicts = match_papers(papers.values())
    write(ROOT / "expansion-conflicts.jsonl", "".join(dump(r) + "\n" for r in conflicts))
    completed = done()
    attempts, recent = last_seen()
    numbers = Counter()
    venues = Counter()
    tasks = Counter()
    present = set()
    for (title, kind), row in completed.items():
        pid = by_title.get(title)
        if not pid:
            continue
        present.add((pid, kind))
        numbers[kind] += 1
        task = (papers[pid].get("tasks") or [""])[0]
        tasks[task, kind] += 1
        if source[pid] != "pilot":
            venues[(row["venue"], row["year"]), kind] += 1
    pool = {}
    edits = decisions()
    for key, row in jobs.items():
        if edits.get(key, {}).get("reject"):
            continue
        pid, kind = row["pid"], row["kind"]
        prev = attempts.get(key)
        if prev and (prev["code"] in BLOCKED or prev["code"] == "OK" or not retry):
            continue
        if row["venue"] in paused or (clean(row["title"]), kind) in completed:
            continue
        item = dict(row, route=source[pid], task=(papers[pid].get("tasks") or [""])[0])
        pool[pid, kind] = item
    for (pid, kind), row in pool.items():
        if kind == "slides" and (pid, "poster") in pool:
            row["poster_link"] = pool[pid, "poster"]["url"]
    limits = dict(poster=opts.posters, slides=opts.slides)
    has_slides = any(k[1] == "slides" for k in pool)
    batch = []
    used = set()
    routes = {"pilot": -9.0, "verified": -1.6, "r37": 0, "fig1": .31}
    for _ in range(opts.batch):
        best = None
        for (pid, kind), row in pool.items():
            if pid in used or numbers[kind] >= limits[kind]:
                continue
            remaining = max(opts.slides - numbers["slides"], 0)
            if has_slides and kind == "poster" and row["route"] != "pilot" and limits["poster"] - numbers["poster"] < .42 * remaining:
                continue
            if kind == "poster" and (pid, "slides") in pool and numbers["slides"] < opts.slides:
                continue
            source_id = row["route"]
            venue = (row["venue"], row["year"])
            weight = RATES.get(venue, (10, 5))[int(kind == "slides")]
            stage = routes[source_id] + venues[venue, kind] / weight
            balance = .75 * numbers[kind] / max(1, limits[kind])
            diversity = .012 * min(tasks[row["task"], kind], 24)
            prior = -.12 if (pid, "slides") in present or (pid, "poster") in present else 0
            named = -.025 if 2 <= len(row["title"].split(":")[0]) <= 19 else 0
            same = .075 if batch and row["venue"] == batch[-1]["venue"] else 0
            rank = round(stage + balance + diversity + prior + named + same, 5), pid
            if best is None or rank < best[0]:
                best = rank, row
        if best is None:
            break
        row = best[1]
        kind = row["kind"]
        used.add(row["pid"])
        batch.append(row)
        numbers[kind] += 1
        venues[(row["venue"], row["year"]), kind] += 1
        tasks[row["task"], kind] += 1
    write(ROOT / "next-batch.jsonl", "".join(dump(row) + "\n" for row in batch))
    summary = Counter((r["route"], r["venue"], r["year"], r["kind"]) for r in batch)
    print("Eligible papers", len(papers), "pending jobs", len(pool), "planned", len(batch), dict(summary), flush=True)
    return batch, recent


def guard(limit, reserve_gib):
    boundary = reserve_gib * 1024**3 + 72 * MIB
    free = shutil.disk_usage(ROOT).free
    if free < boundary:
        print("DISK PAUSE", round(free / 1024**3, 2), "GiB free, rechecking in 6 minutes", flush=True)
        time.sleep(360)
        free = shutil.disk_usage(ROOT).free
    if free < boundary:
        print("DISK STOP", round(free / 1024**3, 2), "GiB free", flush=True)
        return False
    amount = storage()
    if amount >= min(limit, MAX_WORK - 72):
        print("WORKSPACE STOP", round(amount, 2), "MiB", flush=True)
        return False
    return True


def run(opts):
    blocked = set()
    failures, total = Counter(), Counter()
    for cycle in range(opts.batches):
        if not opts.plan_only and not guard(opts.max_mib, opts.reserve_gib):
            break
        batch, last = selection(opts, blocked, cycle == 0 and opts.retry)
        if not batch or opts.plan_only:
            break
        for n, row in enumerate(batch, 1):
            venue = row["venue"]
            if venue in blocked:
                continue
            host = urlsplit(row["url"]).hostname
            pause = max(0, last.get(host, 0) + max(11, opts.interval) - time.time())
            if pause:
                time.sleep(pause)
            if not guard(opts.max_mib, opts.reserve_gib):
                release()
                return
            logs("batches.jsonl", dict(batch=cycle + 1, source=row["route"], id=row["id"], pid=row["pid"], task=row["task"]))
            result = collect(row, False, opts.reserve_gib)
            last[host] = time.time()
            total[result] += 1
            if result != "OK":
                failures[venue] += 1
                print("Failed", row["id"], result, flush=True)
                if result in BLOCKED or failures[venue] >= 4:
                    blocked.add(venue)
                    print("Paused", venue, flush=True)
            else:
                failures[venue] = 0
            if n % 8 == 0 or n == len(batch):
                release()
                print("Batch", cycle + 1, n, "/", len(batch), dict(total), "workspace MiB", round(storage(), 1),
                      "disk GiB", round(shutil.disk_usage(ROOT).free / 1024**3, 1), flush=True)
    if not opts.plan_only:
        release()
    print("Expansion complete", dict(total), "paused", sorted(blocked), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--batches", type=int, default=1)
    parser.add_argument("--posters", type=int, default=395)
    parser.add_argument("--slides", type=int, default=175)
    parser.add_argument("--interval", type=float, default=12)
    parser.add_argument("--max-mib", type=int, default=845)
    parser.add_argument("--reserve-gib", type=float, default=13)
    parser.add_argument("--verified-only", action="store_true")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--retry", action="store_true")
    run(parser.parse_args())
