import argparse
import collections
import csv
import datetime
import hashlib
import io
import json
import re

from columns import LOG, ORDER, PLAN, atomic, project
from db_stream import SPECS, member_name
from diagram import PARQUET, catalog, metadata
from join import DATA, ROOT, db, norm, rows

def diagnostics():
    completed={}
    if LOG.is_file():
        for record in rows(LOG):
            if record['event']=='finished':
                completed[record['file']]=record['digest']
    for filename,digest in completed.items():
        if not re.fullmatch(r'group\d+\.(head|cap)',filename):
            raise ValueError('unexpected cache name')
        if hashlib.sha256((ROOT/filename).read_bytes()).hexdigest()!=digest:
            raise ValueError(f'cached metadata changed in {filename}')
    remaining=list(project())
    heads=list(project(True))
    status=json.loads(PLAN.read_bytes())['state']if PLAN.exists() else 'unknown'
    return dict(caption_groups_remaining=len(remaining),title_groups_remaining=len(heads),metadata_state=status,full=not remaining and not heads,required_groups=len(ORDER),source=PARQUET)

def refs(p):
    keys=[('title',norm(p['title']))]
    if p.get('doi'):
        keys.append(('doi',p['doi'].lower()))
    if p.get('arxiv'):
        keys.append(('arxiv',p['arxiv'].split('v')[0]))
    return keys

def current():
    base=db()
    remaining={r['id'] for r in base.values()}
    old=set()
    for r in rows(DATA/'candidates.jsonl'):
        if r['id'] not in remaining:
            old.update(refs(r))
    eligible={}
    for k,p in base.items():
        if k[0] not in ('iclr','icml','neurips') or k[1] not in (2024,2025):
            continue
        if p['id'] not in remaining or any(ref in old for ref in refs(p)):
            continue
        eligible[k]=p
    return eligible

def outcomes():
    latest={}
    for f in sorted((DATA.parent/'logs').glob('*-paper.jsonl')):
        with f.open(encoding='utf8') as fp:
            for line in fp:
                if not line.endswith('\n'):
                    break
                r=json.loads(line)
                k=r.get('id')
                if k and r.get('time',0)>=latest.get(k,(0,None))[0]:
                    latest[k]=(r.get('time',0),r.get('event'))
    return {k:v for k,(t,v) in latest.items()}

def portfolios(stats):
    frontier=[(0,0,0,())]
    for s in stats:
        extra=[(n+s['bytes'],k+s['papers'],f+s['figures'],keys+(s['archive'],)) for n,k,f,keys in frontier]
        choices=frontier+extra
        frontier=[]
        for point in sorted(choices,key=lambda d:(d[0],-d[1],-d[2])):
            if not frontier or point[1]>frontier[-1][1]:
                frontier.append(point)
    output=[]
    for limit in (100,150,250,500,1000,2000,5000,7500,10000):
        size,n,f,archives=max((v for v in frontier if v[0]<=limit*1000000),key=lambda d:d[1])
        output.append(dict(budget_MB=limit,bytes=size,papers=n,figures=f,archives=archives))
    return output

def ranked():
    report=diagnostics()
    base=current()
    audit=collections.Counter()
    selected=catalog(base,audit=audit)
    papers={p['id']:p for p in base.values()}
    by_id=collections.defaultdict(set)
    sources=collections.defaultdict(set)
    for r in selected:
        member_name(r,SPECS[r['archive']])
        for k in refs(papers[r['pid']]):
            by_id[k].add(r['pid'])
        sources[r['pid']].add((r['dataset_id'],r['archive']))
    ambiguous={pid for ids in by_id.values() if len(ids)>1 for pid in ids}|{pid for pid,t in sources.items()if len(t)>1}
    items=[r for r in selected if r['pid'] not in ambiguous]
    direct={r['pid'] for r in rows(ROOT/'r37_extra.jsonl')} if (ROOT/'r37_extra.jsonl').exists() else set()
    pdf={p['id'] for p in rows(DATA/'pdf-plan.jsonl')}if (DATA/'pdf-plan.jsonl').exists() else set()
    events=outcomes()
    papers_with_art={f.stem for f in (DATA/'records').rglob('*.json')}|{f.stem.split('-')[0] for f in (DATA/'art').rglob('*.json')}
    items=[r for r in items if r['pid'] not in papers_with_art and events.get(r['pid'])!='ok']
    grouped=collections.defaultdict(list)
    unique=set()
    for r in items:
        if r['member'] in unique:
            raise ValueError('duplicate member')
        unique.add(r['member'])
        grouped[r['archive']].append(r)
    stats=[]
    for name,spec in SPECS.items():
        group=grouped[name]
        ids={r['pid']for r in group}
        count=len(ids)
        size=spec['size']
        stats.append(dict(
            archive=name,papers=count,figures=len(group),bytes=size,MB=round(size/1e6,2),
            papers_per_GB=round(count*1e9/size,2),MB_per_paper=round(size/1e6/count,3)if count else '',
            outside_pdf_plan=len(ids-pdf),in_pdf_plan=len(ids&pdf),direct_r37=len(ids&direct),
            prior_pdf_issue=sum(events.get(pid)in ('empty','missing') for pid in ids),
            new_after_r37=len(ids-direct),fig1_papers=len({r['pid'] for r in group if r['number']==1}),
            method_candidates=len({r['pid']for r in group if re.search(r'\b(?:overview|pipeline|architecture|framework|workflow)\b',r['caption'],re.I)}),
            sha256=spec['sha256']))
    stats.sort(key=lambda s:(-s['papers']/s['bytes'],s['bytes']))
    uniq={r['pid']for r in items}
    if sum(s['papers']for s in stats)!=len(uniq):
        raise ValueError('paper appears across decisions')
    source_rows=collections.Counter()
    source_papers=collections.defaultdict(set)
    for r in metadata():
        key=r['venue']+str(r['year'])
        source_rows[key]+=1
        source_papers[key].add(r['platform_id'])
    report.update(time_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        eligible_papers=len(papers),matched_papers=len(uniq),matched_figures=len(items),
        acquisition_bytes=sum(r['bytes']for r in stats if r['papers']),
        pending_pdf=len(uniq&pdf),separate_r37=len(uniq&direct),
        pdf_outcomes=dict(collections.Counter(events.get(pid,'untried')for pid in uniq)),
        ambiguous=sorted(ambiguous),audit=dict(audit),indexed_rows=dict(source_rows),
        indexed_papers={k:len(v)for k,v in source_papers.items()},by_title_origin=dict(collections.Counter(r['title_basis']for r in items)),
        by_conference=dict(collections.Counter(papers[pid]['venue']+str(papers[pid]['year'])for pid in uniq)),packages=stats,budgets=portfolios(stats))
    return report,[r for s in stats for r in sorted(grouped[s['archive']],key=lambda r:r['member'])]

def publish(partial=False):
    report,items=ranked()
    if not partial and not report['full']:
        raise ValueError('metadata incomplete; use --partial to inspect current results')
    name='partial' if partial else 'diagram'
    fp=io.StringIO(newline='')
    writer=csv.DictWriter(fp,fieldnames=report['packages'][0].keys())
    writer.writeheader()
    writer.writerows(report['packages'])
    atomic(ROOT/(name+'_budget.csv'),fp.getvalue().encode('utf-8-sig'))
    atomic(ROOT/(name+'_summary.json'),json.dumps(report,ensure_ascii=False,indent=1).encode())
    if not partial:
        atomic(ROOT/'diagram_queue.jsonl',b''.join(json.dumps(r,ensure_ascii=False,separators=(',',':')).encode()+b'\n'for r in items))
        atomic(ROOT/'BATCHES.md',summary(report).encode('utf8'))
    print(report['matched_papers'],report['matched_figures'],report['by_conference'],report['pending_pdf'],report['separate_r37'])
    for s in report['packages']:
        print(s['archive'],s['papers'],s['figures'],s['MB'],s['papers_per_GB'])
    return report

def summary(report):
    def label(path):
        venue,year=path[5:].split('_')[:2]
        section=path.removesuffix('.tar.gz').split('_')[-1]
        return f'{venue} {year} {section}'
    lines=[
        '# DiagramBank 图包选择','',
        f"统计时间为 {report['time_utc']}。已核对 2024、2025 年 ICLR、ICML 和 NeurIPS 的 {sum(report['indexed_rows'].values()):,} 张图文索引。排除主流程已完成论文与已有图包计划后，剩余 **{report['matched_papers']:,} 篇、{report['matched_figures']:,} 条候选**。其中 {report['pending_pdf']:,} 篇也列在 PDF 计划，{report['separate_r37']} 篇另有 r37 单图来源。数据表示可提前补图的论文数，尚未计作已下载或已上线。",'',
        f"18 个相关图包共 {report['acquisition_bytes']/1e9:.3f} GB。按每 GB 可新增的不同论文数降序排列。按期刊或会议归属计数时，同一论文只计算一次。口头报告、重点报告和海报均指论文录用类别。",'',
        '| 图包 | 待处理论文 | 候选图 | 下载 MB | 篇数/GB | 已遇 PDF 缺失或空白 |',
        '|---|---:|---:|---:|---:|---:|']
    for p in report['packages']:
        lines.append(f"| {label(p['archive'])} | {p['papers']} | {p['figures']} | {p['MB']:.2f} | {p['papers_per_GB']:.2f} | {p['prior_pdf_issue']} |")
    lines.extend(['','## 指定下载量下覆盖最多论文的组合','',
        '| 预算 MB | 实际 MB | 论文 | 图 | 图包 |','|---:|---:|---:|---:|---|'])
    for b in report['budgets']:
        labels='、'.join(map(label,b['archives']))
        lines.append(f"| {b['budget_MB']} | {b['bytes']/1e6:.2f} | {b['papers']} | {b['figures']} | {labels} |")
    lines.extend(['','按十进制 GB、MB 计算。使用单连接串行处理时只需要为当前压缩包和输出图片保留空间。读入图片后仍需复核裁图质量与正文误截。','',
        '参见[取图接口与证据边界](DIAGRAMBANK.md)、[逐包字节和 SHA-256](diagram_budget.csv)、[完整统计](diagram_summary.json)和[公开来源](https://huggingface.co/datasets/ghzlmc/DiagramBank-Anon/tree/f2219ed0945c53f7fd4ebfd3ba6797e8d7d1a190/data)。',''])
    return '\n'.join(lines)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--partial',action='store_true')
    publish(ap.parse_args().partial)
