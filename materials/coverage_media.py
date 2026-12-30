from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
import argparse
import csv
import html
import io
import json
import re
from events import ROOT, SITES, clean, dump, fixes, now, records, write


def lines(path):
    if not path.is_file():
        return
    with path.open(encoding="utf-8-sig") as f:
        for s in f:
            if s.strip():
                yield json.loads(s)


def key(r):
    return r["venue"], int(r["year"]), clean(r["title"])


class VideoListing(HTMLParser):
    def __init__(self):
        super().__init__()
        self.url = None
        self.entries = {}
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        href = dict(attrs).get("href", "")
        if re.fullmatch(r"/virtual/2026/poster/[0-9]+", href):
            self.url = "https://cvpr.thecvf.com" + href
            self.parts = []

    def handle_data(self, data):
        if self.url:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.url:
            title = html.unescape(" ".join(self.parts).strip())
            self.entries[("CVPR", 2026, clean(title))] = (title, self.url)
            self.url = None


def reconcile(seen, selected, counts):
    data = ROOT.parent / "data"
    known = {key(r): r["id"] for r in lines(data / "pilot.jsonl")}
    edits = fixes("papers.tsv")
    reported = []
    for identity, media in selected.items():
        if identity in seen:
            continue
        item = media[0]
        source = json.loads((ROOT / "records" / (item["id"] + ".json")).read_bytes())
        pid = source.get("pid") or known.get(identity)
        decision = edits.get(pid, [""])[0]
        if decision in {"hold", "omit"}:
            reason = decision
        elif not pid or not (data / "records" / (pid + ".json")).is_file():
            reason = "no_paper_record"
        else:
            reason = "no_eligible_figure_or_metadata_mismatch"
        reported.append(dict(id=pid, venue=item["venue"], year=item["year"], title=item["title"], reason=reason,
                             materials=[r["id"] for r in media]))
    stats = dict(checked_at=now(), covered=counts, unmatched=reported)
    write(ROOT / "release_status.json", json.dumps(stats, ensure_ascii=False, indent=2) + "\n")


def coverage(paths, prefix):
    linked = VideoListing()
    video = ROOT / "lists/CVPR-2026-videos.html"
    if video.is_file():
        linked.feed(video.read_text("utf-8"))
        write(ROOT / "cvpr26_program.jsonl", "".join(dump(dict(venue="CVPR", year=2026, title=t, source=u,
             list="https://cvpr.thecvf.com/Conferences/2026/Videos")) + "\n" for t, u in linked.entries.values()))
    available = defaultdict(list)
    for r in lines(ROOT / "events.jsonl"):
        available[key(r)].append(r)
    no_media = {key(r): r["source"] for r in lines(ROOT / "unlisted.jsonl")}
    excluded = {row["id"] for row in lines(ROOT / "excluded.jsonl")}
    endpoint = {row["url"]: ("excluded" if row["id"] in excluded else row["code"]) for row in lines(ROOT / "results.jsonl")}
    selected = defaultdict(list)
    for r in lines(ROOT / "ready.jsonl"):
        selected[key(r)].append(r)
    seen = set()
    detail = []
    summary = defaultdict(Counter)
    for path in paths:
        for paper in records(path):
            identity = key(paper)
            if identity in seen:
                continue
            seen.add(identity)
            venue, year, _ = identity
            events = available.get(identity, [])
            actual = selected.get(identity, [])
            src = (events[0]["source"] if events else no_media.get(identity) or
                   linked.entries.get(identity, ("", ""))[1] or paper.get("virtual", ""))
            listed = {r[k] for r in events for k in ("poster", "slides") if r[k]}
            raw_poster = any(r["poster"] for r in events)
            raw_slide = any(r["slides"] for r in events)
            posters = [r for r in actual if r["kind"] == "poster"]
            decks = [r for r in actual if r["kind"] == "slides"]
            active = {r["url"] for r in actual} | {r["alternate"] for r in actual if r.get("alternate")}
            remaining = sorted(listed - active)
            if actual:
                status = "ready"
            elif listed:
                states = {endpoint.get(url) for url in remaining}
                if "OK" in states:
                    status = "review"
                elif None in states:
                    status = "pending"
                elif states == {"excluded"}:
                    status = "excluded"
                elif "render_error" in states:
                    status = "render_error"
                else:
                    status = "download_failed"
            elif identity in no_media:
                status = "no_media_in_event"
            elif venue not in SITES:
                status = "outside_event_sources"
            elif identity in linked.entries:
                status = "program_link_only"
            else:
                status = "not_matched"
            extra = " | ".join(f"{endpoint.get(url, 'pending')} {url}" for url in remaining)
            output = dict(id=paper.get("id", ""), venue=venue, year=year, title=paper["title"], event=src,
                          declared_poster=int(raw_poster), declared_slides=int(raw_slide), status=status,
                          poster=posters[0]["url"] if posters else "", slides=decks[0]["url"] if decks else "",
                          slide_pages=sum(len(d["pages"]) for d in decks), other=extra)
            detail.append(output)
            for label in (f"{venue} {year}", "all"):
                count = summary[label]
                count.update(dict(records=1, linked_events=int(bool(src)), with_files=int(bool(listed)),
                                  declared_poster=int(raw_poster), declared_slides=int(raw_slide), posters=len(posters),
                                  decks=len(decks), slide_pages=output["slide_pages"]))
                count[status] += 1
    if not detail:
        raise ValueError("No paper records")
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(detail[0]))
    writer.writeheader()
    writer.writerows(detail)
    write(ROOT / f"{prefix}.csv", "\ufeff" + out.getvalue())
    write(ROOT / f"{prefix}.json", json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    if prefix == "coverage_release":
        reconcile(seen, selected, summary["all"])
    print(dump(summary["all"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--papers", nargs="+", type=Path, required=True)
    parser.add_argument("--prefix", choices=("pilot", "current", "release", "all_sources"), default="current")
    args = parser.parse_args()
    coverage(args.papers, "coverage_" + args.prefix)
